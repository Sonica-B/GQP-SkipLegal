# extractor.py  (OpenAI integration)
import os
import json
import base64
import io
from typing import Dict, Any, List, Tuple

import pypdfium2 as pdfium
from PIL import Image

from openai import OpenAI

# path to templates folder (relative to this file)
TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "templates")

TEMPLATE_REGISTRY: Dict[str, Dict[str, str]] = {
    "i129": {"document_type": "I-129 H-1B Petition", "template_file": "i129_h1b_petition.json"},
    "passport": {"document_type": "Passport", "template_file": "passport.json"},
    "visa": {"document_type": "US Visa", "template_file": "us_visa.json"},
    "i94": {"document_type": "Form I-94", "template_file": "i_94.json"},
    "employment": {"document_type": "Employment Letter", "template_file": "employment_letter.json"},
    "resume": {"document_type": "Resume", "template_file": "resume.json"},
    "transcript": {"document_type": "School Transcript", "template_file": "school_transcripts.json"},
    "diploma": {"document_type": "Diploma", "template_file": "diplomas.json"},
    "marriage": {"document_type": "Marriage Certificate", "template_file": "marriage_certificate.json"},
    "tax": {"document_type": "Corporate Tax Return", "template_file": "corporate_tax_returns.json"},
    "proof": {"document_type": "Proof of In-Country Status", "template_file": "proof_of_in_country_status.json"},
}


# OpenAI client (reads OPENAI_API_KEY from env)
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

ALLOWED_MODELS = [
    "gpt-4.1-2025-04-14",
    "gpt-4.1-mini-2025-04-14",
    "gpt-5-2025-08-07",
    "gpt-5-mini-2025-08-07",
]
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini-2025-04-14")


def load_template(template_file: str) -> Dict[str, Any]:
    path = os.path.join(TEMPLATES_DIR, template_file)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Template not found: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def infer_template_from_filename(filename: str) -> Tuple[str, Dict[str, Any]]:
    basename = filename.lower()
    for k, v in TEMPLATE_REGISTRY.items():
        if k in basename:
            tmpl = load_template(v["template_file"])
            return v["document_type"], tmpl
    # fallback: raise to force user to add mapping or rename file
    raise ValueError(f"Could not infer document type from filename '{filename}'. Known keys: {list(TEMPLATE_REGISTRY.keys())}")


def pdf_bytes_to_base64_images(pdf_bytes: bytes, max_pages: int = 10) -> List[str]:
    """Convert PDF bytes to list of base64 data URLs (PNG). Limit pages by max_pages."""
    pdf = pdfium.PdfDocument(pdf_bytes)
    images: List[str] = []
    n_pages = min(len(pdf), max_pages)
    for pidx in range(n_pages):
        page = pdf[pidx]
        # Render page to PIL Image at 300 DPI (scale factor ~4.17)
        pil_image = page.render(scale=4.17).to_pil()
        # Convert to PNG bytes
        ob = io.BytesIO()
        pil_image.save(ob, format="PNG")
        img_b64 = base64.b64encode(ob.getvalue()).decode()
        images.append(f"data:image/png;base64,{img_b64}")
    pdf.close()
    return images


def build_extraction_prompt(document_type: str, template: Dict[str, Any]) -> str:
    return f"""
You are an expert document extraction engine.
Document Type: {document_type}

Please extract all fields and output a JSON object that exactly matches this structure (no extra commentary):

{json.dumps(template, indent=2)}

Rules:
- Output ONLY the JSON object (no explanation).
- If a field is not present, return an empty string for that field.
- Use exact field names and structure.
- Use data from all pages provided.
"""


def call_openai_extract(document_type: str, template: Dict[str, Any], images: List[str], model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    if model not in ALLOWED_MODELS:
        # still allow if user passes other model names, but warn
        pass

    prompt = build_extraction_prompt(document_type, template)

    # build messages; include prompt then one message per image
    messages = [
        {"role": "system", "content": "You are a precise document extraction engine."},
        {"role": "user", "content": prompt},
    ]

    # Add each image as an image content entry (the client supports content list)
    for img in images:
        # we add the image as a "user" message containing an image_url structured chunk
        messages.append({
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {"url": img}
                }
            ]
        })

    # call chat completions with response_format json_object
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.0,
        max_tokens=6000,
        response_format={"type": "json_object"},
    )

    # extract the JSON from the response
    content = resp.choices[0].message.content
    # content may be a str or structured; handle both
    if isinstance(content, str):
        json_str = content
    else:
        # assemble text parts
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(part.get("text", ""))
            elif hasattr(part, "text"):
                parts.append(part.text)
        json_str = "".join(parts)

    return json.loads(json_str)


def extract_using_openai_from_pdf_bytes(pdf_bytes: bytes, filename: str, max_pages: int = 10, model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    # infer template
    document_type, template = infer_template_from_filename(filename)
    # convert pdf to images (limit pages to avoid token blow up)
    images = pdf_bytes_to_base64_images(pdf_bytes, max_pages=max_pages)
    if len(images) == 0:
        raise RuntimeError("No images were extracted from PDF")
    # call the model
    output_json = call_openai_extract(document_type, template, images, model=model)
    return output_json

import json
import re
from typing import Any, Dict, List

from .deterministic import FIELD_LABELS
from .config import FIELD_TO_DOC_MAP


def label_to_json_key(label: str) -> str:
  """
  Convert a human-readable field label into a stable JSON key.

  Example: "Employer name" -> "employer_name"
  """
  key = label.strip().lower()
  # Replace non-alphanumeric characters with underscores
  key = re.sub(r"[^a-z0-9]+", "_", key)
  # Collapse multiple underscores and trim
  key = re.sub(r"_+", "_", key).strip("_")
  return key or "value"


def build_question(field_entry: Dict[str, Any]) -> str:
  """
  Build a question + single-field JSON template for a given field.

  The template is included directly in the prompt so that the RAG model
  can fill it and return ONLY a JSON object, similar to Agent1's
  vision_handler templates.
  """
  field_path = field_entry.get("field_path", "")
  label = FIELD_LABELS.get(field_path, field_path)

  mapped_docs = FIELD_TO_DOC_MAP.get(field_path, {})
  doc_types: List[str] = list(mapped_docs.keys())

  json_key = label_to_json_key(label)
  template = {json_key: ""}

  if doc_types:
    docs_text = ", ".join(doc_types)
    question_line = (
      f"Using ONLY the information from the {docs_text}, extract the value for \"{label}\"."
    )
  else:
    question_line = f"Using ONLY the provided context, extract the value for \"{label}\"."

  prompt = (
    f"{question_line}\n\n"
    "Fill the following JSON template with your answer. You must keep the same keys and structure:\n\n"
    f"{json.dumps(template, indent=2)}\n\n"
    "Rules:\n"
    "- Put the extracted value as a string for this key, choosing the best-supported candidate in the context.\n"
    "- If the document uses a different label or wording (for example, business name, taxpayer name, mailing address, etc.), you must still map it logically to this field.\n"
    "- If the value is not present in the context, set the string to \"NOT_FOUND\".\n"
    "- If multiple conflicting plausible values exist, set the string to \"AMBIGUOUS\".\n"
    "- Output ONLY the JSON object and nothing else."
  )

  return prompt

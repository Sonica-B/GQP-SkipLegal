# DOCUMENT_MAP = {
#     "passport": {
#         "doc_type": "passport",
#         "keys": ["passport"]
#     },
#     "us_passport": {
#         "doc_type": "us_passport",
#         "keys": ["us_passport"]
#     },
#     "us_visa": {
#         "doc_type": "us_visa",
#         "keys": ["us_visa"]
#     },
#     "green_card": {
#         "doc_type": "green_card",
#         "keys": ["green_card"]
#     },
#     "i_94": {
#         "doc_type": "i_94",
#         "keys": ["i_94"]
#     },
#     "employment_letter": {
#         "doc_type": "employment_letter",
#         "keys": ["employment_letter"]
#     },
#     "resume": {
#         "doc_type": "resume",
#         "keys": ["resume"]
#     },
#     "school_transcripts": {
#         "doc_type": "school_transcripts",
#         "keys": ["school_transcripts"]
#     },
#     "corporate_tax_returns": {
#         "doc_type": "corporate_tax_returns",
#         "keys": ["corporate_tax_returns"]
#     },
#     "diplomas": {
#         "doc_type": "diplomas",
#         "keys": ["diplomas"]
#     },
#     "proof_of_in_country_status": {
#         "doc_type": "proof_of_in_country_status",
#         "keys": ["proof_of_in_country_status"]
#     },
#     "marriage_certificate": {
#         "doc_type": "marriage_certificate",
#         "keys": ["marriage_certificate"]
#     },
#     "form_i129": {
#         "doc_type": "form_I129",
#         "keys": ["form_I129"]
#     },
#     "license": {
#         "doc_type": "license",
#         "keys": ["license"]
#     },
#     "unknown": {
#         "doc_type": "unknown",
#         "keys": ["unknown"]
#     }
# }

# DOCUMENT_MAP = {
#     "passport": {
#         "doc_type": "passport",
#         "keys": ["passport"]
#     },
#     "us_passport": {
#         "doc_type": "us_passport",
#         "keys": ["us_passport"]
#     },
#     "us_visa": {
#         "doc_type": "us_visa",
#         "keys": ["us_visa"]
#     },
#     "green_card": {
#         "doc_type": "green_card",
#         "keys": ["green_card"]
#     },
#     "i_94": {
#         "doc_type": "i_94",
#         "keys": ["i_94"]
#     },
#     "resume": {
#         "doc_type": "resume",
#         "keys": ["resume"]
#     },
#     "proof_of_in_country_status": {
#         "doc_type": "proof_of_in_country_status",
#         "keys": ["proof_of_in_country_status"]
#     },
#     "marriage_certificate": {
#         "doc_type": "marriage_certificate",
#         "keys": ["marriage_certificate"]
#     },

#     # Unsupported → fallback to unknown
#     "form_i129": {
#         "doc_type": "unknown",
#         "keys": ["unknown"]
#     },
#     "license": {
#         "doc_type": "unknown",
#         "keys": ["unknown"]
#     },
#     "employment_letter": {
#         "doc_type": "employment_letter",
#         "keys": ["employment_letter"]
#     },
#     "school_transcripts": {
#         "doc_type": "school_transcripts",
#         "keys": ["school_transcripts"]
#     },
#     "corporate_tax_returns": {
#         "doc_type": "corporate_tax_returns",
#         "keys": ["corporate_tax_returns"]
#     },
#     "diplomas": {
#         "doc_type": "diplomas",
#         "keys": ["diplomas"]
#     },

#     # Ensure unknown is handled correctly
#     "unknown": {
#         "doc_type": "unknown",
#         "keys": ["unknown"]
#     }
# }
# document_config.py

DOCUMENT_MAP = {
    # canonical keys used by detect_document_type()
    "us_passport": {
        "doc_type": "us_passport",
        "template": "us_passport.json"
    },
    "passport": {
        "doc_type": "passport",
        "template": "passport.json"
    },
    "i_94": {
        "doc_type": "i_94",
        "template": "i_94.json"
    },
    "form_i129": {
        # fallback to a generic template or unknown mapping
        "doc_type": "I129",
        "template": "i129_h1b_petition"
    },
    "unknown": {
        "doc_type": "unknown",
        "template": "unknown.json"
    }
}

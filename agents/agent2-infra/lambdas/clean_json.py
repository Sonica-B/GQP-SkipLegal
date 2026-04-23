import json
import re
from dateutil.parser import parse

def normalize_key(key):
    key = key.strip().lower()
    key = re.sub(r'\s+', '_', key)
    key = re.sub(r'[^a-z0-9_]', '', key)
    return key

def clean_json(data):
    cleaned = {}
    for k, v in data.items():
        key = normalize_key(k)

        # Trim and lowercase strings
        if isinstance(v, str):
            v = v.strip()
            if not any(x in key for x in ["email", "id"]):  # avoid lowercasing email/id
                v = v.lower()

        # Skip null / empty
        if v in [None, "", "null", "NULL"]:
            continue

        # Standardize date
        if "date" in key:
            try:
                v = parse(v).strftime("%Y-%m-%d")
            except Exception:
                pass

        # Normalize phone
        if "phone" in key:
            v = re.sub(r'\D', '', v)
            if len(v) == 10:
                v = "+1" + v

        # Normalize country
        if "country" in key and str(v).upper() in ["US", "U.S.", "USA"]:
            v = "USA"

        cleaned[key] = v
    return cleaned


def process_local_jsonl(input_path, output_path):
    with open(input_path, 'r') as f:
        lines = f.readlines()

    cleaned_records = []
    for line in lines:
        record = json.loads(line)
        cleaned = clean_json(record)
        cleaned_records.append(cleaned)

    with open(output_path, 'w') as f:
        for r in cleaned_records:
            f.write(json.dumps(r) + '\n')

    print("✅ Cleaned JSON saved to:", output_path)


if __name__ == "__main__":
    process_local_jsonl("sample_data/raw_form.jsonl", "output/cleaned_form.jsonl")

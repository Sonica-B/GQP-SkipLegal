import json
import boto3
from clean_json import clean_json  # importing your cleaning function

s3 = boto3.client('s3')

def lambda_handler(event, context):
    try:
        # 🔹 Get event details
        bucket = event['bucket']
        key = event['key']
        output_bucket = event.get('output_bucket', bucket)  # default to same bucket

        # 🔹 Read file from S3
        raw_obj = s3.get_object(Bucket=bucket, Key=key)
        lines = raw_obj['Body'].read().decode('utf-8').splitlines()

        cleaned_records = []
        for line in lines:
            try:
                record = json.loads(line)
                cleaned = clean_json(record)
                cleaned_records.append(cleaned)
            except Exception as e:
                print(f"Error cleaning record: {e}")

        # 🔹 Prepare cleaned key path
        cleaned_key = key.replace("raw_forms/", "cleaned_forms/")

        # 🔹 Upload cleaned file back to S3
        s3.put_object(
            Bucket=output_bucket,
            Key=cleaned_key,
            Body="\n".join([json.dumps(r) for r in cleaned_records]).encode('utf-8')
        )

        return {
            "statusCode": 200,
            "message": f"Cleaned file uploaded to s3://{output_bucket}/{cleaned_key}"
        }

    except Exception as e:
        print(f"Error in Lambda: {e}")
        return {"statusCode": 500, "error": str(e)}

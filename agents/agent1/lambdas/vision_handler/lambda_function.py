import boto3
import json
import os
import traceback
from extractor import extract_using_openai_from_pdf_bytes

s3 = boto3.client('s3')

def lambda_handler(event, context):
    # Accept input from Step Function Map state
    bucket = event['bucket']
    key = event['key']
    product_id = event['product_id']
    filename = os.path.basename(key)
    
    try:
        # Download PDF from S3
        pdf_obj = s3.get_object(Bucket=bucket, Key=key)
        pdf_bytes = pdf_obj['Body'].read()
        
        # Extract using OpenAI
        extracted = extract_using_openai_from_pdf_bytes(pdf_bytes, filename)
        
        # Save individual result to staging
        staging_key = f'{product_id}/{filename}.json'
        s3.put_object(
            Bucket=os.environ['STAGING_BUCKET'],
            Key=staging_key,
            Body=json.dumps(extracted, indent=2),
            ContentType='application/json'
        )
        
        return {
            'status': 'success',
            'filename': filename,
            'product_id': product_id,
            'extracted_data': extracted
        }
    
    except Exception as e:
        error_msg = f"Failed to process {filename}: {str(e)}"
        print(f"ERROR: {error_msg}")
        print(traceback.format_exc())
        
        # Return error but don't raise - allows pipeline to continue
        return {
            'status': 'failed',
            'filename': filename,
            'product_id': product_id,
            'error': error_msg,
            'extracted_data': None
        }

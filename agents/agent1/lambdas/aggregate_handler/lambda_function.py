import boto3
import json
import os

s3 = boto3.client('s3')

def lambda_handler(event, context):
    product_id = event['product_id']
    results = event.get('results', [])
    
    # Combine all extraction results
    combined = {}
    failed_files = []
    
    for result in results:
        payload = result.get('Payload', {})
        filename = payload.get('filename', 'unknown')
        status = payload.get('status', 'unknown')
        
        if status == 'success' and 'extracted_data' in payload:
            combined[filename] = payload['extracted_data']
        elif status == 'failed':
            failed_files.append({
                'filename': filename,
                'error': payload.get('error', 'Unknown error')
            })
    
    # Create manifest with success and failure info
    manifest = {
        'product_id': product_id,
        'total_files': len(results),
        'successful': len(combined),
        'failed': len(failed_files),
        'extracted_data': combined,
        'errors': failed_files
    }
    
    # Save combined manifest to staging bucket
    manifest_key = f'{product_id}/manifest.json'
    s3.put_object(
        Bucket=os.environ['STAGING_BUCKET'],
        Key=manifest_key,
        Body=json.dumps(manifest, indent=2),
        ContentType='application/json'
    )
    
    return {
        'statusCode': 200,
        'product_id': product_id,
        'files_processed': len(combined),
        'files_failed': len(failed_files),
        'output_location': f"s3://{os.environ['STAGING_BUCKET']}/{manifest_key}"
    }

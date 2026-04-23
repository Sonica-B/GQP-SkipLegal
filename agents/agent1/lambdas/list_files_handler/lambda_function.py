import boto3
import os

s3 = boto3.client('s3')

def lambda_handler(event, context):
    # Handle both S3 event and direct invocation
    if 'Records' in event:
        # S3 event format
        bucket = event['Records'][0]['s3']['bucket']['name']
        key = event['Records'][0]['s3']['object']['key']
    elif 'detail' in event:
        # EventBridge format
        bucket = event['detail']['bucket']['name']
        key = event['detail']['object']['key']
    else:
        # Direct invocation (for testing) - require explicit bucket/key to avoid stale defaults
        bucket = event.get('bucket', os.environ.get('INCOMING_BUCKET'))
        key = event.get('key')
        if not bucket or not key:
            return {
                "statusCode": 400,
                "error": "Missing required parameters: bucket and key",
                "hint": "Start the state machine from an S3 event or provide bucket/key in the input"
            }
    
    product_id = key.split('/')[0]
    
    # List all PDFs in this product folder
    response = s3.list_objects_v2(
        Bucket=bucket,
        Prefix=f'{product_id}/'
    )
    
    files = []
    for obj in response.get('Contents', []):
        if obj['Key'].endswith('.pdf'):
            files.append({
                'bucket': bucket,
                'key': obj['Key'],
                'product_id': product_id
            })
    
    return {
        'product_id': product_id,
        'bucket': bucket,
        'files': files
    }

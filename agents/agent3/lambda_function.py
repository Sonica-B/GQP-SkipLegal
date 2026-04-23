"""
Lambda handler for Agent3 (Agent2C) - Deterministic field comparison
Runs parallel with Agent2A and Agent2B after manifest.json creation
"""
import json
import boto3
import os
from src.agent3.deterministic import evaluate_case

s3 = boto3.client("s3")

def lambda_handler(event, context):
    """
    Lambda handler for Agent3 (Agent2C) - Field comparison
    
    Input: product_id from aggregate_lambda
    Reads: All JSON files from staging/{product_id}/
    Output: Comparison results saved to staging/{product_id}/agent2c/
    """
    try:
        # Extract product_id from aggregate output
        product_id = event.get("product_id")
        if not product_id:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "product_id not found in input"})
            }
        
        staging_bucket = os.environ.get("STAGING_BUCKET", "agent1-staging")
        prefix = f"{product_id}/"
        output_key = f"{product_id}/agent2c/comparison_results.json"
        
        # List all JSON files in product folder
        resp = s3.list_objects_v2(Bucket=staging_bucket, Prefix=prefix)
        files = [
            obj["Key"] for obj in resp.get("Contents", []) 
            if obj["Key"].endswith(".json") and "manifest.json" not in obj["Key"]
        ]
        
        print(f"Found {len(files)} JSON files for Agent3 comparison: {product_id}")
        
        # Load all supplementary docs
        supplementary_docs = {}
        i129_form = None
        
        for file_key in files:
            # Get filename without path and extension
            filename = file_key.split("/")[-1].replace(".json", "")
            
            # Download and parse JSON
            obj = s3.get_object(Bucket=staging_bucket, Key=file_key)
            content = obj["Body"].read().decode("utf-8")
            doc_json = json.loads(content)
            
            # Check if this is I-129 form
            if "i129" in filename.lower():
                i129_form = doc_json
                print(f"Found I-129 form: {file_key}")
            else:
                # Map filename to doc type expected by Agent3
                doc_type = map_filename_to_doc_type(filename)
                if doc_type:
                    supplementary_docs[doc_type] = doc_json
                    print(f"Loaded {doc_type}: {file_key}")
        
        if not i129_form:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "I-129 form not found in staging bucket"})
            }
        
        # Build Agent3 input event
        agent3_event = {
            "case_id": product_id,
            "i129_form": i129_form,
            "supplementary_docs": supplementary_docs,
            "supplementary_meta": {
                doc_type: {"structured": True} 
                for doc_type in supplementary_docs.keys()
            }
        }
        
        # Run Agent3 evaluation
        print(f"Running Agent3 field comparison for {product_id}...")
        decision, decision_dict = evaluate_case(agent3_event)
        
        # Save results to S3
        s3.put_object(
            Bucket=staging_bucket,
            Key=output_key,
            Body=json.dumps(decision_dict, indent=2),
            ContentType="application/json"
        )
        
        print(f"Agent3 comparison complete. Status: {decision.status}")
        print(f"Results saved to: {output_key}")
        
        return {
            "statusCode": 200,
            "product_id": product_id,
            "status": decision.status,
            "total_fields_compared": len(decision.field_comparisons),
            "output_location": output_key,
            "user_summary": decision_dict.get("user_summary", {})
        }
        
    except Exception as e:
        print(f"Error in Agent3 (Agent2C): {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }


def map_filename_to_doc_type(filename):
    """
    Map Agent1 output filename to Agent3 expected doc_type
    """
    filename_lower = filename.lower()
    
    # Mapping based on Agent3 config.py doc types
    if "passport" in filename_lower:
        return "passport"
    elif "visa" in filename_lower or "us_visa" in filename_lower:
        return "us_visa"
    elif "i94" in filename_lower or "i-94" in filename_lower:
        return "i_94"
    elif "employment" in filename_lower or "offer" in filename_lower:
        return "employment_letter"
    elif "tax" in filename_lower or "corporate" in filename_lower:
        return "corporate_tax_returns"
    elif "diploma" in filename_lower or "degree" in filename_lower:
        return "diplomas"
    elif "transcript" in filename_lower:
        return "school_transcripts"
    elif "i20" in filename_lower or "i-20" in filename_lower or "status" in filename_lower:
        return "proof_of_in_country_status"
    elif "resume" in filename_lower or "cv" in filename_lower:
        return "resume"
    else:
        print(f"Warning: Unknown document type for filename: {filename}")
        return None

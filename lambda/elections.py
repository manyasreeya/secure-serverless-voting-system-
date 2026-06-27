import json
import os
import uuid
import time
import boto3
from botocore.exceptions import ClientError

# Initialize DynamoDB client
dynamodb = boto3.resource('dynamodb')
ELECTIONS_TABLE = os.environ.get('ELECTIONS_TABLE', 'VotingSystemElections')

def make_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "OPTIONS,POST,GET",
            "Content-Type": "application/json"
        },
        "body": json.dumps(body)
    }

def lambda_handler(event, context):
    if event.get('httpMethod') == 'OPTIONS':
        return make_response(200, {})
        
    # Get user context passed by Authorizer
    authorizer = event.get('requestContext', {}).get('authorizer', {})
    username = authorizer.get('username')
    role = authorizer.get('role')
    
    if not username:
        return make_response(401, {"message": "Unauthorized"})
        
    table = dynamodb.Table(ELECTIONS_TABLE)
    http_method = event.get('httpMethod')
    
    if http_method == 'GET':
        # List all elections
        try:
            response = table.scan()
            items = response.get('items', response.get('Items', []))
            return make_response(200, items)
        except ClientError as e:
            return make_response(500, {"message": "Database error", "details": str(e)})
            
    elif http_method == 'POST':
        # Create election (Admin only)
        if role != 'admin':
            return make_response(403, {"message": "Forbidden: Admin access required"})
            
        body_str = event.get('body', '') or '{}'
        try:
            body = json.loads(body_str)
        except Exception:
            return make_response(400, {"message": "Invalid JSON body"})
            
        title = body.get('title')
        description = body.get('description', '')
        candidates = body.get('candidates', [])
        
        if not title or not candidates or not isinstance(candidates, list) or len(candidates) < 2:
            return make_response(400, {"message": "Title and at least 2 candidates are required"})
            
        election_id = str(uuid.uuid4())
        
        # Save to database
        try:
            item = {
                'election_id': election_id,
                'title': title,
                'description': description,
                'candidates': candidates,
                'status': 'active',  # defaults to active
                'created_at': int(time.time())
            }
            table.put_item(Item=item)
            return make_response(210, {"message": "Election created successfully", "election": item})
        except ClientError as e:
            return make_response(500, {"message": "Could not create election", "details": str(e)})
            
    return make_response(405, {"message": "Method Not Allowed"})

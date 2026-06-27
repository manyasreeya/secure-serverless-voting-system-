import json
import os
import time
import boto3
from botocore.exceptions import ClientError

# Initialize DynamoDB client
dynamodb_resource = boto3.resource('dynamodb')
dynamodb_client = boto3.client('dynamodb')

ELECTIONS_TABLE = os.environ.get('ELECTIONS_TABLE', 'VotingSystemElections')
VOTERS_VOTED_TABLE = os.environ.get('VOTERS_VOTED_TABLE', 'VotingSystemVotersVoted')
RESULTS_TABLE = os.environ.get('RESULTS_TABLE', 'VotingSystemResults')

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
        
    if role != 'voter':
        return make_response(403, {"message": "Forbidden: Only voters can cast votes"})
        
    body_str = event.get('body', '') or '{}'
    try:
        body = json.loads(body_str)
    except Exception:
        return make_response(400, {"message": "Invalid JSON body"})
        
    election_id = body.get('election_id')
    candidate_name = body.get('candidate')
    
    if not election_id or not candidate_name:
        return make_response(400, {"message": "Election ID and candidate are required"})
        
    # 1. Fetch the election to verify it exists, is active, and the candidate is valid
    elections_table = dynamodb_resource.Table(ELECTIONS_TABLE)
    try:
        response = elections_table.get_item(Key={'election_id': election_id})
        if 'Item' not in response:
            return make_response(404, {"message": "Election not found"})
            
        election = response['Item']
        if election.get('status') != 'active':
            return make_response(400, {"message": f"Voting is closed for this election. Status is: {election.get('status')}"})
            
        candidates = election.get('candidates', [])
        if candidate_name not in candidates:
            return make_response(400, {"message": f"Invalid candidate. Choose from: {', '.join(candidates)}"})
            
    except ClientError as e:
        return make_response(500, {"message": "Database error checking election", "details": str(e)})
        
    # 2. Perform a DynamoDB Transaction to record the voter and increment the candidate count.
    # This prevents duplicate voting and race conditions.
    try:
        dynamodb_client.transact_write_items(
            TransactItems=[
                {
                    # Put a voter record to check-and-set duplicate
                    'Put': {
                        'TableName': VOTERS_VOTED_TABLE,
                        'Item': {
                            'election_id': {'S': election_id},
                            'username': {'S': username},
                            'voted_at': {'N': str(int(time.time()))}
                        },
                        'ConditionExpression': 'attribute_not_exists(election_id) AND attribute_not_exists(username)'
                    }
                },
                {
                    # Increment the candidate's count
                    'Update': {
                        'TableName': RESULTS_TABLE,
                        'Key': {
                            'election_id': {'S': election_id},
                            'candidate_name': {'S': candidate_name}
                        },
                        'UpdateExpression': 'ADD vote_count :inc',
                        'ExpressionAttributeValues': {
                            ':inc': {'N': '1'}
                        }
                    }
                }
            ]
        )
        return make_response(200, {"message": "Vote cast successfully!", "election_id": election_id, "candidate": candidate_name})
        
    except ClientError as e:
        # If the condition expression fails, it means the user already voted
        error_code = e.response['Error']['Code']
        error_msg = e.response['Error']['Message']
        
        if error_code == 'TransactionCanceledException' and 'ConditionalCheckFailed' in error_msg:
            return make_response(400, {"message": "You have already voted in this election."})
            
        return make_response(500, {"message": "Transaction failed, vote not recorded", "details": str(e)})

import json
import os
import boto3
from botocore.exceptions import ClientError
from boto3.dynamodb.conditions import Key

# Initialize DynamoDB client
dynamodb = boto3.resource('dynamodb')
ELECTIONS_TABLE = os.environ.get('ELECTIONS_TABLE', 'VotingSystemElections')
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
    
    if not username:
        return make_response(401, {"message": "Unauthorized"})
        
    query_params = event.get('queryStringParameters', {}) or {}
    election_id = query_params.get('election_id')
    
    if not election_id:
        return make_response(400, {"message": "election_id query parameter is required"})
        
    elections_table = dynamodb.Table(ELECTIONS_TABLE)
    results_table = dynamodb.Table(RESULTS_TABLE)
    
    try:
        # 1. Fetch the election to get title, description, and list of candidate names
        election_resp = elections_table.get_item(Key={'election_id': election_id})
        if 'Item' not in election_resp:
            return make_response(404, {"message": "Election not found"})
            
        election = election_resp['Item']
        candidates = election.get('candidates', [])
        
        # Initialize results dictionary with 0 votes for each candidate
        results_data = {candidate: 0 for candidate in candidates}
        
        # 2. Query actual vote counts from results table
        # Partition key is election_id
        results_resp = results_table.query(
            KeyConditionExpression=Key('election_id').eq(election_id)
        )
        
        items = results_resp.get('Items', [])
        for item in items:
            candidate = item.get('candidate_name')
            votes = int(item.get('vote_count', 0))
            if candidate in results_data:
                results_data[candidate] = votes
                
        # 3. Format and return results
        response_body = {
            "election_id": election_id,
            "title": election.get('title'),
            "description": election.get('description'),
            "status": election.get('status'),
            "results": [
                {"candidate": cand, "votes": votes} 
                for cand, votes in results_data.items()
            ]
        }
        
        return make_response(200, response_body)
        
    except ClientError as e:
        return make_response(500, {"message": "Database error retrieving results", "details": str(e)})

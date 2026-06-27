import json
import os
import hashlib
import hmac
import time
import base64

JWT_SECRET = os.environ.get('JWT_SECRET', 'super-secret-voting-key-12345')

def base64url_decode(payload: str) -> bytes:
    rem = len(payload) % 4
    if rem > 0:
        payload += '=' * (4 - rem)
    return base64.urlsafe_b64decode(payload)

def verify_jwt(token: str) -> dict:
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return None
            
        header_segment, payload_segment, signature_segment = parts
        
        # Verify signature
        signature_input = f"{header_segment}.{payload_segment}".encode('utf-8')
        expected_signature = hmac.new(
            JWT_SECRET.encode('utf-8'),
            signature_input,
            hashlib.sha256
        ).digest()
        
        actual_signature = base64url_decode(signature_segment)
        if not hmac.compare_digest(expected_signature, actual_signature):
            return None
            
        # Decode and verify payload
        payload_bytes = base64url_decode(payload_segment)
        payload = json.loads(payload_bytes.decode('utf-8'))
        
        # Verify expiration
        exp = payload.get('exp', 0)
        if time.time() > exp:
            return None
            
        return payload
    except Exception:
        return None

def generate_policy(principal_id, effect, resource, context):
    auth_response = {
        'principalId': principal_id
    }
    
    if effect and resource:
        policy_document = {
            'Version': '2012-10-17',
            'Statement': [
                {
                    'Action': 'execute-api:Invoke',
                    'Effect': effect,
                    'Resource': resource
                }
            ]
        }
        auth_response['policyDocument'] = policy_document
        
    auth_response['context'] = context
    return auth_response

def lambda_handler(event, context):
    token = event.get('authorizationToken', '')
    if token.startswith('Bearer '):
        token = token[7:]
    elif token.startswith('bearer '):
        token = token[7:]
        
    method_arn = event.get('methodArn', '')
    
    # We want to authorize all methods in the API, so wildcard the method and path
    # methodArn is like arn:aws:execute-api:region:account:apiId/stage/METHOD/path
    # We want: arn:aws:execute-api:region:account:apiId/stage/*
    resource = None
    if method_arn:
        arn_parts = method_arn.split('/')
        if len(arn_parts) >= 2:
            resource = arn_parts[0] + '/' + arn_parts[1] + '/*'
        else:
            resource = method_arn
            
    payload = verify_jwt(token)
    
    if payload:
        username = payload.get('username')
        role = payload.get('role', 'voter')
        
        context_data = {
            "username": username,
            "role": role
        }
        return generate_policy(username, 'Allow', resource, context_data)
    else:
        return generate_policy('user', 'Deny', resource, {})

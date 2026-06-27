import json
import os
import hashlib
import hmac
import time
import base64
import boto3
from botocore.exceptions import ClientError

# Initialize DynamoDB client
dynamodb = boto3.resource('dynamodb')
USERS_TABLE = os.environ.get('USERS_TABLE', 'VotingSystemUsers')
JWT_SECRET = os.environ.get('JWT_SECRET', 'super-secret-voting-key-12345')

def base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('utf-8')

def generate_jwt(username: str, role: str) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    # Token expires in 2 hours
    payload = {
        "username": username,
        "role": role,
        "exp": int(time.time()) + 7200
    }
    
    encoded_header = base64url_encode(json.dumps(header).encode('utf-8'))
    encoded_payload = base64url_encode(json.dumps(payload).encode('utf-8'))
    
    signature_input = f"{encoded_header}.{encoded_payload}".encode('utf-8')
    signature = hmac.new(JWT_SECRET.encode('utf-8'), signature_input, hashlib.sha256).digest()
    encoded_signature = base64url_encode(signature)
    
    return f"{encoded_header}.{encoded_payload}.{encoded_signature}"

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    db_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return f"{base64.b64encode(salt).decode('utf-8')}:{base64.b64encode(db_hash).decode('utf-8')}"

def verify_password(stored_password: str, provided_password: str) -> bool:
    try:
        salt_b64, hash_b64 = stored_password.split(':')
        salt = base64.b64decode(salt_b64)
        stored_hash = base64.b64decode(hash_b64)
        provided_hash = hashlib.pbkdf2_hmac('sha256', provided_password.encode('utf-8'), salt, 100000)
        return hmac.compare_digest(stored_hash, provided_hash)
    except Exception:
        return False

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
    # Handle preflight OPTIONS requests
    if event.get('httpMethod') == 'OPTIONS':
        return make_response(200, {})
        
    path = event.get('path', '')
    body_str = event.get('body', '') or '{}'
    
    try:
        body = json.loads(body_str)
    except Exception:
        return make_response(400, {"message": "Invalid JSON body"})
        
    table = dynamodb.Table(USERS_TABLE)
    
    if path.endswith('/register'):
        username = body.get('username')
        password = body.get('password')
        role = body.get('role', 'voter') # default to voter
        
        if not username or not password:
            return make_response(400, {"message": "Username and password are required"})
            
        if role not in ['voter', 'admin']:
            return make_response(400, {"message": "Role must be 'voter' or 'admin'"})
            
        # Check if user already exists
        try:
            response = table.get_item(Key={'username': username})
            if 'Item' in response:
                return make_response(400, {"message": "User already exists"})
        except ClientError as e:
            return make_response(500, {"message": "Database error", "details": str(e)})
            
        # Create user
        hashed = hash_password(password)
        try:
            table.put_item(
                Item={
                    'username': username,
                    'password_hash': hashed,
                    'role': role,
                    'created_at': int(time.time())
                }
            )
            return make_response(201, {"message": "User registered successfully", "username": username, "role": role})
        except ClientError as e:
            return make_response(500, {"message": "Could not register user", "details": str(e)})
            
    elif path.endswith('/login'):
        username = body.get('username')
        password = body.get('password')
        
        if not username or not password:
            return make_response(400, {"message": "Username and password are required"})
            
        try:
            response = table.get_item(Key={'username': username})
            if 'Item' not in response:
                return make_response(401, {"message": "Invalid username or password"})
                
            user = response['Item']
            if not verify_password(user['password_hash'], password):
                return make_response(401, {"message": "Invalid username or password"})
                
            token = generate_jwt(username, user['role'])
            return make_response(200, {
                "message": "Login successful",
                "token": token,
                "user": {
                    "username": username,
                    "role": user['role']
                }
            })
        except ClientError as e:
            return make_response(500, {"message": "Database error", "details": str(e)})
            
    return make_response(404, {"message": "Not Found"})

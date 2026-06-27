import sys
import os
import unittest
from unittest.mock import MagicMock, patch

# Add the lambda directory to system path so we can import the handlers
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'lambda'))

# Import the handler modules
import auth
import authorizer
import elections
import votes
import results

class TestVotingSystemBackend(unittest.TestCase):
    
    # ----------------------------------------------------
    # PASSWORD & JWT TESTS
    # ----------------------------------------------------
    def test_password_hashing_and_verification(self):
        password = "mySecretPassword123"
        hashed = auth.hash_password(password)
        
        self.assertTrue(auth.verify_password(hashed, password))
        self.assertFalse(auth.verify_password(hashed, "wrongPassword"))
        self.assertFalse(auth.verify_password("invalidhash", password))

    def test_jwt_generation_and_verification(self):
        username = "testvoter"
        role = "voter"
        
        # Generate token
        token = auth.generate_jwt(username, role)
        self.assertIsNotNone(token)
        
        # Verify token using authorizer's verify function
        payload = authorizer.verify_jwt(token)
        self.assertIsNotNone(payload)
        self.assertEqual(payload['username'], username)
        self.assertEqual(payload['role'], role)
        
        # Check invalid token
        invalid_payload = authorizer.verify_jwt(token + "manipulated")
        self.assertIsNone(invalid_payload)

    # ----------------------------------------------------
    # AUTH LAMBDA HANDLER TESTS
    # ----------------------------------------------------
    @patch('auth.dynamodb')
    def test_register_user_success(self, mock_db):
        # Setup mocks
        mock_table = MagicMock()
        mock_db.Table.return_value = mock_table
        # Simulate user does not exist yet (get_item returns empty)
        mock_table.get_item.return_value = {}
        
        event = {
            "httpMethod": "POST",
            "path": "/auth/register",
            "body": '{"username": "voter1", "password": "voterPassword", "role": "voter"}'
        }
        
        response = auth.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 201)
        body = json_loads(response['body'])
        self.assertEqual(body['message'], "User registered successfully")
        self.assertEqual(body['username'], "voter1")

    @patch('auth.dynamodb')
    def test_register_user_already_exists(self, mock_db):
        mock_table = MagicMock()
        mock_db.Table.return_value = mock_table
        # Simulate user already exists (get_item returns an Item)
        mock_table.get_item.return_value = {"Item": {"username": "voter1"}}
        
        event = {
            "httpMethod": "POST",
            "path": "/auth/register",
            "body": '{"username": "voter1", "password": "voterPassword", "role": "voter"}'
        }
        
        response = auth.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 400)
        body = json_loads(response['body'])
        self.assertEqual(body['message'], "User already exists")

    @patch('auth.dynamodb')
    def test_login_success(self, mock_db):
        mock_table = MagicMock()
        mock_db.Table.return_value = mock_table
        
        password = "voterPassword"
        hashed = auth.hash_password(password)
        
        # Simulate user profile retrieved from db
        mock_table.get_item.return_value = {
            "Item": {
                "username": "voter1",
                "password_hash": hashed,
                "role": "voter"
            }
        }
        
        event = {
            "httpMethod": "POST",
            "path": "/auth/login",
            "body": f'{{"username": "voter1", "password": "{password}"}}'
        }
        
        response = auth.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 200)
        body = json_loads(response['body'])
        self.assertEqual(body['message'], "Login successful")
        self.assertIn('token', body)
        self.assertEqual(body['user']['username'], "voter1")
        self.assertEqual(body['user']['role'], "voter")

    # ----------------------------------------------------
    # AUTHORIZER LAMBDA HANDLER TESTS
    # ----------------------------------------------------
    def test_authorizer_handler_allow(self):
        token = auth.generate_jwt("voter1", "voter")
        event = {
            "authorizationToken": f"Bearer {token}",
            "methodArn": "arn:aws:execute-api:us-east-1:123456789012:api-id/prod/POST/votes"
        }
        
        response = authorizer.lambda_handler(event, None)
        self.assertEqual(response['principalId'], "voter1")
        self.assertEqual(response['policyDocument']['Statement'][0]['Effect'], 'Allow')
        self.assertEqual(response['context']['username'], "voter1")
        self.assertEqual(response['context']['role'], "voter")

    def test_authorizer_handler_deny_invalid_token(self):
        event = {
            "authorizationToken": "Bearer invalid.token.signature",
            "methodArn": "arn:aws:execute-api:us-east-1:123456789012:api-id/prod/POST/votes"
        }
        
        response = authorizer.lambda_handler(event, None)
        self.assertEqual(response['policyDocument']['Statement'][0]['Effect'], 'Deny')

    # ----------------------------------------------------
    # ELECTIONS LAMBDA HANDLER TESTS
    # ----------------------------------------------------
    @patch('elections.dynamodb')
    def test_create_election_admin_success(self, mock_db):
        mock_table = MagicMock()
        mock_db.Table.return_value = mock_table
        
        event = {
            "httpMethod": "POST",
            "requestContext": {
                "authorizer": {
                    "username": "admin1",
                    "role": "admin"
                }
            },
            "body": '{"title": "Presidential Election", "description": "National votes", "candidates": ["Alice", "Bob"]}'
        }
        
        response = elections.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 210)
        body = json_loads(response['body'])
        self.assertEqual(body['message'], "Election created successfully")
        self.assertEqual(body['election']['title'], "Presidential Election")
        self.assertEqual(body['election']['status'], "active")

    @patch('elections.dynamodb')
    def test_create_election_voter_denied(self, mock_db):
        event = {
            "httpMethod": "POST",
            "requestContext": {
                "authorizer": {
                    "username": "voter1",
                    "role": "voter"
                }
            },
            "body": '{"title": "Presidential Election", "candidates": ["Alice", "Bob"]}'
        }
        
        response = elections.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 403)
        body = json_loads(response['body'])
        self.assertEqual(body['message'], "Forbidden: Admin access required")

    # ----------------------------------------------------
    # VOTES LAMBDA HANDLER TESTS
    # ----------------------------------------------------
    @patch('votes.dynamodb_client')
    @patch('votes.dynamodb_resource')
    def test_cast_vote_success(self, mock_db_res, mock_db_cli):
        # 1. Mock Election details lookup
        mock_elections_table = MagicMock()
        mock_db_res.Table.return_value = mock_elections_table
        mock_elections_table.get_item.return_value = {
            "Item": {
                "election_id": "election123",
                "title": "General Election",
                "candidates": ["Alice", "Bob"],
                "status": "active"
            }
        }
        
        # 2. Mock transaction execution
        mock_db_cli.transact_write_items.return_value = {}
        
        event = {
            "httpMethod": "POST",
            "requestContext": {
                "authorizer": {
                    "username": "voter1",
                    "role": "voter"
                }
            },
            "body": '{"election_id": "election123", "candidate": "Alice"}'
        }
        
        response = votes.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 200)
        body = json_loads(response['body'])
        self.assertEqual(body['message'], "Vote cast successfully!")
        
        # Ensure transaction was triggered
        self.assertTrue(mock_db_cli.transact_write_items.called)

    # ----------------------------------------------------
    # RESULTS LAMBDA HANDLER TESTS
    # ----------------------------------------------------
    @patch('results.dynamodb')
    def test_results_retrieval(self, mock_db):
        mock_elections_table = MagicMock()
        mock_results_table = MagicMock()
        
        def table_resolver(table_name):
            if table_name == 'VotingSystemElections':
                return mock_elections_table
            return mock_results_table
            
        mock_db.Table.side_effect = table_resolver
        
        # Mock election lookup
        mock_elections_table.get_item.return_value = {
            "Item": {
                "election_id": "election123",
                "title": "General Election",
                "candidates": ["Alice", "Bob"],
                "status": "active"
            }
        }
        
        # Mock results query
        mock_results_table.query.return_value = {
            "Items": [
                {"election_id": "election123", "candidate_name": "Alice", "vote_count": 10},
                {"election_id": "election123", "candidate_name": "Bob", "vote_count": 5}
            ]
        }
        
        event = {
            "httpMethod": "GET",
            "requestContext": {
                "authorizer": {
                    "username": "voter1",
                    "role": "voter"
                }
            },
            "queryStringParameters": {
                "election_id": "election123"
            }
        }
        
        response = results.lambda_handler(event, None)
        self.assertEqual(response['statusCode'], 200)
        body = json_loads(response['body'])
        self.assertEqual(body['title'], "General Election")
        
        # Check results mapping
        results_list = body['results']
        alice_res = next(x for x in results_list if x['candidate'] == 'Alice')
        bob_res = next(x for x in results_list if x['candidate'] == 'Bob')
        
        self.assertEqual(alice_res['votes'], 10)
        self.assertEqual(bob_res['votes'], 5)

# Helper to deserialize response bodies
import json
def json_loads(text):
    return json.loads(text)

if __name__ == '__main__':
    unittest.main()

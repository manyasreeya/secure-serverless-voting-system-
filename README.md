# Secure Serverless Voting System

A highly available, secure, and scalable serverless voting application deployed on AWS. This application enables voters to register, log in, and securely cast their ballots in real-time while ensuring data integrity, strict role-based access control, and complete prevention of duplicate voting.

---

## 🏗️ Architecture Overview

The system is built entirely on a serverless stack, optimizing for high scalability, fault tolerance, and minimal operational overhead.

```mermaid
graph TD
    Client[S3 Static Website] -->|HTTP Requests| APIGW[API Gateway]
    APIGW -->|Authorize| AuthLambda[Lambda Authorizer]
    APIGW -->|POST /auth/register & /auth/login| LambdaAuth[Auth Service Lambda]
    APIGW -->|GET & POST /elections| LambdaElections[Election Service Lambda]
    APIGW -->|POST /votes| LambdaVotes[Vote Service Lambda]
    APIGW -->|GET /results| LambdaResults[Results Service Lambda]

    LambdaAuth -->|Read/Write| UsersTable[(DynamoDB Users)]
    LambdaElections -->|Read/Write| ElectionsTable[(DynamoDB Elections)]
    LambdaVotes -->|Query/Write| VotersVotedTable[(DynamoDB Voters Voted)]
    LambdaVotes -->|Increment Count| ResultsTable[(DynamoDB Results)]
    LambdaResults -->|Read| ResultsTable
    
    classDef aws fill:#FF9900,stroke:#333,stroke-width:2px,color:white;
    class APIGW,AuthLambda,LambdaAuth,LambdaElections,LambdaVotes,LambdaResults,UsersTable,ElectionsTable,VotersVotedTable,ResultsTable aws;
```

### 1. Frontend (S3 Static Hosting)
- Stored in a public-read AWS S3 bucket configured for static web hosting.
- Responsive, premium glassmorphic dark-theme user interface built with HTML5, CSS3, and Vanilla JavaScript.
- Interfaces directly with API Gateway using fetch requests.
- Dynamic visual representations (animated bars) for election results.

### 2. API Gateway & Custom Authorization
- Exposes REST API endpoints.
- Integrated with a Custom Lambda Authorizer. The authorizer decodes and validates custom JSON Web Tokens (JWT) signed using HMAC-SHA256, mapping claims (e.g. username, role) to API Gateway policy context.
- Full CORS preflight support configured for all endpoints.

### 3. Backend (AWS Lambda)
- Handlers written in **Python 3.12** using `boto3`.
- No external module dependencies (uses standard python libraries for cryptographic operations and JWT token encoding/decoding), making it lightweight and instantly deployable.
- Roles are segregated:
  - **Auth Handler**: Handles voter/admin registration (secure password hashing using PBKDF2 with a unique salt) and login (signs and issues JWTs).
  - **Elections Handler**: Manages election lifecycle. Restricts creation to the `admin` role.
  - **Votes Handler**: Records user votes. Restricts access to the `voter` role.
  - **Results Handler**: Aggregates and returns standings.

### 4. Database (Amazon DynamoDB)
- **`VotingSystemUsers`**: Primary key `username` (String). Stores password hashes and user roles (`voter` or `admin`).
- **`VotingSystemElections`**: Primary key `election_id` (String). Stores election metadata and candidates list.
- **`VotingSystemVotersVoted`**: Composite key `election_id` (String) and `username` (String). Tracks user participation to prevent double-voting.
- **`VotingSystemResults`**: Composite key `election_id` (String) and `candidate_name` (String). Tracks candidates' current vote totals.

---

## 🔒 Security Implementations

1. **Duplicate Voting Prevention**: To eliminate race conditions and double-voting, the `votes` Lambda executes a **DynamoDB Transaction** (`transact_write_items`). It attempts to:
   - Insert a record into `VotingSystemVotersVoted` with a conditional expression: `attribute_not_exists(election_id) AND attribute_not_exists(username)`.
   - Increment the candidate's score in `VotingSystemResults`.
   If a voter has already cast a ballot, the transaction fails atomically, ensuring no candidate counts are inflated.
2. **API Authorization**: Endpoints are locked behind API Gateway authorization, validating signatures and token expiration (`exp` claim validation).
3. **Role-Based Access Control (RBAC)**: Enforced inside Lambda functions (e.g., only roles equal to `admin` can call `POST /elections`, and only `voter` can call `POST /votes`).
4. **Credential Hashing**: User passwords are encrypted with `PBKDF2-HMAC-SHA256` with 100,000 iterations and a secure 16-byte random salt.
5. **Least Privilege Principle**: Lambda execution roles are granted permissions restricted solely to the specific DynamoDB resource ARNs they need to access.

---

## 🛠️ Local Development & Testing

You can run mock-based unit tests for all Lambda handlers locally.

### 1. Prerequisites
- Python 3.8+ installed on your machine.
- AWS CLI configured if deploying.

### 2. Run Test Suite
To execute the unit tests verifying JWT verification, authentication checks, voting transactions, and user flow authorization:
```bash
python -m unittest tests/test_lambda_handlers.py
```

---

## 🚀 Deployment Guide

Deployment is fully automated using **Terraform** and the provided PowerShell script.

### 1. Automatic Deployment
Simply execute the PowerShell script from your terminal:
```powershell
.\deploy.ps1
```
The script will automatically:
1. Initialize Terraform.
2. Plan and apply the configuration to create the DynamoDB tables, Lambda functions, REST API Gateway, S3 hosting bucket, and IAM security roles.
3. Generate the frontend configuration file `frontend/config.js` containing the deployed API URL.
4. Upload all static website assets to the S3 bucket.
5. Display the public URL to access your application.

### 2. Manual Configuration (Optional)
If you prefer to run Terraform manually:
```bash
cd terraform
terraform init
terraform apply -auto-approve
```
Locate the output variables:
- `api_endpoint`
- `website_url`

Create a file named `config.js` under `frontend/` containing:
```javascript
window.API_BASE = 'YOUR_API_ENDPOINT_URL';
```
Then sync the frontend directory to your S3 bucket:
```bash
aws s3 sync ../frontend/ s3://YOUR_S3_BUCKET_NAME
```

---

## 📊 API Reference

All requests must contain an `Authorization` header containing the JWT: `Authorization: Bearer <token>` (except registration and login).

| Method | Endpoint | Auth Required | Allowed Roles | Description |
| :--- | :--- | :--- | :--- | :--- |
| **POST** | `/auth/register` | No | Public | Register user (requires `username`, `password`, and optional `role`) |
| **POST** | `/auth/login` | No | Public | Log in user and receive JWT |
| **GET** | `/elections` | Yes | Voter / Admin | List all active and completed elections |
| **POST** | `/elections` | Yes | Admin | Create a new election (requires `title`, `description`, `candidates`) |
| **POST** | `/votes` | Yes | Voter | Cast a vote (requires `election_id` and chosen `candidate`) |
| **GET** | `/results` | Yes | Voter / Admin | Get live standings (requires `election_id` query param) |

---

## 🧪 Verification Steps (Post-Deployment)

1. Open the **Static Website URL** printed by the deployment script in your browser.
2. **Register Admin**: Sign up for an account, choosing the "Admin" role option.
3. **Register Voter**: Sign up for a separate account, choosing the "Voter" role option.
4. **Log In (Admin)**: Log in with your admin credentials. Create a new election with at least two candidates (e.g. candidate "Alice" and candidate "Bob").
5. **Log In (Voter)**: Sign out of the admin panel and sign in using the voter account.
6. **Cast Ballot**: Find the active election you created. Click "Cast Ballot" and select candidate "Alice".
7. **Double Voting Check**: Try to vote again in the same election. The application will return a `400 Bad Request` informing you that "You have already voted in this election."
8. **View Live Standings**: Click "View Live Standings" to see the real-time vote totals (Alice: 1 vote, Bob: 0 votes).

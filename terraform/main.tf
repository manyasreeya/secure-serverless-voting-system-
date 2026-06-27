terraform {
  required_version = ">= 1.0.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# ==========================================
# 1. DYNAMODB TABLES
# ==========================================

resource "aws_dynamodb_table" "users" {
  name           = "VotingSystemUsers"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "username"

  attribute {
    name = "username"
    type = "S"
  }

  tags = {
    Environment = var.environment
    Project     = "SecureServerlessVotingSystem"
  }
}

resource "aws_dynamodb_table" "elections" {
  name           = "VotingSystemElections"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "election_id"

  attribute {
    name = "election_id"
    type = "S"
  }

  tags = {
    Environment = var.environment
    Project     = "SecureServerlessVotingSystem"
  }
}

resource "aws_dynamodb_table" "voters_voted" {
  name           = "VotingSystemVotersVoted"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "election_id"
  range_key      = "username"

  attribute {
    name = "election_id"
    type = "S"
  }

  attribute {
    name = "username"
    type = "S"
  }

  tags = {
    Environment = var.environment
    Project     = "SecureServerlessVotingSystem"
  }
}

resource "aws_dynamodb_table" "results" {
  name           = "VotingSystemResults"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "election_id"
  range_key      = "candidate_name"

  attribute {
    name = "election_id"
    type = "S"
  }

  attribute {
    name = "candidate_name"
    type = "S"
  }

  tags = {
    Environment = var.environment
    Project     = "SecureServerlessVotingSystem"
  }
}

# ==========================================
# 2. IAM EXECUTION ROLES FOR LAMBDA
# ==========================================

resource "aws_iam_role" "lambda_exec" {
  name = "voting-system-lambda-exec-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "lambda_policy" {
  name = "voting-system-lambda-policy"
  role = aws_iam_role.lambda_exec.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:Scan",
          "dynamodb:Query",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:BatchWriteItem",
          "dynamodb:BatchGetItem"
        ]
        Resource = [
          aws_dynamodb_table.users.arn,
          aws_dynamodb_table.elections.arn,
          aws_dynamodb_table.voters_voted.arn,
          aws_dynamodb_table.results.arn
        ]
      }
    ]
  })
}

# ==========================================
# 3. ARCHIVE LAMBDA HANDLERS (ZIP)
# ==========================================

data "archive_file" "auth" {
  type        = "zip"
  source_file = "${path.module}/../lambda/auth.py"
  output_path = "${path.module}/../lambda/auth.zip"
}

data "archive_file" "authorizer" {
  type        = "zip"
  source_file = "${path.module}/../lambda/authorizer.py"
  output_path = "${path.module}/../lambda/authorizer.zip"
}

data "archive_file" "elections" {
  type        = "zip"
  source_file = "${path.module}/../lambda/elections.py"
  output_path = "${path.module}/../lambda/elections.zip"
}

data "archive_file" "votes" {
  type        = "zip"
  source_file = "${path.module}/../lambda/votes.py"
  output_path = "${path.module}/../lambda/votes.zip"
}

data "archive_file" "results" {
  type        = "zip"
  source_file = "${path.module}/../lambda/results.py"
  output_path = "${path.module}/../lambda/results.zip"
}

# ==========================================
# 4. LAMBDA FUNCTIONS
# ==========================================

resource "aws_lambda_function" "auth" {
  filename         = data.archive_file.auth.output_path
  function_name    = "voting-system-auth"
  role             = aws_iam_role.lambda_exec.arn
  handler          = "auth.lambda_handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.auth.output_base64sha256

  environment {
    variables = {
      USERS_TABLE = aws_dynamodb_table.users.name
      JWT_SECRET  = var.jwt_secret
    }
  }
}

resource "aws_lambda_function" "authorizer" {
  filename         = data.archive_file.authorizer.output_path
  function_name    = "voting-system-authorizer"
  role             = aws_iam_role.lambda_exec.arn
  handler          = "authorizer.lambda_handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.authorizer.output_base64sha256

  environment {
    variables = {
      JWT_SECRET = var.jwt_secret
    }
  }
}

resource "aws_lambda_function" "elections" {
  filename         = data.archive_file.elections.output_path
  function_name    = "voting-system-elections"
  role             = aws_iam_role.lambda_exec.arn
  handler          = "elections.lambda_handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.elections.output_base64sha256

  environment {
    variables = {
      ELECTIONS_TABLE = aws_dynamodb_table.elections.name
    }
  }
}

resource "aws_lambda_function" "votes" {
  filename         = data.archive_file.votes.output_path
  function_name    = "voting-system-votes"
  role             = aws_iam_role.lambda_exec.arn
  handler          = "votes.lambda_handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.votes.output_base64sha256

  environment {
    variables = {
      ELECTIONS_TABLE    = aws_dynamodb_table.elections.name
      VOTERS_VOTED_TABLE = aws_dynamodb_table.voters_voted.name
      RESULTS_TABLE      = aws_dynamodb_table.results.name
    }
  }
}

resource "aws_lambda_function" "results" {
  filename         = data.archive_file.results.output_path
  function_name    = "voting-system-results"
  role             = aws_iam_role.lambda_exec.arn
  handler          = "results.lambda_handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.results.output_base64sha256

  environment {
    variables = {
      ELECTIONS_TABLE = aws_dynamodb_table.elections.name
      RESULTS_TABLE   = aws_dynamodb_table.results.name
    }
  }
}

# ==========================================
# 5. API GATEWAY REST API
# ==========================================

resource "aws_api_gateway_rest_api" "voting_api" {
  name        = "VotingSystemAPI"
  description = "API Gateway for Secure Serverless Voting System"
}

# Lambda Authorizer
resource "aws_api_gateway_authorizer" "jwt_auth" {
  name                             = "VotingSystemAuthorizer"
  rest_api_id                      = aws_api_gateway_rest_api.voting_api.id
  authorizer_uri                   = aws_lambda_function.authorizer.invoke_arn
  authorizer_result_ttl_in_seconds = 0
  type                             = "TOKEN"
  identity_source                  = "method.request.header.Authorization"
}

# API Permission to invoke Authorizer Lambda
resource "aws_lambda_permission" "apigw_authorizer" {
  statement_id  = "AllowAPIGatewayInvokeAuthorizer"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.authorizer.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.voting_api.execution_arn}/*"
}

# ==========================================
# ENDPOINTS DEFINITION
# ==========================================

# 1. /auth resource
resource "aws_api_gateway_resource" "auth" {
  rest_api_id = aws_api_gateway_rest_api.voting_api.id
  parent_id   = aws_api_gateway_rest_api.voting_api.root_resource_id
  path_part   = "auth"
}

# 1a. /auth/register
resource "aws_api_gateway_resource" "register" {
  rest_api_id = aws_api_gateway_rest_api.voting_api.id
  parent_id   = aws_api_gateway_resource.auth.id
  path_part   = "register"
}

resource "aws_api_gateway_method" "register_post" {
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  resource_id   = aws_api_gateway_resource.register.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "register_integration" {
  rest_api_id             = aws_api_gateway_rest_api.voting_api.id
  resource_id             = aws_api_gateway_resource.register.id
  http_method             = aws_api_gateway_method.register_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.auth.invoke_arn
}

resource "aws_lambda_permission" "apigw_auth_register" {
  statement_id  = "AllowAPIGatewayInvokeAuthRegister"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.auth.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.voting_api.execution_arn}/*/*/auth/register"
}

# 1b. /auth/login
resource "aws_api_gateway_resource" "login" {
  rest_api_id = aws_api_gateway_rest_api.voting_api.id
  parent_id   = aws_api_gateway_resource.auth.id
  path_part   = "login"
}

resource "aws_api_gateway_method" "login_post" {
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  resource_id   = aws_api_gateway_resource.login.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "login_integration" {
  rest_api_id             = aws_api_gateway_rest_api.voting_api.id
  resource_id             = aws_api_gateway_resource.login.id
  http_method             = aws_api_gateway_method.login_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.auth.invoke_arn
}

resource "aws_lambda_permission" "apigw_auth_login" {
  statement_id  = "AllowAPIGatewayInvokeAuthLogin"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.auth.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.voting_api.execution_arn}/*/*/auth/login"
}

# OPTIONS /auth/register and OPTIONS /auth/login (for preflight)
module "cors_register" {
  source  = "squidfunk/api-gateway-enable-cors/aws"
  version = "0.3.3"
  api_id            = aws_api_gateway_rest_api.voting_api.id
  api_resource_id   = aws_api_gateway_resource.register.id
  allow_headers     = ["Content-Type", "X-Amz-Date", "Authorization", "X-Api-Key", "X-Amz-Security-Token"]
  allow_methods     = ["OPTIONS", "POST"]
  allow_origin      = "*"
}

module "cors_login" {
  source  = "squidfunk/api-gateway-enable-cors/aws"
  version = "0.3.3"
  api_id            = aws_api_gateway_rest_api.voting_api.id
  api_resource_id   = aws_api_gateway_resource.login.id
  allow_headers     = ["Content-Type", "X-Amz-Date", "Authorization", "X-Api-Key", "X-Amz-Security-Token"]
  allow_methods     = ["OPTIONS", "POST"]
  allow_origin      = "*"
}


# 2. /elections resource
resource "aws_api_gateway_resource" "elections" {
  rest_api_id = aws_api_gateway_rest_api.voting_api.id
  parent_id   = aws_api_gateway_rest_api.voting_api.root_resource_id
  path_part   = "elections"
}

# GET /elections
resource "aws_api_gateway_method" "elections_get" {
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  resource_id   = aws_api_gateway_resource.elections.id
  http_method   = "GET"
  authorization = "CUSTOM"
  authorizer_id = aws_api_gateway_authorizer.jwt_auth.id
}

resource "aws_api_gateway_integration" "elections_get_integration" {
  rest_api_id             = aws_api_gateway_rest_api.voting_api.id
  resource_id             = aws_api_gateway_resource.elections.id
  http_method             = aws_api_gateway_method.elections_get.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.elections.invoke_arn
}

# POST /elections
resource "aws_api_gateway_method" "elections_post" {
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  resource_id   = aws_api_gateway_resource.elections.id
  http_method   = "POST"
  authorization = "CUSTOM"
  authorizer_id = aws_api_gateway_authorizer.jwt_auth.id
}

resource "aws_api_gateway_integration" "elections_post_integration" {
  rest_api_id             = aws_api_gateway_rest_api.voting_api.id
  resource_id             = aws_api_gateway_resource.elections.id
  http_method             = aws_api_gateway_method.elections_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.elections.invoke_arn
}

resource "aws_lambda_permission" "apigw_elections" {
  statement_id  = "AllowAPIGatewayInvokeElections"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.elections.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.voting_api.execution_arn}/*/*/elections"
}

module "cors_elections" {
  source  = "squidfunk/api-gateway-enable-cors/aws"
  version = "0.3.3"
  api_id            = aws_api_gateway_rest_api.voting_api.id
  api_resource_id   = aws_api_gateway_resource.elections.id
  allow_headers     = ["Content-Type", "X-Amz-Date", "Authorization", "X-Api-Key", "X-Amz-Security-Token"]
  allow_methods     = ["OPTIONS", "GET", "POST"]
  allow_origin      = "*"
}


# 3. /votes resource
resource "aws_api_gateway_resource" "votes" {
  rest_api_id = aws_api_gateway_rest_api.voting_api.id
  parent_id   = aws_api_gateway_rest_api.voting_api.root_resource_id
  path_part   = "votes"
}

# POST /votes
resource "aws_api_gateway_method" "votes_post" {
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  resource_id   = aws_api_gateway_resource.votes.id
  http_method   = "POST"
  authorization = "CUSTOM"
  authorizer_id = aws_api_gateway_authorizer.jwt_auth.id
}

resource "aws_api_gateway_integration" "votes_post_integration" {
  rest_api_id             = aws_api_gateway_rest_api.voting_api.id
  resource_id             = aws_api_gateway_resource.votes.id
  http_method             = aws_api_gateway_method.votes_post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.votes.invoke_arn
}

resource "aws_lambda_permission" "apigw_votes" {
  statement_id  = "AllowAPIGatewayInvokeVotes"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.votes.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.voting_api.execution_arn}/*/*/votes"
}

module "cors_votes" {
  source  = "squidfunk/api-gateway-enable-cors/aws"
  version = "0.3.3"
  api_id            = aws_api_gateway_rest_api.voting_api.id
  api_resource_id   = aws_api_gateway_resource.votes.id
  allow_headers     = ["Content-Type", "X-Amz-Date", "Authorization", "X-Api-Key", "X-Amz-Security-Token"]
  allow_methods     = ["OPTIONS", "POST"]
  allow_origin      = "*"
}


# 4. /results resource
resource "aws_api_gateway_resource" "results" {
  rest_api_id = aws_api_gateway_rest_api.voting_api.id
  parent_id   = aws_api_gateway_rest_api.voting_api.root_resource_id
  path_part   = "results"
}

# GET /results
resource "aws_api_gateway_method" "results_get" {
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  resource_id   = aws_api_gateway_resource.results.id
  http_method   = "GET"
  authorization = "CUSTOM"
  authorizer_id = aws_api_gateway_authorizer.jwt_auth.id
}

resource "aws_api_gateway_integration" "results_get_integration" {
  rest_api_id             = aws_api_gateway_rest_api.voting_api.id
  resource_id             = aws_api_gateway_resource.results.id
  http_method             = aws_api_gateway_method.results_get.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.results.invoke_arn
}

resource "aws_lambda_permission" "apigw_results" {
  statement_id  = "AllowAPIGatewayInvokeResults"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.results.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.voting_api.execution_arn}/*/*/results"
}

module "cors_results" {
  source  = "squidfunk/api-gateway-enable-cors/aws"
  version = "0.3.3"
  api_id            = aws_api_gateway_rest_api.voting_api.id
  api_resource_id   = aws_api_gateway_resource.results.id
  allow_headers     = ["Content-Type", "X-Amz-Date", "Authorization", "X-Api-Key", "X-Amz-Security-Token"]
  allow_methods     = ["OPTIONS", "GET"]
  allow_origin      = "*"
}


# ==========================================
# DEPLOYMENT AND STAGE
# ==========================================

resource "aws_api_gateway_deployment" "api_dep" {
  depends_on = [
    aws_api_gateway_integration.register_integration,
    aws_api_gateway_integration.login_integration,
    aws_api_gateway_integration.elections_get_integration,
    aws_api_gateway_integration.elections_post_integration,
    aws_api_gateway_integration.votes_post_integration,
    aws_api_gateway_integration.results_get_integration
  ]

  rest_api_id = aws_api_gateway_rest_api.voting_api.id

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "prod" {
  deployment_id = aws_api_gateway_deployment.api_dep.id
  rest_api_id   = aws_api_gateway_rest_api.voting_api.id
  stage_name    = "prod"
}

# ==========================================
# 6. S3 STATIC WEBSITE FRONTEND
# ==========================================

# Generate a unique bucket name prefix
resource "random_id" "bucket_suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "frontend" {
  bucket        = "voting-system-frontend-${random_id.bucket_suffix.hex}"
  force_destroy = true

  tags = {
    Environment = var.environment
    Project     = "SecureServerlessVotingSystem"
  }
}

resource "aws_s3_bucket_public_access_block" "frontend_public" {
  bucket = aws_s3_bucket.frontend.id

  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_website_configuration" "frontend_config" {
  bucket = aws_s3_bucket.frontend.id

  index_document {
    suffix = "index.html"
  }

  error_document {
    key = "index.html"
  }
}

resource "aws_s3_bucket_policy" "frontend_policy" {
  depends_on = [aws_s3_bucket_public_access_block.frontend_public]
  bucket     = aws_s3_bucket.frontend.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "PublicReadGetObject"
        Effect    = "Allow"
        Principal = "*"
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.frontend.arn}/*"
      }
    ]
  })
}

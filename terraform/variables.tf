variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = "string"
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment name (e.g. production, staging)"
  type        = "string"
  default     = "production"
}

variable "jwt_secret" {
  description = "Secret key used to sign and verify JSON Web Tokens (JWT)"
  type        = "string"
  default     = "super-secret-voting-key-12345"
  sensitive   = true
}

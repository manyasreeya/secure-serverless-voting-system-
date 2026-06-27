output "api_endpoint" {
  description = "URL of the API Gateway Stage endpoint"
  value       = "${aws_api_gateway_stage.prod.invoke_url}"
}

output "website_url" {
  description = "URL of the S3 Static Website hosting the frontend"
  value       = "http://${aws_s3_bucket_website_configuration.frontend_config.website_endpoint}"
}

output "s3_bucket_name" {
  description = "Name of the S3 bucket hosting the static website"
  value       = aws_s3_bucket.frontend.id
}

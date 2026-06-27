# ==========================================================================
# Secure Serverless Voting System - Deploy Script (PowerShell)
# ==========================================================================

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " Deploying Secure Serverless Voting System" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# Ensure AWS CLI is authenticated
Write-Host "[*] Checking AWS authentication..." -ForegroundColor Yellow
$identity = aws sts get-caller-identity --query "Arn" --output text 2>$null
if (-not $identity) {
    Write-Error "AWS CLI is not authenticated or not installed. Please run 'aws configure' first."
    Exit
}
Write-Host "[+] Authenticated as: $identity" -ForegroundColor Green

# Navigate to terraform directory
$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $scriptPath) { $scriptPath = Get-Location }

$terraformDir = Join-Path $scriptPath "terraform"
$frontendDir = Join-Path $scriptPath "frontend"

Write-Host "[*] Navigating to Terraform directory: $terraformDir" -ForegroundColor Yellow

# Initialize Terraform
Write-Host "[*] Initializing Terraform..." -ForegroundColor Yellow
cd $terraformDir
terraform init
if ($LASTEXITCODE -ne 0) {
    Write-Error "Terraform initialization failed."
    Exit
}

# Apply Terraform Configuration
Write-Host "[*] Applying Terraform configuration..." -ForegroundColor Yellow
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) {
    Write-Error "Terraform apply failed."
    Exit
}

# Retrieve outputs from Terraform
Write-Host "[*] Retrieving deployment outputs..." -ForegroundColor Yellow
$apiEndpoint = terraform output -raw api_endpoint
$bucketName = terraform output -raw s3_bucket_name
$websiteUrl = terraform output -raw website_url

if (-not $apiEndpoint -or -not $bucketName) {
    Write-Error "Failed to retrieve Terraform outputs."
    Exit
}

Write-Host "[+] API Gateway Endpoint: $apiEndpoint" -ForegroundColor Green
Write-Host "[+] S3 Frontend Bucket: $bucketName" -ForegroundColor Green
Write-Host "[+] Static Website URL: $websiteUrl" -ForegroundColor Green

# Generate config.js for the frontend
Write-Host "[*] Generating frontend configuration..." -ForegroundColor Yellow
$configContent = "window.API_BASE = '$apiEndpoint';"
$configPath = Join-Path $frontendDir "config.js"
Set-Content -Path $configPath -Value $configContent -Encoding utf8
Write-Host "[+] Configured frontend with API URL in: $configPath" -ForegroundColor Green

# Upload Frontend assets to S3
Write-Host "[*] Uploading frontend assets to S3 bucket ($bucketName)..." -ForegroundColor Yellow
aws s3 sync "$frontendDir" "s3://$bucketName" --exclude ".git*"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to upload frontend assets to S3."
    Exit
}

Write-Host "==========================================" -ForegroundColor Green
Write-Host "   Deployment Completed Successfully!     " -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host "You can access your secure voting portal at:" -ForegroundColor Green
Write-Host "👉 $websiteUrl" -ForegroundColor Cyan -NoNewline
Write-Host ""
Write-Host "==========================================" -ForegroundColor Green

# Get fresh token by logging in
$loginResponse = Invoke-RestMethod -Uri 'http://localhost:8000/api/auth/login' -Method POST -Body (Get-Content 'test_login_new.json' -Raw) -ContentType 'application/json'
$token = $loginResponse.access_token

# Test chat endpoint with the token
$headers = @{
    "Authorization" = "Bearer $token"
    "Content-Type" = "application/json"
}

$chatBody = @{
    message = "Hello"
} | ConvertTo-Json

$chatResponse = Invoke-RestMethod -Uri 'http://localhost:8000/api/chat/chat' -Method POST -Body $chatBody -ContentType 'application/json' -Headers $headers
Write-Output $chatResponse

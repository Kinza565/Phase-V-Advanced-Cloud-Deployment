# Login with existing user and get the token
$loginResponse = Invoke-RestMethod -Uri 'http://localhost:8000/api/auth/login' -Method POST -Body (Get-Content 'test_register2.json' -Raw) -ContentType 'application/json'
$token = $loginResponse.access_token

# Now test the chat endpoint
$headers = @{
    "Authorization" = "Bearer $token"
    "Content-Type" = "application/json"
}

$chatResponse = Invoke-RestMethod -Uri 'http://localhost:8000/api/chat/chat' -Method POST -Body (Get-Content 'test_chat.json' -Raw) -ContentType 'application/json' -Headers $headers
Write-Output $chatResponse

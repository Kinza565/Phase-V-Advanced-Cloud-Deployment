$token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJkZWEzYTEyNy1hZDFiLTRiYzktYjViMi0xZGI2ZWM2Njg2OTciLCJleHAiOjE3NzE5NTAyMDDh9.dGuPPNQuODKcesuY0XzR18LC-O8jhwh2F7mmJAwCoXw"
$headers = @{
    "Authorization" = "Bearer $token"
}
$body = @{
    message = "Hello, create a task for me"
    conversation_id = ""
} | ConvertTo-Json

$response = Invoke-RestMethod -Uri 'http://localhost:8000/api/chat/chat' -Method POST -Headers $headers -Body $body -ContentType 'application/json'
Write-Output $response

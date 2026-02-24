$response = Invoke-RestMethod -Uri 'http://localhost:8000/api/auth/login' -Method POST -Body (Get-Content 'test_login_new.json' -Raw) -ContentType 'application/json'
Write-Output $response.access_token

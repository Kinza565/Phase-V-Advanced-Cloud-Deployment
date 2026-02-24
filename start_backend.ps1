$env:DATABASE_URL = "sqlite:///./taskai.db"
$env:OPENAI_API_KEY = ""
$env:DAPR_ENABLED = "false"
cd "c:/Users/lenovo/Desktop/Prompt engineering/hackathon/phase-5/backend"
python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

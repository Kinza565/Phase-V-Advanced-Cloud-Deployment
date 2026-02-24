import os
import subprocess
import time

def run(cmd):
    print(f">>> Running: {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error: {result.stderr}")
    else:
        print(result.stdout)
    return result.returncode

print("Phase V Auto-Setup Agent Starting...")

# 1 Remove old/conflicting containers
containers = ["taskai-backend", "taskai-frontend", "taskai-postgres"]
for c in containers:
    run(f"docker rm -f {c} || true")

# 2 Build and start Postgres
run("docker pull postgres:16-alpine")
run("docker run -d --name taskai-postgres -e POSTGRES_USER=taskai -e POSTGRES_PASSWORD=taskai_secret -e POSTGRES_DB=taskai -p 5432:5432 postgres:16-alpine")

# Wait for DB
print("Waiting for Postgres to initialize...")
time.sleep(10)

# 3 Start backend
run("docker build -t taskai-backend ./backend")
run("docker run -d --name taskai-backend --env-file ./backend/.env -p 8000:8000 taskai-backend")

# 4 Start frontend
run("docker build -t taskai-frontend ./frontend")
run("docker run -d --name taskai-frontend -p 3001:3000 taskai-frontend")

# 5 Health Check Backend
print("Checking backend health...")
health = subprocess.run("curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/health", shell=True, capture_output=True, text=True)
if health.stdout.strip() == "200":
    print("Backend is healthy!")
else:
    print("Backend is NOT healthy!")

# 6 Summary
print("Running Containers:")
run("docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'")

print("Phase V is ready for video presentation!")
print("Frontend: http://localhost:3001")
print("Backend: http://localhost:8000")

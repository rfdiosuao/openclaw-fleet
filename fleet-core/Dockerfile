# Fleet Core API Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies with Chinese mirror
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# Copy application
COPY app/ ./app/

# Environment
ENV PYTHONUNBUFFERED=1
ENV DATABASE_URL=postgresql+asyncpg://fleet:fleet@postgres:5432/fleet
ENV REDIS_URL=redis://redis:6379/0

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
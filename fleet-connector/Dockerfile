# Fleet Connector - OpenClaw 实例连接插件
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY connector.py .

CMD ["python", "-m", "connector"]
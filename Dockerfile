FROM python:3.11-slim

WORKDIR /app

# 先装依赖，利用镜像层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 应用与前端静态文件
COPY app.py .
COPY frontend/ ./frontend/

RUN mkdir -p /app/frontend/uploads

EXPOSE 5000

CMD ["python", "app.py"]

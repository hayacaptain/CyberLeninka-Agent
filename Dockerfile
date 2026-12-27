FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 HF_HOME=/cache/huggingface
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements*.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r requirements-models.txt
RUN pip install --no-cache-dir "playwright==1.62.0" && python -m playwright install --with-deps firefox
ENV CYBERLENINKA_READER=firefox
COPY app ./app
COPY seeds.json ./
CMD ["python", "-m", "app.web", "--host", "0.0.0.0"]

FROM python:3.13-slim
WORKDIR /app
ENV UPLOAD_TEMP_DIR=/tmp/cadence
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.lock backend/requirements.lock
RUN pip install --no-cache-dir -r backend/requirements.lock
COPY backend/app backend/app
RUN useradd --create-home cadence
USER cadence
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--app-dir","backend","--host","0.0.0.0","--port","8000","--no-access-log"]

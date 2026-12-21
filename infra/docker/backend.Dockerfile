# Backend image (template, see docker-compose.yml).
# This image does NOT contain a JRE or the Hadoop client. In the full profile it therefore uses HDFS (WebHDFS)
# and Kafka, but it cannot submit MapReduce jobs: keep MAPREDUCE_ENGINE=local (the compose default), which the
# UI labels "Local runner · not distributed". With "auto"/"hadoop" a reachable YARN would be selected and the job
# would fail visibly at submission. To run on YARN from Docker, extend this image with a JRE and the Hadoop 3.4
# client + streaming jar, set HADOOP_STREAMING_JAR, then set MAPREDUCE_ENGINE=auto.
FROM python:3.12-slim
WORKDIR /app/backend
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
RUN useradd -m earthscape && mkdir -p var && chown -R earthscape var
USER earthscape
EXPOSE 8000
CMD ["sh", "-c", "python -m scripts.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

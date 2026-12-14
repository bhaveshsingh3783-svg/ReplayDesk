FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 replay && mkdir /data && chown replay /data
COPY app.py engine.py refund_review.py assurance.py studio.py sandbox.py replaydesk_client.py ./
COPY web web
ARG BUILD_SHA=container-local
ENV BUILD_SHA=$BUILD_SHA HOST=0.0.0.0 PORT=8765 REPLAY_DB=/data/replaydesk.db PYTHONUNBUFFERED=1
USER replay
VOLUME ["/data"]
EXPOSE 8765
CMD ["python","app.py"]

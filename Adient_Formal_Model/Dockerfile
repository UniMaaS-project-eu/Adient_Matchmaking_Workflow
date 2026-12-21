# Formal Models Engine: intent-satisfying subgraph -> matchmaking model
FROM python:3.12-slim

WORKDIR /app
COPY build_model.py .

ENV SUBGRAPH_FILE=/data/subgraph.json \
    MODEL_FILE=/data/model.json \
    WEIGHT_TRANSPORT_COST=0.4 \
    WEIGHT_LEAD_TIME=0.4 \
    WEIGHT_LOAD=0.2 \
    PYTHONUNBUFFERED=1

CMD ["python", "build_model.py"]

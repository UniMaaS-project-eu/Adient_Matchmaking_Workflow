# Query Generation Module: RM + KG (GraphDB) -> intent-satisfying subgraph
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY extract_subgraph.py .

ENV GRAPHDB_URL=http://graphdb:7202 \
    GRAPHDB_REPOSITORY=adient \
    RM_FILE=/data/rm.json \
    SUBGRAPH_FILE=/data/subgraph.json \
    PYTHONUNBUFFERED=1

CMD ["python", "extract_subgraph.py"]

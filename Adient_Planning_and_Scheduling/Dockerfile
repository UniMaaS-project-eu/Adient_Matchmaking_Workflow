# Planning and Scheduling Manager: matchmaking model -> solution (selected site per MSC stage)
FROM python:3.12-slim

WORKDIR /app
COPY solve.py .

ENV MODEL_FILE=/data/model.json \
    SOLUTION_FILE=/data/solution.json \
    PYTHONUNBUFFERED=1

CMD ["python", "solve.py"]

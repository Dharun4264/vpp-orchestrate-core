FROM python:3.12-slim

WORKDIR /app

COPY backend-api/requirements.txt /app/backend-api/requirements.txt
RUN pip install --no-cache-dir -r backend-api/requirements.txt

COPY backend-api/main.py /app/backend-api/main.py
COPY optimization-engine/solver.py /app/optimization-engine/solver.py

WORKDIR /app/backend-api

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

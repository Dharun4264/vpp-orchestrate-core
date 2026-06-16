FROM python:3.12-slim

WORKDIR /app

COPY data-adapters/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY data-adapters/simulator.py /app/simulator.py

CMD ["python", "-u", "simulator.py"]

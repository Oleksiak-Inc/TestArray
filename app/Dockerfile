FROM python:3.12-slim

WORKDIR /app

RUN apt-get update
RUN apt-get install -y gcc postgresql-client
RUN rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "uvicorn run:app --host ${SERVER_HOST} --port ${SERVER_PORT}"]

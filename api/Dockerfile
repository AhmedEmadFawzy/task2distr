FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Wait-for-it script to delay startup until RabbitMQ & DB are ready
COPY wait-for-it.sh /wait-for-it.sh
RUN chmod +x /wait-for-it.sh

EXPOSE 5000

CMD ["/wait-for-it.sh", "rabbitmq:5672", "--", \
     "/wait-for-it.sh", "db:3306", "--", \
     "gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]

FROM python:3.14-slim

WORKDIR /back-app

COPY requirements.txt .
RUN pip install --default-timeout=1000 --retries=5 -r requirements.txt

COPY . .

CMD [ "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port",  "8000"]

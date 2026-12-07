FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY engine.py demo.py app.py ./
COPY static ./static
USER 1000
EXPOSE 7860
CMD ["uvicorn", "demo:app", "--host", "0.0.0.0", "--port", "7860", "--no-access-log"]

FROM python:3.12-slim
WORKDIR /app
COPY requirements-issuer.txt .
RUN pip install --no-cache-dir -r requirements-issuer.txt
COPY issuer ./issuer
EXPOSE 8080
CMD ["uvicorn","issuer.app:app","--host","0.0.0.0","--port","8080"]

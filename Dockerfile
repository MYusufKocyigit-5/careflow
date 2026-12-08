# Konteyner kurulumu henüz doğrulanmadı.
FROM python:3.12-slim
LABEL org.opencontainers.image.title="CareFlow" \
      org.opencontainers.image.description="Modular healthcare operations automation prototype"
WORKDIR /uygulama
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY kb ./kb
ENV DB_YOLU=/veri/clinic.db
EXPOSE 8000
CMD ["uvicorn", "app.sunucu:app", "--host", "0.0.0.0", "--port", "8000"]

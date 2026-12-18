FROM python:3.12-slim
# PYTHONUNBUFFERED: log (vd [DEV MAIL]) hien ngay trong `docker compose logs`
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
RUN useradd --system --uid 10001 app
USER app
EXPOSE 3005
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "3005"]

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["sh", "-c", "gunicorn webapp.app:app --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 --timeout 180"]

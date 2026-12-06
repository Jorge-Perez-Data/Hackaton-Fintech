# SD Pay para Cloud Run. Los secretos llegan por variables de entorno (Secret Manager), nunca en la imagen.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Los estáticos se generan en la imagen y los sirve whitenoise
RUN DJANGO_SECRET_KEY=build-only DJANGO_DEBUG=false python manage.py collectstatic --noinput

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

# Cloud Run define $PORT; 1 worker + hilos alcanza para la demo y respeta el pool de Supabase
CMD exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT} --workers 2 --threads 4 --timeout 150 --access-logfile -

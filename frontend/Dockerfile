# Frontend image: the Dash dashboard, served by gunicorn.
#
# Build from the frontend directory:
#     docker build -t mqe-frontend frontend
#
# Configuration (environment variables):
#     BACKEND_URL         address of the backend, e.g. http://mqe-backend:8000
#                         (required in a deployment; the default only works
#                         when both run on one machine)
#     BACKEND_API_TOKEN   the backend's shared secret, sent with every
#                         request (required when the backend has one)
#     PORT                port to listen on (default 8050)
#     GUNICORN_WORKERS    worker processes (default 2)
#     GUNICORN_THREADS    threads per worker (default 4)
#     GUNICORN_TIMEOUT    seconds a request may take (default 3600)

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so a code change reuses this layer.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# The app writes nothing to disk, so any user may run it. OpenShift
# replaces this with a random user id; elsewhere it avoids root.
USER 1001

EXPOSE 8050

# Settings come from gunicorn.conf.py, which gunicorn reads from the
# working directory.
CMD ["gunicorn", "app:server"]

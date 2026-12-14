# Backend image: the FastAPI evaluation API.
#
# Build from the backend directory:
#     docker build -t mqe-backend backend
#
# Configuration (environment variables):
#     GRAPH_CACHE_MAX_TRIPLES   triples the graph cache may hold in total
#                               (default 5000000, about 3.5 GB of graphs)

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

EXPOSE 8000

# Exactly one process: the graph and export caches live in this
# process's memory, so several workers would not see each other's
# caches. Concurrent requests are served by uvicorn's thread pool.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

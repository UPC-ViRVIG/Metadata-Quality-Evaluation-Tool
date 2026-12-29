# Backend image: the FastAPI evaluation API.
#
# Build from the backend directory:
#     docker build -t mqe-backend backend
#
# Configuration (environment variables):
#     GRAPH_CACHE_MAX_TRIPLES   triples the graph cache may hold in total
#                               (default 5000000, about 3.5 GB of graphs)
#     UPLOAD_CACHE_MAX_TRIPLES  the part of that total kept for uploaded
#                               files (default half of it)
#     BACKEND_API_TOKEN         shared secret; when set, every request
#                               must carry it in the X-API-Token header
#                               (give the frontend the same value)

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so a code change reuses this layer.
COPY requirements.txt .
RUN pip install -r requirements.txt

# The application as the same package the CLI is installed from. Its
# dependencies are already in place from the pinned list; pip check
# fails the build if that list lacks one the package needs.
COPY pyproject.toml .
COPY src ./src
RUN pip install --no-deps . && pip check

# The app writes nothing to disk, so any user may run it. OpenShift
# replaces this with a random user id; elsewhere it avoids root.
USER 1001

EXPOSE 8000

# Exactly one process: the graph and export caches live in this
# process's memory, so several workers would not see each other's
# caches. Concurrent requests are served by uvicorn's thread pool.
CMD ["uvicorn", "echoes_mqe.main:app", "--host", "0.0.0.0", "--port", "8000"]

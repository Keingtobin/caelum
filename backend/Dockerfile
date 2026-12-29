FROM python:3.14.11-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY pyproject.toml alembic.ini ./
COPY src ./src
COPY migrations ./migrations
RUN pip install --no-cache-dir --no-index --no-deps --no-build-isolation .


FROM base AS test

COPY requirements-test.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements-test.txt

# Editable so the package resolves to /app/src, which compose bind-mounts
# over with the live source. Edits show up without rebuilding the image.
RUN pip install --no-cache-dir --no-index --no-deps --no-build-isolation -e .

COPY tests ./tests

CMD ["pytest"]

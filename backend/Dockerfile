FROM python:3.15.2-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e AS base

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

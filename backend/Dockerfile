FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml alembic.ini ./
COPY src ./src
COPY migrations ./migrations
RUN pip install --no-cache-dir .


FROM base AS test

# Editable so the package resolves to /app/src, which compose bind-mounts
# over with the live source. Edits show up without rebuilding the image.
RUN pip install --no-cache-dir -e ".[test]"

COPY tests ./tests

CMD ["pytest"]

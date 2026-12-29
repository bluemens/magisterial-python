# magisterial sync as a container:
#   docker build -t magisterial-sync .
#   docker run -e MAGISTERIAL_API_KEY -e MAGISTERIAL_SYNC_DATABASE_URL magisterial-sync --sports mens-soccer
FROM python:3.12-slim
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY magisterial ./magisterial
RUN pip install --no-cache-dir ".[sync]" && rm -rf /src/*
# Debian already has a user called sync.
RUN useradd --create-home magisterial
USER magisterial
WORKDIR /home/magisterial
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["magisterial", "sync", "--watch", "--yes"]

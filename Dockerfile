# magisterial sync as a container:
#   docker build -t magisterial-sync .
#   docker run -e MAGISTERIAL_API_KEY -e MAGISTERIAL_SYNC_DATABASE_URL magisterial-sync --sports mens-soccer
FROM python:3.12-slim
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY magisterial ./magisterial
RUN pip install --no-cache-dir ".[sync]" && rm -rf /src/*
RUN useradd --create-home sync
USER sync
WORKDIR /home/sync
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["magisterial", "sync", "--watch", "--yes"]

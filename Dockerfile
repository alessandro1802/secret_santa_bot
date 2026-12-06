FROM python:3.14-slim

WORKDIR /app

COPY pyproject.toml poetry.lock* ./
RUN pip install --no-cache-dir poetry \
    && poetry config virtualenvs.create false \
    && poetry install --only main --no-root

COPY bot ./bot
COPY README.md ./

VOLUME /data
ENV DB_PATH=/data/secret_santa.db

CMD ["python", "-m", "bot.main"]

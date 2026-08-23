# Образ с ffmpeg «из коробки» — не нужно ничего доустанавливать
FROM python:3.11-slim

# ffmpeg обязателен для склейки видео+аудио в 1080p и выше
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Слой зависимостей кэшируется отдельно — пересборка быстрее
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Непривилегированный пользователь — базовая гигиена безопасности
RUN useradd -m -u 1000 botuser \
    && mkdir -p /app/tmp /app/data \
    && chown -R botuser:botuser /app
USER botuser

ENV PYTHONUNBUFFERED=1 \
    TEMP_DIR=/app/tmp \
    HISTORY_FILE=/app/data/history.json

CMD ["python", "main.py"]

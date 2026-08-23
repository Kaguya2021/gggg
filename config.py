"""
config.py — централизованная конфигурация бота.

Все значения читаются из переменных окружения (.env / панель хостинга).
Ни один секрет НЕ должен попадать в репозиторий — используйте config.example
как шаблон и создайте на его основе локальный файл .env
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Загружаем .env, если он есть (на Railway/Replit переменные приходят из панели)
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


def _env_str(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


def _env_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_bool(key: str, default: bool = False) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on", "да"}


# --------------------------------------------------------------------------- #
#  Обязательные параметры
# --------------------------------------------------------------------------- #

#: Токен бота от @BotFather
TELEGRAM_BOT_TOKEN: str = _env_str("TELEGRAM_BOT_TOKEN")

# --------------------------------------------------------------------------- #
#  Ограничения загрузки
# --------------------------------------------------------------------------- #

#: Максимальная высота кадра, которую бот вообще предложит (2160 = 4K).
MAX_VIDEO_RESOLUTION: int = _env_int("MAX_VIDEO_RESOLUTION", 2160)

#: Жёсткий потолок размера итогового файла в байтах (по умолчанию 2 GiB —
#: абсолютный максимум Bot API при использовании локального сервера Bot API).
MAX_FILE_SIZE: int = _env_int("MAX_FILE_SIZE", 2 * 1024 * 1024 * 1024)

#: Реальный лимит на отправку файла ботом.
#:  * 50 MiB   — облачный api.telegram.org (значение по умолчанию!);
#:  * 2 GiB    — если вы подняли собственный Telegram Bot API Server.
#: Если поставить больше 50 MiB без локального сервера — Telegram вернёт ошибку.
TELEGRAM_UPLOAD_LIMIT: int = _env_int("TELEGRAM_UPLOAD_LIMIT", 50 * 1024 * 1024)

#: Базовый URL локального Bot API Server (пусто = облачный api.telegram.org).
LOCAL_BOT_API_URL: str = _env_str("LOCAL_BOT_API_URL", "")

#: Максимальная длительность ролика в секундах (0 = без ограничения).
MAX_DURATION_SECONDS: int = _env_int("MAX_DURATION_SECONDS", 3 * 60 * 60)

# --------------------------------------------------------------------------- #
#  Файлы и очистка
# --------------------------------------------------------------------------- #

#: Каталог для временных файлов. На бесплатных хостингах диск эфемерный —
#: это нормально, файлы всё равно удаляются сразу после отправки.
TEMP_DIR: Path = Path(_env_str("TEMP_DIR", str(BASE_DIR / "tmp"))).resolve()

#: Файл истории загрузок (JSON). Хранятся ТОЛЬКО метаданные, не сам контент.
HISTORY_FILE: Path = Path(_env_str("HISTORY_FILE", str(BASE_DIR / "data" / "history.json"))).resolve()

#: Сколько записей истории держать на пользователя.
HISTORY_LIMIT_PER_USER: int = _env_int("HISTORY_LIMIT_PER_USER", 20)

#: Период фоновой уборки TEMP_DIR, секунды.
CLEANUP_INTERVAL_SECONDS: int = _env_int("CLEANUP_INTERVAL_SECONDS", 600)

#: Максимальный «возраст» осиротевшего временного файла, секунды.
TEMP_FILE_TTL_SECONDS: int = _env_int("TEMP_FILE_TTL_SECONDS", 1800)

# --------------------------------------------------------------------------- #
#  Производительность / антифлуд
# --------------------------------------------------------------------------- #

#: Сколько одновременных загрузок разрешено боту суммарно.
MAX_CONCURRENT_DOWNLOADS: int = _env_int("MAX_CONCURRENT_DOWNLOADS", 2)

#: Минимальная пауза между запусками загрузки для одного пользователя, секунды.
USER_COOLDOWN_SECONDS: int = _env_int("USER_COOLDOWN_SECONDS", 15)

#: Таймаут на извлечение метаданных, секунды.
METADATA_TIMEOUT: int = _env_int("METADATA_TIMEOUT", 60)

#: Таймаут на саму загрузку, секунды.
DOWNLOAD_TIMEOUT: int = _env_int("DOWNLOAD_TIMEOUT", 1800)

# --------------------------------------------------------------------------- #
#  Прочее
# --------------------------------------------------------------------------- #

LOG_LEVEL: str = _env_str("LOG_LEVEL", "INFO").upper()

#: Путь к ffmpeg. Пусто = искать в PATH.
FFMPEG_LOCATION: str = _env_str("FFMPEG_LOCATION", "")

#: Белый список user_id через запятую. Пусто = бот открыт для всех.
_raw_allowed = _env_str("ALLOWED_USER_IDS", "")
ALLOWED_USER_IDS: set[int] = {
    int(x) for x in _raw_allowed.replace(";", ",").split(",") if x.strip().isdigit()
}

#: Требовать повторное подтверждение прав на КАЖДУЮ ссылку (рекомендуется True).
CONFIRM_EVERY_LINK: bool = _env_bool("CONFIRM_EVERY_LINK", True)


def validate() -> None:
    """Проверка конфигурации на старте. Бросает RuntimeError при фатальной ошибке."""
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN не задан. Создайте .env на основе config.example "
            "или задайте переменную окружения в панели хостинга."
        )
    if ":" not in TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN выглядит некорректно (нет символа ':').")

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)

    if TELEGRAM_UPLOAD_LIMIT > 50 * 1024 * 1024 and not LOCAL_BOT_API_URL:
        # Не фатально, но пользователь должен знать
        import logging

        logging.getLogger(__name__).warning(
            "TELEGRAM_UPLOAD_LIMIT > 50 MiB, но LOCAL_BOT_API_URL пуст. "
            "Облачный Bot API откажется принимать такие файлы."
        )

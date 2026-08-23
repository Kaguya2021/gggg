"""
utils.py — вспомогательные функции: разбор ссылок, форматирование, безопасность.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from urllib.parse import urlparse

# --------------------------------------------------------------------------- #
#  Поддерживаемые платформы
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Platform:
    key: str          # внутренний идентификатор (короткий, для callback_data)
    title: str        # человекочитаемое имя
    emoji: str
    domains: tuple[str, ...]


PLATFORMS: dict[str, Platform] = {
    "yt": Platform(
        key="yt",
        title="YouTube",
        emoji="▶️",
        domains=("youtube.com", "youtu.be", "m.youtube.com", "music.youtube.com",
                 "www.youtube.com", "youtube-nocookie.com", "shorts.youtube.com"),
    ),
    "tt": Platform(
        key="tt",
        title="TikTok",
        emoji="🎵",
        domains=("tiktok.com", "www.tiktok.com", "m.tiktok.com", "vm.tiktok.com",
                 "vt.tiktok.com"),
    ),
    "ig": Platform(
        key="ig",
        title="Instagram",
        emoji="📸",
        domains=("instagram.com", "www.instagram.com", "instagr.am", "ddinstagram.com"),
    ),
}

#: Плоский индекс домен → платформа
_DOMAIN_INDEX: dict[str, Platform] = {
    domain: platform for platform in PLATFORMS.values() for domain in platform.domains
}

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_url(text: str) -> str | None:
    """Достаёт первую http(s)-ссылку из произвольного текста."""
    if not text:
        return None
    match = URL_RE.search(text.strip())
    return match.group(0).rstrip(".,;)!") if match else None


def normalize_domain(url: str) -> str:
    """Возвращает домен без префикса www."""
    try:
        netloc = urlparse(url).netloc.lower()
    except ValueError:
        return ""
    netloc = netloc.split("@")[-1].split(":")[0]
    return netloc[4:] if netloc.startswith("www.") else netloc


def detect_platform(url: str) -> Platform | None:
    """Определяет платформу по домену ссылки. None — платформа не поддерживается."""
    domain = normalize_domain(url)
    if not domain:
        return None
    if domain in _DOMAIN_INDEX:
        return _DOMAIN_INDEX[domain]
    # поддомены вида mobile.youtube.com
    for known, platform in _DOMAIN_INDEX.items():
        if domain.endswith("." + known):
            return platform
    return None


def is_valid_url(url: str) -> bool:
    """Базовая валидация: схема http(s) и непустой хост."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


# --------------------------------------------------------------------------- #
#  Форматирование
# --------------------------------------------------------------------------- #


def human_size(num_bytes: float | int | None) -> str:
    """1536000 → '1.5 MB'. None → '~?'."""
    if not num_bytes or num_bytes <= 0:
        return "~?"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(num_bytes)
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    return f"{value:.0f} {units[index]}" if index < 2 else f"{value:.1f} {units[index]}"


def human_duration(seconds: float | int | None) -> str:
    """3725 → '1:02:05'. None → '?'."""
    if not seconds or seconds <= 0:
        return "?"
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def quality_label(height: int) -> str:
    """720 → '720p HD', 2160 → '2160p 4K'."""
    marks = {
        2160: "4K",
        1440: "2K",
        1080: "Full HD",
        720: "HD",
    }
    suffix = marks.get(height)
    return f"{height}p {suffix}" if suffix else f"{height}p"


def safe(text: str | None, limit: int = 0) -> str:
    """Экранирует HTML и при необходимости обрезает строку."""
    value = html.escape(str(text or "").strip(), quote=False)
    if limit and len(value) > limit:
        value = value[: limit - 1].rstrip() + "…"
    return value


_FS_UNSAFE = re.compile(r"[^\w\s.\-()\[\]]", re.UNICODE)


def safe_filename(name: str, max_length: int = 80) -> str:
    """Приводит название к безопасному имени файла (без path traversal)."""
    cleaned = _FS_UNSAFE.sub("_", (name or "video").strip())
    cleaned = re.sub(r"[\s_]+", "_", cleaned).strip("._")
    return (cleaned or "video")[:max_length]


def truncate_error(exc: BaseException, limit: int = 300) -> str:
    """Готовит текст ошибки для показа пользователю: без ANSI, без длинных трейсов."""
    message = re.sub(r"\x1b\[[0-9;]*m", "", str(exc)).strip()
    message = re.sub(r"\s+", " ", message)
    for noise in ("ERROR: ", "[generic] ", "[youtube] ", "[tiktok] ", "[instagram] "):
        message = message.replace(noise, "")
    return safe(message, limit) or exc.__class__.__name__


# --------------------------------------------------------------------------- #
#  Классификация ошибок yt-dlp
# --------------------------------------------------------------------------- #

ERROR_PRIVATE = "private"
ERROR_AGE = "age"
ERROR_LIVE = "live"
ERROR_UNAVAILABLE = "unavailable"
ERROR_NETWORK = "network"
ERROR_UNKNOWN = "unknown"

_ERROR_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (ERROR_PRIVATE, (
        "private video", "this video is private", "login required", "sign in",
        "requested content is not available", "account is private",
        "restricted video", "members-only", "video unavailable to you",
        "cookies", "authentication", "rate-limit reached",
    )),
    (ERROR_AGE, (
        "age-restricted", "age restricted", "confirm your age", "inappropriate for some users",
    )),
    (ERROR_LIVE, (
        "is live", "live event will begin", "premieres in", "live stream",
    )),
    (ERROR_UNAVAILABLE, (
        "video unavailable", "has been removed", "does not exist", "not found",
        "404", "deleted", "no longer available", "unable to extract",
        "unsupported url", "blocked in your country", "copyright",
    )),
    (ERROR_NETWORK, (
        "timed out", "timeout", "connection", "temporary failure", "network",
        "read operation", "ssl", "handshake",
    )),
)


def classify_error(exc: BaseException) -> str:
    """Определяет тип ошибки, чтобы показать пользователю точное объяснение."""
    text = str(exc).lower()
    for category, patterns in _ERROR_PATTERNS:
        if any(pattern in text for pattern in patterns):
            return category
    return ERROR_UNKNOWN

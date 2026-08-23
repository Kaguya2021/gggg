"""
downloader.py — обёртка над yt-dlp.

Ключевые решения:
  * yt_dlp — синхронная библиотека, поэтому все её вызовы уходят в
    ThreadPoolExecutor через asyncio.to_thread — цикл событий не блокируется;
  * никаких обходов защиты: не подставляем чужие cookies, не эмулируем
    авторизацию, не трогаем DRM. Если контент закрыт — возвращаем ошибку;
  * форматы фильтруются по высоте кадра и по лимиту размера;
  * склейка видео+аудио выполняется ffmpeg'ом через постпроцессор yt-dlp.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

import config
from utils import human_size, quality_label, safe_filename

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
#  Модели данных
# --------------------------------------------------------------------------- #


@dataclass
class FormatOption:
    """Один вариант качества, предлагаемый пользователю."""

    selector_id: str          # короткий ID для callback_data, напр. "1080"
    height: int               # высота кадра (0 для аудио)
    filesize: int | None      # оценка размера в байтах
    ext: str                  # контейнер
    fps: int | None
    vcodec: str
    is_audio_only: bool = False

    @property
    def fits_limit(self) -> bool:
        """Влезает ли в лимит отправки Telegram."""
        if not self.filesize:
            return True  # размер неизвестен — не пугаем заранее
        return self.filesize <= config.TELEGRAM_UPLOAD_LIMIT

    @property
    def label(self) -> str:
        if self.is_audio_only:
            return f"Только аудио ({self.ext})"
        return quality_label(self.height)

    def ytdlp_selector(self) -> str:
        """
        Строка выбора формата для yt-dlp.

        Для видео берём лучший видеопоток нужной высоты + лучшее аудио,
        с фолбэком на готовый прогрессивный файл.
        """
        if self.is_audio_only:
            return "bestaudio[ext=m4a]/bestaudio/best"
        h = self.height
        return (
            f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={h}]+bestaudio/"
            f"best[height<={h}]/best"
        )


@dataclass
class VideoMeta:
    """Метаданные ролика + доступные варианты качества."""

    url: str
    title: str
    uploader: str
    duration: int
    thumbnail: str | None
    is_live: bool
    options: list[FormatOption]


class DownloadError(Exception):
    """Обёртка над ошибками yt-dlp с человеческим сообщением."""


# --------------------------------------------------------------------------- #
#  Базовые опции yt-dlp
# --------------------------------------------------------------------------- #


def _base_opts() -> dict:
    """Опции, общие для извлечения метаданных и скачивания."""
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,          # только одно видео, даже если ссылка на плейлист
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "ignoreerrors": False,
        "geo_bypass": False,         # НЕ обходим региональные ограничения
        "age_limit": None,
        "extractor_retries": 2,
    }
    if config.FFMPEG_LOCATION:
        opts["ffmpeg_location"] = config.FFMPEG_LOCATION
    return opts


def ffmpeg_available() -> bool:
    """Проверяет наличие ffmpeg — без него не будет склейки 1080p+."""
    if config.FFMPEG_LOCATION:
        candidate = Path(config.FFMPEG_LOCATION)
        if candidate.is_file():
            return True
        if (candidate / "ffmpeg").exists() or (candidate / "ffmpeg.exe").exists():
            return True
    return shutil.which("ffmpeg") is not None


# --------------------------------------------------------------------------- #
#  Извлечение метаданных
# --------------------------------------------------------------------------- #


def _pick_best_audio_size(formats: list[dict]) -> int:
    """Оценка размера лучшей аудиодорожки — нужна для суммарного размера."""
    sizes = [
        f.get("filesize") or f.get("filesize_approx") or 0
        for f in formats
        if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    return max(sizes) if sizes else 0


def _build_options(info: dict) -> list[FormatOption]:
    """
    Превращает сырой список форматов yt-dlp в компактный список вариантов.

    Логика: группируем по высоте кадра, для каждой высоты берём вариант
    с наибольшим известным размером (обычно = лучший битрейт).
    """
    formats = [f for f in (info.get("formats") or []) if f.get("url")]
    if not formats:
        return []

    audio_size = _pick_best_audio_size(formats)
    by_height: dict[int, FormatOption] = {}

    for fmt in formats:
        height = fmt.get("height") or 0
        if height <= 0 or height > config.MAX_VIDEO_RESOLUTION:
            continue
        if fmt.get("vcodec") in (None, "none"):
            continue

        size = fmt.get("filesize") or fmt.get("filesize_approx") or 0
        # если поток без звука — прибавим аудио для честной оценки
        if size and fmt.get("acodec") in (None, "none"):
            size += audio_size

        existing = by_height.get(height)
        if existing and (existing.filesize or 0) >= size:
            continue

        by_height[height] = FormatOption(
            selector_id=str(height),
            height=height,
            filesize=size or None,
            ext=fmt.get("ext") or "mp4",
            fps=fmt.get("fps"),
            vcodec=(fmt.get("vcodec") or "?").split(".")[0],
        )

    options = sorted(by_height.values(), key=lambda o: o.height, reverse=True)

    # Ограничиваем список, чтобы клавиатура не разрасталась:
    # оставляем стандартную лесенку разрешений.
    preferred = [2160, 1440, 1080, 720, 480, 360, 240, 144]
    filtered = [o for o in options if o.height in preferred]
    result = filtered or options[:6]

    # Аудио-вариант отдельной кнопкой
    if audio_size or any(
        f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
        for f in formats
    ):
        result.append(
            FormatOption(
                selector_id="audio",
                height=0,
                filesize=audio_size or None,
                ext="m4a",
                fps=None,
                vcodec="none",
                is_audio_only=True,
            )
        )
    return result


def _extract_info_sync(url: str) -> dict:
    """Синхронный вызов yt-dlp без скачивания. Выполняется в отдельном потоке."""
    opts = _base_opts()
    opts["skip_download"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if info is None:
        raise DownloadError("Пустой ответ от экстрактора")
    # Ссылка на плейлист — берём первый элемент
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise DownloadError("В плейлисте нет доступных видео")
        info = entries[0]
    return info


async def fetch_metadata(url: str) -> VideoMeta:
    """
    Асинхронно получает метаданные и список качеств.

    :raises DownloadError: при недоступности контента, таймауте и т.п.
    """
    try:
        info = await asyncio.wait_for(
            asyncio.to_thread(_extract_info_sync, url),
            timeout=config.METADATA_TIMEOUT,
        )
    except asyncio.TimeoutError as exc:
        raise DownloadError("Таймаут при получении информации о видео") from exc
    except yt_dlp.utils.DownloadError as exc:
        raise DownloadError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — на пользователя всё равно уходит текст
        raise DownloadError(str(exc)) from exc

    is_live = bool(info.get("is_live") or info.get("live_status") == "is_live")

    return VideoMeta(
        url=url,
        title=info.get("title") or "Без названия",
        uploader=info.get("uploader") or info.get("channel") or info.get("uploader_id") or "—",
        duration=int(info.get("duration") or 0),
        thumbnail=info.get("thumbnail"),
        is_live=is_live,
        options=_build_options(info),
    )


# --------------------------------------------------------------------------- #
#  Скачивание
# --------------------------------------------------------------------------- #


@dataclass
class DownloadResult:
    path: Path
    filesize: int
    title: str
    duration: int
    width: int
    height: int
    ext: str


def _download_sync(url: str, option: FormatOption, target_dir: Path) -> DownloadResult:
    """
    Синхронное скачивание. Запускается в отдельном потоке.

    yt-dlp сам вызовет ffmpeg для склейки, если видео и аудио пришли раздельно.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(target_dir / "%(title).70B.%(ext)s")

    opts = _base_opts()
    opts.update(
        {
            "format": option.ytdlp_selector(),
            "outtmpl": outtmpl,
            "restrictfilenames": True,
            "windowsfilenames": True,
            "overwrites": True,
            "concurrent_fragment_downloads": 4,
        }
    )

    if option.is_audio_only:
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "m4a", "preferredquality": "0"}
        ]
    else:
        # Гарантируем mp4-контейнер: он лучше всего проигрывается в Telegram
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [
            {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}
        ]

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if info is None:
            raise DownloadError("Экстрактор не вернул данные")
        if info.get("_type") == "playlist":
            info = (info.get("entries") or [None])[0]
            if info is None:
                raise DownloadError("Плейлист пуст")
        filename = Path(ydl.prepare_filename(info))

    # После постпроцессинга расширение могло измениться — ищем реальный файл
    if not filename.exists():
        candidates = sorted(
            (p for p in target_dir.iterdir() if p.is_file() and p.stat().st_size > 0),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not candidates:
            raise DownloadError("Файл не найден после загрузки")
        filename = candidates[0]

    size = filename.stat().st_size
    if size == 0:
        raise DownloadError("Скачан пустой файл")

    return DownloadResult(
        path=filename,
        filesize=size,
        title=info.get("title") or filename.stem,
        duration=int(info.get("duration") or 0),
        width=int(info.get("width") or 0),
        height=int(info.get("height") or option.height or 0),
        ext=filename.suffix.lstrip("."),
    )


async def download(url: str, option: FormatOption, session_dir: Path) -> DownloadResult:
    """
    Асинхронная обёртка скачивания.

    :param session_dir: изолированный подкаталог TEMP_DIR для этой загрузки
    :raises DownloadError: при любой проблеме
    """
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_download_sync, url, option, session_dir),
            timeout=config.DOWNLOAD_TIMEOUT,
        )
    except asyncio.TimeoutError as exc:
        raise DownloadError("Таймаут загрузки") from exc
    except yt_dlp.utils.DownloadError as exc:
        raise DownloadError(str(exc)) from exc
    except DownloadError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DownloadError(str(exc)) from exc


# --------------------------------------------------------------------------- #
#  Уборка временных файлов
# --------------------------------------------------------------------------- #


def cleanup_dir(path: Path) -> None:
    """Рекурсивно удаляет каталог, молча игнорируя ошибки."""
    try:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    except OSError as exc:
        log.debug("Не удалось удалить %s: %s", path, exc)


def sweep_temp(root: Path, ttl_seconds: int) -> int:
    """
    Удаляет «осиротевшие» файлы старше ttl_seconds.

    Возвращает количество удалённых элементов. Вызывается фоновой задачей —
    страховка на случай падения бота посреди загрузки.
    """
    if not root.exists():
        return 0
    removed = 0
    now = time.time()
    for child in root.iterdir():
        try:
            age = now - child.stat().st_mtime
            if age < ttl_seconds:
                continue
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    if removed:
        log.info("Фоновая уборка: удалено элементов — %d", removed)
    return removed


def describe_options(options: list[FormatOption]) -> str:
    """Текстовое описание списка форматов — для логов и отладки."""
    return ", ".join(f"{o.label}({human_size(o.filesize)})" for o in options) or "нет"


__all__ = [
    "DownloadError",
    "DownloadResult",
    "FormatOption",
    "VideoMeta",
    "cleanup_dir",
    "describe_options",
    "download",
    "fetch_metadata",
    "ffmpeg_available",
    "safe_filename",
    "sweep_temp",
]

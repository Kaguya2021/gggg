"""
storage.py — минималистичное хранилище истории загрузок.

Принципы приватности:
  * храним ТОЛЬКО метаданные (название, качество, размер, дата);
  * НЕ храним сами файлы и НЕ храним исходные ссылки целиком;
  * пользователь может стереть свою историю командой /clear;
  * ограничиваем количество записей на пользователя.

Хранилище — обычный JSON-файл. Для бесплатных хостингов с эфемерным диском
этого достаточно: потеря истории не критична. При необходимости класс легко
заменить на SQLite/Redis, интерфейс останется тем же.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class HistoryEntry:
    """Одна запись истории. Ссылку сохраняем усечённой — только домен и ID."""

    title: str
    quality: str
    size: str
    platform: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "HistoryEntry":
        return cls(
            title=str(raw.get("title", "—")),
            quality=str(raw.get("quality", "—")),
            size=str(raw.get("size", "—")),
            platform=str(raw.get("platform", "—")),
            timestamp=float(raw.get("timestamp", 0.0)),
        )


class HistoryStorage:
    """Асинхронно-безопасное JSON-хранилище истории."""

    def __init__(self, path: Path, limit_per_user: int = 20) -> None:
        self._path = Path(path)
        self._limit = max(1, limit_per_user)
        self._lock = asyncio.Lock()
        self._data: dict[str, list[dict]] = {}
        self._loaded = False

    # ------------------------------------------------------------------ #
    #  Внутреннее чтение/запись
    # ------------------------------------------------------------------ #

    def _load_sync(self) -> None:
        if not self._path.exists():
            self._data = {}
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._data = raw if isinstance(raw, dict) else {}
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("Не удалось прочитать историю (%s), начинаю с пустой", exc)
            self._data = {}

    def _save_sync(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            tmp.replace(self._path)  # атомарная замена
        except OSError as exc:
            log.warning("Не удалось сохранить историю: %s", exc)

    async def _ensure_loaded(self) -> None:
        if not self._loaded:
            await asyncio.to_thread(self._load_sync)
            self._loaded = True

    # ------------------------------------------------------------------ #
    #  Публичный API
    # ------------------------------------------------------------------ #

    async def add(self, user_id: int, entry: HistoryEntry) -> None:
        """Добавляет запись, обрезая историю до лимита."""
        async with self._lock:
            await self._ensure_loaded()
            key = str(user_id)
            items = self._data.setdefault(key, [])
            items.insert(0, entry.to_dict())
            del items[self._limit :]
            await asyncio.to_thread(self._save_sync)

    async def get(self, user_id: int) -> list[HistoryEntry]:
        """Возвращает историю пользователя, новые записи первыми."""
        async with self._lock:
            await self._ensure_loaded()
            raw_items = self._data.get(str(user_id), [])
        return [HistoryEntry.from_dict(item) for item in raw_items]

    async def clear(self, user_id: int) -> int:
        """Удаляет историю пользователя. Возвращает число удалённых записей."""
        async with self._lock:
            await self._ensure_loaded()
            removed = len(self._data.pop(str(user_id), []))
            if removed:
                await asyncio.to_thread(self._save_sync)
            return removed

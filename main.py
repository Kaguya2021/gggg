"""
main.py — Telegram-бот для загрузки видео с подтверждением прав.

═══════════════════════════════════════════════════════════════════════════
  ⚖️  ПРАВОВОЕ ПРЕДУПРЕЖДЕНИЕ
  Бот скачивает ТОЛЬКО тот контент, на который пользователь документально
  подтвердил право использования (собственное авторство, разрешение
  правообладателя, public domain или свободная лицензия).

  Бот НЕ обходит технические средства защиты, НЕ работает с приватным
  контентом, НЕ подставляет чужие учётные данные и НЕ снимает возрастные
  или региональные ограничения. Если платформа закрыла доступ — бот
  корректно сообщает об этом и прекращает работу.

  Ответственность за использование лежит на пользователе.
═══════════════════════════════════════════════════════════════════════════

Стек: Python 3.10+, aiogram 3.x, yt-dlp, ffmpeg — всё бесплатное и open-source.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ChatAction, ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message

import config
import keyboards as kb
import texts
import utils
from downloader import (
    DownloadError,
    FormatOption,
    VideoMeta,
    cleanup_dir,
    download,
    fetch_metadata,
    ffmpeg_available,
    sweep_temp,
)
from storage import HistoryEntry, HistoryStorage
from utils import human_duration, human_size, safe

# --------------------------------------------------------------------------- #
#  Логирование
# --------------------------------------------------------------------------- #

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)-14s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
# yt-dlp и aiohttp слишком болтливы на DEBUG
logging.getLogger("yt_dlp").setLevel(logging.ERROR)
logging.getLogger("aiohttp").setLevel(logging.WARNING)

log = logging.getLogger("bot")

# --------------------------------------------------------------------------- #
#  Состояние в памяти
# --------------------------------------------------------------------------- #


@dataclass
class UserSession:
    """
    Состояние диалога одного пользователя.

    Живёт в памяти: при перезапуске бота теряется, и это нормально —
    пользователь просто присылает ссылку заново (см. ERR_SESSION_LOST).
    """

    platform_key: str | None = None       # выбранная в меню платформа
    pending_url: str | None = None        # ссылка, ждущая подтверждения прав
    rights_confirmed: bool = False        # права подтверждены для pending_url
    meta: VideoMeta | None = None         # метаданные после разбора ссылки
    options: dict[str, FormatOption] = field(default_factory=dict)
    token: str = ""                       # короткий ID сессии для callback_data
    last_download_at: float = 0.0         # для антифлуда
    active_task: asyncio.Task | None = None
    work_dir: Path | None = None

    def reset_flow(self) -> None:
        """Сбрасывает данные текущей загрузки, сохраняя счётчики антифлуда."""
        self.platform_key = None
        self.pending_url = None
        self.rights_confirmed = False
        self.meta = None
        self.options = {}
        self.token = ""
        self.active_task = None
        self.work_dir = None


SESSIONS: dict[int, UserSession] = {}
history = HistoryStorage(config.HISTORY_FILE, config.HISTORY_LIMIT_PER_USER)
download_semaphore = asyncio.Semaphore(config.MAX_CONCURRENT_DOWNLOADS)

dp = Dispatcher()


def session_of(user_id: int) -> UserSession:
    """Возвращает (создавая при необходимости) сессию пользователя."""
    if user_id not in SESSIONS:
        SESSIONS[user_id] = UserSession()
    return SESSIONS[user_id]


def access_allowed(user_id: int) -> bool:
    """Белый список: пустой = бот открыт для всех."""
    return not config.ALLOWED_USER_IDS or user_id in config.ALLOWED_USER_IDS


# --------------------------------------------------------------------------- #
#  Вспомогательные функции ответа
# --------------------------------------------------------------------------- #


async def safe_edit(message: Message, text: str, markup=None) -> None:
    """Редактирует сообщение, игнорируя ошибку 'message is not modified'."""
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as exc:
        if "not modified" not in str(exc).lower():
            log.debug("edit_text не удался: %s", exc)


async def send_error(target: Message, text: str) -> None:
    """Единая точка отправки ошибок — всегда с кнопкой возврата в меню."""
    await target.answer(text, reply_markup=kb.back_to_menu())


def error_text_for(exc: BaseException) -> str:
    """Подбирает пользовательское сообщение по типу ошибки yt-dlp."""
    category = utils.classify_error(exc)
    mapping = {
        utils.ERROR_PRIVATE: texts.ERR_PRIVATE,
        utils.ERROR_AGE: texts.ERR_AGE_RESTRICTED,
        utils.ERROR_LIVE: texts.ERR_LIVE,
        utils.ERROR_UNAVAILABLE: texts.ERR_PRIVATE,
        utils.ERROR_NETWORK: texts.ERR_TIMEOUT,
    }
    if category in mapping:
        return mapping[category]
    return texts.ERR_GENERIC.format(error=utils.truncate_error(exc))


# --------------------------------------------------------------------------- #
#  Команды
# --------------------------------------------------------------------------- #


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    user = message.from_user
    if not access_allowed(user.id):
        await message.answer(texts.ERR_NOT_ALLOWED.format(user_id=user.id))
        return

    session_of(user.id).reset_flow()
    await message.answer(
        texts.START.format(name=safe(user.first_name or "друг")),
        reply_markup=kb.main_menu(),
    )
    log.info("Пользователь %s (%s) запустил бота", user.id, user.username)


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        texts.HELP.format(
            limit=human_size(config.TELEGRAM_UPLOAD_LIMIT),
            max_res=config.MAX_VIDEO_RESOLUTION,
        ),
        reply_markup=kb.back_to_menu(),
    )


@dp.message(Command("legal"))
async def cmd_legal(message: Message) -> None:
    await message.answer(texts.LEGAL_FULL, reply_markup=kb.back_to_menu())


@dp.message(Command("downloads"))
async def cmd_downloads(message: Message) -> None:
    await show_history(message, message.from_user.id)


@dp.message(Command("clear"))
async def cmd_clear(message: Message) -> None:
    await history.clear(message.from_user.id)
    await message.answer(texts.HISTORY_CLEARED, reply_markup=kb.back_to_menu())


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message) -> None:
    session = session_of(message.from_user.id)
    if session.active_task and not session.active_task.done():
        session.active_task.cancel()
    if session.work_dir:
        cleanup_dir(session.work_dir)
    session.reset_flow()
    await message.answer(texts.CANCELLED, reply_markup=kb.main_menu())


async def show_history(target: Message, user_id: int) -> None:
    """Показывает историю загрузок пользователя."""
    entries = await history.get(user_id)
    if not entries:
        await target.answer(texts.HISTORY_EMPTY, reply_markup=kb.back_to_menu())
        return

    body = texts.HISTORY_HEADER.format(count=len(entries))
    for index, entry in enumerate(entries, start=1):
        date = datetime.fromtimestamp(entry.timestamp).strftime("%d.%m.%Y %H:%M")
        body += texts.HISTORY_ITEM.format(
            n=index,
            title=safe(entry.title, 60),
            quality=safe(entry.quality),
            size=safe(entry.size),
            date=date,
        )
    body += texts.HISTORY_FOOTER
    await target.answer(body, reply_markup=kb.history_menu())


# --------------------------------------------------------------------------- #
#  Callback: главное меню
# --------------------------------------------------------------------------- #


@dp.callback_query(F.data.startswith(f"{kb.CB_MENU}|"))
async def on_menu(callback: CallbackQuery) -> None:
    action = callback.data.split("|", 1)[1]
    user_id = callback.from_user.id
    session = session_of(user_id)

    if action == "home":
        session.reset_flow()
        await safe_edit(
            callback.message,
            texts.START.format(name=safe(callback.from_user.first_name or "друг")),
            kb.main_menu(),
        )

    elif action == "help":
        await safe_edit(
            callback.message,
            texts.HELP.format(
                limit=human_size(config.TELEGRAM_UPLOAD_LIMIT),
                max_res=config.MAX_VIDEO_RESOLUTION,
            ),
            kb.back_to_menu(),
        )

    elif action == "legal":
        await safe_edit(callback.message, texts.LEGAL_FULL, kb.back_to_menu())

    elif action == "rights_info":
        await safe_edit(callback.message, texts.HOW_TO_GET_RIGHTS, kb.rights_help_menu())

    elif action == "dl":
        await show_history(callback.message, user_id)

    elif action == "clear":
        await history.clear(user_id)
        await safe_edit(callback.message, texts.HISTORY_CLEARED, kb.back_to_menu())

    elif action == "cancel":
        if session.active_task and not session.active_task.done():
            session.active_task.cancel()
        if session.work_dir:
            cleanup_dir(session.work_dir)
        session.reset_flow()
        await safe_edit(callback.message, texts.CANCELLED, kb.main_menu())

    await callback.answer()


# --------------------------------------------------------------------------- #
#  Callback: выбор платформы
# --------------------------------------------------------------------------- #


@dp.callback_query(F.data.startswith(f"{kb.CB_PLATFORM}|"))
async def on_platform(callback: CallbackQuery) -> None:
    key = callback.data.split("|", 1)[1]
    platform = utils.PLATFORMS.get(key)
    if platform is None:
        await callback.answer("Неизвестная платформа", show_alert=True)
        return

    session = session_of(callback.from_user.id)
    session.reset_flow()
    session.platform_key = key

    await safe_edit(
        callback.message,
        texts.ASK_LINK.format(platform=f"{platform.emoji} {platform.title}"),
        kb.back_to_menu(),
    )
    await callback.answer()


# --------------------------------------------------------------------------- #
#  Приём ссылки
# --------------------------------------------------------------------------- #


@dp.message(F.text & ~F.text.startswith("/"))
async def on_text(message: Message) -> None:
    """Любой текст трактуем как потенциальную ссылку на видео."""
    user_id = message.from_user.id
    if not access_allowed(user_id):
        await message.answer(texts.ERR_NOT_ALLOWED.format(user_id=user_id))
        return

    session = session_of(user_id)
    url = utils.extract_url(message.text)

    if not url or not utils.is_valid_url(url):
        await send_error(message, texts.ERR_BAD_URL)
        return

    platform = utils.detect_platform(url)
    if platform is None:
        domain = safe(utils.normalize_domain(url)) or "неизвестный"
        await send_error(message, texts.ERR_UNSUPPORTED.format(domain=domain))
        return

    # Если пользователь пришёл из меню конкретной платформы — сверяем
    if session.platform_key and session.platform_key != platform.key:
        expected = utils.PLATFORMS[session.platform_key].title
        await send_error(
            message,
            texts.ERR_PLATFORM_MISMATCH.format(expected=expected, actual=platform.title),
        )
        return

    # ───────────────────────────────────────────────────────────────────
    #  КЛЮЧЕВОЙ ШАГ: подтверждение прав. Без «да» дальше хода нет.
    # ───────────────────────────────────────────────────────────────────
    session.platform_key = platform.key
    session.pending_url = url
    session.rights_confirmed = False

    await message.answer(
        texts.CONFIRM_RIGHTS.format(
            url=safe(url, 120),
            platform=f"{platform.emoji} {platform.title}",
        ),
        reply_markup=kb.rights_confirmation(),
        disable_web_page_preview=True,
    )


# --------------------------------------------------------------------------- #
#  Callback: ответ о правах
# --------------------------------------------------------------------------- #


@dp.callback_query(F.data.startswith(f"{kb.CB_RIGHTS}|"))
async def on_rights(callback: CallbackQuery) -> None:
    answer = callback.data.split("|", 1)[1]
    session = session_of(callback.from_user.id)

    # Отказ — показываем инструкцию и завершаем поток
    if answer != "yes":
        session.reset_flow()
        await safe_edit(callback.message, texts.RIGHTS_DENIED, kb.back_to_menu())
        await callback.answer("Загрузка отменена")
        log.info("Пользователь %s не подтвердил права", callback.from_user.id)
        return

    if not session.pending_url:
        await safe_edit(callback.message, texts.ERR_SESSION_LOST, kb.back_to_menu())
        await callback.answer()
        return

    session.rights_confirmed = True
    log.info("Пользователь %s подтвердил права на %s",
             callback.from_user.id, session.pending_url[:60])

    await safe_edit(callback.message, texts.RIGHTS_CONFIRMED)
    await callback.answer()

    await analyze_link(callback.message, session)


async def analyze_link(message: Message, session: UserSession) -> None:
    """Получает метаданные и показывает клавиатуру выбора качества."""
    url = session.pending_url
    platform = utils.PLATFORMS.get(session.platform_key or "")

    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        meta = await fetch_metadata(url)
    except DownloadError as exc:
        log.warning("Метаданные не получены (%s): %s", url[:60], exc)
        session.reset_flow()
        await safe_edit(message, error_text_for(exc), kb.back_to_menu())
        return

    # Прямые трансляции не качаем
    if meta.is_live:
        session.reset_flow()
        await safe_edit(message, texts.ERR_LIVE, kb.back_to_menu())
        return

    # Слишком длинное видео
    if config.MAX_DURATION_SECONDS and meta.duration > config.MAX_DURATION_SECONDS:
        session.reset_flow()
        await safe_edit(
            message,
            texts.ERR_TOO_LONG.format(
                duration=human_duration(meta.duration),
                limit=human_duration(config.MAX_DURATION_SECONDS),
            ),
            kb.back_to_menu(),
        )
        return

    if not meta.options:
        session.reset_flow()
        await safe_edit(message, texts.ERR_NO_FORMATS, kb.back_to_menu())
        return

    # Сохраняем варианты под коротким токеном
    session.meta = meta
    session.token = secrets.token_urlsafe(6)
    session.options = {opt.selector_id: opt for opt in meta.options}

    await safe_edit(
        message,
        texts.CHOOSE_QUALITY.format(
            title=safe(meta.title, 90),
            uploader=safe(meta.uploader, 50),
            duration=human_duration(meta.duration),
            platform=platform.title if platform else "—",
            limit=human_size(config.TELEGRAM_UPLOAD_LIMIT),
        ),
        kb.quality_menu(meta.options, session.token),
    )


# --------------------------------------------------------------------------- #
#  Callback: выбор качества → загрузка
# --------------------------------------------------------------------------- #


@dp.callback_query(F.data.startswith(f"{kb.CB_QUALITY}|"))
async def on_quality(callback: CallbackQuery) -> None:
    parts = callback.data.split("|")
    if len(parts) != 3:
        await callback.answer("Некорректные данные", show_alert=True)
        return

    _, token, selector_id = parts
    user_id = callback.from_user.id
    session = session_of(user_id)

    # Сессия могла протухнуть после перезапуска бота
    if not session.meta or session.token != token:
        await safe_edit(callback.message, texts.ERR_SESSION_LOST, kb.back_to_menu())
        await callback.answer()
        return

    if not session.rights_confirmed:
        # Страховка: сюда попасть невозможно при нормальном потоке
        await safe_edit(callback.message, texts.RIGHTS_DENIED, kb.back_to_menu())
        await callback.answer("Права не подтверждены", show_alert=True)
        return

    option = session.options.get(selector_id)
    if option is None:
        await callback.answer("Формат больше недоступен", show_alert=True)
        return

    # Антифлуд
    elapsed = time.monotonic() - session.last_download_at
    if session.last_download_at and elapsed < config.USER_COOLDOWN_SECONDS:
        wait = int(config.USER_COOLDOWN_SECONDS - elapsed)
        await callback.answer(f"Подождите {wait} с", show_alert=True)
        return

    if download_semaphore.locked() and download_semaphore._value == 0:  # noqa: SLF001
        await callback.answer("Очередь занята, попробуйте через минуту", show_alert=True)
        return

    await callback.answer()
    session.last_download_at = time.monotonic()

    task = asyncio.create_task(run_download(callback.message, session, option, user_id))
    session.active_task = task


async def run_download(
    message: Message,
    session: UserSession,
    option: FormatOption,
    user_id: int,
) -> None:
    """
    Полный цикл: скачивание → проверка размера → отправка → уборка.

    Всегда чистит временные файлы, даже при ошибке или отмене.
    """
    meta = session.meta
    work_dir = config.TEMP_DIR / f"{user_id}_{secrets.token_hex(4)}"
    session.work_dir = work_dir

    async with download_semaphore:
        try:
            await safe_edit(message, texts.DOWNLOADING.format(quality=option.label))
            await message.bot.send_chat_action(message.chat.id, ChatAction.RECORD_VIDEO)

            result = await download(meta.url, option, work_dir)

            # ── Проверка размера перед отправкой ──────────────────────
            if result.filesize > config.TELEGRAM_UPLOAD_LIMIT:
                await safe_edit(
                    message,
                    texts.ERR_TOO_BIG.format(
                        size=human_size(result.filesize),
                        limit=human_size(config.TELEGRAM_UPLOAD_LIMIT),
                    ),
                    kb.back_to_menu(),
                )
                log.info("Файл превысил лимит: %s", human_size(result.filesize))
                return

            # ── Отправка ──────────────────────────────────────────────
            await safe_edit(
                message,
                texts.UPLOADING.format(size=human_size(result.filesize)),
            )

            caption = texts.SENT_CAPTION.format(
                title=safe(result.title, 90),
                quality=option.label,
                size=human_size(result.filesize),
                uploader=safe(meta.uploader, 50),
            )
            file = FSInputFile(result.path, filename=result.path.name)

            if option.is_audio_only:
                await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_VOICE)
                await message.answer_audio(
                    audio=file,
                    caption=caption,
                    title=safe(result.title, 60),
                    performer=safe(meta.uploader, 40),
                    duration=result.duration or None,
                )
            else:
                await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_VIDEO)
                # Большие файлы надёжнее уходят документом: Telegram не пытается
                # их перекодировать и не режет качество.
                as_document = result.filesize > 45 * 1024 * 1024
                if as_document:
                    await message.answer_document(
                        document=file,
                        caption=caption,
                        disable_content_type_detection=True,
                    )
                else:
                    await message.answer_video(
                        video=file,
                        caption=caption,
                        width=result.width or None,
                        height=result.height or None,
                        duration=result.duration or None,
                        supports_streaming=True,
                    )

            await safe_edit(message, "✅ Готово! Файл отправлен.", kb.back_to_menu())

            await history.add(
                user_id,
                HistoryEntry(
                    title=result.title,
                    quality=option.label,
                    size=human_size(result.filesize),
                    platform=utils.PLATFORMS[session.platform_key].title
                    if session.platform_key in utils.PLATFORMS
                    else "—",
                ),
            )
            log.info(
                "Отправлено пользователю %s: %s (%s, %s)",
                user_id, result.title[:40], option.label, human_size(result.filesize),
            )

        except asyncio.CancelledError:
            log.info("Загрузка отменена пользователем %s", user_id)
            raise

        except DownloadError as exc:
            log.warning("Ошибка загрузки для %s: %s", user_id, exc)
            await safe_edit(message, error_text_for(exc), kb.back_to_menu())

        except TelegramNetworkError as exc:
            log.warning("Сеть Telegram: %s", exc)
            await safe_edit(
                message,
                texts.ERR_GENERIC.format(error="Проблема связи с Telegram, повторите"),
                kb.back_to_menu(),
            )

        except TelegramBadRequest as exc:
            # Чаще всего — превышение лимита размера на стороне Telegram
            log.warning("Telegram отклонил файл: %s", exc)
            if "too large" in str(exc).lower() or "entity too large" in str(exc).lower():
                await safe_edit(
                    message,
                    texts.ERR_TOO_BIG.format(
                        size="больше лимита",
                        limit=human_size(config.TELEGRAM_UPLOAD_LIMIT),
                    ),
                    kb.back_to_menu(),
                )
            else:
                await safe_edit(
                    message,
                    texts.ERR_GENERIC.format(error=utils.truncate_error(exc)),
                    kb.back_to_menu(),
                )

        except Exception as exc:  # noqa: BLE001 — последний рубеж
            log.exception("Непредвиденная ошибка при загрузке")
            await safe_edit(
                message,
                texts.ERR_GENERIC.format(error=utils.truncate_error(exc)),
                kb.back_to_menu(),
            )

        finally:
            # Временные файлы удаляются ВСЕГДА — приватность и место на диске
            cleanup_dir(work_dir)
            session.reset_flow()


# --------------------------------------------------------------------------- #
#  Прочие типы сообщений
# --------------------------------------------------------------------------- #


@dp.message()
async def on_other(message: Message) -> None:
    """Стикеры, фото, документы — вежливо направляем к ссылке."""
    await message.answer(texts.ERR_BAD_URL, reply_markup=kb.main_menu())


# --------------------------------------------------------------------------- #
#  Фоновая уборка
# --------------------------------------------------------------------------- #


async def cleanup_worker() -> None:
    """Периодически удаляет осиротевшие временные файлы."""
    while True:
        try:
            await asyncio.sleep(config.CLEANUP_INTERVAL_SECONDS)
            await asyncio.to_thread(
                sweep_temp, config.TEMP_DIR, config.TEMP_FILE_TTL_SECONDS
            )
        except asyncio.CancelledError:
            break
        except Exception:  # noqa: BLE001
            log.exception("Ошибка фоновой уборки")


# --------------------------------------------------------------------------- #
#  Точка входа
# --------------------------------------------------------------------------- #


def build_bot() -> Bot:
    """Создаёт Bot, при необходимости указывая локальный Bot API Server."""
    default = DefaultBotProperties(parse_mode=ParseMode.HTML)

    if config.LOCAL_BOT_API_URL:
        api = TelegramAPIServer.from_base(config.LOCAL_BOT_API_URL)
        session = AiohttpSession(api=api)
        log.info("Использую локальный Bot API: %s", config.LOCAL_BOT_API_URL)
        return Bot(token=config.TELEGRAM_BOT_TOKEN, session=session, default=default)

    return Bot(token=config.TELEGRAM_BOT_TOKEN, default=default)


async def main() -> None:
    config.validate()

    if not ffmpeg_available():
        log.warning(
            "ffmpeg не найден в PATH! Качество выше 720p требует склейки "
            "видео и аудио. Установите ffmpeg — см. README."
        )
    else:
        log.info("ffmpeg найден ✓")

    bot = build_bot()
    me = await bot.get_me()
    log.info("Бот @%s запущен. Лимит отправки: %s. Максимум: %sp",
             me.username, human_size(config.TELEGRAM_UPLOAD_LIMIT),
             config.MAX_VIDEO_RESOLUTION)
    log.info("⚖️  Загрузка только с подтверждением прав пользователем.")

    # Стартовая уборка + фоновая задача
    await asyncio.to_thread(sweep_temp, config.TEMP_DIR, 0)
    cleaner = asyncio.create_task(cleanup_worker())

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        cleaner.cancel()
        await asyncio.to_thread(sweep_temp, config.TEMP_DIR, 0)
        await bot.session.close()
        log.info("Бот остановлен, временные файлы очищены.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        log.info("Выход по сигналу пользователя.")
    except RuntimeError as exc:
        log.error("Ошибка конфигурации: %s", exc)
        sys.exit(1)

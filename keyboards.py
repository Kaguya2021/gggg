"""
keyboards.py — построение inline-клавиатур.

Формат callback_data: "<scope>|<action>|<value>" — коротко, чтобы уложиться
в лимит Telegram (64 байта).

ASCII-схема главного меню:

    ┌──────────────────────────────────────┐
    │  ▶️ YouTube      │   🎵 TikTok       │
    ├──────────────────────────────────────┤
    │  📸 Instagram    │   📥 Мои загрузки │
    ├──────────────────────────────────────┤
    │  ❓ Помощь       │   ⚖️ Правовая инфо│
    └──────────────────────────────────────┘

Экран выбора качества:

    ┌──────────────────────────────────────┐
    │  🎬 2160p 4K  · ~412 MB              │
    │  🎬 1440p 2K  · ~198 MB              │
    │  🎬 1080p FHD · ~96 MB               │
    │  🎬 720p HD   · ~48 MB               │
    │  🎵 Только аудио (m4a) · ~8 MB       │
    ├──────────────────────────────────────┤
    │  ❌ Отмена                            │
    └──────────────────────────────────────┘
"""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from utils import PLATFORMS, human_size, quality_label

# --------------------------------------------------------------------------- #
#  Константы callback_data
# --------------------------------------------------------------------------- #

CB_PLATFORM = "p"     # p|<key>            — выбрана платформа
CB_RIGHTS = "r"       # r|yes  / r|no      — ответ на вопрос о правах
CB_QUALITY = "q"      # q|<token>|<fmt_id> — выбрано качество
CB_MENU = "m"         # m|home / m|help / m|legal / m|dl / m|clear / m|cancel


def main_menu() -> InlineKeyboardMarkup:
    """Главное меню бота."""
    builder = InlineKeyboardBuilder()
    for platform in PLATFORMS.values():
        builder.button(
            text=f"{platform.emoji} {platform.title}",
            callback_data=f"{CB_PLATFORM}|{platform.key}",
        )
    builder.button(text="📥 Мои загрузки", callback_data=f"{CB_MENU}|dl")
    builder.button(text="❓ Помощь", callback_data=f"{CB_MENU}|help")
    builder.button(text="⚖️ Правовая информация", callback_data=f"{CB_MENU}|legal")
    # 3 платформы в ряд по 2, затем сервисные кнопки
    builder.adjust(2, 1, 1, 1, 1)
    return builder.as_markup()


def rights_confirmation() -> InlineKeyboardMarkup:
    """Кнопки подтверждения прав. Намеренно без «пропустить»."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Да, у меня есть права",
                    callback_data=f"{CB_RIGHTS}|yes",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="❌ Нет / не уверен",
                    callback_data=f"{CB_RIGHTS}|no",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📄 Как получить разрешение",
                    callback_data=f"{CB_MENU}|rights_info",
                ),
            ],
        ]
    )


def quality_menu(options: list, token: str) -> InlineKeyboardMarkup:
    """
    Клавиатура выбора качества.

    :param options: список FormatOption (см. downloader.py)
    :param token:   короткий идентификатор сессии загрузки
    """
    builder = InlineKeyboardBuilder()
    for option in options:
        if option.is_audio_only:
            label = f"🎵 Только аудио · {human_size(option.filesize)}"
        else:
            fits = "" if option.fits_limit else " ⚠️"
            label = (
                f"🎬 {quality_label(option.height)} · "
                f"{human_size(option.filesize)}{fits}"
            )
        builder.button(text=label, callback_data=f"{CB_QUALITY}|{token}|{option.selector_id}")
    builder.button(text="❌ Отмена", callback_data=f"{CB_MENU}|cancel")
    builder.adjust(1)
    return builder.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    """Одна кнопка возврата в главное меню."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data=f"{CB_MENU}|home")]
        ]
    )


def rights_help_menu() -> InlineKeyboardMarkup:
    """Меню под инструкцией о получении прав."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data=f"{CB_MENU}|home")],
            [InlineKeyboardButton(text="⚖️ Полная правовая информация",
                                  callback_data=f"{CB_MENU}|legal")],
        ]
    )


def history_menu() -> InlineKeyboardMarkup:
    """Меню под списком загрузок."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Очистить историю", callback_data=f"{CB_MENU}|clear")],
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data=f"{CB_MENU}|home")],
        ]
    )

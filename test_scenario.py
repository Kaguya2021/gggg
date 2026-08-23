"""
test_scenario.py — автотесты + чек-лист ручной проверки.

Запуск:
    python test_scenario.py

Тесты НЕ обращаются к сети и НЕ скачивают видео: проверяется только
внутренняя логика (разбор ссылок, форматирование, классификация ошибок).
Сетевые сценарии вынесены в чек-лист ручной проверки внизу файла.
"""

from __future__ import annotations

import sys
import traceback

import utils
from utils import (
    classify_error,
    detect_platform,
    extract_url,
    human_duration,
    human_size,
    is_valid_url,
    normalize_domain,
    quality_label,
    safe,
    safe_filename,
)

# --------------------------------------------------------------------------- #
#  Микро-фреймворк
# --------------------------------------------------------------------------- #

PASSED = 0
FAILED = 0
FAILURES: list[str] = []


def check(name: str, actual, expected) -> None:
    global PASSED, FAILED
    if actual == expected:
        PASSED += 1
        print(f"  ✓ {name}")
    else:
        FAILED += 1
        FAILURES.append(f"{name}: получено {actual!r}, ожидалось {expected!r}")
        print(f"  ✗ {name}\n      получено:  {actual!r}\n      ожидалось: {expected!r}")


def check_true(name: str, value) -> None:
    check(name, bool(value), True)


def section(title: str) -> None:
    print(f"\n{'─' * 66}\n  {title}\n{'─' * 66}")


# --------------------------------------------------------------------------- #
#  1. Разбор ссылок
# --------------------------------------------------------------------------- #


def test_url_parsing() -> None:
    section("1. Извлечение и валидация ссылок")

    check(
        "ссылка из текста",
        extract_url("Вот видео https://youtu.be/dQw4w9WgXcQ посмотри"),
        "https://youtu.be/dQw4w9WgXcQ",
    )
    check("нет ссылки", extract_url("просто текст без ссылок"), None)
    check("пустая строка", extract_url(""), None)
    check(
        "хвостовая точка отсекается",
        extract_url("смотри https://youtu.be/abc123."),
        "https://youtu.be/abc123",
    )
    check_true("валидная https", is_valid_url("https://youtube.com/watch?v=x"))
    check("невалидная схема", is_valid_url("ftp://example.com"), False)
    check("не ссылка", is_valid_url("youtube.com"), False)

    check("домен без www", normalize_domain("https://www.youtube.com/watch"), "youtube.com")
    check("домен с портом", normalize_domain("https://youtu.be:443/abc"), "youtu.be")


# --------------------------------------------------------------------------- #
#  2. Определение платформы
# --------------------------------------------------------------------------- #


def test_platform_detection() -> None:
    section("2. Определение платформы")

    cases = [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "YouTube"),
        ("https://youtu.be/dQw4w9WgXcQ", "YouTube"),
        ("https://m.youtube.com/watch?v=abc", "YouTube"),
        ("https://www.youtube.com/shorts/abc123", "YouTube"),
        ("https://music.youtube.com/watch?v=abc", "YouTube"),
        ("https://www.tiktok.com/@user/video/1234567890", "TikTok"),
        ("https://vm.tiktok.com/ZMabcdefg/", "TikTok"),
        ("https://vt.tiktok.com/ZSabcdefg/", "TikTok"),
        ("https://www.instagram.com/reel/Cabc123/", "Instagram"),
        ("https://instagram.com/p/Cabc123/", "Instagram"),
        ("https://instagr.am/p/Cabc123/", "Instagram"),
    ]
    for url, expected in cases:
        platform = detect_platform(url)
        check(f"{expected}: {url[:44]}", platform.title if platform else None, expected)

    section("2b. Неподдерживаемые платформы отклоняются")
    for url in (
        "https://vimeo.com/123456",
        "https://example.com/video.mp4",
        "https://rutube.ru/video/abc/",
        "https://vk.com/video-1_2",
    ):
        check(f"отклонено: {url[:40]}", detect_platform(url), None)


# --------------------------------------------------------------------------- #
#  3. Форматирование
# --------------------------------------------------------------------------- #


def test_formatting() -> None:
    section("3. Форматирование размеров и длительности")

    check("нулевой размер", human_size(0), "~?")
    check("None размер", human_size(None), "~?")
    check("512 байт", human_size(512), "512 B")
    check("1 KB", human_size(1024), "1 KB")
    check("1.5 MB", human_size(1536 * 1024), "1.5 MB")
    check("50 MB (лимит Telegram)", human_size(50 * 1024 * 1024), "50.0 MB")
    check("2 GB", human_size(2 * 1024 ** 3), "2.0 GB")

    check("длительность None", human_duration(None), "?")
    check("45 секунд", human_duration(45), "0:45")
    check("3:05", human_duration(185), "3:05")
    check("час с лишним", human_duration(3725), "1:02:05")

    check("метка 2160p", quality_label(2160), "2160p 4K")
    check("метка 1440p", quality_label(1440), "1440p 2K")
    check("метка 1080p", quality_label(1080), "1080p Full HD")
    check("метка 720p", quality_label(720), "720p HD")
    check("метка 480p", quality_label(480), "480p")


# --------------------------------------------------------------------------- #
#  4. Безопасность строк
# --------------------------------------------------------------------------- #


def test_safety() -> None:
    section("4. Экранирование и безопасные имена файлов")

    check("HTML экранируется", safe("<script>alert(1)</script>"),
          "&lt;script&gt;alert(1)&lt;/script&gt;")
    check("амперсанд", safe("Rock & Roll"), "Rock &amp; Roll")
    check("обрезка по длине", safe("абвгдежзий", limit=6), "абвгд…")
    check("None → пустая строка", safe(None), "")

    check("path traversal обезврежен", safe_filename("../../etc/passwd"), "etc_passwd")
    check("слэши убраны", safe_filename("my/video:name*"), "my_video_name")
    check("пробелы схлопнуты", safe_filename("Моё   видео"), "Моё_видео")
    check("пустое имя", safe_filename(""), "video")
    check_true("длина ограничена", len(safe_filename("а" * 300)) <= 80)


# --------------------------------------------------------------------------- #
#  5. Классификация ошибок
# --------------------------------------------------------------------------- #


def test_error_classification() -> None:
    section("5. Классификация ошибок yt-dlp")

    cases = [
        ("ERROR: Private video. Sign in if you've been granted access", utils.ERROR_PRIVATE),
        ("This video is age-restricted and cannot be played", utils.ERROR_AGE),
        ("ERROR: The channel is live now, live event will begin", utils.ERROR_LIVE),
        ("ERROR: Video unavailable. This video has been removed", utils.ERROR_UNAVAILABLE),
        ("ERROR: Unsupported URL: https://example.com", utils.ERROR_UNAVAILABLE),
        ("Connection timed out after 30 seconds", utils.ERROR_NETWORK),
        ("Something completely different happened", utils.ERROR_UNKNOWN),
    ]
    for message, expected in cases:
        check(f"{expected}: {message[:42]}", classify_error(Exception(message)), expected)


# --------------------------------------------------------------------------- #
#  6. Логика форматов
# --------------------------------------------------------------------------- #


def test_format_options() -> None:
    section("6. Селекторы форматов yt-dlp")

    from downloader import FormatOption

    hd = FormatOption(
        selector_id="1080", height=1080, filesize=90 * 1024 * 1024,
        ext="mp4", fps=30, vcodec="avc1",
    )
    check_true("селектор содержит высоту", "height<=1080" in hd.ytdlp_selector())
    check_true("селектор содержит bestvideo", "bestvideo" in hd.ytdlp_selector())
    check_true("селектор имеет фолбэк", hd.ytdlp_selector().count("/") >= 3)
    check("метка качества", hd.label, "1080p Full HD")

    audio = FormatOption(
        selector_id="audio", height=0, filesize=5 * 1024 * 1024,
        ext="m4a", fps=None, vcodec="none", is_audio_only=True,
    )
    check_true("аудио-селектор", "bestaudio" in audio.ytdlp_selector())
    check_true("аудио без bestvideo", "bestvideo" not in audio.ytdlp_selector())

    import config

    small = FormatOption(
        selector_id="480", height=480, filesize=10 * 1024 * 1024,
        ext="mp4", fps=30, vcodec="avc1",
    )
    huge = FormatOption(
        selector_id="2160", height=2160, filesize=config.TELEGRAM_UPLOAD_LIMIT + 1,
        ext="mp4", fps=60, vcodec="vp9",
    )
    unknown = FormatOption(
        selector_id="720", height=720, filesize=None,
        ext="mp4", fps=30, vcodec="avc1",
    )
    check("малый файл влезает", small.fits_limit, True)
    check("огромный не влезает", huge.fits_limit, False)
    check("неизвестный размер не пугает", unknown.fits_limit, True)


# --------------------------------------------------------------------------- #
#  7. Клавиатуры и тексты
# --------------------------------------------------------------------------- #


def test_ui() -> None:
    section("7. Клавиатуры и тексты")

    import keyboards as kb
    import texts

    menu = kb.main_menu()
    flat = [b for row in menu.inline_keyboard for b in row]
    check("кнопок в главном меню", len(flat), 6)
    check_true("есть YouTube", any("YouTube" in b.text for b in flat))
    check_true("есть TikTok", any("TikTok" in b.text for b in flat))
    check_true("есть Instagram", any("Instagram" in b.text for b in flat))
    check_true("есть Мои загрузки", any("загрузки" in b.text for b in flat))

    rights = kb.rights_confirmation()
    rights_flat = [b for row in rights.inline_keyboard for b in row]
    check("кнопок подтверждения", len(rights_flat), 3)
    check_true("нет кнопки «пропустить»",
               not any("пропуст" in b.text.lower() for b in rights_flat))
    check_true("есть явное «Да»", any(b.callback_data == "r|yes" for b in rights_flat))
    check_true("есть явное «Нет»", any(b.callback_data == "r|no" for b in rights_flat))

    check_true("все callback_data ≤ 64 байт",
               all(len(b.callback_data.encode()) <= 64 for b in flat + rights_flat))

    check_true("правовой текст упоминает правообладателя",
               "правообладател" in texts.LEGAL_SHORT.lower())
    check_true("инструкция упоминает официальные API",
               "api" in texts.HOW_TO_GET_RIGHTS.lower())
    check_true("отказ содержит инструкцию",
               "разрешение" in texts.RIGHTS_DENIED.lower())


# --------------------------------------------------------------------------- #
#  8. Окружение
# --------------------------------------------------------------------------- #


def test_environment() -> None:
    section("8. Окружение")

    check_true("Python ≥ 3.10", sys.version_info >= (3, 10))

    try:
        import yt_dlp
        print(f"  ✓ yt-dlp установлен, версия {yt_dlp.version.__version__}")
        globals()["PASSED"] = PASSED + 1
    except ImportError:
        print("  ✗ yt-dlp НЕ установлен → pip install -U yt-dlp")

    try:
        import aiogram
        print(f"  ✓ aiogram установлен, версия {aiogram.__version__}")
    except ImportError:
        print("  ✗ aiogram НЕ установлен → pip install aiogram")

    from downloader import ffmpeg_available

    if ffmpeg_available():
        print("  ✓ ffmpeg найден — доступно качество 1080p и выше")
    else:
        print("  ⚠ ffmpeg НЕ найден — качество ограничено 720p")
        print("      Linux:   sudo apt install ffmpeg")
        print("      macOS:   brew install ffmpeg")
        print("      Windows: winget install Gyan.FFmpeg")


# --------------------------------------------------------------------------- #
#  Чек-лист ручной проверки
# --------------------------------------------------------------------------- #

MANUAL_CHECKLIST = """
╔══════════════════════════════════════════════════════════════════╗
║           ЧЕК-ЛИСТ РУЧНОЙ ПРОВЕРКИ (требует запуска бота)        ║
╚══════════════════════════════════════════════════════════════════╝

Подготовка:
  □ .env создан, TELEGRAM_BOT_TOKEN заполнен
  □ ffmpeg -version отрабатывает
  □ python main.py стартует без ошибок
  □ В логах: «Бот @… запущен»

─── Сценарий A: успешная загрузка ────────────────────────────────
  1. /start                      → появилось меню из 6 кнопок
  2. Нажать «▶️ YouTube»          → просьба прислать ссылку
  3. Прислать ссылку на СВОЁ видео
                                 → экран подтверждения прав
  4. Нажать «✅ Да»               → «Запрашиваю форматы…»
  5. Через 5–20 с                → список качеств с размерами
  6. Выбрать 720p                → «Скачиваю…» → «Загружаю…» → файл
  7. Проверить: видео играется, подпись содержит правовое напоминание
  8. ls tmp/                     → каталог ПУСТ (файлы удалены)

─── Сценарий B: отказ от подтверждения (ключевой!) ───────────────
  1. Прислать любую ссылку       → экран подтверждения прав
  2. Нажать «❌ Нет / не уверен»
     ✅ ОЖИДАЕТСЯ: загрузка отменена, показана инструкция
     ❌ ПРОВАЛ ТЕСТА: если бот всё равно что-то скачал
  3. Нажать «📄 Как получить разрешение» → инструкция с API платформ

─── Сценарий C: обработка ошибок ─────────────────────────────────
  □ Текст без ссылки             → «Не похоже на ссылку»
  □ https://vimeo.com/123        → «Платформа не поддерживается»
  □ Приватное видео + «Да»       → «Контент закрыт», БЕЗ попыток обхода
  □ Удалённое видео              → корректное сообщение
  □ Ссылка на активный стрим     → «Это прямая трансляция»
  □ Выбрать YouTube, прислать TikTok → «Вы выбрали …, а ссылка ведёт …»

─── Сценарий D: лимиты ───────────────────────────────────────────
  □ Видео 4K → выбрать 2160p     → предупреждение о размере с вариантами
  □ Две загрузки подряд за 5 с   → «Подождите N с»
  □ /cancel во время загрузки    → отмена, tmp/ очищен

─── Сценарий E: история и приватность ────────────────────────────
  □ /downloads после загрузки    → запись присутствует
  □ В data/history.json НЕТ ссылок и НЕТ видеофайлов
  □ /clear                       → история пуста
  □ /downloads                   → «История пуста»

─── Сценарий F: устойчивость ─────────────────────────────────────
  □ Перезапустить бота, нажать старую кнопку качества
                                 → «Сессия истекла», без падения
  □ Отправить стикер             → вежливый ответ, без ошибки
  □ Проверить логи: нет трейсбеков уровня ERROR
"""


# --------------------------------------------------------------------------- #
#  Точка входа
# --------------------------------------------------------------------------- #


def main() -> int:
    print("=" * 66)
    print("  АВТОТЕСТЫ: Telegram Video Downloader Bot")
    print("=" * 66)

    suites = (
        test_url_parsing,
        test_platform_detection,
        test_formatting,
        test_safety,
        test_error_classification,
        test_format_options,
        test_ui,
        test_environment,
    )

    for suite in suites:
        try:
            suite()
        except Exception:  # noqa: BLE001
            print(f"\n  ⚠ Набор {suite.__name__} упал с исключением:")
            traceback.print_exc()

    print("\n" + "=" * 66)
    print(f"  ИТОГ: {PASSED} пройдено, {FAILED} провалено")
    print("=" * 66)

    if FAILURES:
        print("\nПроваленные проверки:")
        for failure in FAILURES:
            print(f"  • {failure}")

    print(MANUAL_CHECKLIST)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())

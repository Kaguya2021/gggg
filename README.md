# 🎬 Telegram Video Downloader Bot

Бот для Telegram, который скачивает видео с **YouTube, TikTok и Instagram** в максимально доступном качестве (до 4K) — **только после подтверждения прав пользователем**.

Полностью бесплатный стек: Python + aiogram + yt-dlp + ffmpeg. Ни одного платного API.

---

## ⚖️ Юридические оговорки

> **Прочитайте до запуска. Это не формальность.**

Бот скачивает **исключительно** тот контент, на который у пользователя есть подтверждённое право использования. Перед каждой загрузкой бот в явном виде спрашивает подтверждение и **отказывается работать без него**.

**Скачивание допустимо, только если верно хотя бы одно:**

- вы автор ролика;
- у вас есть письменное разрешение правообладателя;
- материал в общественном достоянии (public domain);
- материал под свободной лицензией (например, CC-BY), и вы соблюдаете её условия.

**Чего бот принципиально НЕ делает:**

| Не делает | Почему |
|---|---|
| Не обходит DRM и технические средства защиты | Незаконно в большинстве юрисдикций (DMCA §1201, ст. 1299 ГК РФ) |
| Не скачивает приватный контент | Требует авторизацию под чужой учёткой |
| Не подставляет чужие cookies и сессии | Нарушение ToS и приватности |
| Не обходит возрастные ограничения | `age_limit` не подменяется |
| Не обходит географические блокировки | `geo_bypass=False` жёстко зашит в код |
| Не скачивает плейлисты пачками | `noplaylist=True` — только одно видео за раз |

**Важно понимать:** условия использования YouTube, TikTok и Instagram в общем случае **запрещают** загрузку контента вне официальных механизмов. Даже при наличии авторских прав на конкретный ролик вы можете нарушить пользовательское соглашение платформы. Наличие подтверждения прав в боте — необходимое, но не всегда достаточное условие законности.

**Правила платформ:**
- YouTube — `youtube.com/t/terms`
- Instagram — `help.instagram.com/581066165581870`
- TikTok — `tiktok.com/legal/terms-of-service`

**Официальные легальные альтернативы:**

| Платформа | Легальный способ |
|---|---|
| YouTube | Кнопка «Скачать» в приложении (офлайн), Google Takeout для своих роликов, YouTube Data API |
| Instagram | «Ваша информация и разрешения → Скачать информацию», Instagram Graph API |
| TikTok | «Настройки → Скачать мои данные», штатная кнопка «Сохранить видео», TikTok Display API |

**Свободные источники видео:** Wikimedia Commons, Internet Archive, Pexels, Pixabay, Coverr.

Ответственность за использование бота полностью лежит на пользователе. Автор кода не несёт ответственности за ваши действия. Код распространяется «как есть».

---

## 📁 Структура проекта

```
tg_video_bot/
├── main.py             # Бот: хендлеры, диалог, отправка файлов
├── config.py           # Конфигурация из переменных окружения
├── downloader.py       # Обёртка над yt-dlp (метаданные, скачивание)
├── keyboards.py        # Inline-клавиатуры + ASCII-схемы
├── texts.py            # Все тексты сообщений
├── storage.py          # История загрузок (только метаданные)
├── utils.py            # Разбор ссылок, форматирование, классификация ошибок
├── test_scenario.py    # Тесты и чек-лист ручной проверки
├── requirements.txt    # Python-зависимости
├── config.example      # Шаблон .env с комментариями
├── Dockerfile          # Образ с ffmpeg
├── railway.json        # Конфиг Railway
├── .replit             # Конфиг Replit
├── replit.nix          # ffmpeg для Replit
├── Procfile            # Для Render/Heroku-совместимых
├── runtime.txt         # Версия Python
├── colab_setup.ipynb   # Запуск в Google Colab
└── .gitignore
```

---

## 🚀 Быстрый старт (локально)

### 1. Получите токен

Напишите [@BotFather](https://t.me/BotFather) → `/newbot` → придумайте имя → скопируйте токен.

### 2. Установите ffmpeg

**Linux (Debian/Ubuntu):**
```bash
sudo apt update && sudo apt install -y ffmpeg
```

**Linux (Fedora / RHEL):**
```bash
sudo dnf install -y ffmpeg
```

**Linux (Arch):**
```bash
sudo pacman -S ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

**Windows (winget, рекомендуется):**
```powershell
winget install Gyan.FFmpeg
```

**Windows (вручную):**
1. Скачайте сборку с `ffmpeg.org/download.html` → Windows builds
2. Распакуйте, например, в `C:\ffmpeg`
3. Добавьте `C:\ffmpeg\bin` в переменную PATH
4. Либо просто пропишите в `.env`: `FFMPEG_LOCATION=C:\ffmpeg\bin`

**Проверка:**
```bash
ffmpeg -version
```

**Если нет прав администратора** — чистый Python-фолбэк:
```bash
pip install imageio-ffmpeg
python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
# путь из вывода вставьте в FFMPEG_LOCATION
```

### 3. Установите проект

```bash
git clone <ваш-репозиторий> tg_video_bot
cd tg_video_bot

python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 4. Настройте `.env`

```bash
cp config.example .env
nano .env        # впишите TELEGRAM_BOT_TOKEN
```

### 5. Запустите

```bash
python main.py
```

В консоли появится:
```
12:00:01 | INFO  | bot | ffmpeg найден ✓
12:00:02 | INFO  | bot | Бот @your_bot запущен. Лимит отправки: 50 MB. Максимум: 2160p
12:00:02 | INFO  | bot | ⚖️  Загрузка только с подтверждением прав пользователем.
```

---

## 🆓 Бесплатное развертывание

### ⚠️ Про лимит 50 MB — прочитайте первым

Облачный `api.telegram.org` **не принимает от ботов файлы больше 50 MB**. Это ограничение Telegram, а не бота.

Что это значит на практике:
- ролик 1080p длиной 3–5 минут ≈ 40–80 MB — на грани;
- ролик 4K любой заметной длины **гарантированно не пройдёт**;
- TikTok и Instagram Reels обычно проходят без проблем.

**Как снять лимит до 2 GB:** поднять собственный Telegram Bot API Server (бесплатно, open-source).

```bash
# Debian/Ubuntu
sudo apt install -y git cmake g++ make zlib1g-dev libssl-dev gperf

git clone --recursive https://github.com/tdlib/telegram-bot-api.git
cd telegram-bot-api && mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
cmake --build . --target install -j$(nproc)

# api_id / api_hash получите на my.telegram.org → API development tools
telegram-bot-api --api-id=<ID> --api-hash=<HASH> --local --http-port=8081
```

Затем в `.env`:
```env
LOCAL_BOT_API_URL=http://127.0.0.1:8081
TELEGRAM_UPLOAD_LIMIT=2147483648
```

Сборка требует ~2 GB RAM, поэтому на бесплатных тарифах хостингов обычно не помещается — но отлично работает на домашнем ПК или Raspberry Pi.

---

### Вариант 1 — Railway

Бесплатный триал даёт стартовый кредит; далее тариф платный. Проверяйте актуальные условия — они регулярно меняются.

1. Залейте код на GitHub.
2. На `railway.app` → **New Project → Deploy from GitHub repo**.
3. Railway подхватит `Dockerfile` (ffmpeg уже внутри).
4. **Variables** → добавьте `TELEGRAM_BOT_TOKEN`.
5. Deploy. Логи — во вкладке **Deployments**.

Важно: у бота нет HTTP-порта (он на polling). Если платформа требует открытый порт, добавьте health-check заглушку:

```python
# добавить в main(), если хостинг требует порт
from aiohttp import web
async def health(_): return web.Response(text="ok")
app = web.Application(); app.router.add_get("/", health)
runner = web.AppRunner(app); await runner.setup()
await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 8080))).start()
```

---

### Вариант 2 — Replit

Бесплатный тариф засыпает при отсутствии активности. Для постоянной работы нужен платный Always-On — то есть для круглосуточного бота Replit скорее среда разработки, чем продакшн.

1. `replit.com` → **Create Repl → Import from GitHub**.
2. Файлы `.replit` и `replit.nix` уже настроены — ffmpeg установится автоматически.
3. Вкладка **Secrets** (значок замка) → добавьте `TELEGRAM_BOT_TOKEN`.
4. Нажмите **Run**.

Проверить ffmpeg в консоли Replit:
```bash
ffmpeg -version
```

---

### Вариант 3 — Google Colab (временный запуск)

Отлично для теста, непригодно для постоянной работы: сессия живёт до 12 часов и рвётся при закрытии вкладки.

Создайте ноутбук и выполните ячейки:

```python
# Ячейка 1 — зависимости
!apt-get -qq update && apt-get -qq install -y ffmpeg
!pip install -q aiogram yt-dlp python-dotenv aiofiles
```

```python
# Ячейка 2 — код проекта
!git clone <ваш-репозиторий> /content/bot
%cd /content/bot
```

```python
# Ячейка 3 — токен (не вписывайте его в код!)
import os, getpass
os.environ["TELEGRAM_BOT_TOKEN"] = getpass.getpass("Токен: ")
os.environ["TEMP_DIR"] = "/content/tmp"
```

```python
# Ячейка 4 — запуск (Colab уже имеет активный event loop)
!pip install -q nest_asyncio
import nest_asyncio, asyncio
nest_asyncio.apply()
from main import main
await main()
```

Готовый ноутбук — `colab_setup.ipynb` в репозитории.

---

### Вариант 4 — Oracle Cloud Always Free (лучший для 24/7)

Бессрочный бесплатный тариф: до 4 ARM-ядер и 24 GB RAM. Единственный из перечисленных, где реально собрать локальный Bot API Server и снять лимит 50 MB.

```bash
sudo apt update && sudo apt install -y python3-pip python3-venv ffmpeg git
git clone <репозиторий> ~/bot && cd ~/bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example .env && nano .env
```

Автозапуск через systemd:

```bash
sudo tee /etc/systemd/system/tgbot.service > /dev/null <<'EOF'
[Unit]
Description=Telegram Video Bot
After=network-online.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/bot
ExecStart=/home/ubuntu/bot/.venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now tgbot
sudo journalctl -u tgbot -f      # логи
```

---

### Вариант 5 — Docker (где угодно)

```bash
docker build -t tg-video-bot .
docker run -d --name tgbot --restart unless-stopped \
  -e TELEGRAM_BOT_TOKEN="ваш_токен" \
  tg-video-bot

docker logs -f tgbot
```

---

### Сравнение платформ

| Платформа | 24/7 | ffmpeg | RAM | Подходит для |
|---|---|---|---|---|
| Oracle Always Free | ✅ бессрочно | ✅ | до 24 GB | продакшн + свой Bot API |
| Railway | ⚠️ триал, потом платно | ✅ Docker | 512 MB+ | быстрый старт |
| Replit | ❌ засыпает | ✅ nix | 512 MB | разработка |
| Google Colab | ❌ до 12 ч | ✅ | 12 GB | тестирование |
| Домашний ПК / RPi | ✅ | ✅ | любая | полный контроль |

**GitHub Actions для бота не подходит** — job ограничен 6 часами и предназначен для CI, а не для постоянно работающих процессов. Использовать его как хостинг — нарушение условий сервиса.

---

## 🎛 Интерфейс

**Главное меню:**
```
┌──────────────────────────────────────┐
│  ▶️ YouTube      │   🎵 TikTok       │
├──────────────────────────────────────┤
│  📸 Instagram                        │
├──────────────────────────────────────┤
│  📥 Мои загрузки                     │
├──────────────────────────────────────┤
│  ❓ Помощь                            │
├──────────────────────────────────────┤
│  ⚖️ Правовая информация              │
└──────────────────────────────────────┘
```

**Подтверждение прав:**
```
┌──────────────────────────────────────┐
│  ✅ Да, у меня есть права            │
├──────────────────────────────────────┤
│  ❌ Нет / не уверен                  │
├──────────────────────────────────────┤
│  📄 Как получить разрешение          │
└──────────────────────────────────────┘
```

**Выбор качества:**
```
┌──────────────────────────────────────┐
│  🎬 2160p 4K   · 412 MB ⚠️           │
│  🎬 1440p 2K   · 198 MB ⚠️           │
│  🎬 1080p Full HD · 96 MB ⚠️         │
│  🎬 720p HD    · 48 MB               │
│  🎬 480p       · 22 MB               │
│  🎵 Только аудио · 8 MB              │
├──────────────────────────────────────┤
│  ❌ Отмена                            │
└──────────────────────────────────────┘

⚠️ = файл превышает лимит отправки
```

**Поток диалога:**
```
/start
  └─> Главное меню
        └─> [Платформа] ──> «Пришлите ссылку»
              └─> ссылка ──> ПОДТВЕРЖДЕНИЕ ПРАВ  ◄── обязательный шаг
                    ├─ «Нет»  ──> инструкция по получению прав → СТОП
                    └─ «Да»   ──> анализ форматов
                          └─> выбор качества
                                └─> загрузка → отправка → очистка temp
```

---

## ⚙️ Команды бота

| Команда | Действие |
|---|---|
| `/start` | Главное меню |
| `/help` | Справка |
| `/downloads` | История загрузок |
| `/clear` | Стереть историю |
| `/legal` | Юридическая информация |
| `/cancel` | Прервать текущую загрузку |

---

## 🔧 Как это устроено

**Получение форматов** — `downloader.py`:
```python
info = ydl.extract_info(url, download=False)
formats = info["formats"]
# группировка по height, оценка размера = видео + лучшее аудио
```

**Выбор формата при скачивании:**
```
bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/
bestvideo[height<=1080]+bestaudio/
best[height<=1080]/best
```
Три уровня фолбэка: сначала идеальный mp4+m4a, затем любые потоки, затем готовый прогрессивный файл.

**Асинхронность.** `yt_dlp` синхронный, поэтому все вызовы уходят в отдельный поток:
```python
await asyncio.wait_for(
    asyncio.to_thread(_download_sync, url, option, target_dir),
    timeout=config.DOWNLOAD_TIMEOUT,
)
```
Event loop не блокируется, бот отвечает другим пользователям во время загрузки.

**Склейка.** yt-dlp сам вызывает ffmpeg через `merge_output_format="mp4"`, когда видео и аудио пришли раздельно (это норма для 1080p+ на YouTube).

**Отправка.** Файлы до 45 MB уходят как `send_video` (проигрываются прямо в чате), крупнее — как `send_document` с `disable_content_type_detection=True`, чтобы Telegram не пережимал качество.

**Приватность.** Временные файлы удаляются в блоке `finally` — при успехе, ошибке и отмене. Фоновая задача каждые 10 минут подчищает осиротевшие файлы. В истории хранятся только название, качество, размер и дата — ни ссылок, ни самих видео.

---

## 🧪 Тестирование

```bash
python test_scenario.py
```

Скрипт проверяет разбор ссылок, определение платформ, форматирование размеров, классификацию ошибок и наличие ffmpeg. Полный чек-лист ручной проверки — внутри файла.

---

## 🩺 Решение проблем

**`TELEGRAM_BOT_TOKEN не задан`** — не создан `.env` или не задана переменная в панели хостинга.

**`ffmpeg не найден в PATH`** — установите ffmpeg (см. выше) или укажите `FFMPEG_LOCATION`. Без него доступно только качество до 720p.

**`Request Entity Too Large`** — файл больше 50 MB. Выберите качество ниже или поднимите свой Bot API Server.

**`Sign in to confirm you're not a bot`** — YouTube применил антибот-защиту к IP хостинга. Это ожидаемое поведение: обходить её бот не будет. Попробуйте другой IP или скачайте локально.

**`Unsupported URL` / `Unable to extract`** — платформа поменяла разметку. Обновите загрузчик:
```bash
pip install -U yt-dlp
```
Это самая частая причина поломок — обновляйтесь регулярно.

**Бот молчит** — проверьте, что запущен один экземпляр. Два процесса с одним токеном конфликтуют за `getUpdates`.

**Нехватка памяти на бесплатном тарифе** — уменьшите `MAX_CONCURRENT_DOWNLOADS` до `1` и `MAX_VIDEO_RESOLUTION` до `1080`.

---

## 📜 Лицензия

Код проекта — MIT.

Зависимости: aiogram (MIT), yt-dlp (Unlicense), ffmpeg (LGPL/GPL) — все свободные.

Лицензия распространяется **только на код**. Она не даёт никаких прав на контент, который вы скачиваете, и не освобождает от соблюдения авторского права и условий использования платформ.

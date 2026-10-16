# Threads Auto Poster

Автоматичний постинг в Threads від імені особистого бренду. Генерує пости через Claude AI, публікує 10–14 разів на день, відповідає на коментарі, збирає аналітику.

---

## Що робить

- **Автопостинг** — 28 тригерів на день (кожні 30 хв, 8:00–21:30 за Іспанією), ~50% запусків публікують пост
- **Генерація контенту** — Claude Haiku пише пости за TRIP-формулою з реальними числами з рекламних кабінетів
- **Відповіді на коментарі** — реагує на кожен коментар, включно з емодзі
- **Аналітика** — щодня о 23:00 збирає метрики постів (перегляди, лайки, відповіді) і дані Meta BM
- **Адаптивний контент** — аналізує що залітає і підсилює ефективні формати

---

## Швидкий старт

### 1. Fork репозиторію

Натисни **Fork** у правому верхньому куті на GitHub.

### 2. Додай секрети

Перейди в репозиторії: **Settings → Secrets and variables → Actions → New repository secret**

| Назва секрету | Де взяти |
|---|---|
| `THREADS_ACCESS_TOKEN` | [developers.facebook.com](https://developers.facebook.com) → твій Threads додаток → Access Token |
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) → API Keys |
| `META_ACCESS_TOKEN` | Meta Business Manager → System Users → токен з доступом до рекламних акаунтів (необов'язково) |

### 3. Поповни баланс Anthropic

Перейди на [console.anthropic.com](https://console.anthropic.com) → **Plans & Billing** → поповни на $5–20. Один пост коштує ~$0.001 (Claude Haiku).

### 4. Увімкни воркфлоу

Перейди у **Actions** → знайди **Threads Auto Post** → натисни **Enable workflow**.

Готово. Перший пост вийде протягом 30 хвилин.

---

## Структура файлів

```
threads_poster.py          # Головний скрипт
knowledge_base.json        # База знань: топ теми, BM кейси, психологія
posts_analytics.json       # Аналітика постів (оновлюється автоматично)
replied_comments.json      # Стан відповідей на коментарі
.env.example               # Приклад змінних для локального запуску
.github/workflows/
  threads-post.yml         # Крони постингу (кожні 30 хв)
  threads-analytics.yml    # Щоденна аналітика (23:00 UTC)
```

---

## Ручний запуск

**Опублікувати пост зараз:**
Actions → **Threads Auto Post** → **Run workflow** → увімкни **Force post** → Run

**Зібрати аналітику зараз:**
Actions → **Threads Analytics** → **Run workflow** → Run

---

## Локальний запуск (для розробки)

```bash
# Створи файл з токенами
cp .env.example .env.local
# Заповни THREADS_ACCESS_TOKEN, ANTHROPIC_API_KEY, META_ACCESS_TOKEN

# Опублікувати пост
python3 threads_poster.py --post --force

# Відповісти на коментарі
python3 threads_poster.py --reply

# Зібрати аналітику
python3 threads_poster.py --analytics
```

---

## Контентна стратегія

Пости чергуються між категоріями на основі аналітики:

| Категорія | Частота | Опис |
|---|---|---|
| `cabinet_numbers` | кожен 4-й | "Відкрив кабінети зранку — цифри дикі. Ніша А: €X. Ніша Б: €Y." Найвищий охват. |
| `case_pivot` | кожен 4-й | Кейс з before/after: "Змінили одну річ → результат у числах" |
| `opinion` | решта | Провокаційна думка з конкретними числами |
| `personal` | решта | Особиста помилка або інсайт з досвіду |
| `lifehack` | решта | Конкретний прийом з результатом |
| `education` | решта | Counter-intuitive ідея з поясненням |
| `engagement` | решта | Питання з реальним контекстом |

Кожен 4-й пост містить CTA на Telegram-канал. Кожен 5-й — кейс з реальних даних Meta BM.

---

## Вимоги

- Python 3.8+ (тільки стандартна бібліотека, без pip install)
- GitHub Actions (безкоштовний план достатній)
- Anthropic API ключ з балансом
- Threads Graph API токен

---

## Налаштування під свій акаунт

Відкрий `threads_poster.py` і зміни константи на початку файлу:

```python
TELEGRAM_LINK    = "https://t.me/твій_нікнейм"       # для лідів
TELEGRAM_CHANNEL = "https://t.me/твій_канал"          # для CTA в постах

BM_AD_ACCOUNTS = [
    {"id": "act_XXXXXXXXX", "niche": "назва ніші"},   # твої рекламні акаунти
]
```

Теми постів і стиль — в `TOPICS` і `build_post_system()`.

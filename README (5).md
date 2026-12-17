# Сервис учёта заявок в службу поддержки

Принимает заявки пользователей по категориям, ведёт их по статусам «новая», «в работе», «закрыта» и хранит переписку комментариями. Считает срок реакции — время от создания заявки до первого ответа сотрудника — и сравнивает его с нормативом категории. Учебный сервис курсовой работы по дисциплине «Оптимизация клиент-серверных приложений», вариант 2.

## Требования

- Docker Desktop 4.x (Docker Engine 27 и новее, Docker Compose v2);
- Git.

Внутри контейнеров используются:

- Python 3.12, FastAPI 0.115.6, Uvicorn 0.32.1;
- SQLAlchemy 2.0.36 (ORM), драйвер psycopg 3.2.3;
- Jinja2 3.1.4 для страниц клиентской части;
- PostgreSQL 16.4;
- pytest 8.3.4.

## Установка и запуск

Команды выполняются из корня проекта в терминале (PowerShell, Terminal, bash).

```
git clone <адрес репозитория>
cd helpdesk
cp .env.example .env
docker compose up -d --build
docker compose exec app python -m app.init_db
docker compose exec app python -m app.seed small
```

После `cp` в файле `.env` указывается свой префикс (переменная `PREFIX`).

Рабочее наполнение загружается командой `docker compose exec app python -m app.seed work`. Каждое наполнение очищает таблицы и загружает данные заново; генератор случайных чисел инициализируется постоянным значением, поэтому повторный запуск даёт ту же базу.

Остановка: `docker compose down`. Удаление вместе с данными: `docker compose down -v`.

## Переменные окружения

| Переменная | Назначение | Пример |
|---|---|---|
| PREFIX | префикс работы: имя базы данных, имя схемы и имя проекта Docker Compose | ivan_ivanov |
| DB_PASSWORD | пароль пользователя `app` базы данных | changeme |
| SECRET_KEY | ключ подписи cookie сессии | changeme |
| APP_PORT | порт сервиса на машине | 8080 |
| DB_PORT | порт PostgreSQL на машине | 5433 |

Строка подключения `DATABASE_URL` собирается в `docker-compose.yml` из этих переменных.

## Проверка работоспособности

Интерфейс открывается по адресу http://localhost:8080. Учётные записи для проверки:

- `demo` / `demo` — сотрудник, может менять статусы заявок;
- `user` / `user` — пользователь.

Остальные пользователи наполнения имеют логины вида `user00003` и пароль `password`.

Экраны: список заявок с фильтром по статусу и категории и постраничным выводом (`/tickets`), карточка заявки с категорией, автором и комментариями (`/tickets/{id}`), сводка по категориям (`/summary`), создание заявки (`/tickets/new`).

## Тесты

```
docker compose exec app pytest
```

Тесты бизнес-правил (`tests/test_rules.py`) проверяют функции модуля `app/rules.py` без обращения к базе данных. Тесты операций интерфейса (`tests/test_api.py`) работают с отдельной базой `<префикс>_test`: она создаётся автоматически, перед прогоном в неё загружается малое наполнение.

## Правила предметной области

- Заявка создаётся в статусе «новая» (`new`). Допустимые переходы: `new → in_progress`, `in_progress → closed`, `closed → in_progress`. Статус меняет только сотрудник.
- Первый комментарий сотрудника, не являющегося автором заявки, переводит новую заявку в работу.
- Закрытую заявку комментировать нельзя.
- Срок реакции — время от создания заявки до первого комментария сотрудника, не являющегося её автором.
- Норматив нарушен, если ответ дан позже норматива категории либо ответа нет дольше норматива.
- Сводка показывает по каждой категории число открытых заявок (статус не `closed`), общее число заявок и долю заявок с нарушенным нормативом.

## Программный интерфейс

Все операции, кроме входа и выхода, требуют авторизации: сессия хранится в подписанной cookie `session`, которую устанавливает `POST /api/login`. Тела запросов и ответов — JSON, даты — ISO 8601 в UTC.

| Метод и путь | Параметры | Ответ | Ошибки |
|---|---|---|---|
| POST /api/login | тело: `login`, `password` | 200, `{"id", "login", "full_name", "is_staff"}`, устанавливается cookie `session` | 401, 422 |
| POST /api/logout | — | 204, сессия очищена | — |
| GET /api/me | — | 200, `{"id", "login", "full_name", "is_staff"}` | 401 |
| GET /api/categories | — | 200, `[{"id", "name", "reaction_norm_minutes"}]` | 401 |
| GET /api/tickets | `page` (≥ 1, по умолчанию 1), `size` (1–100, по умолчанию 20), `status` (`new`, `in_progress`, `closed`), `category_id` | 200, `{"items": [{"id", "title", "status", "category": {"id", "name"}, "author": {"id", "full_name"}, "created_at", "comments_count"}], "total", "page", "size"}`, записи упорядочены от новых к старым | 401, 422 |
| GET /api/tickets/{id} | `id` в пути | 200, `{"id", "title", "body", "status", "category": {"id", "name", "reaction_norm_minutes"}, "author": {"id", "full_name"}, "created_at", "closed_at", "reaction_minutes", "norm_violated", "comments": [{"id", "author": {"id", "full_name", "is_staff"}, "body", "created_at"}]}` | 401, 404, 422 |
| POST /api/tickets | тело: `title` (1–200 символов), `body`, `category_id` | 201, созданная заявка в формате `GET /api/tickets/{id}` | 401, 404 (нет категории), 422 |
| POST /api/tickets/{id}/comments | тело: `body` | 201, `{"id", "ticket_id", "ticket_status", "author", "body", "created_at"}` | 401, 404, 409 (заявка закрыта), 422 |
| PATCH /api/tickets/{id}/status | тело: `status` | 200, `{"id", "status", "closed_at"}` | 401, 403 (не сотрудник), 404, 409 (недопустимый переход), 422 |
| GET /api/summary | — | 200, `{"categories": [{"id", "name", "reaction_norm_minutes", "open", "total", "violated", "violated_share"}], "total_open", "total", "violated_share"}` | 401 |

Каждый ответ содержит служебные заголовки `Server-Timing: total;dur=<мс>, db;dur=<мс>` и `X-DB-Queries: <число>` — время обработки запроса на сервере, суммарное время запросов к базе данных и их число. Время запросов к базе измеряется отметками времени вокруг каждого обращения (события `before_cursor_execute` и `after_cursor_execute` SQLAlchemy, модуль `app/timing.py`).

## Замеры

```
docker compose exec app python -m app.seed small
docker compose exec app python -m bench.measure --label small
docker compose exec app python -m app.seed work
docker compose exec app python -m bench.measure --label work
docker compose exec app python -m bench.compare small work
```

Скрипт `bench/measure.py` входит под учётной записью `demo`, для каждой операции выполняет 5 обращений прогрева (в расчёт не входят) и серию из 30 повторов, считает медиану, 95-й процентиль и максимум времени ответа, а также медианы времени в базе данных и числа запросов. Результаты сохраняются в `results/<метка>.json` и `results/<метка>_raw.csv`. Операции записи выполняются после операций чтения и добавляют в базу 35 заявок и 35 комментариев, поэтому перед каждой серией база наполняется заново.

Число записей в таблицах, контрольные суммы данных и список индексов:

```
docker compose exec db psql -f /scripts/counts.sql
docker compose exec db psql -f /scripts/checksum.sql
docker compose exec db psql -f /scripts/indexes.sql
```

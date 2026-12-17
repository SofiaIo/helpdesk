"""Наполнение базы данных.

Запуск: python -m app.seed small   (малое наполнение)
        python -m app.seed work    (рабочее наполнение)

Генератор случайных чисел инициализируется постоянным значением, все даты
отсчитываются от фиксированной точки, поэтому повторный запуск даёт ту же базу.
"""

import argparse
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg import sql

from app.config import Settings, settings
from app.security import hash_password

SEED = 42
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
PERIOD_DAYS = 270


@dataclass(frozen=True)
class Volume:
    users: int
    staff: int
    categories: int
    tickets: int
    comments_per_ticket: float


VOLUMES = {
    "small": Volume(users=50, staff=5, categories=5, tickets=300, comments_per_ticket=3.0),
    "work": Volume(users=3000, staff=150, categories=10, tickets=80_000, comments_per_ticket=3.0),
}

CATEGORIES = [
    ("Доступ и учётные записи", 60),
    ("Оборудование", 240),
    ("Программное обеспечение", 120),
    ("Сеть и связь", 60),
    ("Прочее", 480),
    ("Печать", 240),
    ("Электронная почта", 60),
    ("Учётные системы", 120),
    ("Телефония", 120),
    ("Закупка техники", 1440),
]

SUBJECTS = {
    "Доступ и учётные записи": ["Не входит в систему", "Заблокирована учётная запись", "Нужен доступ к папке", "Сброс пароля"],
    "Оборудование": ["Не включается компьютер", "Сломалась мышь", "Мерцает монитор", "Шумит системный блок"],
    "Программное обеспечение": ["Не запускается программа", "Ошибка при обновлении", "Установить программу", "Зависает браузер"],
    "Сеть и связь": ["Нет интернета", "Медленно работает сеть", "Не работает Wi-Fi", "Нет доступа к серверу"],
    "Прочее": ["Вопрос по работе сервиса", "Консультация", "Перенос рабочего места", "Другое"],
    "Печать": ["Не печатает принтер", "Замятие бумаги", "Закончился картридж", "Подключить принтер"],
    "Электронная почта": ["Не приходят письма", "Переполнен почтовый ящик", "Настроить почту на телефоне", "Письма уходят в спам"],
    "Учётные системы": ["Ошибка при проведении документа", "Нет прав на справочник", "Медленно формируется отчёт", "Обновить конфигурацию"],
    "Телефония": ["Не работает телефон", "Настроить переадресацию", "Плохо слышно собеседника", "Новый внутренний номер"],
    "Закупка техники": ["Нужен новый ноутбук", "Заменить монитор", "Купить гарнитуру", "Нужна док-станция"],
}

FIRST_NAMES = ["Анна", "Мария", "Елена", "Ольга", "Ирина", "Дмитрий", "Алексей", "Сергей", "Андрей", "Павел",
               "Наталья", "Татьяна", "Михаил", "Иван", "Екатерина", "Юлия", "Никита", "Артём", "Светлана", "Кирилл"]
LAST_NAMES = ["Иванов", "Смирнов", "Кузнецов", "Попов", "Васильев", "Петров", "Соколов", "Михайлов", "Новиков",
              "Фёдоров", "Морозов", "Волков", "Алексеев", "Лебедев", "Семёнов", "Егоров", "Павлов", "Козлов"]

USER_PHRASES = ["Проблема появилась сегодня утром.", "Перезагрузка не помогла.", "Прошу помочь как можно скорее.",
                "Ошибка повторяется каждый раз.", "Раньше всё работало.", "Скриншот ошибки могу прислать."]
FIRST_ANSWERS = ["Заявка принята в работу.", "Здравствуйте, смотрим.", "Принято, уточняем причину."]
STAFF_PHRASES = ["Уточните, пожалуйста, номер кабинета.", "Проверили, проблема устранена.",
                 "Подключились удалённо, смотрим.", "Требуется замена оборудования, оформляем.", "Попробуйте ещё раз, пожалуйста."]
FOLLOWUPS = ["Спасибо, всё работает.", "Проблема осталась.", "Жду ответа.", "Уточняю детали."]


def last_name(base: str, first: str) -> str:
    female = first in {"Анна", "Мария", "Елена", "Ольга", "Ирина", "Наталья", "Татьяна", "Екатерина", "Юлия", "Светлана"}
    return base + "а" if female else base


def build(volume: Volume, rng: random.Random):
    common_hash = hash_password("password", salt="seedsalt")
    users = [
        (1, "demo", "Демо Сотрудник", hash_password("demo", salt="demosalt"), True),
        (2, "user", "Демо Пользователь", hash_password("user", salt="usersalt"), False),
    ]
    for uid in range(3, volume.users + 1):
        first = rng.choice(FIRST_NAMES)
        name = f"{last_name(rng.choice(LAST_NAMES), first)} {first}"
        is_staff = uid <= volume.staff
        users.append((uid, f"user{uid:05d}", name, common_hash, is_staff))
    staff_ids = [u[0] for u in users if u[4]]
    client_ids = [u[0] for u in users if not u[4]]

    categories = [(i + 1, name, norm) for i, (name, norm) in enumerate(CATEGORIES[: volume.categories])]

    tickets = []
    comments = []
    comment_id = 1
    period = PERIOD_DAYS * 24 * 60
    for tid in range(1, volume.tickets + 1):
        cat_id, cat_name, norm = rng.choice(categories)
        author = rng.choice(client_ids)
        created = START + timedelta(minutes=rng.randrange(period))
        roll = rng.random()
        status = "new" if roll < 0.15 else "in_progress" if roll < 0.40 else "closed"
        title = rng.choice(SUBJECTS[cat_name])
        body = " ".join(rng.sample(USER_PHRASES, 2))

        moment = created
        thread = []
        if status == "new":
            if rng.random() < 0.3:
                moment += timedelta(minutes=rng.randint(5, 120))
                thread.append((author, rng.choice(FOLLOWUPS), moment))
        else:
            n = max(1, round(rng.gauss(volume.comments_per_ticket, 1.0)))
            responder = rng.choice(staff_ids)
            moment += timedelta(minutes=max(1, int(rng.expovariate(1 / (norm * 0.7)))))
            thread.append((responder, rng.choice(FIRST_ANSWERS), moment))
            for i in range(1, n):
                moment += timedelta(minutes=rng.randint(10, 600))
                if i % 2 == 1:
                    thread.append((author, rng.choice(FOLLOWUPS), moment))
                else:
                    thread.append((responder, rng.choice(STAFF_PHRASES), moment))
        closed_at = moment + timedelta(minutes=rng.randint(10, 240)) if status == "closed" else None

        tickets.append((tid, title, body, status, cat_id, author, created, closed_at))
        for author_id, text, at in thread:
            comments.append((comment_id, tid, author_id, text, at))
            comment_id += 1

    return users, categories, tickets, comments


def copy_rows(conn, table: str, columns: list[str], rows) -> None:
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    with conn.cursor().copy(statement) as copy:
        for row in rows:
            copy.write_row(row)


def seed(size: str, cfg: Settings = settings) -> dict[str, int]:
    volume = VOLUMES[size]
    rng = random.Random(SEED)
    users, categories, tickets, comments = build(volume, rng)

    with psycopg.connect(cfg.psycopg_url) as conn:
        conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cfg.schema)))
        conn.execute("TRUNCATE comments, tickets, categories, users RESTART IDENTITY")
        copy_rows(conn, "users", ["id", "login", "full_name", "password_hash", "is_staff"], users)
        copy_rows(conn, "categories", ["id", "name", "reaction_norm_minutes"], categories)
        copy_rows(conn, "tickets", ["id", "title", "body", "status", "category_id", "author_id", "created_at", "closed_at"], tickets)
        copy_rows(conn, "comments", ["id", "ticket_id", "author_id", "body", "created_at"], comments)
        for table in ("users", "categories", "tickets", "comments"):
            conn.execute(
                sql.SQL("SELECT setval(pg_get_serial_sequence({}, 'id'), (SELECT max(id) FROM {}))").format(
                    sql.Literal(table), sql.Identifier(table)
                )
            )
        conn.commit()
    with psycopg.connect(cfg.psycopg_url, autocommit=True) as conn:
        conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cfg.schema)))
        conn.execute("VACUUM ANALYZE users, categories, tickets, comments")

    return {"users": len(users), "categories": len(categories), "tickets": len(tickets), "comments": len(comments)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Наполнение базы данных сервиса заявок")
    parser.add_argument("size", choices=sorted(VOLUMES), help="small - малое, work - рабочее наполнение")
    args = parser.parse_args()
    counts = seed(args.size)
    print(f"Наполнение {args.size} загружено в схему {settings.schema}:")
    for table, count in counts.items():
        print(f"  {table}: {count}")


if __name__ == "__main__":
    main()

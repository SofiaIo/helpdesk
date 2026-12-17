"""Бизнес-правила варианта 2: заявки в службу поддержки.

Функции модуля не обращаются к базе данных и работают с переданными значениями,
поэтому проверяются тестами на подготовленных данных.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

NEW = "new"
IN_PROGRESS = "in_progress"
CLOSED = "closed"

STATUSES = (NEW, IN_PROGRESS, CLOSED)

STATUS_LABELS = {
    NEW: "новая",
    IN_PROGRESS: "в работе",
    CLOSED: "закрыта",
}

ALLOWED_TRANSITIONS = {
    NEW: {IN_PROGRESS},
    IN_PROGRESS: {CLOSED},
    CLOSED: {IN_PROGRESS},
}


@dataclass(frozen=True)
class CommentInfo:
    author_id: int
    author_is_staff: bool
    created_at: datetime


@dataclass(frozen=True)
class TicketState:
    category_id: int
    status: str
    norm_violated: bool


def can_change_status(current: str, target: str) -> bool:
    """Заявка проходит статусы новая -> в работе -> закрыта; закрытую можно вернуть в работу."""
    return target in ALLOWED_TRANSITIONS.get(current, set())


def can_comment(status: str) -> bool:
    return status != CLOSED


def status_after_comment(status: str, by_staff: bool) -> str:
    """Первый ответ сотрудника переводит новую заявку в работу."""
    if status == NEW and by_staff:
        return IN_PROGRESS
    return status


def reaction_time(
    created_at: datetime, ticket_author_id: int, comments: Iterable[CommentInfo]
) -> timedelta | None:
    """Время от создания заявки до первого ответа сотрудника.

    Ответом считается комментарий сотрудника, не являющегося автором заявки.
    Если ответа ещё нет, возвращается None.
    """
    answers = [
        c.created_at
        for c in comments
        if c.author_is_staff and c.author_id != ticket_author_id
    ]
    if not answers:
        return None
    return min(answers) - created_at


def is_norm_violated(
    created_at: datetime, reaction: timedelta | None, norm_minutes: int, now: datetime
) -> bool:
    """Норматив нарушен, если ответ дан позже норматива или ответа нет дольше норматива."""
    norm = timedelta(minutes=norm_minutes)
    if reaction is not None:
        return reaction > norm
    return now - created_at > norm


def summarize(tickets: Iterable[TicketState]) -> dict[int, dict]:
    """Сводка по категориям: открытые заявки и доля заявок с нарушенным нормативом."""
    result: dict[int, dict] = {}
    for t in tickets:
        row = result.setdefault(t.category_id, {"open": 0, "total": 0, "violated": 0})
        row["total"] += 1
        if t.status != CLOSED:
            row["open"] += 1
        if t.norm_violated:
            row["violated"] += 1
    for row in result.values():
        row["violated_share"] = round(row["violated"] / row["total"], 4) if row["total"] else 0.0
    return result

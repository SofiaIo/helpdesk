"""Учёт числа и длительности запросов к базе данных в пределах одного HTTP-запроса."""

import time
from contextvars import ContextVar
from dataclasses import dataclass

from sqlalchemy import event
from sqlalchemy.engine import Engine


@dataclass
class QueryStats:
    count: int = 0
    seconds: float = 0.0


current_stats: ContextVar[QueryStats | None] = ContextVar("current_stats", default=None)


def install(engine: Engine) -> None:
    @event.listens_for(engine, "before_cursor_execute")
    def before_execute(conn, cursor, statement, parameters, context, executemany):
        conn.info["query_started"] = time.perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def after_execute(conn, cursor, statement, parameters, context, executemany):
        stats = current_stats.get()
        if stats is None:
            return
        stats.count += 1
        stats.seconds += time.perf_counter() - conn.info.pop("query_started")

import time

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app import api, web
from app.config import settings
from app.timing import QueryStats, current_stats

app = FastAPI(title=f"Сервис заявок ({settings.prefix})")


@app.middleware("http")
async def query_timing(request: Request, call_next):
    """Добавляет к ответу время запросов к базе данных и их число."""
    stats = QueryStats()
    token = current_stats.set(stats)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        current_stats.reset(token)
    total_ms = (time.perf_counter() - started) * 1000
    db_ms = stats.seconds * 1000
    response.headers["Server-Timing"] = f"total;dur={total_ms:.2f}, db;dur={db_ms:.2f}"
    response.headers["X-DB-Queries"] = str(stats.count)
    return response


app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, session_cookie="session")


@app.exception_handler(web.LoginRequired)
async def login_required(request: Request, exc: web.LoginRequired):
    return RedirectResponse("/login", status_code=303)


app.include_router(api.router)
app.include_router(web.router)

"""Страницы клиентской части, формируемые сервером."""

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app import rules, services
from app.db import get_db
from app.models import User

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.globals["status_labels"] = rules.STATUS_LABELS


class LoginRequired(Exception):
    pass


def page_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise LoginRequired()
    return user


def render(request: Request, name: str, user: User | None, status_code: int = 200, **context):
    return templates.TemplateResponse(
        request, name, {"user": user, **context}, status_code=status_code
    )


def parse_int(value: str | None) -> int | None:
    if value is None or value.strip() == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


@router.get("/", include_in_schema=False)
def index():
    return RedirectResponse("/tickets", status_code=303)


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_form(request: Request):
    return render(request, "login.html", None, error=None)


@router.post("/login", include_in_schema=False)
def login_submit(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = services.authenticate(db, login, password)
    if user is None:
        return render(request, "login.html", None, 401, error="Неверный логин или пароль")
    request.session["user_id"] = user.id
    return RedirectResponse("/tickets", status_code=303)


@router.post("/logout", include_in_schema=False)
def logout_submit(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@router.get("/tickets", response_class=HTMLResponse, include_in_schema=False)
def tickets_page(
    request: Request,
    page: str | None = None,
    status: str | None = None,
    category_id: str | None = None,
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
):
    page_number = max(parse_int(page) or 1, 1)
    status_value = status if status in rules.STATUSES else None
    category_value = parse_int(category_id)
    size = 20
    data = services.list_tickets(db, page_number, size, status_value, category_value)
    pages = max((data["total"] + size - 1) // size, 1)
    return render(
        request,
        "tickets.html",
        user,
        data=data,
        pages=pages,
        categories=services.list_categories(db),
        status=status_value or "",
        category_id=category_value or "",
    )


@router.get("/tickets/new", response_class=HTMLResponse, include_in_schema=False)
def new_ticket_form(request: Request, user: User = Depends(page_user), db: Session = Depends(get_db)):
    return render(request, "new_ticket.html", user, categories=services.list_categories(db), error=None)


@router.post("/tickets/new", include_in_schema=False)
def new_ticket_submit(
    request: Request,
    title: str = Form(...),
    body: str = Form(...),
    category_id: int = Form(...),
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
):
    try:
        ticket = services.create_ticket(db, user, title.strip(), body.strip(), category_id)
    except services.ServiceError as exc:
        return render(
            request,
            "new_ticket.html",
            user,
            exc.status_code,
            categories=services.list_categories(db),
            error=exc.detail,
        )
    return RedirectResponse(f"/tickets/{ticket['id']}", status_code=303)


@router.get("/tickets/{ticket_id}", response_class=HTMLResponse, include_in_schema=False)
def ticket_page(
    request: Request,
    ticket_id: int,
    error: str | None = None,
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
):
    try:
        ticket = services.get_ticket(db, ticket_id)
    except services.ServiceError as exc:
        return render(request, "error.html", user, exc.status_code, message=exc.detail)
    transitions = sorted(rules.ALLOWED_TRANSITIONS[ticket["status"]])
    return render(request, "ticket.html", user, ticket=ticket, transitions=transitions, error=error)


@router.post("/tickets/{ticket_id}/comments", include_in_schema=False)
def comment_submit(
    request: Request,
    ticket_id: int,
    body: str = Form(...),
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
):
    try:
        services.add_comment(db, user, ticket_id, body.strip())
    except services.ServiceError as exc:
        return render(request, "error.html", user, exc.status_code, message=exc.detail)
    return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)


@router.post("/tickets/{ticket_id}/status", include_in_schema=False)
def status_submit(
    request: Request,
    ticket_id: int,
    status: str = Form(...),
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
):
    try:
        services.change_status(db, user, ticket_id, status)
    except services.ServiceError as exc:
        return render(request, "error.html", user, exc.status_code, message=exc.detail)
    return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)


@router.get("/summary", response_class=HTMLResponse, include_in_schema=False)
def summary_page(request: Request, user: User = Depends(page_user), db: Session = Depends(get_db)):
    return render(request, "summary.html", user, data=services.summary(db))

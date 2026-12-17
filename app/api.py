from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import services
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/api")

Status = Literal["new", "in_progress", "closed"]


class LoginIn(BaseModel):
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TicketIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10_000)
    category_id: int


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)


class StatusIn(BaseModel):
    status: Status


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    return user


def call(func, *args):
    try:
        return func(*args)
    except services.ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = services.authenticate(db, data.login, data.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    request.session["user_id"] = user.id
    return services.user_view(user)


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()
    return Response(status_code=204)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return services.user_view(user)


@router.get("/categories")
def categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.list_categories(db)


@router.get("/tickets")
def tickets(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: Status | None = None,
    category_id: int | None = Query(None, ge=1),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return services.list_tickets(db, page, size, status, category_id)


@router.get("/tickets/{ticket_id}")
def ticket(ticket_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return call(services.get_ticket, db, ticket_id)


@router.post("/tickets", status_code=201)
def create_ticket(data: TicketIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return call(services.create_ticket, db, user, data.title, data.body, data.category_id)


@router.post("/tickets/{ticket_id}/comments", status_code=201)
def add_comment(
    ticket_id: int, data: CommentIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return call(services.add_comment, db, user, ticket_id, data.body)


@router.patch("/tickets/{ticket_id}/status")
def change_status(
    ticket_id: int, data: StatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return call(services.change_status, db, user, ticket_id, data.status)


@router.get("/summary")
def summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.summary(db)

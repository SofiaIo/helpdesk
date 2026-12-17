from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import rules
from app.models import Category, Comment, Ticket, User
from app.security import verify_password


class ServiceError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def user_view(user: User) -> dict:
    return {"id": user.id, "login": user.login, "full_name": user.full_name, "is_staff": user.is_staff}


def authenticate(db: Session, login: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.login == login))
    if user is None or not verify_password(password, user.password_hash):
        return None
    return user


def list_categories(db: Session) -> list[dict]:
    categories = db.scalars(select(Category).order_by(Category.id)).all()
    return [
        {"id": c.id, "name": c.name, "reaction_norm_minutes": c.reaction_norm_minutes}
        for c in categories
    ]


def ticket_brief(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "title": ticket.title,
        "status": ticket.status,
        "category": {"id": ticket.category.id, "name": ticket.category.name},
        "author": {"id": ticket.author.id, "full_name": ticket.author.full_name},
        "created_at": ticket.created_at.isoformat(),
        "comments_count": len(ticket.comments),
    }


def list_tickets(
    db: Session, page: int, size: int, status: str | None, category_id: int | None
) -> dict:
    query = select(Ticket)
    if status is not None:
        query = query.where(Ticket.status == status)
    if category_id is not None:
        query = query.where(Ticket.category_id == category_id)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    tickets = db.scalars(
        query.order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return {
        "items": [ticket_brief(t) for t in tickets],
        "total": total,
        "page": page,
        "size": size,
    }


def comment_info(comment: Comment) -> rules.CommentInfo:
    return rules.CommentInfo(
        author_id=comment.author_id,
        author_is_staff=comment.author.is_staff,
        created_at=comment.created_at,
    )


def get_ticket(db: Session, ticket_id: int) -> dict:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ServiceError(404, "Заявка не найдена")

    reaction = rules.reaction_time(
        ticket.created_at, ticket.author_id, [comment_info(c) for c in ticket.comments]
    )
    violated = rules.is_norm_violated(
        ticket.created_at, reaction, ticket.category.reaction_norm_minutes, now_utc()
    )
    return {
        "id": ticket.id,
        "title": ticket.title,
        "body": ticket.body,
        "status": ticket.status,
        "category": {
            "id": ticket.category.id,
            "name": ticket.category.name,
            "reaction_norm_minutes": ticket.category.reaction_norm_minutes,
        },
        "author": {"id": ticket.author.id, "full_name": ticket.author.full_name},
        "created_at": ticket.created_at.isoformat(),
        "closed_at": ticket.closed_at.isoformat() if ticket.closed_at else None,
        "reaction_minutes": round(reaction.total_seconds() / 60, 1) if reaction is not None else None,
        "norm_violated": violated,
        "comments": [
            {
                "id": c.id,
                "author": {
                    "id": c.author.id,
                    "full_name": c.author.full_name,
                    "is_staff": c.author.is_staff,
                },
                "body": c.body,
                "created_at": c.created_at.isoformat(),
            }
            for c in ticket.comments
        ],
    }


def create_ticket(db: Session, user: User, title: str, body: str, category_id: int) -> dict:
    if db.get(Category, category_id) is None:
        raise ServiceError(404, "Категория не найдена")
    ticket = Ticket(
        title=title,
        body=body,
        status=rules.NEW,
        category_id=category_id,
        author_id=user.id,
        created_at=now_utc(),
    )
    db.add(ticket)
    db.commit()
    return get_ticket(db, ticket.id)


def add_comment(db: Session, user: User, ticket_id: int, body: str) -> dict:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ServiceError(404, "Заявка не найдена")
    if not rules.can_comment(ticket.status):
        raise ServiceError(409, "Закрытую заявку комментировать нельзя")

    comment = Comment(ticket_id=ticket.id, author_id=user.id, body=body, created_at=now_utc())
    db.add(comment)
    by_staff = user.is_staff and user.id != ticket.author_id
    ticket.status = rules.status_after_comment(ticket.status, by_staff)
    db.commit()
    return {
        "id": comment.id,
        "ticket_id": ticket.id,
        "ticket_status": ticket.status,
        "author": {"id": user.id, "full_name": user.full_name, "is_staff": user.is_staff},
        "body": comment.body,
        "created_at": comment.created_at.isoformat(),
    }


def change_status(db: Session, user: User, ticket_id: int, status: str) -> dict:
    if not user.is_staff:
        raise ServiceError(403, "Менять статус может только сотрудник")
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ServiceError(404, "Заявка не найдена")
    if not rules.can_change_status(ticket.status, status):
        raise ServiceError(409, f"Переход {ticket.status} -> {status} недопустим")

    ticket.status = status
    ticket.closed_at = now_utc() if status == rules.CLOSED else None
    db.commit()
    return {
        "id": ticket.id,
        "status": ticket.status,
        "closed_at": ticket.closed_at.isoformat() if ticket.closed_at else None,
    }


def summary(db: Session) -> dict:
    categories = db.scalars(select(Category).order_by(Category.id)).all()
    tickets = db.scalars(select(Ticket)).all()
    staff_ids = set(db.scalars(select(User.id).where(User.is_staff)).all())
    comments = db.scalars(select(Comment)).all()

    comments_by_ticket: dict[int, list[rules.CommentInfo]] = {}
    for c in comments:
        comments_by_ticket.setdefault(c.ticket_id, []).append(
            rules.CommentInfo(c.author_id, c.author_id in staff_ids, c.created_at)
        )

    norms = {c.id: c.reaction_norm_minutes for c in categories}
    now = now_utc()
    states = []
    for t in tickets:
        reaction = rules.reaction_time(t.created_at, t.author_id, comments_by_ticket.get(t.id, []))
        violated = rules.is_norm_violated(t.created_at, reaction, norms[t.category_id], now)
        states.append(rules.TicketState(t.category_id, t.status, violated))

    by_category = rules.summarize(states)
    rows = []
    for c in categories:
        stat = by_category.get(c.id, {"open": 0, "total": 0, "violated": 0, "violated_share": 0.0})
        rows.append(
            {
                "id": c.id,
                "name": c.name,
                "reaction_norm_minutes": c.reaction_norm_minutes,
                **stat,
            }
        )
    total = sum(r["total"] for r in rows)
    violated = sum(r["violated"] for r in rows)
    return {
        "categories": rows,
        "total_open": sum(r["open"] for r in rows),
        "total": total,
        "violated_share": round(violated / total, 4) if total else 0.0,
    }

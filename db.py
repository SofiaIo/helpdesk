from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app import timing
from app.config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"options": f"-csearch_path={settings.schema}"},
    pool_size=10,
)
timing.install(engine)

SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

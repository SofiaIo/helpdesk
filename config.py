import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    prefix: str
    database_url: str
    secret_key: str

    @property
    def schema(self) -> str:
        return self.prefix

    @property
    def psycopg_url(self) -> str:
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def load_settings() -> Settings:
    prefix = os.environ.get("PREFIX", "student")
    return Settings(
        prefix=prefix,
        database_url=os.environ.get(
            "DATABASE_URL", f"postgresql+psycopg://app:changeme@localhost:5432/{prefix}"
        ),
        secret_key=os.environ.get("SECRET_KEY", "changeme"),
    )


settings = load_settings()

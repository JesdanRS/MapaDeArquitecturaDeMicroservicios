"""Engine y sesión de SQLAlchemy (capa de persistencia)."""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


def crear_engine(url: str):
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk(dbapi_conn, _):  # SQLite no aplica claves foráneas por defecto
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


engine = crear_engine(config.DATABASE_URL)
SesionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def obtener_sesion():
    """Dependencia de FastAPI."""
    with SesionLocal() as sesion:
        yield sesion


def crear_tablas(eng=None) -> None:
    from . import modelos  # noqa: F401  (registra las tablas)
    Base.metadata.create_all(eng or engine)

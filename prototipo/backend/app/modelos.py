"""Tablas del modelo de datos (Figura 3.27 / Tabla 3.9 del documento).

En el prototipo se usan repositorio, analisis, elemento, relacion, evidencia y
evaluacion. usuario, rol, usuario_rol y auditoria se crean para dejar el
esquema completo, pero su lógica llega en los Sprints 1 y 4.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def ahora() -> datetime:
    return datetime.now(timezone.utc)


# --- Seguridad (Sprint 1 / Sprint 4) -----------------------------------------

class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(primary_key=True)
    correo: Mapped[str] = mapped_column(String(255), unique=True)
    hash_contrasena: Mapped[str] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(default=True)


class Rol(Base):
    __tablename__ = "rol"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), unique=True)  # Administrador, Desarrollador, Lector


class UsuarioRol(Base):
    __tablename__ = "usuario_rol"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    rol_id: Mapped[int] = mapped_column(ForeignKey("rol.id", ondelete="CASCADE"), primary_key=True)


class Auditoria(Base):
    """Solo inserción (RF-26)."""
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    accion: Mapped[str] = mapped_column(String(100))
    recurso: Mapped[str | None] = mapped_column(String(255))
    resultado: Mapped[str] = mapped_column(String(50))


# --- Núcleo del prototipo ------------------------------------------------------

class Repositorio(Base):
    __tablename__ = "repositorio"
    id: Mapped[int] = mapped_column(primary_key=True)
    propietario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    nombre: Mapped[str] = mapped_column(String(200))
    origen: Mapped[str] = mapped_column(String(20))          # "git" | "local" (| "zip" en Sprint 1)
    url: Mapped[str] = mapped_column(String(500))            # URL https o ruta bajo DATOS_DIR
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)

    analisis: Mapped[list["Analisis"]] = relationship(back_populates="repositorio",
                                                      cascade="all, delete-orphan")


class Analisis(Base):
    __tablename__ = "analisis"
    id: Mapped[int] = mapped_column(primary_key=True)
    repositorio_id: Mapped[int] = mapped_column(ForeignKey("repositorio.id", ondelete="CASCADE"))
    referencia: Mapped[str | None] = mapped_column(String(200))   # rama, tag o commit pedido
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(String(20), default="En cola")  # En cola|En curso|Completado|Fallido
    etapa: Mapped[str | None] = mapped_column(String(100))
    motivo_error: Mapped[str | None] = mapped_column(Text)
    eventos: Mapped[list] = mapped_column(JSON, default=list)     # [{fecha, etapa, mensaje}]
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    finalizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duracion_s: Mapped[float | None] = mapped_column(Float)

    repositorio: Mapped[Repositorio] = relationship(back_populates="analisis")
    elementos: Mapped[list["Elemento"]] = relationship(cascade="all, delete-orphan",
                                                      back_populates="analisis")


class Elemento(Base):
    __tablename__ = "elemento"
    id: Mapped[int] = mapped_column(primary_key=True)
    analisis_id: Mapped[int] = mapped_column(ForeignKey("analisis.id", ondelete="CASCADE"), index=True)
    padre_id: Mapped[int | None] = mapped_column(ForeignKey("elemento.id", ondelete="CASCADE"))
    clave: Mapped[str] = mapped_column(String(300))   # nombre normalizado (para comparar análisis)
    nombre: Mapped[str] = mapped_column(String(300))
    tipo: Mapped[str] = mapped_column(String(30))
    nivel_c4: Mapped[int] = mapped_column(Integer)
    tecnologia: Mapped[str | None] = mapped_column(String(100))
    atributos: Mapped[dict] = mapped_column(JSON, default=dict)

    analisis: Mapped[Analisis] = relationship(back_populates="elementos")
    evidencias: Mapped[list["Evidencia"]] = relationship(cascade="all, delete-orphan",
                                                         foreign_keys="Evidencia.elemento_id")


class Relacion(Base):
    __tablename__ = "relacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    analisis_id: Mapped[int] = mapped_column(ForeignKey("analisis.id", ondelete="CASCADE"), index=True)
    origen_id: Mapped[int] = mapped_column(ForeignKey("elemento.id", ondelete="CASCADE"))
    destino_id: Mapped[int] = mapped_column(ForeignKey("elemento.id", ondelete="CASCADE"))
    tipo: Mapped[str] = mapped_column(String(30))
    protocolo: Mapped[str | None] = mapped_column(String(30))
    confianza: Mapped[str] = mapped_column(String(10))   # alta | media | baja
    detalle: Mapped[str | None] = mapped_column(Text)

    evidencias: Mapped[list["Evidencia"]] = relationship(cascade="all, delete-orphan",
                                                         foreign_keys="Evidencia.relacion_id")


class Evidencia(Base):
    """Trazabilidad a archivo y líneas. No se guarda código fuente (solo la ruta)."""
    __tablename__ = "evidencia"
    __table_args__ = (
        CheckConstraint("(elemento_id IS NULL) <> (relacion_id IS NULL)",
                        name="evidencia_exactamente_un_duenio"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    elemento_id: Mapped[int | None] = mapped_column(ForeignKey("elemento.id", ondelete="CASCADE"), index=True)
    relacion_id: Mapped[int | None] = mapped_column(ForeignKey("relacion.id", ondelete="CASCADE"), index=True)
    archivo: Mapped[str] = mapped_column(String(500))
    linea_inicio: Mapped[int] = mapped_column(Integer)
    linea_fin: Mapped[int] = mapped_column(Integer)
    extractor: Mapped[str | None] = mapped_column(String(50))


class Evaluacion(Base):
    __tablename__ = "evaluacion"
    __table_args__ = (UniqueConstraint("analisis_id", "caracteristica"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    analisis_id: Mapped[int] = mapped_column(ForeignKey("analisis.id", ondelete="CASCADE"))
    caracteristica: Mapped[str] = mapped_column(String(50))   # componentes | conexiones | puntos_entrada
    vp: Mapped[int] = mapped_column(Integer)
    fp: Mapped[int] = mapped_column(Integer)
    fn: Mapped[int] = mapped_column(Integer)

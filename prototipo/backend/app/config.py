"""Configuración por variables de entorno (sin credenciales en el código, RNF-12)."""
from __future__ import annotations

import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent          # prototipo/backend

# Con Docker Compose se usa PostgreSQL; sin Docker, SQLite local para el desarrollo.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(BASE / 'prototipo.db').as_posix()}")

# Carpeta desde la que se permite registrar repositorios locales (no se sale de aquí).
DATOS_DIR = Path(os.getenv("DATOS_DIR", BASE.parent / "datos")).resolve()

# Almacén temporal: copia de trabajo que se borra al terminar el análisis.
TEMP_DIR = Path(os.getenv("TEMP_DIR", BASE / ".tmp_analisis")).resolve()

# Interfaz web estática
WEB_DIR = Path(os.getenv("WEB_DIR", BASE.parent / "web")).resolve()

# Clonación
GIT_TIMEOUT_S = int(os.getenv("GIT_TIMEOUT_S", "120"))

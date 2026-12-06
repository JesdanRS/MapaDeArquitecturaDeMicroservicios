"""Configuración común de pytest.

Las variables de entorno se fijan ANTES de importar la app: cada corrida usa
una base SQLite temporal y los mini-repositorios de tests/fixtures.
"""
import os
import tempfile
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
_tmp = Path(tempfile.mkdtemp(prefix="pruebas_prototipo_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'pruebas.db').as_posix()}"
os.environ["DATOS_DIR"] = str(FIXTURES)
os.environ["TEMP_DIR"] = str(_tmp / "almacen")


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


@pytest.fixture
def cliente():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c

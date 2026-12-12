"""
Configuración global de pytest.
Usa la base de datos PostgreSQL real del contenedor.
Cada test corre dentro de una transacción que se deshace al terminar (rollback),
por lo que los datos no persisten entre tests ni afectan la DB real.
"""
import os

import pytest

# Base descartable: si se pasa TEST_DATABASE_URL, la app y los tests usan esa
# base en vez de la de desarrollo. `app.database` lee DATABASE_URL al
# importarse, así que hay que pisarla antes de importar la app. Los tests de
# fotos (test_media.py) solo corren así. Ver tests/README.md.
_TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if _TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = _TEST_DATABASE_URL

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.main import app  # noqa: E402
from app.database import get_db
from app.models.usuario import Usuario
from app.models.enums import TipoUsuario
from app.dependencies.permissions import require_superuser, require_admin, require_editor

# ─── Conexión a PostgreSQL del contenedor ────────────────────────────────────
TEST_DB_URL = _TEST_DATABASE_URL or "postgresql://hockey_user:hockey1234@db:5432/hockey_db"

engine = create_engine(TEST_DB_URL, future=True, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)



@pytest.fixture()
def db():
    """
    Sesión simple por test. Los datos persisten en la DB
    pero los nombres únicos (uid) evitan colisiones entre corridas.
    """
    session = TestingSessionLocal()
    yield session
    session.close()


# ─── Usuarios mock ────────────────────────────────────────────────────────────

def _make_user(tipo: TipoUsuario) -> Usuario:
    user = Usuario()
    user.id_usuario = 1
    user.username = "test_user"
    user.tipo = tipo
    user.activo = True
    return user


@pytest.fixture()
def superuser():
    return _make_user(TipoUsuario.SUPERUSUARIO)


@pytest.fixture()
def admin_user():
    return _make_user(TipoUsuario.ADMIN)


@pytest.fixture()
def editor_user():
    return _make_user(TipoUsuario.EDITOR)


# ─── Clientes HTTP ────────────────────────────────────────────────────────────

def _client_with_user(user: Usuario) -> TestClient:
    app.dependency_overrides[require_superuser] = lambda: user
    app.dependency_overrides[require_admin] = lambda: user
    app.dependency_overrides[require_editor] = lambda: user
    return TestClient(app)


@pytest.fixture()
def client_superuser(superuser):
    yield _client_with_user(superuser)
    app.dependency_overrides.clear()


@pytest.fixture()
def client_admin(admin_user):
    yield _client_with_user(admin_user)
    app.dependency_overrides.clear()


@pytest.fixture()
def client_editor(editor_user):
    yield _client_with_user(editor_user)
    app.dependency_overrides.clear()


@pytest.fixture()
def client_publico():
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()

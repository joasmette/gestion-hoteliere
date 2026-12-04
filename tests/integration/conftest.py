"""Tests sur un vrai PostgreSQL. Une base temporaire est créée puis supprimée.

Activer en indiquant un serveur (l'utilisateur doit pouvoir créer des bases) :
    set HOTEL_TEST_ADMIN_URL=postgresql://postgres:motdepasse@localhost:5432/postgres
Sans cette variable, ces tests sont ignorés.
"""
import os
import uuid

import psycopg
import pytest

from outils.donnees_demo import charger
from outils.migrer import migrer

ADMIN = os.environ.get("HOTEL_TEST_ADMIN_URL")


@pytest.fixture(scope="session")
def url_base():
    if not ADMIN:
        pytest.skip("HOTEL_TEST_ADMIN_URL non défini : tests PostgreSQL ignorés")
    nom = f"hotel_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute(f"CREATE DATABASE {nom}")
    url = psycopg.conninfo.make_conninfo(ADMIN, dbname=nom)
    migrer(url)
    charger(url)
    yield url
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute(f"DROP DATABASE {nom} WITH (FORCE)")


@pytest.fixture
def sql(url_base):
    with psycopg.connect(url_base, autocommit=True) as c:
        yield c

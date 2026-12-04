"""Vérifie automatiquement les règles de dépendance entre couches."""
import ast
from pathlib import Path

HOTEL = Path(__file__).resolve().parent.parent / "hotel"
STANDARD = {"dataclasses", "datetime", "enum", "typing", "re", "copy"}


def imports(fichier: Path) -> set[str]:
    noms = set()
    for noeud in ast.walk(ast.parse(fichier.read_text("utf-8"))):
        if isinstance(noeud, ast.Import):
            noms |= {a.name for a in noeud.names}
        elif isinstance(noeud, ast.ImportFrom):
            noms.add("." * noeud.level + (noeud.module or ""))
    return noms


def test_le_domaine_ne_depend_que_de_la_bibliotheque_standard():
    for f in (HOTEL / "domaine").glob("*.py"):
        externes = {i for i in imports(f) if not i.startswith(".")}
        assert externes <= STANDARD, (f.name, externes - STANDARD)


def test_l_application_ignore_postgres_http_et_adaptateurs():
    interdits = ("psycopg", "fastapi", "mcp", "requests", "adaptateurs", "api")
    for f in (HOTEL / "application").glob("*.py"):
        assert not any(m in i for i in imports(f) for m in interdits), f.name


def test_seule_la_composition_connait_postgres():
    for f in HOTEL.rglob("*.py"):
        if f.name == "composition.py" or "adaptateurs" in f.parts:
            continue
        assert not any("psycopg" in i or "postgres" in i for i in imports(f)), f


def test_seuls_mcp_et_composition_connaissent_le_sdk_mcp():
    for f in HOTEL.rglob("*.py"):
        if f.name == "composition.py" or "mcp" in f.parts:
            continue
        assert not any(i == "mcp" or i.startswith("mcp.") for i in imports(f)), f

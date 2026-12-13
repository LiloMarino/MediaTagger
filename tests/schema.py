"""Descrição determinística do esquema de um banco SQLite, lida pelo `inspect` do SQLAlchemy."""

from typing import Any

from sqlalchemy import Engine, inspect

# A tabela do próprio Alembic não é esquema do app.
IGNORED_TABLES = {"alembic_version"}


def describe_schema(engine: Engine) -> dict[str, Any]:
    """Tabelas, colunas (tipo, nulidade, default de servidor), chave primária, índices, chaves
    estrangeiras, únicas e checks, com tudo ordenado por nome para o JSON sair igual a cada
    leitura: a posição da coluna na tabela não faz parte do esquema, as consultas usam o nome."""
    inspector = inspect(engine)
    schema: dict[str, Any] = {}
    for table in sorted(set(inspector.get_table_names()) - IGNORED_TABLES):
        primary_key = inspector.get_pk_constraint(table)
        schema[table] = {
            "columns": sorted(
                (
                    {
                        "name": column["name"],
                        "type": str(column["type"]),
                        "nullable": column["nullable"],
                        "server_default": column["default"],
                    }
                    for column in inspector.get_columns(table)
                ),
                key=lambda column: column["name"],
            ),
            "primary_key": {
                "name": primary_key["name"],
                "columns": primary_key["constrained_columns"],
            },
            "indexes": sorted(
                (
                    {
                        "name": index["name"],
                        "columns": index["column_names"],
                        "unique": bool(index["unique"]),
                    }
                    for index in inspector.get_indexes(table)
                ),
                key=lambda index: index["name"] or "",
            ),
            "foreign_keys": sorted(
                (
                    {
                        "name": key["name"],
                        "columns": key["constrained_columns"],
                        "referred_table": key["referred_table"],
                        "referred_columns": key["referred_columns"],
                        "options": key.get("options", {}),
                    }
                    for key in inspector.get_foreign_keys(table)
                ),
                key=lambda key: (key["name"] or "", key["columns"]),
            ),
            "unique_constraints": sorted(
                (
                    {"name": unique["name"], "columns": unique["column_names"]}
                    for unique in inspector.get_unique_constraints(table)
                ),
                key=lambda unique: (unique["name"] or "", unique["columns"]),
            ),
            "check_constraints": sorted(
                (
                    {"name": check["name"], "sqltext": check["sqltext"]}
                    for check in inspector.get_check_constraints(table)
                ),
                key=lambda check: (check["name"] or "", check["sqltext"]),
            ),
        }
    return schema

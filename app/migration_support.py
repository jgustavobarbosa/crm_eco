"""Ajustes usados pelo Alembic (env.py) e pelos testes de migração."""
from sqlalchemy import DateTime

from app.db import UTCDateTime


def render_item(type_, obj, autogen_context):
    # Grava UTCDateTime como DateTime(timezone=True) para a migração não depender do app.
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def compare_type(context, inspected_column, metadata_column, inspected_type, metadata_type):
    if isinstance(metadata_type, UTCDateTime):
        return not (isinstance(inspected_type, DateTime) and inspected_type.timezone) \
            if context.dialect.name == "postgresql" else False
    return None

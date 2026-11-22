"""
#############################################################################
### ORM declarative base file
###
### @file base.py
### @author WorthJob team
### @date 2026
#############################################################################

Declarative base shared by every ORM table. All tables are created in the
dedicated WorthJob schema (``DB_SCHEMA``, default ``worthjob``), never in
``public`` (ADR-015). The naming convention keeps Alembic-generated
constraint names stable across environments.
"""

# Third-party imports
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Other files imports
from src.core_specs.configuration.settings import get_settings

"""VARIABLES-----------------------------------------------------------"""
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for all WorthJob ORM models."""

    metadata = MetaData(schema=get_settings().db_schema, naming_convention=NAMING_CONVENTION)

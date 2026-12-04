"""Request-scoped PostgreSQL access and local configuration."""

import os
from pathlib import Path

from psycopg import IsolationLevel

from retailops.load import connect


def processed_directory():
    return Path(os.getenv("RETAILOPS_PROCESSED", "data/processed"))


def database():
    with connect() as connection:
        connection.read_only = True
        connection.isolation_level = IsolationLevel.REPEATABLE_READ
        connection.execute("SET LOCAL statement_timeout = '15s'")
        yield connection

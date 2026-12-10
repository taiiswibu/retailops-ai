"""Request-scoped PostgreSQL access and local configuration."""

import os
from pathlib import Path

import psycopg
from fastapi import Request
from psycopg import IsolationLevel

from retailops.load import connect


def processed_directory():
    return Path(os.getenv("RETAILOPS_PROCESSED", "data/processed"))


def database(request: Request = None):
    historical_staff = request is not None and request.url.path.startswith('/api/v1/store/staff/historical/')
    if historical_staff:
        # Staff auth uses the operating DB; these GET reports read only UCI history.
        connection = psycopg.connect(host=os.getenv('PGHOST', '127.0.0.1'),
                                     port=os.getenv('PGPORT', '55432'), dbname='retailops',
                                     user=os.getenv('PGUSER', 'retailops'), connect_timeout=5)
    else:
        connection = connect()
    with connection:
        connection.read_only = True
        connection.isolation_level = IsolationLevel.REPEATABLE_READ
        connection.execute("SET LOCAL statement_timeout = '15s'")
        yield connection

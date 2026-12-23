"""Open the database and create its tables."""
import sqlite3
from contextlib import closing
from pathlib import Path

from meddesk.config import database_path

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def connect() -> sqlite3.Connection:
    """Open the database. The caller must close the connection."""
    connection = sqlite3.connect(database_path())
    connection.row_factory = sqlite3.Row  # read columns by name
    # SQLite ignores foreign keys unless each connection turns them on.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_tables() -> None:
    """Create the tables that do not exist yet. Existing data is kept."""
    with closing(connect()) as connection:
        connection.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))

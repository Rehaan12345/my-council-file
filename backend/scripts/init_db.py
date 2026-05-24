from pathlib import Path

from app.db import get_connection

schema_path = Path(__file__).resolve().parent.parent / "schema.sql"
with get_connection() as connection, connection.cursor() as cursor:
    cursor.execute(schema_path.read_text())
print("Database initialized.")

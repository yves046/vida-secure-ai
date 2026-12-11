import json
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import inspect, text

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

from database import engine

BACKUP_DIR = BASE_DIR / "backups"
TABLES = [
    "users",
    "cameras",
    "incidents",
    "camera_health_events",
    "alerts",
    "payments",
    "leads",
]


def serialize(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


inspector = inspect(engine)
available = set(inspector.get_table_names())

if not set(TABLES).issubset(available):
    raise RuntimeError("Une ou plusieurs tables attendues sont absentes.")

backup = {
    "created_at": datetime.now().astimezone().isoformat(),
    "database": engine.url.get_backend_name(),
    "tables": {},
}

with engine.connect() as connection:
    for table in TABLES:
        result = connection.execute(text(f'SELECT * FROM "{table}"'))
        columns = list(result.keys())
        rows = [
            {
                column: serialize(value)
                for column, value in zip(columns, row)
            }
            for row in result.fetchall()
        ]
        backup["tables"][table] = {
            "columns": columns,
            "row_count": len(rows),
            "rows": rows,
        }
        print(f"{table}: {len(rows)} lignes sauvegardées")

output = BACKUP_DIR / (
    "neon_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json"
)

output.write_text(
    json.dumps(backup, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

# Vérification de lecture et des nombres de lignes
verified = json.loads(output.read_text(encoding="utf-8"))

for table in TABLES:
    expected = backup["tables"][table]["row_count"]
    actual = len(verified["tables"][table]["rows"])
    if expected != actual:
        raise RuntimeError(f"Vérification échouée pour {table}")

print("\nSAUVEGARDE JSON VÉRIFIÉE :", output)
print("TAILLE :", output.stat().st_size, "octets")

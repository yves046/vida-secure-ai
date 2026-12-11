import sqlite3
import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import Boolean, DateTime, func, select, text

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
SQLITE_FILE = BASE_DIR / "backups" / "vida_incidents_backup_20261110_185607.db"

load_dotenv(dotenv_path=ENV_FILE, override=True)

if not SQLITE_FILE.exists():
    raise SystemExit("Sauvegarde SQLite introuvable.")

from database import engine, Base
import models

TABLES = ["users", "cameras", "incidents", "alerts", "payments"]


def convert_value(value, column):
    if value is None:
        return None
    if isinstance(column.type, Boolean):
        return bool(value)
    if isinstance(column.type, DateTime):
        return datetime.fromisoformat(value) if isinstance(value, str) else value
    return value


def canonical(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec="microseconds")
    if isinstance(value, bool):
        return value
    return value


def row_hash(record, columns):
    payload = [
        [column.name, canonical(record[column.name])]
        for column in columns
    ]
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class DryRunComplete(Exception):
    pass


def migrate(dry_run=False):
    source = sqlite3.connect(
        f"file:{SQLITE_FILE}?mode=ro",
        uri=True
    )
    source.row_factory = sqlite3.Row

    try:
        with engine.begin() as target:
            expected_hashes = {}

            # Vérifier que les tables Neon sont vides
            for name in TABLES:
                table = Base.metadata.tables[name]
                count = target.execute(
                    select(func.count()).select_from(table)
                ).scalar_one()

                if count != 0:
                    raise RuntimeError(
                        f"{name} contient déjà {count} ligne(s). "
                        "Migration refusée."
                    )

            # Transfert
            for name in TABLES:
                table = Base.metadata.tables[name]
                columns = list(table.columns)

                rows = source.execute(
                    f'SELECT * FROM "{name}" ORDER BY id'
                ).fetchall()

                expected_hashes[name] = {}

                records = []
                for row in rows:
                    record = {
                        column.name: convert_value(
                            row[column.name], column
                        )
                        for column in columns
                    }
                    records.append(record)
                    expected_hashes[name][record["id"]] = row_hash(
                        record, columns
                    )

                if records:
                    target.execute(table.insert(), records)

                print(f"{name} : {len(records)} ligne(s) transférée(s).")

            # Comparaison de chaque ligne
            print("\nVÉRIFICATION DE L'INTÉGRITÉ :")

            for name in TABLES:
                table = Base.metadata.tables[name]
                columns = list(table.columns)

                rows = target.execute(
                    select(table).order_by(table.c.id)
                ).mappings().all()

                if len(rows) != len(expected_hashes[name]):
                    raise RuntimeError(
                        f"Nombre de lignes incorrect dans {name}."
                    )

                for row in rows:
                    record = dict(row)
                    expected = expected_hashes[name].get(record["id"])

                    if expected is None or row_hash(record, columns) != expected:
                        raise RuntimeError(
                            f"Différence détectée dans {name}, "
                            f"identifiant {record['id']}."
                        )

                print(f"{name} : intégrité vérifiée ({len(rows)} lignes).")

            if dry_run:
                print("\nSIMULATION : intégrité vérifiée.")
                raise DryRunComplete()

            # Synchroniser les séquences
            print("\nSYNCHRONISATION DES SÉQUENCES :")

            for name in TABLES:
                sequence = target.execute(
                    text(
                        "SELECT pg_get_serial_sequence(:table_name, 'id')"
                    ),
                    {"table_name": f"public.{name}"}
                ).scalar_one()

                if sequence is None:
                    raise RuntimeError(
                        f"Séquence introuvable pour {name}."
                    )

                max_id = target.execute(
                    select(func.max(Base.metadata.tables[name].c.id))
                ).scalar_one()

                target.execute(
                    text(
                        "SELECT setval(CAST(:sequence AS regclass), "
                        ":value, :used)"
                    ),
                    {
                        "sequence": sequence,
                        "value": max_id if max_id is not None else 1,
                        "used": max_id is not None
                    }
                )

                print(f"{name} : séquence synchronisée.")

            print("\nTOUS LES CONTRÔLES SONT VALIDÉS.")

        print("\nTRANSACTION VALIDÉE.")
        print("MIGRATION TERMINÉE AVEC SUCCÈS.")

    finally:
        source.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        migrate(dry_run=args.dry_run)
    except DryRunComplete:
        print("SIMULATION TERMINÉE : transaction annulée.")
    except Exception as error:
        print("\\nMIGRATION ANNULÉE.")
        print("Type d'erreur :", type(error).__name__)
        print("Détails :", str(error).splitlines()[0])
        raise SystemExit(1)

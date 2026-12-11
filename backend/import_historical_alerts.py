import argparse
import csv
from pathlib import Path
from collections import Counter
from datetime import datetime

from sqlalchemy import select, func, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from main import engine
import models


SOURCE_DB = "app.db"
CSV_FILE = Path("/tmp/vida_historical_alerts_preview.csv")
VIDEO_ROOT = (Path.cwd() / "videos").resolve()

USER_MAPPING = {1: 3, 2: 1}

EXPECTED_STATUSES = Counter({
    "FIRST_FRAME_OK": 1739,
    "NO_REFERENCE": 1,
    "NO_VIDEO_STREAM": 22,
    "UNVERIFIED_CONTENT": 3,
})

EXPECTED_OWNERS = Counter({
    3: 1709,
    1: 56,
})

EXPECTED_TOTAL = 1765
TABLE = models.HistoricalAlert.__table__


def parse_timestamp(value):
    if not value:
        return None

    parsed = datetime.fromisoformat(value)

    if parsed.tzinfo is not None:
        raise RuntimeError(
            "Une date possède un fuseau horaire inattendu : "
            "vérification nécessaire avant import."
        )

    return parsed


def load_and_validate_csv():
    if not CSV_FILE.is_file():
        raise RuntimeError(f"Rapport introuvable : {CSV_FILE}")

    records = []
    statuses = Counter()
    owners = Counter()
    unique_paths = set()
    source_ids = set()

    with CSV_FILE.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)

        required = {
            "source_db", "source_alert_id", "user_id",
            "source_user_id", "message", "message_is_null",
            "source_video_url", "source_video_url_is_null",
            "stored_video_path", "video_status", "timestamp",
        }

        if not required.issubset(set(reader.fieldnames or [])):
            raise RuntimeError("Le CSV ne possède pas toutes les colonnes requises.")

        for row in reader:
            if row["source_db"] != SOURCE_DB:
                raise RuntimeError("Source inattendue dans le rapport.")

            source_id = int(row["source_alert_id"])

            if source_id in source_ids:
                raise RuntimeError(f"Identifiant source en double : {source_id}")

            source_ids.add(source_id)

            source_user_id = int(row["source_user_id"])
            target_user_id = int(row["user_id"])

            if USER_MAPPING.get(source_user_id) != target_user_id:
                raise RuntimeError(
                    f"Correspondance utilisateur invalide pour l'alerte {source_id}"
                )

            if row["message_is_null"] not in {"true", "false"}:
                raise RuntimeError(f"Indicateur message invalide : {source_id}")

            if row["source_video_url_is_null"] not in {"true", "false"}:
                raise RuntimeError(f"Indicateur URL invalide : {source_id}")

            status = row["video_status"]
            stored_path = row["stored_video_path"].strip()

            if status == "FIRST_FRAME_OK":
                relative = Path(stored_path)

                if (
                    len(relative.parts) != 2
                    or relative.parts[0] != "videos"
                    or relative.name != relative.parts[1]
                ):
                    raise RuntimeError(f"Chemin vidéo interdit : {source_id}")

                absolute = (Path.cwd() / relative).resolve()

                if (
                    not absolute.is_relative_to(VIDEO_ROOT)
                    or not absolute.is_file()
                    or absolute.stat().st_size <= 1024
                ):
                    raise RuntimeError(f"Fichier vidéo invalide : {source_id}")

                unique_paths.add(stored_path)

            elif stored_path:
                raise RuntimeError(
                    f"Une vidéo non validée possède un chemin : {source_id}"
                )

            message = (
                None if row["message_is_null"] == "true"
                else row["message"]
            )

            source_video_url = (
                None if row["source_video_url_is_null"] == "true"
                else row["source_video_url"]
            )

            record = {
                "source_db": SOURCE_DB,
                "source_alert_id": source_id,
                "user_id": target_user_id,
                "source_user_id": source_user_id,
                "message": message,
                "source_video_url": source_video_url,
                "stored_video_path": stored_path or None,
                "video_status": status,
                "timestamp": parse_timestamp(row["timestamp"]),
            }

            records.append(record)
            statuses[status] += 1
            owners[target_user_id] += 1

    if len(records) != EXPECTED_TOTAL:
        raise RuntimeError(f"Nombre inattendu : {len(records)}")

    if statuses != EXPECTED_STATUSES:
        raise RuntimeError(f"Répartition vidéo incorrecte : {statuses}")

    if owners != EXPECTED_OWNERS:
        raise RuntimeError(f"Répartition utilisateurs incorrecte : {owners}")

    return records, statuses, owners, unique_paths


def check_neon(conn):
    if engine.dialect.name != "postgresql":
        raise RuntimeError("La connexion n'est pas PostgreSQL.")

    host = engine.url.host or ""

    if "neon.tech" not in host:
        raise RuntimeError("La connexion ne pointe pas vers l'hôte Neon attendu.")

    revision = conn.execute(
        text("SELECT version_num FROM alembic_version")
    ).scalar_one_or_none()

    if revision != "04a4ac8f130a":
        raise RuntimeError(f"Révision Alembic inattendue : {revision}")

    archive_count = conn.execute(
        select(func.count()).select_from(TABLE)
    ).scalar_one()

    if archive_count != 0:
        raise RuntimeError(
            f"La table historique contient déjà {archive_count} lignes. "
            "Import interrompu."
        )

    existing_users = set(
        conn.execute(
            select(models.User.id).where(
                models.User.id.in_([1, 3])
            )
        ).scalars()
    )

    if existing_users != {1, 3}:
        raise RuntimeError("Les utilisateurs cibles ne correspondent pas.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Exécuter réellement l'import dans Neon."
    )
    args = parser.parse_args()

    records, statuses, owners, unique_paths = load_and_validate_csv()

    print("===== RAPPORT CONTRÔLÉ =====")
    print("Alertes :", len(records))
    print("Utilisateurs :", dict(owners))
    print("Statuts vidéo :", dict(statuses))
    print("Fichiers distincts :", len(unique_paths))

    if len(unique_paths) != 1734:
        raise RuntimeError("Nombre de fichiers distincts inattendu.")

    if not args.apply:
        with engine.connect() as conn:
            check_neon(conn)

        print("\nPRÉPARATION VALIDÉE.")
        print("AUCUNE DONNÉE NEON MODIFIÉE.")
        print("Pour lancer l'import transactionnel :")
        print("python import_historical_alerts.py --apply")
        return

    inserted = 0

    with engine.begin() as conn:
        check_neon(conn)

        for start in range(0, len(records), 250):
            batch = records[start:start + 250]

            statement = (
                pg_insert(TABLE)
                .values(batch)
                .on_conflict_do_nothing(
                    index_elements=[
                        TABLE.c.source_db,
                        TABLE.c.source_alert_id,
                    ]
                )
                .returning(TABLE.c.id)
            )

            inserted += len(conn.execute(statement).fetchall())

        total = conn.execute(
            select(func.count()).select_from(TABLE)
        ).scalar_one()

        actual_owners = Counter(dict(
            conn.execute(
                select(TABLE.c.user_id, func.count())
                .group_by(TABLE.c.user_id)
            ).all()
        ))

        actual_statuses = Counter(dict(
            conn.execute(
                select(TABLE.c.video_status, func.count())
                .group_by(TABLE.c.video_status)
            ).all()
        ))

        if inserted != EXPECTED_TOTAL:
            raise RuntimeError(
                f"Nombre inséré inattendu : {inserted}. Annulation."
            )

        if total != EXPECTED_TOTAL:
            raise RuntimeError(
                f"Nombre final inattendu : {total}. Annulation."
            )

        if actual_owners != EXPECTED_OWNERS:
            raise RuntimeError("Répartition finale des utilisateurs incorrecte.")

        if actual_statuses != EXPECTED_STATUSES:
            raise RuntimeError("Répartition finale des vidéos incorrecte.")

    print("\n===== IMPORT TERMINÉ =====")
    print("Nouvelles archives insérées :", inserted)
    print("Total dans historical_alerts :", total)
    print("Utilisateurs :", dict(actual_owners))
    print("Statuts vidéo :", dict(actual_statuses))
    print("Transaction validée.")


if __name__ == "__main__":
    main()

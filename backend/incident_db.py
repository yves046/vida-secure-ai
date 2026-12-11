from sqlalchemy import func
from datetime import datetime, timedelta

from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from database import SessionLocal, engine
import models


def init_incident_db():
    """
    Compatibilité historique :
    vérifie la version du schéma sans créer ni modifier de tables.
    """
    config_path = Path(__file__).resolve().parent / "alembic.ini"

    if not config_path.is_file():
        raise RuntimeError("Configuration Alembic introuvable.")

    config = AlembicConfig(str(config_path))
    script = ScriptDirectory.from_config(config)
    expected_heads = set(script.get_heads())

    if not expected_heads:
        raise RuntimeError("Aucune migration Alembic disponible.")

    with engine.connect() as connection:
        current_heads = set(
            MigrationContext.configure(connection).get_current_heads()
        )

    if current_heads != expected_heads:
        raise RuntimeError(
            "SCHÉMA VIDA NON À JOUR. "
            f"Version actuelle : {sorted(current_heads)}. "
            f"Version attendue : {sorted(expected_heads)}. "
            "Une migration contrôlée est nécessaire."
        )

    print("Base de données VIDA vérifiée par Alembic.")

def save_incident(
    user_id,
    camera_id,
    incident_id,
    timestamp,
    client_name,
    site_name,
    zone_name,
    alert_level,
    persons_count,
    intrusion_duration,
    pdf_path,
    image_path,
    video_path
):
    db = SessionLocal()

    try:
        incident = models.Incident(
            user_id=user_id,
            camera_id=camera_id,
            incident_id=incident_id,
            timestamp=timestamp,
            client_name=client_name,
            site_name=site_name,
            zone_name=zone_name,
            alert_level=alert_level,
            persons_count=persons_count,
            intrusion_duration=intrusion_duration,
            pdf_path=pdf_path,
            image_path=image_path,
            video_path=video_path,
            status="OPEN",
            start_time=timestamp,
            last_seen=timestamp,
            images_count=1,
            videos_count=1
        )

        db.add(incident)
        db.commit()

        print("Incident enregistré avec SQLAlchemy.")
        return incident.id

    except Exception as e:
        db.rollback()
        print("ERREUR SQLALCHEMY :", e)
        raise

    finally:
        db.close()


def find_open_incident(user_id, camera_id, zone_name):
    db = SessionLocal()

    try:
        incident = (
            db.query(models.Incident.id)
            .filter(
                models.Incident.user_id == user_id,
                models.Incident.camera_id == camera_id,
                models.Incident.zone_name == zone_name,
                models.Incident.status == "OPEN"
            )
            .first()
        )

        return incident

    finally:
        db.close()


def update_last_detection(incident_id):
    db = SessionLocal()

    try:
        now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        db.query(models.Incident).filter(
            models.Incident.id == incident_id
        ).update(
            {"last_seen": now},
            synchronize_session=False
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def close_old_incidents():
    db = SessionLocal()

    try:
        now = datetime.utcnow()
        cutoff = now - timedelta(minutes=2)

        now_string = now.strftime("%Y-%m-%d %H:%M:%S")
        cutoff_string = cutoff.strftime("%Y-%m-%d %H:%M:%S")

        count = (
            db.query(models.Incident)
            .filter(
                models.Incident.status == "OPEN",
                func.replace(
                    models.Incident.last_seen,
                    "T",
                    " "
                ) <= cutoff_string
                )
                .update(
                {
                    "status": "CLOSED",
                    "end_time": now_string
                },
                synchronize_session=False
            )
        )

        db.commit()
        print("Incidents fermés :", count)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

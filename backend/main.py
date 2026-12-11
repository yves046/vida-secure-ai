import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=False)

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import StreamingResponse, FileResponse, Response
from fastapi.middleware.cors import CORSMiddleware

from database import engine, SessionLocal

import numpy as np
from incident_db import close_old_incidents

import time
import models
import threading

from zones import load_camera_zones, zone_to_points
from deps import get_current_user, require_paid, require_client_paid, get_db

from routers.cameras import router as cameras_router
from routers.auth import router as auth_router
from routers.dashboard import router as dashboard_router
from routers.payments_saspay import router as saspay_router
from routers.leads import router as leads_router
from routers.edge import router as edge_router
from routers.schedules import router as schedules_router

from services.alert_service import create_alert
from sqlalchemy.orm import Session
from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from services.storage_service import get_storage_path
from services.camera_notification_service import process_pending_camera_notifications
from services.camera_health_service import update_camera_status

import uuid
from pathlib import Path




def verify_database_revision():
    """Vérifie que la base est positionnée sur la dernière migration VIDA."""
    config_path = os.path.join(BASE_DIR, "alembic.ini")

    if not os.path.isfile(config_path):
        raise RuntimeError("Configuration Alembic introuvable.")

    config = AlembicConfig(config_path)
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
            "Exécuter alembic upgrade head avant de démarrer VIDA."
        )

    print(
        "ALEMBIC : schéma vérifié :",
        ", ".join(sorted(current_heads))
    )

def _incident_camera_belongs_to_user(db, incident, user_id):
    if incident.camera_id is None:
        return True

    return (
        db.query(models.Camera.id)
        .filter(
            models.Camera.id == incident.camera_id,
            models.Camera.user_id == user_id
        )
        .first()
        is not None
    )


def _get_safe_media_path(category, filename):
    safe_filename = os.path.basename(filename)

    if not safe_filename or safe_filename in {".", ".."}:
        raise HTTPException(status_code=404, detail="Fichier introuvable")

    filepath = get_storage_path(category, safe_filename)
    allowed_directory = os.path.realpath(os.path.dirname(filepath))
    resolved_filepath = os.path.realpath(filepath)

    try:
        if os.path.commonpath([allowed_directory, resolved_filepath]) != allowed_directory:
            raise HTTPException(status_code=404, detail="Fichier introuvable")
    except ValueError:
        raise HTTPException(status_code=404, detail="Fichier introuvable")

    if not os.path.isfile(resolved_filepath):
        raise HTTPException(status_code=404, detail="Fichier introuvable")

    return resolved_filepath





BASE_DIR = os.path.dirname(os.path.abspath(__file__))


app = FastAPI()

app.include_router(cameras_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(saspay_router)
app.include_router(schedules_router)
app.include_router(leads_router)
app.include_router(edge_router)



# ==========================================
# File d'attente des incidents
# ==========================================

import cv2

# DIAGNOSTIC TEMPORAIRE H264
if os.getenv("VIDA_H264_DIAGNOSTIC") == "1":
    import h264_diagnostic

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"

def generate_frames(camera_id):
    import intrusion
    state = intrusion.get_camera_state(camera_id)
    frame_lock = state["frame_lock"]

    zones = []
    last_zones_reload = 0
    ZONES_RELOAD_INTERVAL = 2

    while True:
        now = time.time()

        if now - last_zones_reload >= ZONES_RELOAD_INTERVAL:
            zones = load_camera_zones(camera_id)
            last_zones_reload = now

        with frame_lock:
            if state["latest_frame"] is None:
                frame = None
            else:
                frame = state["latest_frame"].copy()

        if frame is None:
            time.sleep(0.01)
            continue

        for zone in zones:
            points = zone_to_points(
                zone,
                frame.shape[1],
                frame.shape[0]
            )

            if len(points) < 3:
                continue

            pts = np.array(points, dtype=np.int32).reshape((-1, 1, 2))

            cv2.polylines(
                frame,
                [pts],
                True,
                (0, 0, 255),
                2
            )

            cv2.putText(
                frame,
                zone.get("name", "Zone interdite"),
                tuple(pts[0][0]),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2
            )

        ok, buffer = cv2.imencode(".jpg", frame)

        if not ok:
            continue

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + buffer.tobytes()
            + b"\r\n"
        )


@app.get("/video_feed/{camera_id}")
def video_feed(
    camera_id: int,
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):
    if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
        raise HTTPException(
            status_code=503,
            detail="Flux vidéo local indisponible en mode CLOUD."
        )
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if camera is None:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable"
        )

    if not camera.is_enabled:
        raise HTTPException(
            status_code=403,
            detail="Cette caméra est désactivée"
        )

    return StreamingResponse(
        generate_frames(camera_id),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@app.get("/camera_frame/{camera_id}")
def get_camera_frame(
    camera_id: int,
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):
    if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
        raise HTTPException(
            status_code=503,
            detail="Capture vidéo locale indisponible en mode CLOUD."
        )
    import intrusion
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if camera is None:
        raise HTTPException(status_code=404, detail="Caméra introuvable.")

    if not camera.is_enabled:
        raise HTTPException(status_code=403, detail="Caméra désactivée.")

    state = intrusion.get_camera_state(camera_id)

    with state["frame_lock"]:
        frame = (
            state["latest_frame"].copy()
            if state["latest_frame"] is not None
            else None
        )

    if frame is None:
        raise HTTPException(status_code=503, detail="Image caméra indisponible.")

    ok, buffer = cv2.imencode(".jpg", frame)

    if not ok:
        raise HTTPException(status_code=500, detail="Impossible de produire l'image.")

    return Response(
        content=buffer.tobytes(),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"}
    )


@app.get("/")
def home():
    return {"message": "VIDA Secure AI Backend Online"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        'http://localhost:5173',
        'http://localhost:5174',
        'http://localhost:5175',
        'http://127.0.0.1:5173',
        'http://127.0.0.1:5174',
        'http://127.0.0.1:5175',
        'http://localhost:8501',
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/historical-alerts")
def get_historical_alerts(
    limit: int = 100,
    offset: int = 0,
    current_user: models.User = Depends(require_client_paid)
):
    """Retourne les archives du client connecté."""

    if limit < 1 or limit > 500 or offset < 0:
        raise HTTPException(
            status_code=422,
            detail="Paramètres de pagination invalides."
        )

    db = SessionLocal()

    try:
        query = db.query(models.HistoricalAlert).filter(
            models.HistoricalAlert.user_id == current_user.id
        )

        total = query.count()

        rows = (
            query
            .order_by(
                models.HistoricalAlert.timestamp.desc(),
                models.HistoricalAlert.id.desc()
            )
            .offset(offset)
            .limit(limit)
            .all()
        )

        return {
            "items": [
                {
                    "id": row.id,
                    "source_db": row.source_db,
                    "source_alert_id": row.source_alert_id,
                    "message": row.message,
                    "timestamp": row.timestamp,
                    "video_status": row.video_status,
                    "video": (
                        f"/secure-alert-video/{row.id}"
                        if (
                            row.video_status == "FIRST_FRAME_OK"
                            and row.stored_video_path
                        )
                        else None
                    )
                }
                for row in rows
            ],
            "total": total,
            "limit": limit,
            "offset": offset
        }

    finally:
        db.close()


@app.get("/secure-alert-video/{alert_id}")
def get_historical_alert_video(
    alert_id: int,
    current_user: models.User = Depends(require_client_paid)
):
    """Sert uniquement une vidéo historique vérifiée et autorisée."""

    db = SessionLocal()

    try:
        alert = (
            db.query(models.HistoricalAlert)
            .filter(
                models.HistoricalAlert.id == alert_id,
                models.HistoricalAlert.user_id == current_user.id
            )
            .first()
        )

        if (
            alert is None
            or alert.video_status != "FIRST_FRAME_OK"
            or not alert.stored_video_path
        ):
            raise HTTPException(
                status_code=404,
                detail="Vidéo historique introuvable."
            )

        stored_path = str(alert.stored_video_path).strip().replace("\\", "/")

    finally:
        db.close()

    parts = stored_path.split("/")

    # Autorise uniquement un nom de fichier ou videos/nom_de_fichier.mp4.
    if len(parts) == 1:
        filename = parts[0]
    elif len(parts) == 2 and parts[0] == "videos":
        filename = parts[1]
    else:
        raise HTTPException(
            status_code=404,
            detail="Vidéo historique introuvable."
        )

    if (
        not filename
        or filename in {".", ".."}
        or ":" in filename
        or not filename.lower().endswith(".mp4")
    ):
        raise HTTPException(
            status_code=404,
            detail="Vidéo historique introuvable."
        )

    filepath = _get_safe_media_path("videos", filename)

    return FileResponse(
        filepath,
        media_type="video/mp4",
        filename=filename
    )


@app.get("/secure-video/{filename}")
def get_video(
    filename: str,
    current_user: models.User = Depends(require_client_paid)
):
    safe_filename = os.path.basename(filename)

    db = SessionLocal()

    try:
        incident = (
            db.query(models.Incident)
            .filter(
                models.Incident.user_id == current_user.id,
                models.Incident.video_path.in_([
                    safe_filename,
                    os.path.join("videos", safe_filename)
                ])
            )
            .first()
        )
        camera_owned = (
            incident is not None
            and _incident_camera_belongs_to_user(db, incident, current_user.id)
        )
    finally:
        db.close()

    if incident is None or not camera_owned:
        raise HTTPException(
            status_code=404,
            detail="Vidéo introuvable"
        )

    filepath = _get_safe_media_path("videos", safe_filename)

    return FileResponse(
        filepath,
        media_type="video/mp4",
        filename=safe_filename
    )


@app.get("/secure-image/{filename}")
def get_image(
    filename: str,
    current_user: models.User = Depends(require_client_paid)
):
    safe_filename = os.path.basename(filename)
    db = SessionLocal()

    try:
        incident = (
            db.query(models.Incident)
            .filter(
                models.Incident.user_id == current_user.id,
                models.Incident.image_path.in_([
                    safe_filename,
                    os.path.join("incidents", safe_filename)
                ])
            )
            .first()
        )
        camera_owned = (
            incident is not None
            and _incident_camera_belongs_to_user(db, incident, current_user.id)
        )
    finally:
        db.close()

    if incident is None or not camera_owned:
        raise HTTPException(
            status_code=404,
            detail="Image introuvable"
        )


    filepath = _get_safe_media_path("images", safe_filename)

    return FileResponse(
        filepath,
        media_type="image/jpeg",
        filename=safe_filename
    )


@app.get("/secure-pdf/{filename}")
def get_pdf(
    filename: str,
    current_user: models.User = Depends(require_client_paid)
):
    safe_filename = os.path.basename(filename)
    db = SessionLocal()

    try:
        incident = (
            db.query(models.Incident)
            .filter(
                models.Incident.user_id == current_user.id,
                models.Incident.pdf_path == safe_filename
            )
            .first()
        )
        camera_owned = (
            incident is not None
            and _incident_camera_belongs_to_user(db, incident, current_user.id)
        )
    finally:
        db.close()

    if incident is None or not camera_owned:
        raise HTTPException(
            status_code=404,
            detail="PDF introuvable"
        )


    filepath = _get_safe_media_path("reports", safe_filename)

    return FileResponse(
        filepath,
        media_type="application/pdf",
        filename=safe_filename
    )


maintenance_stop_event = threading.Event()
maintenance_thread = None


def check_stale_edge_agents(timeout_seconds=90):
    """
    Détecte les agents EDGE sans heartbeat récent.
    Utilise des mises à jour conditionnelles compatibles SQLite et PostgreSQL.
    Réessaie également les caméras des agents déjà hors ligne.
    """
    from datetime import datetime, timedelta

    cutoff = datetime.utcnow() - timedelta(seconds=timeout_seconds)

    db = SessionLocal()
    try:
        candidate_agent_ids = [
            agent_id
            for (agent_id,) in (
                db.query(models.EdgeAgent.id)
                .filter(
                    models.EdgeAgent.status.in_(("ONLINE", "OFFLINE")),
                    models.EdgeAgent.revoked_at.is_(None),
                    models.EdgeAgent.last_seen_at.isnot(None),
                    models.EdgeAgent.last_seen_at < cutoff,
                )
                .all()
            )
        ]
    finally:
        db.close()

    transitioned_agent_ids = []
    processed_camera_ids = []

    for agent_id in candidate_agent_ids:
        db = SessionLocal()

        try:
            updated = (
                db.query(models.EdgeAgent)
                .filter(
                    models.EdgeAgent.id == agent_id,
                    models.EdgeAgent.status == "ONLINE",
                    models.EdgeAgent.revoked_at.is_(None),
                    models.EdgeAgent.last_seen_at.isnot(None),
                    models.EdgeAgent.last_seen_at < cutoff,
                )
                .update(
                    {"status": "OFFLINE"},
                    synchronize_session=False,
                )
            )

            transitioned = updated == 1

            if not transitioned:
                updated = (
                    db.query(models.EdgeAgent)
                    .filter(
                        models.EdgeAgent.id == agent_id,
                        models.EdgeAgent.status == "OFFLINE",
                        models.EdgeAgent.revoked_at.is_(None),
                        models.EdgeAgent.last_seen_at.isnot(None),
                        models.EdgeAgent.last_seen_at < cutoff,
                    )
                    .update(
                        {"status": "OFFLINE"},
                        synchronize_session=False,
                    )
                )

            if updated != 1:
                db.rollback()
                continue

            camera_ids = [
                camera_id
                for (camera_id,) in (
                    db.query(models.EdgeAgentCamera.camera_id)
                    .join(
                        models.Camera,
                        models.Camera.id == models.EdgeAgentCamera.camera_id,
                    )
                    .filter(
                        models.EdgeAgentCamera.agent_id == agent_id,
                        models.Camera.is_enabled.is_(True),
                    )
                    .all()
                )
            ]

            for camera_id in camera_ids:
                camera_updated = update_camera_status(
                    camera_id,
                    "OFFLINE",
                    db=db,
                )

                if not camera_updated:
                    raise RuntimeError(
                        f"Échec de mise à jour de la caméra {camera_id}"
                    )

            db.commit()

            if transitioned:
                transitioned_agent_ids.append(agent_id)

            processed_camera_ids.extend(camera_ids)

        except Exception as exc:
            db.rollback()
            print(
                f"EDGE : échec du traitement de l'agent "
                f"{agent_id} : {exc}. Nouvelle tentative ultérieure."
            )

        finally:
            db.close()

    if transitioned_agent_ids:
        print(
            f"EDGE : {len(transitioned_agent_ids)} agent(s) "
            "passé(s) hors ligne."
        )

    if processed_camera_ids:
        print(
            f"EDGE : {len(processed_camera_ids)} caméra(s) "
            "traitée(s) hors ligne."
        )

    return len(transitioned_agent_ids)


def incident_maintenance():
    while not maintenance_stop_event.is_set():
        try:
            print("Vérification des incidents...")
            close_old_incidents()
            if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
                print("Vérification de la disponibilité des agents EDGE...")
                check_stale_edge_agents()
            print("Traitement des notifications santé caméra...")
            process_pending_camera_notifications()
        except Exception as error:
            print(
                "ERREUR MAINTENANCE INCIDENTS :",
                type(error).__name__,
                str(error)
            )
        maintenance_stop_event.wait(30)


def start_incident_maintenance():
    global maintenance_thread

    if maintenance_thread is not None and maintenance_thread.is_alive():
        print("Maintenance des incidents déjà démarrée")
        return False

    maintenance_stop_event.clear()
    maintenance_thread = threading.Thread(
        target=incident_maintenance,
        name="vida-incident-maintenance",
        daemon=True,
    )
    maintenance_thread.start()
    print("Maintenance des incidents démarrée")
    return True


@app.on_event("startup")
def start_camera():
    vida_mode = os.getenv("VIDA_MODE", "LOCAL").upper()
    print(f"MODE VIDA : {vida_mode}")

    if vida_mode not in ("LOCAL", "CLOUD"):
        raise ValueError(f"VIDA_MODE invalide : {vida_mode}")

    verify_database_revision()

    if vida_mode == "CLOUD":
        start_incident_maintenance()
        print("Mode CLOUD : maintenance centrale activée.")
        print("Mode CLOUD : surveillance locale désactivée.")
        return

    start_incident_maintenance()
    print("Mode LOCAL : maintenance des incidents activée.")

    import intrusion
    import surveillance_scheduler
    from intrusion import start_detection

    db = SessionLocal()

    try:
        cameras = (
            db.query(models.Camera)
            .filter(models.Camera.is_enabled.is_(True))
            .all()
        )

        for camera in cameras:
            try:
                state = intrusion.get_camera_state(camera.id)

                with intrusion.camera_states_lock:
                    state["ai_enabled"] = False

                desired_state = surveillance_scheduler.get_camera_ai_enabled(
                    db,
                    camera
                )

                with intrusion.camera_states_lock:
                    state["ai_enabled"] = desired_state

                print(
                    f"CAMÉRA {camera.id} : "
                    f"détection IA initiale = {desired_state}"
                )

            except Exception:
                print(
                    f"ERREUR INITIALISATION IA CAMÉRA {camera.id} : "
                    "détection désactivée par précaution."
                )

                with intrusion.camera_states_lock:
                    state = intrusion.camera_states.get(camera.id)
                    if state is not None:
                        state["ai_enabled"] = False

    finally:
        db.close()

    print("=" * 50)
    print(f"CAMÉRAS TROUVÉES : {len(cameras)}")
    print("=" * 50)

    for camera in cameras:
        print(f"Lancement : {camera.name}")

        thread = threading.Thread(
            target=start_detection,
            args=(
                camera.rtsp_url,
                camera.user_id,
                camera.id,
                create_alert
            )
        )

        thread.daemon = True
        thread.start()

    print("=" * 50)
    print("SURVEILLANCE DÉMARRÉE")
    print("=" * 50)

    scheduler_started = surveillance_scheduler.start_scheduler()
    print(f"Planificateur horaire démarré : {scheduler_started}")



@app.on_event("shutdown")
def stop_camera_scheduler():
    vida_mode = os.getenv("VIDA_MODE", "LOCAL").upper()

    if vida_mode == "LOCAL":
        import surveillance_scheduler
        stopped = surveillance_scheduler.stop_scheduler(timeout=15)
        print(f"Arrêt du planificateur horaire : {stopped}")

    maintenance_stop_event.set()
    if maintenance_thread is not None and maintenance_thread.is_alive():
        maintenance_thread.join(timeout=10)
        print(
            "Arrêt du worker de maintenance :",
            not maintenance_thread.is_alive()
        )

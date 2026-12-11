import os

from fastapi import APIRouter, Depends
from sqlalchemy import or_

import models

from database import SessionLocal

from deps import require_client, require_client_paid


router = APIRouter(
    tags=["Dashboard"]
)


@router.get("/dashboard")
def dashboard(
    user: models.User = Depends(require_client)
):
    print("========== USER CONNECTÉ ==========")
    print("ID :", user.id)
    print("EMAIL :", user.email)
    print("PAID :", user.paid)
    print("===================================")

    return {
        "message": "Bienvenue !",
        "email": user.email
    }


@router.get("/stats")
def get_stats(
    user: models.User = Depends(require_client_paid)
):
    db = SessionLocal()

    try:
        total_alerts = (
            db.query(models.Incident)
            .filter(
                models.Incident.user_id == user.id,
                or_(
                    models.Incident.camera_id.is_(None),
                    models.Incident.camera_id.in_(
                        db.query(models.Camera.id).filter(
                            models.Camera.user_id == user.id
                        )
                    )
                )
            )
            .count()
        )

        total_cameras = (
            db.query(models.Camera)
            .filter(models.Camera.user_id == user.id)
            .count()
        )

        online_cameras = (
            db.query(models.Camera)
            .filter(
                models.Camera.user_id == user.id,
                models.Camera.is_enabled == True,
                models.Camera.status == "ACTIVE"
            )
            .count()
        )

        offline_cameras = total_cameras - online_cameras

        return {
            "cameras": total_cameras,
            "alerts": total_alerts,
            "status": "ACTIVE",
            "paid": user.paid,
            "online_cameras": online_cameras,
            "offline_cameras": offline_cameras
        }

    finally:
        db.close()


@router.get("/alerts")
def get_alerts(
    current_user: models.User = Depends(require_client_paid)
):
    db = SessionLocal()

    try:
        incidents = (
            db.query(models.Incident)
            .filter(
                models.Incident.user_id == current_user.id,
                or_(
                    models.Incident.camera_id.is_(None),
                    models.Incident.camera_id.in_(
                        db.query(models.Camera.id).filter(
                            models.Camera.user_id == current_user.id
                        )
                    )
                )
            )
            .order_by(models.Incident.id.desc())
            .limit(20)
            .all()
        )

        print("ALERTS POUR USER =", current_user.id)

        return [
            {
                "id": row.incident_id,
                "type": row.alert_level,
                "zone": row.zone_name,
                "persons": row.persons_count,
                "timestamp": row.timestamp,
                "image": (
                    f"/secure-image/{os.path.basename(row.image_path)}"
                    if row.image_path
                    else None
                ),
                "video": (
                    f"/secure-video/{os.path.basename(row.video_path)}"
                    if row.video_path
                    else None
                ),
                "pdf": (
                    f"/secure-pdf/{os.path.basename(row.pdf_path)}"
                    if row.pdf_path
                    else None
                )
            }
            for row in incidents
        ]

    finally:
        db.close()


# ================= HISTORIQUE SANTÉ DES CAMÉRAS =================

@router.get("/camera-health")
def get_camera_health(
    user: models.User = Depends(require_client_paid)
):
    db = SessionLocal()
    try:
        events = (
            db.query(
                models.CameraHealthEvent,
                models.Camera.name
            )
            .join(
                models.Camera,
                models.Camera.id == models.CameraHealthEvent.camera_id
            )
            .filter(
                models.CameraHealthEvent.user_id == user.id,
                models.Camera.user_id == user.id
            )
            .order_by(
                models.CameraHealthEvent.started_at.desc()
            )
            .limit(100)
            .all()
        )

        return [
            {
                "id": event.id,
                "camera_id": event.camera_id,
                "camera_name": camera_name,
                "reason": event.reason,
                "started_at": event.started_at.isoformat(),
                "resolved_at": (
                    event.resolved_at.isoformat()
                    if event.resolved_at else None
                ),
                "duration_seconds": event.duration_seconds,
                "status": (
                    "OFFLINE" if event.resolved_at is None
                    else "RESOLVED"
                )
            }
            for event, camera_name in events
        ]
    finally:
        db.close()

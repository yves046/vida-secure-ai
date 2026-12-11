from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session

import models

from services.schedule_service import get_camera_ai_enabled
from deps import get_db, require_client_paid


router = APIRouter(prefix="/schedules", tags=["Surveillance Schedules"])


def validate_timezone(timezone: str) -> str:
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, TypeError):
        raise HTTPException(status_code=400, detail="Fuseau horaire invalide.")
    return timezone


def validate_rules(rules):
    if not isinstance(rules, list):
        raise HTTPException(status_code=400, detail="Les règles doivent être une liste.")

    validated = []

    for rule in rules:
        weekday = rule.get("weekday")
        start_time = rule.get("start_time")
        end_time = rule.get("end_time")
        is_active = rule.get("is_active", True)

        if not isinstance(weekday, int) or isinstance(weekday, bool) or not 0 <= weekday <= 6:
            raise HTTPException(status_code=400, detail="Jour invalide : utiliser 0 à 6.")

        try:
            start = datetime.strptime(start_time, "%H:%M").time()
            end = datetime.strptime(end_time, "%H:%M").time()
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="Heure invalide. Format attendu : HH:MM.")

        if start == end:
            raise HTTPException(status_code=400, detail="Une plage horaire ne peut pas avoir la même heure de début et de fin.")

        if not isinstance(is_active, bool):
            raise HTTPException(status_code=400, detail="is_active doit être un booléen.")

        validated.append({
            "weekday": weekday,
            "start_time": start.strftime("%H:%M"),
            "end_time": end.strftime("%H:%M"),
            "is_active": is_active,
        })

    return validated


def serialize_schedule(schedule):
    return {
        "id": schedule.id,
        "name": schedule.name,
        "timezone": schedule.timezone,
        "is_active": schedule.is_active,
        "is_default": schedule.is_default,
        "created_at": schedule.created_at.isoformat() if schedule.created_at else None,
        "rules": [
            {
                "id": rule.id,
                "weekday": rule.weekday,
                "start_time": rule.start_time,
                "end_time": rule.end_time,
                "is_active": rule.is_active,
            }
            for rule in schedule.rules
        ],
    }


def refresh_camera_ai_state(db: Session, camera):
    import os

    # En CLOUD, l'agent EDGE applique l'état de détection.
    if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
        return

    # En LOCAL, conserver le comportement historique.
    import intrusion

    state = intrusion.camera_states.get(camera.id)
    if state is None:
        return

    desired_state = get_camera_ai_enabled(db, camera)

    with intrusion.camera_states_lock:
        state["ai_enabled"] = desired_state




@router.get("/")
def list_schedules(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    schedules = (
        db.query(models.SurveillanceSchedule)
        .filter(models.SurveillanceSchedule.user_id == current_user.id)
        .order_by(models.SurveillanceSchedule.id.asc())
        .all()
    )

    return {
        "total": len(schedules),
        "schedules": [serialize_schedule(schedule) for schedule in schedules],
    }


@router.post("/", status_code=201)
def create_schedule(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    name = payload.get("name")
    timezone = validate_timezone(payload.get("timezone", "Africa/Abidjan"))
    is_active = payload.get("is_active", True)
    is_default = payload.get("is_default", False)
    rules = validate_rules(payload.get("rules", []))

    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail="Le nom du planning est obligatoire.")

    if not isinstance(is_active, bool) or not isinstance(is_default, bool):
        raise HTTPException(status_code=400, detail="is_active et is_default doivent être des booléens.")

    if is_default:
        db.query(models.SurveillanceSchedule).filter(
            models.SurveillanceSchedule.user_id == current_user.id
        ).update({"is_default": False}, synchronize_session=False)

    schedule = models.SurveillanceSchedule(
        user_id=current_user.id,
        name=name.strip(),
        timezone=timezone,
        is_active=is_active,
        is_default=is_default,
        rules=[
            models.SurveillanceScheduleRule(**rule)
            for rule in rules
        ],
    )

    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    return {
        "message": "Planning créé avec succès.",
        "schedule": serialize_schedule(schedule),
    }


@router.put("/{schedule_id}")
def update_schedule(
    schedule_id: int,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    schedule = (
        db.query(models.SurveillanceSchedule)
        .filter(
            models.SurveillanceSchedule.id == schedule_id,
            models.SurveillanceSchedule.user_id == current_user.id,
        )
        .first()
    )

    if not schedule:
        raise HTTPException(status_code=404, detail="Planning introuvable.")

    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str) or not name.strip():
            raise HTTPException(status_code=400, detail="Nom de planning invalide.")
        schedule.name = name.strip()

    if "timezone" in payload:
        schedule.timezone = validate_timezone(payload["timezone"])

    for field in ("is_active", "is_default"):
        if field in payload:
            if not isinstance(payload[field], bool):
                raise HTTPException(status_code=400, detail=f"{field} doit être un booléen.")
            setattr(schedule, field, payload[field])

    if payload.get("is_default") is True:
        db.query(models.SurveillanceSchedule).filter(
            models.SurveillanceSchedule.user_id == current_user.id,
            models.SurveillanceSchedule.id != schedule_id,
        ).update({"is_default": False}, synchronize_session=False)

    if "rules" in payload:
        validated_rules = validate_rules(payload["rules"])
        schedule.rules.clear()
        schedule.rules.extend([
            models.SurveillanceScheduleRule(**rule)
            for rule in validated_rules
        ])

    db.commit()
    db.refresh(schedule)

    return {
        "message": "Planning mis à jour.",
        "schedule": serialize_schedule(schedule),
    }


@router.delete("/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    schedule = (
        db.query(models.SurveillanceSchedule)
        .filter(
            models.SurveillanceSchedule.id == schedule_id,
            models.SurveillanceSchedule.user_id == current_user.id,
        )
        .first()
    )

    if not schedule:
        raise HTTPException(status_code=404, detail="Planning introuvable.")

    assignments = (
        db.query(models.CameraScheduleAssignment)
        .filter(
            models.CameraScheduleAssignment.schedule_id == schedule_id,
            models.CameraScheduleAssignment.user_id == current_user.id,
        )
        .all()
    )

    affected_camera_ids = [item.camera_id for item in assignments]

    for assignment in assignments:
        db.delete(assignment)

    for rule in list(schedule.rules):
        db.delete(rule)

    db.delete(schedule)
    db.commit()

    # Les caméras concernées repassent sur le planning par défaut,
    # ou sur le comportement standard si aucun planning n'existe.
    for camera_id in affected_camera_ids:
        camera = (
            db.query(models.Camera)
            .filter(
                models.Camera.id == camera_id,
                models.Camera.user_id == current_user.id,
            )
            .first()
        )
        if camera:
            refresh_camera_ai_state(db, camera)

    return {"message": "Planning supprimé avec succès."}


@router.put("/cameras/{camera_id}/assignment")
def assign_camera_schedule(
    camera_id: int,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id,
        )
        .first()
    )

    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable.")

    if "schedule_id" not in payload:
        raise HTTPException(status_code=400, detail="schedule_id est obligatoire.")

    schedule_id = payload["schedule_id"]

    assignment = (
        db.query(models.CameraScheduleAssignment)
        .filter(
            models.CameraScheduleAssignment.camera_id == camera_id,
            models.CameraScheduleAssignment.user_id == current_user.id,
        )
        .first()
    )

    if schedule_id is None:
        if assignment:
            db.delete(assignment)
    else:
        if not isinstance(schedule_id, int) or isinstance(schedule_id, bool):
            raise HTTPException(status_code=400, detail="Identifiant de planning invalide.")

        schedule = (
            db.query(models.SurveillanceSchedule)
            .filter(
                models.SurveillanceSchedule.id == schedule_id,
                models.SurveillanceSchedule.user_id == current_user.id,
            )
            .first()
        )

        if not schedule:
            raise HTTPException(status_code=404, detail="Planning introuvable.")

        if assignment:
            assignment.schedule_id = schedule_id
        else:
            assignment = models.CameraScheduleAssignment(
                user_id=current_user.id,
                camera_id=camera_id,
                schedule_id=schedule_id,
            )
            db.add(assignment)

    db.commit()
    refresh_camera_ai_state(db, camera)

    return {
        "message": "Affectation mise à jour.",
        "camera_id": camera_id,
        "schedule_id": schedule_id,
    }


@router.put("/cameras/{camera_id}/control")
def control_camera_ai(
    camera_id: int,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id,
        )
        .first()
    )

    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable.")

    mode = payload.get("mode")
    if mode not in ("AUTO", "FORCE_ON", "FORCE_OFF"):
        raise HTTPException(status_code=400, detail="Mode invalide.")

    expires_at = None

    if mode != "AUTO":
        duration = payload.get("duration_minutes")

        if (
            not isinstance(duration, int)
            or isinstance(duration, bool)
            or not 1 <= duration <= 10080
        ):
            raise HTTPException(
                status_code=400,
                detail="La durée doit être comprise entre 1 et 10080 minutes.",
            )

        now_utc = datetime.utcnow()
        expires_at = now_utc + timedelta(minutes=duration)
        

    control = (
        db.query(models.CameraSurveillanceControl)
        .filter(models.CameraSurveillanceControl.camera_id == camera_id)
        .first()
    )

    if control:
        control.mode = mode
        control.expires_at = expires_at
        control.updated_at = datetime.utcnow()
    else:
        control = models.CameraSurveillanceControl(
            camera_id=camera_id,
            mode=mode,
            expires_at=expires_at,
            updated_at=datetime.utcnow(),
        )
        db.add(control)

    db.commit()
    refresh_camera_ai_state(db, camera)

    return {
        "message": "Contrôle de la détection IA mis à jour.",
        "camera_id": camera_id,
        "mode": mode,
        "expires_at": expires_at.isoformat() if expires_at else None,
    }


@router.get("/cameras/{camera_id}/status")
def get_camera_schedule_status(
    camera_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_client_paid),
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id,
        )
        .first()
    )

    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable.")

    control = (
        db.query(models.CameraSurveillanceControl)
        .filter(models.CameraSurveillanceControl.camera_id == camera_id)
        .first()
    )

    assignment = (
        db.query(models.CameraScheduleAssignment)
        .filter(
            models.CameraScheduleAssignment.camera_id == camera_id,
            models.CameraScheduleAssignment.user_id == current_user.id,
        )
        .first()
    )

    schedule = None

    if assignment:
        schedule = db.query(models.SurveillanceSchedule).filter(
            models.SurveillanceSchedule.id == assignment.schedule_id,
            models.SurveillanceSchedule.user_id == current_user.id,
        ).first()

    if schedule is None:
        schedule = db.query(models.SurveillanceSchedule).filter(
            models.SurveillanceSchedule.user_id == current_user.id,
            models.SurveillanceSchedule.is_default.is_(True),
        ).order_by(models.SurveillanceSchedule.id.asc()).first()

    ai_enabled = get_camera_ai_enabled(db, camera)

    return {
        "camera_id": camera.id,
        "camera_name": camera.name,
        "camera_status": camera.status,
        "camera_enabled": camera.is_enabled,
        "ai_enabled": ai_enabled,
        "control_mode": control.mode if control else "AUTO",
        "control_expires_at": (
            control.expires_at.isoformat()
            if control and control.expires_at
            else None
        ),
        "schedule": serialize_schedule(schedule) if schedule else None,
    }

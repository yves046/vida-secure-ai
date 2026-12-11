import logging
from datetime import datetime, time as datetime_time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy.orm import Session

import models


logger = logging.getLogger("VIDA.SURVEILLANCE_SCHEDULER")
DEFAULT_TIMEZONE = "Africa/Abidjan"


def is_schedule_active(schedule, now=None):
    """
    Détermine si un programme horaire autorise la détection IA.
    weekday : 0 = lundi, 6 = dimanche.
    Les plages traversant minuit sont prises en charge.
    """

    if not schedule.is_active:
        return False

    try:
        timezone = ZoneInfo(schedule.timezone or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, TypeError):
        logger.error(
            "Fuseau horaire invalide pour le programme %s",
            schedule.id
        )
        return False

    if now is None:
        now = datetime.now(timezone)
    else:
        now = now.astimezone(timezone)

    current_time = now.time().replace(tzinfo=None)
    current_weekday = now.weekday()

    rules = [
        rule for rule in schedule.rules
        if rule.is_active
    ]

    for rule in rules:
        try:
            start = datetime_time.fromisoformat(rule.start_time)
            end = datetime_time.fromisoformat(rule.end_time)
        except (ValueError, TypeError):
            logger.error(
                "Plage horaire invalide : règle %s",
                rule.id
            )
            continue

        if start == end:
            continue

        # Plage normale : même journée
        if start < end:
            if (
                rule.weekday == current_weekday
                and start <= current_time < end
            ):
                return True

        # Plage traversant minuit
        else:
            if (
                rule.weekday == current_weekday
                and current_time >= start
            ):
                return True

            previous_weekday = (current_weekday - 1) % 7

            if (
                rule.weekday == previous_weekday
                and current_time < end
            ):
                return True

    return False

def get_camera_ai_enabled(db: Session, camera, now_utc=None):
    """
    Calcule l'état souhaité de la détection IA.

    Priorité :
    1. FORCE_ON
    2. FORCE_OFF
    3. Programme individuel
    4. Programme général
    5. Détection activée par défaut
    """

    if now_utc is None:
        now_utc = datetime.utcnow()
    elif now_utc.tzinfo is not None:
        now_utc = now_utc.astimezone(
            ZoneInfo("UTC")
        ).replace(tzinfo=None)

    # 1. Contrôle manuel
    control = (
        db.query(models.CameraSurveillanceControl)
        .filter(
            models.CameraSurveillanceControl.camera_id == camera.id
        )
        .first()
    )

    if control:
        mode = control.mode

        if mode not in ("AUTO", "FORCE_ON", "FORCE_OFF"):
            logger.error(
                "Mode invalide pour caméra %s : %s",
                camera.id,
                mode
            )
            return False

        if control.expires_at is not None:
            expiry = control.expires_at

            if expiry.tzinfo is not None:
                expiry = expiry.astimezone(
                    ZoneInfo("UTC")
                ).replace(tzinfo=None)

            if now_utc >= expiry:
                control.mode = "AUTO"
                control.expires_at = None
                db.commit()
                mode = "AUTO"

        if mode == "FORCE_ON":
            return True

        if mode == "FORCE_OFF":
            return False

    # 2. Programme individuel
    assignment = (
        db.query(models.CameraScheduleAssignment)
        .join(
            models.SurveillanceSchedule,
            models.CameraScheduleAssignment.schedule_id
            == models.SurveillanceSchedule.id
        )
        .filter(
            models.CameraScheduleAssignment.camera_id == camera.id,
            models.CameraScheduleAssignment.user_id == camera.user_id,
            models.SurveillanceSchedule.user_id == camera.user_id
        )
        .first()
    )

    if assignment:
        schedule = (
            db.query(models.SurveillanceSchedule)
            .filter(
                models.SurveillanceSchedule.id == assignment.schedule_id,
                models.SurveillanceSchedule.user_id == camera.user_id
            )
            .first()
        )

        if schedule:
            return is_schedule_active(
                schedule,
                now_utc.replace(tzinfo=ZoneInfo("UTC"))
            )

    # 3. Programme général
    default_schedule = (
        db.query(models.SurveillanceSchedule)
        .filter(
            models.SurveillanceSchedule.user_id == camera.user_id,
            models.SurveillanceSchedule.is_default.is_(True)
        )
        .order_by(models.SurveillanceSchedule.id.asc())
        .first()
    )

    if default_schedule:
        return is_schedule_active(
            default_schedule,
            now_utc.replace(tzinfo=ZoneInfo("UTC"))
        )

    # 4. Aucun programme configuré
    return True


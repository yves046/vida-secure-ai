import logging
import threading
import time

from datetime import datetime, time as datetime_time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

import models

from services.schedule_service import (
    is_schedule_active,
    get_camera_ai_enabled,
)
import intrusion

from database import SessionLocal


logger = logging.getLogger("VIDA.SURVEILLANCE_SCHEDULER")

SCHEDULER_INTERVAL = 10

DEFAULT_TIMEZONE = "Africa/Abidjan"

scheduler_thread = None
scheduler_stop_event = threading.Event()
scheduler_lock = threading.Lock()




def run_scheduler_once():
    """
    Effectue un cycle de vérification des programmes horaires.
    Ne démarre et n'arrête jamais les connexions RTSP.
    """

    db = SessionLocal()

    try:
        cameras = (
            db.query(models.Camera)
            .filter(models.Camera.is_enabled.is_(True))
            .all()
        )

        for camera in cameras:
            try:
                desired_state = get_camera_ai_enabled(
                    db,
                    camera
                )

                # Modifier uniquement les états déjà initialisés.
                with intrusion.camera_states_lock:
                    state = intrusion.camera_states.get(camera.id)

                    if state is None:
                        logger.warning(
                            "État non initialisé pour caméra %s",
                            camera.id
                        )
                        continue

                    previous_state = state["ai_enabled"]
                    state["ai_enabled"] = desired_state

                if previous_state != desired_state:
                    status = "ACTIVÉE" if desired_state else "SUSPENDUE"

                    logger.info(
                        "Caméra %s : détection IA %s",
                        camera.id,
                        status
                    )

            except Exception:
                logger.exception(
                    "Erreur de planification pour caméra %s",
                    camera.id
                )

    finally:
        db.close()


def scheduler_loop():
    """
    Boucle permanente du planificateur.
    """

    logger.info("Planificateur VIDA démarré.")

    while not scheduler_stop_event.is_set():
        try:
            run_scheduler_once()

        except Exception:
            logger.exception(
                "Erreur générale du planificateur VIDA."
            )

        scheduler_stop_event.wait(SCHEDULER_INTERVAL)

    logger.info("Planificateur VIDA arrêté.")

def start_scheduler():
    """
    Démarre un seul thread de planification VIDA.
    """

    global scheduler_thread

    with scheduler_lock:
        if (
            scheduler_thread is not None
            and scheduler_thread.is_alive()
        ):
            logger.warning(
                "Le planificateur VIDA est déjà démarré."
            )
            return False

        scheduler_stop_event.clear()

        scheduler_thread = threading.Thread(
            target=scheduler_loop,
            name="VIDA-Surveillance-Scheduler",
            daemon=True
        )

        scheduler_thread.start()

        logger.info("Thread du planificateur lancé.")

        return True

def stop_scheduler(timeout=15):
    """
    Demande l'arrêt du planificateur et attend sa terminaison.
    """

    global scheduler_thread

    with scheduler_lock:
        if scheduler_thread is None:
            return True

        scheduler_stop_event.set()
        thread = scheduler_thread

    if thread is threading.current_thread():
        return False

    thread.join(timeout=timeout)

    if thread.is_alive():
        logger.error(
            "Le planificateur VIDA ne s'est pas arrêté dans le délai prévu."
        )
        return False

    with scheduler_lock:
        if scheduler_thread is thread:
            scheduler_thread = None

    logger.info("Planificateur VIDA arrêté proprement.")
    return True

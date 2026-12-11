import os
import time



from incident_db import (
    find_open_incident,
    update_last_detection,
    save_incident,
)

from mailer import send_alert
from services.report_service import create_pdf_report
from database import SessionLocal
from models import Camera, User




def create_alert(
    user_id,
    camera_id,
    zone_name,
    persons_count,
    intrusion_duration,
    detection
):
    db = SessionLocal()

    try:
        camera = (
            db.query(Camera)
            .filter(
                Camera.id == camera_id,
                Camera.user_id == user_id
            )
            .first()
        )

        user = (
            db.query(User)
            .filter(User.id == user_id)
            .first()
        )

        if camera is None:
            return {
                "incident_created": False,
                "email_sent": False,
                "error": "Caméra introuvable pour cet utilisateur."
            }

        if user is None or not user.email:
            return {
                "incident_created": False,
                "email_sent": False,
                "error": "Utilisateur ou adresse e-mail introuvable."
            }

        client_name = user.email
        alert_email = user.email

        print(
            "DIAGNOSTIC DESTINATAIRE VIDA :",
            repr(alert_email),
            "| USER_ID :",
            user_id,
            "| CAMERA_ID :",
            camera_id
        )

        site_name = (
            camera.site_name
            or camera.location
            or camera.name
            or f"Caméra #{camera_id}"
        )

    finally:
        db.close()

    incident = find_open_incident(
        user_id,
        camera_id,
        zone_name
    )

    if incident:
        print("Incident déjà ouvert")

        update_last_detection(incident[0])

        return {
            "incident_created": False,
            "email_sent": False,
            "incident_id": incident[0],
            "message": "Incident existant actualisé."
        }

    print("Nouvel incident")

    from intrusion import record_video, get_camera_state

    state = get_camera_state(camera_id)

    # Capture atomique des images et de leurs horodatages.
    with state["frame_buffer_lock"]:
        frames = list(state["frame_buffer"])
        frame_timestamps = list(state["frame_timestamps"])

    # Capture du buffer audio correspondant.
    with state["audio_buffer_lock"]:
        audio_buffer = state.get("audio_buffer")

    audio_chunks = (
        audio_buffer.snapshot()
        if audio_buffer is not None
        else []
    )

    if not frames:
        return {
            "incident_created": False,
            "email_sent": False,
            "error": "Aucune image disponible dans le buffer caméra."
        }

    files = record_video(
        frames,
        detection,
        frame_timestamps=frame_timestamps,
        audio_chunks=audio_chunks
    )

    if not files:
        return {
            "incident_created": False,
            "email_sent": False,
            "error": "Impossible de capturer les preuves."
        }

    video_path = files["video"]
    image_filename = files["image"]

    incident_id = f"VIDA-{int(time.time())}"

    if persons_count >= 3:
        alert_level = "CRITIQUE"
    elif persons_count == 2:
        alert_level = "ÉLEVÉ"
    else:
        alert_level = "MODÉRÉ"

    pdf_filename = create_pdf_report(
        image_path=image_filename,
        incident_id=incident_id,
        client_name=client_name,
        site_name=site_name,
        zone_name=zone_name,
        persons_count=persons_count,
        intrusion_duration=intrusion_duration,
        alert_level=alert_level
    )

    from services.storage_service import get_storage_path

    evidence = {
        "PDF": get_storage_path("reports", pdf_filename),
        "IMAGE": get_storage_path("images", image_filename),
        "VIDEO": get_storage_path("videos", video_path)
    }

    for name, path in evidence.items():
        if not path.is_file():
            raise FileNotFoundError(
                f"Preuve {name} introuvable : {path}"
            )

    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    saved_incident_id = save_incident(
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
        pdf_path=pdf_filename,
        image_path=image_filename,
        video_path=video_path
    )

    print("Incident enregistré :", saved_incident_id)

    try:
        email_sent = send_alert(
            to_email=alert_email,
            timestamp=timestamp,
            intrusion_duration=intrusion_duration,
            persons_count=persons_count,
            pdf_path=str(evidence["PDF"]),
            image_path=str(evidence["IMAGE"]),
            video_path=str(evidence["VIDEO"])
        )

        if email_sent is not True:
            raise RuntimeError(
                "Le service mail n'a pas confirmé l'envoi."
            )

        print("NOTIFICATION EMAIL CONFIRMÉE")

        return {
            "incident_created": True,
            "incident_id": saved_incident_id,
            "email_sent": True,
            "error": None
        }

    except Exception as error:
        print(
            "INCIDENT CONSERVÉ - ÉCHEC NOTIFICATION :",
            type(error).__name__,
            str(error)
        )

        return {
            "incident_created": True,
            "incident_id": saved_incident_id,
            "email_sent": False,
            "error": str(error)
        }

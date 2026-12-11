def send_camera_health_notification(event_id, event_type):
    from database import SessionLocal
    from models import CameraHealthEvent, Camera, User
    from mailer import send_camera_health_alert

    if event_type not in ("OFFLINE", "ACTIVE"):
        print(f"TYPE DE NOTIFICATION INVALIDE : {event_type}")
        return False

    db = SessionLocal()

    try:
        event = (
            db.query(CameraHealthEvent)
            .filter(CameraHealthEvent.id == event_id)
            .first()
        )

        if event is None or not event.notifications_enabled:
            return False

        if event_type == "OFFLINE":
            if event.offline_notification_sent:
                return False
            timestamp = event.started_at
        else:
            if event.resolved_at is None:
                return False

            if not event.offline_notification_sent:
                print(
                    f"NOTIFICATION ACTIVE EN ATTENTE : "
                    f"l'e-mail OFFLINE de l'événement {event_id} "
                    "n'a pas encore été confirmé."
                )
                return False

            if event.restored_notification_sent:
                return False

            timestamp = event.resolved_at

        camera = (
            db.query(Camera)
            .filter(Camera.id == event.camera_id)
            .first()
        )

        user = (
            db.query(User)
            .filter(User.id == event.user_id)
            .first()
        )

        if camera is None or user is None or not user.email:
            print(
                "NOTIFICATION SANTÉ : "
                "caméra, client ou e-mail introuvable."
            )
            return False

        camera_name = camera.name
        to_email = user.email
        duration = event.duration_seconds

    except Exception as exc:
        print(
            f"ERREUR LECTURE NOTIFICATION {event_id} : {exc}"
        )
        return False

    finally:
        db.close()

    try:
        send_camera_health_alert(
            to_email=to_email,
            camera_name=camera_name,
            event_type=event_type,
            timestamp=timestamp,
            duration_seconds=duration
        )

        db = SessionLocal()

        try:
            event = (
                db.query(CameraHealthEvent)
                .filter(CameraHealthEvent.id == event_id)
                .first()
            )

            if event is None or not event.notifications_enabled:
                return False

            if event_type == "OFFLINE":
                event.offline_notification_sent = True
            else:
                if not event.offline_notification_sent:
                    return False

                event.restored_notification_sent = True

            db.commit()

            print(
                f"NOTIFICATION {event_type} CONFIRMÉE "
                f"POUR L'ÉVÉNEMENT {event_id}"
            )
            return True

        finally:
            db.close()

    except Exception as exc:
        print(
            f"ÉCHEC NOTIFICATION {event_type}, "
            f"ÉVÉNEMENT {event_id} : {exc}"
        )
        return False


def process_pending_camera_notifications():
    from database import SessionLocal
    from models import CameraHealthEvent

    db = SessionLocal()

    try:
        events = (
            db.query(CameraHealthEvent)
            .filter(
                CameraHealthEvent.notifications_enabled.is_(True)
            )
            .order_by(CameraHealthEvent.started_at.asc())
            .all()
        )

        pending = [
            (
                event.id,
                event.resolved_at is not None,
                event.offline_notification_sent,
                event.restored_notification_sent
            )
            for event in events
        ]

    except Exception as exc:
        print(
            "ERREUR LECTURE FILE NOTIFICATIONS SANTÉ :",
            exc
        )
        return

    finally:
        db.close()

    for event_id, resolved, offline_sent, restored_sent in pending:
        try:
            if not offline_sent:
                offline_sent = send_camera_health_notification(
                    event_id,
                    "OFFLINE"
                )

            if resolved and offline_sent and not restored_sent:
                send_camera_health_notification(
                    event_id,
                    "ACTIVE"
                )

        except Exception as exc:
            print(
                f"ERREUR TRAITEMENT NOTIFICATION "
                f"ÉVÉNEMENT {event_id} : {exc}"
            )

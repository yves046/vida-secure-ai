def update_camera_status(camera_id, status, db=None):
    from datetime import datetime
    from database import SessionLocal
    from models import Camera, CameraHealthEvent

    owns_session = db is None

    if owns_session:
        db = SessionLocal()

    try:
        camera = (
            db.query(Camera)
            .filter(Camera.id == camera_id)
            .first()
        )

        if camera is None:
            print(
                f"CAMÉRA {camera_id} INTROUVABLE : "
                f"statut {status} non enregistré."
            )
            return False

        if status == "ACTIVE" and not camera.is_enabled:
            print(
                f"CAMÉRA {camera_id} : "
                "passage à ACTIVE refusé car la caméra est désactivée."
            )
            return False

        now = datetime.utcnow()

        if status == "OFFLINE":
            open_event = (
                db.query(CameraHealthEvent)
                .filter(
                    CameraHealthEvent.camera_id == camera_id,
                    CameraHealthEvent.resolved_at.is_(None),
                )
                .first()
            )

            if open_event is None:
                event = CameraHealthEvent(
                    user_id=camera.user_id,
                    camera_id=camera_id,
                    reason="Flux caméra indisponible",
                    started_at=now,
                    notifications_enabled=True,
                )
                db.add(event)

                print(
                    f"CAMÉRA {camera_id} : "
                    "interruption enregistrée."
                )

        elif status == "ACTIVE":
            open_event = (
                db.query(CameraHealthEvent)
                .filter(
                    CameraHealthEvent.camera_id == camera_id,
                    CameraHealthEvent.resolved_at.is_(None),
                )
                .order_by(CameraHealthEvent.started_at.desc())
                .first()
            )

            if open_event is not None:
                open_event.resolved_at = now
                open_event.duration_seconds = max(
                    0,
                    (now - open_event.started_at).total_seconds(),
                )

                print(
                    f"CAMÉRA {camera_id} : "
                    f"interruption clôturée après "
                    f"{open_event.duration_seconds:.1f} secondes."
                )

        camera.status = status

        if owns_session:
            db.commit()

        print(
            f"CAMÉRA {camera_id} : "
            f"STATUT = {status}"
        )

        return True

    except Exception as exc:
        if owns_session:
            db.rollback()

        print(
            f"ERREUR STATUT CAMÉRA {camera_id} : {exc}"
        )

        if owns_session:
            return False

        raise

    finally:
        if owns_session:
            db.close()

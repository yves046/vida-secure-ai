import os
import threading
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session

import models

from deps import get_db, require_client, require_client_paid, get_current_admin
from services.alert_service import create_alert


router = APIRouter(
    prefix="/cameras",
    tags=["Cameras"]
)


def _normalize_zone_ids(zones):
    """Garantit un identifiant unique et persistant par zone."""
    normalized = []
    used_ids = set()

    for zone in zones:
        if not isinstance(zone, dict):
            raise HTTPException(
                status_code=400,
                detail="Chaque zone doit être un objet JSON."
            )

        item = dict(zone)
        raw_id = item.get("id")
        zone_id = str(raw_id).strip() if raw_id is not None else ""

        if not zone_id or zone_id in used_ids:
            zone_id = f"zone-{uuid.uuid4().hex}"
            item["id"] = zone_id

        used_ids.add(zone_id)
        normalized.append(item)

    return normalized


def _get_camera_limit(db, user, current_camera_count):
    """Détermine le quota de caméras de l'abonnement actif."""
    from datetime import datetime

    now = datetime.utcnow()

    paid_is_active = (
        user.paid is True
        and user.paid_until is not None
        and user.paid_until > now
    )

    if paid_is_active:
        latest_payment = (
            db.query(models.Payment)
            .filter(
                models.Payment.user_id == user.id,
                models.Payment.status == "paid",
            )
            .order_by(
                models.Payment.created_at.desc(),
                models.Payment.id.desc(),
            )
            .first()
        )

        if latest_payment and latest_payment.plan:
            plan_code = latest_payment.plan

            if plan_code == "essential":
                return 1

            if plan_code == "professional":
                return 3

            if plan_code.startswith("cameras_"):
                value = plan_code.removeprefix("cameras_")
                if value.isdigit() and 1 <= int(value) <= 10:
                    return int(value)

    # Préserver les équipements des comptes existants
    # sans leur accorder automatiquement de capacité supplémentaire.
    return max(1, current_camera_count)


def initialize_camera_ai_state(db, camera):
    """Initialise l'état IA uniquement pour le moteur LOCAL."""
    import intrusion
    import surveillance_scheduler

    state = intrusion.get_camera_state(camera.id)

    with intrusion.camera_states_lock:
        state["ai_enabled"] = False

    try:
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

    except Exception as error:
        print(
            f"ERREUR INITIALISATION IA CAMÉRA {camera.id} : "
            f"{type(error).__name__}. Détection désactivée."
        )

    return state

@router.get("")
def list_cameras(
    current_user: models.User = Depends(require_client),
    db: Session = Depends(get_db)
):
    cameras = (
        db.query(models.Camera)
        .filter(models.Camera.user_id == current_user.id)
        .all()
    )

    # Ne jamais transmettre les identifiants RTSP au navigateur.
    return [
        {
            "id": camera.id,
            "camera_name": camera.name,
            "rtsp_configured": bool(camera.rtsp_url),
            "is_enabled": camera.is_enabled,
            "status": camera.status,
            "site_name": camera.site_name,
            "location": camera.location,
            "description": camera.description
        }
        for camera in cameras
    ]

@router.post("")
def add_camera(
    data: dict = Body(...),
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):
    camera_name = data.get("camera_name")
    rtsp_url = data.get("rtsp_url")

    if not isinstance(camera_name, str) or not camera_name.strip():
        raise HTTPException(status_code=400, detail="Nom de caméra obligatoire.")

    if not isinstance(rtsp_url, str) or not rtsp_url.strip():
        raise HTTPException(status_code=400, detail="URL RTSP obligatoire.")

    rtsp_url = rtsp_url.strip()

    # Verrouiller le compte pendant le contrôle du quota.
    locked_user = (
        db.query(models.User)
        .filter(models.User.id == current_user.id)
        .with_for_update()
        .first()
    )
    if not locked_user:
        raise HTTPException(status_code=404, detail='Compte introuvable.')

    existing = (
        db.query(models.Camera)
        .filter(
            models.Camera.user_id == current_user.id,
            models.Camera.rtsp_url == rtsp_url
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Cette caméra est déjà enregistrée."
        )

    current_camera_count = (
        db.query(models.Camera)
        .filter(models.Camera.user_id == current_user.id)
        .count()
    )

    camera_limit = _get_camera_limit(
        db, locked_user, current_camera_count
    )

    if current_camera_count >= camera_limit:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Votre abonnement autorise au maximum {camera_limit} caméra(s). "
                'Choisissez une offre supérieure pour en ajouter.'
            ),
        )
    camera = models.Camera(
        user_id=current_user.id,
        name=camera_name.strip(),
        rtsp_url=rtsp_url,
        is_enabled=True,
        status="OFFLINE",
        site_name=data.get("site_name"),
        location=data.get("location"),
        description=data.get("description"),
        zones_json="[]"
    )

    db.add(camera)
    db.flush()

    if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
        # Affecter automatiquement si le client possède exactement
        # un agent EDGE valide. Ne jamais choisir arbitrairement
        # lorsqu'il existe plusieurs agents.
        agents = (
            db.query(models.EdgeAgent)
            .filter(
                models.EdgeAgent.user_id == current_user.id,
                models.EdgeAgent.revoked_at.is_(None),
                models.EdgeAgent.status != "REVOKED"
            )
            .all()
        )

        assigned_agent = None

        if len(agents) == 1:
            assigned_agent = agents[0]
            db.add(
                models.EdgeAgentCamera(
                    agent_id=assigned_agent.id,
                    camera_id=camera.id,
                    user_id=current_user.id
                )
            )

        db.commit()
        db.refresh(camera)

        if assigned_agent:
            message = (
                "Caméra ajoutée et affectée à l'agent EDGE. "
                "La surveillance démarrera après synchronisation."
            )
        elif len(agents) == 0:
            message = (
                "Caméra ajoutée. Aucun agent EDGE valide n'est disponible : "
                "une affectation est nécessaire."
            )
        else:
            message = (
                "Caméra ajoutée. Plusieurs agents EDGE sont disponibles : "
                "une affectation explicite est nécessaire."
            )

        return {
            "message": message,
            "camera_id": camera.id,
            "edge_assigned": assigned_agent is not None,
            "edge_agent_id": assigned_agent.id if assigned_agent else None,
            "edge_assignment_required": assigned_agent is None
        }

    # Mode LOCAL : conserver le moteur historique.
    db.commit()
    db.refresh(camera)

    initialize_camera_ai_state(db, camera)

    from intrusion import start_detection

    thread = threading.Thread(
        target=start_detection,
        args=(
            camera.rtsp_url,
            current_user.id,
            camera.id,
            create_alert
        ),
        daemon=True
    )
    thread.start()

    return {
        "message": "Caméra ajoutée",
        "camera_id": camera.id
    }

@router.post("/{camera_id}/test")
def test_camera(
    camera_id: int,
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable."
        )

    if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
        assignment = (
            db.query(models.EdgeAgentCamera)
            .join(
                models.EdgeAgent,
                models.EdgeAgent.id == models.EdgeAgentCamera.agent_id
            )
            .filter(
                models.EdgeAgentCamera.camera_id == camera.id,
                models.EdgeAgentCamera.user_id == current_user.id,
                models.EdgeAgent.user_id == current_user.id,
                models.EdgeAgent.revoked_at.is_(None),
                models.EdgeAgent.status == "ONLINE"
            )
            .first()
        )

        if assignment is None:
            return {
                "success": False,
                "status": camera.status,
                "message": (
                    "Aucun agent EDGE en ligne n'est affecté à cette caméra. "
                    "Le test du flux doit être réalisé par EDGE."
                )
            }

        return {
            "success": camera.status == "ACTIVE",
            "status": camera.status,
            "message": (
                "L'agent EDGE confirme que le flux est actif."
                if camera.status == "ACTIVE"
                else (
                    "Le dernier statut reçu de l'agent EDGE est "
                    f"{camera.status}. Le contrôle RTSP est effectué "
                    "par l'agent EDGE, pas par le serveur CLOUD."
                )
            )
        }

    # Mode LOCAL uniquement : test direct du flux RTSP.
    import cv2

    cap = None

    try:
        cap = cv2.VideoCapture(camera.rtsp_url)

        if not cap.isOpened():
            camera.status = "OFFLINE"
            db.commit()
            return {
                "success": False,
                "status": "OFFLINE",
                "message": "Impossible d'ouvrir le flux RTSP."
            }

        ok, frame = cap.read()

        if not ok or frame is None:
            camera.status = "OFFLINE"
            db.commit()
            return {
                "success": False,
                "status": "OFFLINE",
                "message": (
                    "Le flux RTSP est accessible mais aucune image "
                    "n'a été reçue."
                )
            }

        camera.status = "ACTIVE"
        db.commit()

        return {
            "success": True,
            "status": "ACTIVE",
            "message": "Caméra accessible et flux vidéo fonctionnel."
        }

    except Exception as error:
        camera.status = "OFFLINE"
        db.commit()
        return {
            "success": False,
            "status": "OFFLINE",
            "message": f"Erreur lors du test : {str(error)}"
        }

    finally:
        if cap is not None:
            cap.release()

@router.delete("/{camera_id}")
def delete_camera(
    camera_id: int,
    current_user: models.User = Depends(require_client),
    db: Session = Depends(get_db)
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable."
        )

    if os.getenv("VIDA_MODE", "LOCAL").upper() != "CLOUD":
        from intrusion import (
            stop_camera_detection,
            wait_for_camera_detection_stop,
        )

        stop_camera_detection(camera_id)

        stopped = wait_for_camera_detection_stop(
            camera_id,
            timeout=10
        )

        if not stopped:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Impossible de supprimer la caméra : "
                    "le moteur de surveillance ne s'est pas arrêté."
                )
            )

    # Retirer explicitement l'affectation EDGE avant la suppression.
    db.query(models.EdgeAgentCamera).filter(
        models.EdgeAgentCamera.camera_id == camera_id,
        models.EdgeAgentCamera.user_id == current_user.id
    ).delete(synchronize_session=False)

    db.delete(camera)
    db.commit()

    return {
        "message": "Caméra supprimée",
        "camera_id": camera_id
    }

@router.get("/{camera_id}/zones")
def get_camera_zones(
    camera_id: int,
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable."
        )

    try:
        zones = json.loads(camera.zones_json or "[]")
        if not isinstance(zones, list):
            zones = []

        normalized_zones = _normalize_zone_ids(zones)

        if normalized_zones != zones:
            camera.zones_json = json.dumps(
                normalized_zones,
                ensure_ascii=False
            )
            db.commit()
            zones = normalized_zones
    except (json.JSONDecodeError, TypeError):
        raise HTTPException(
            status_code=500,
            detail="Les zones enregistrées sont invalides."
        )

    return {
        "success": True,
        "camera_id": camera.id,
        "zones": zones
    }


@router.put("/{camera_id}/zones")
def update_camera_zones(
    camera_id: int,
    data: dict = Body(...),
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):

    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable."
        )

    zones = data.get("zones")

    if zones is None:
        raise HTTPException(
            status_code=400,
            detail="Le champ 'zones' est obligatoire."
        )

    if not isinstance(zones, list):
        raise HTTPException(
            status_code=400,
            detail="Le champ 'zones' doit être une liste."
        )

    zones = _normalize_zone_ids(zones)

    camera.zones_json = json.dumps(
        zones,
        ensure_ascii=False
    )

    db.commit()
    db.refresh(camera)

    return {
        "success": True,
        "message": "Zones de sécurité enregistrées.",
        "camera_id": camera.id,
        "zones": zones
    }

@router.put("/{camera_id}")
def update_camera(
    camera_id: int,
    data: dict = Body(...),
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db)
):
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id
        )
        .first()
    )

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable."
        )

    requested_enabled = data.get("is_enabled")

    if requested_enabled is not None and not isinstance(requested_enabled, bool):
        raise HTTPException(
            status_code=400,
            detail="is_enabled doit être un booléen."
        )

    if "camera_name" in data:
        if not isinstance(data["camera_name"], str) or not data["camera_name"].strip():
            raise HTTPException(status_code=400, detail="Nom de caméra invalide.")

    new_rtsp_url = data.get("rtsp_url")
    if new_rtsp_url is not None and not isinstance(new_rtsp_url, str):
        raise HTTPException(status_code=400, detail="URL RTSP invalide.")

    previous_rtsp_url = camera.rtsp_url
    previous_enabled = camera.is_enabled

    rtsp_changed = (
        isinstance(new_rtsp_url, str)
        and bool(new_rtsp_url.strip())
        and new_rtsp_url.strip() != previous_rtsp_url
    )

    # Ne modifier l'URL que si une nouvelle valeur non vide est fournie.
    # Une valeur vide signifie : conserver la configuration existante.
    if "camera_name" in data:
        camera.name = data["camera_name"].strip()

    if rtsp_changed:
        camera.rtsp_url = new_rtsp_url.strip()

    if "site_name" in data:
        camera.site_name = data["site_name"]

    if "location" in data:
        camera.location = data["location"]

    if "description" in data:
        camera.description = data["description"]

    if os.getenv("VIDA_MODE", "LOCAL").upper() == "CLOUD":
        if requested_enabled is not None:
            camera.is_enabled = requested_enabled

        configuration_changed = (
            rtsp_changed
            or (
                requested_enabled is not None
                and requested_enabled != previous_enabled
            )
        )

        if configuration_changed:
            # EDGE appliquera la nouvelle configuration et remontera
            # le véritable état après son prochain contrôle RTSP.
            camera.status = "OFFLINE"

        db.commit()
        db.refresh(camera)

        return {
            "message": (
                "Configuration enregistrée. "
                "L'agent EDGE appliquera les changements lors de "
                "sa prochaine synchronisation."
            ),
            "camera_id": camera.id,
            "is_enabled": camera.is_enabled,
            "status": camera.status,
            "edge_sync_required": configuration_changed
        }

    # Mode LOCAL : conserver le moteur historique.
    from intrusion import (
        start_detection,
        stop_camera_detection,
        wait_for_camera_detection_stop,
    )

    if requested_enabled is False and previous_enabled is True:
        stop_camera_detection(camera.id)

        stopped = wait_for_camera_detection_stop(
            camera.id,
            timeout=10
        )

        if not stopped:
            db.rollback()
            raise HTTPException(
                status_code=503,
                detail=(
                    "Impossible de désactiver la caméra : "
                    "le moteur de surveillance ne s'est pas arrêté."
                )
            )

        camera.is_enabled = False
        db.commit()
        db.refresh(camera)

    elif requested_enabled is True and previous_enabled is False:
        camera.is_enabled = True
        db.commit()
        db.refresh(camera)

        initialize_camera_ai_state(db, camera)

        thread = threading.Thread(
            target=start_detection,
            args=(
                camera.rtsp_url,
                current_user.id,
                camera.id,
                create_alert
            ),
            daemon=True
        )
        thread.start()

    elif rtsp_changed and camera.is_enabled is True:
        stop_camera_detection(camera.id)

        stopped = wait_for_camera_detection_stop(
            camera.id,
            timeout=10
        )

        if not stopped:
            db.rollback()
            raise HTTPException(
                status_code=503,
                detail=(
                    "Nouvelle URL RTSP enregistrée, mais "
                    "l'ancien moteur de détection ne s'est "
                    "pas arrêté dans le délai prévu. "
                    "Aucun second moteur n'a été lancé."
                )
            )

        db.commit()
        db.refresh(camera)
        initialize_camera_ai_state(db, camera)

        thread = threading.Thread(
            target=start_detection,
            args=(
                camera.rtsp_url,
                current_user.id,
                camera.id,
                create_alert
            ),
            daemon=True
        )
        thread.start()

    else:
        db.commit()
        db.refresh(camera)

    return {
        "message": "Caméra modifiée",
        "camera_id": camera.id,
        "is_enabled": camera.is_enabled,
        "status": camera.status
    }


@router.put("/admin/{camera_id}/rtsp")
def admin_update_camera_rtsp(
    camera_id: int,
    data: dict = Body(...),
    current_admin: models.User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Mise à jour RTSP réservée aux administrateurs VIDA."""

    from urllib.parse import urlparse

    if os.getenv("VIDA_MODE", "LOCAL").upper() != "CLOUD":
        raise HTTPException(
            status_code=409,
            detail="Cette opération administrative est réservée au mode CLOUD.",
        )

    rtsp_url = data.get("rtsp_url")

    if not isinstance(rtsp_url, str) or not rtsp_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Une URL RTSP non vide est obligatoire.",
        )

    rtsp_url = rtsp_url.strip()
    parsed = urlparse(rtsp_url)

    if parsed.scheme.lower() != "rtsp" or not parsed.hostname:
        raise HTTPException(
            status_code=400,
            detail="URL RTSP invalide.",
        )

    camera = (
        db.query(models.Camera)
        .filter(models.Camera.id == camera_id)
        .first()
    )

    if camera is None:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable.",
        )

    if camera.rtsp_url == rtsp_url:
        return {
            "message": "L'URL RTSP est déjà à jour.",
            "camera_id": camera.id,
            "edge_sync_required": False,
        }

    camera.rtsp_url = rtsp_url
    camera.status = "OFFLINE"

    try:
        db.commit()
        db.refresh(camera)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Échec de l'enregistrement de la configuration RTSP.",
        )

    return {
        "message": "URL RTSP mise à jour. Synchronisation EDGE requise.",
        "camera_id": camera.id,
        "status": camera.status,
        "edge_sync_required": True,
    }

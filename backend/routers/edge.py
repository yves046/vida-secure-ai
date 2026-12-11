import hashlib
import secrets
import json
import uuid
from datetime import datetime
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form,
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

import models
from services.camera_health_service import update_camera_status
from deps import get_db, require_client, require_client_paid
from services.storage_service import get_storage_path

router = APIRouter(prefix="/edge", tags=["VIDA EDGE"])

agent_bearer = HTTPBearer(auto_error=False)


class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


def hash_agent_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_authenticated_agent(
    credentials: HTTPAuthorizationCredentials = Depends(agent_bearer),
    db: Session = Depends(get_db),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentification Edge requise")

    token_hash = hash_agent_token(credentials.credentials)

    agent = (
        db.query(models.EdgeAgent)
        .filter(models.EdgeAgent.token_hash == token_hash)
        .first()
    )

    if agent is None or agent.revoked_at is not None or agent.status == "REVOKED":
        raise HTTPException(status_code=401, detail="Agent Edge invalide ou révoqué")

    return agent


@router.post("/agents", status_code=201)
def create_agent(
    payload: AgentCreate,
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()

    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Nom d'agent trop court")

    raw_token = "vida_edge_" + secrets.token_urlsafe(32)

    agent = models.EdgeAgent(
        user_id=current_user.id,
        name=name,
        token_hash=hash_agent_token(raw_token),
        status="PENDING",
    )

    db.add(agent)
    try:
        db.commit()
        db.refresh(agent)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Impossible d'enregistrer l'agent Edge. Veuillez réessayer.",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Erreur lors de l'enregistrement de l'agent Edge.",
        )

    return {
        "message": "Agent VIDA EDGE enregistré",
        "agent": {
            "id": agent.id,
            "name": agent.name,
            "status": agent.status,
            "created_at": agent.created_at.isoformat(),
        },
        "secret": raw_token,
        "warning": "Ce secret ne sera plus affiché. Conservez-le en lieu sûr.",
    }


@router.get("/agents")
def list_agents(
    current_user: models.User = Depends(require_client),
    db: Session = Depends(get_db),
):
    agents = (
        db.query(models.EdgeAgent)
        .filter(models.EdgeAgent.user_id == current_user.id)
        .order_by(models.EdgeAgent.created_at.desc())
        .all()
    )

    results = []

    for agent in agents:
        assignments = (
            db.query(models.EdgeAgentCamera, models.Camera)
            .join(
                models.Camera,
                models.Camera.id == models.EdgeAgentCamera.camera_id,
            )
            .filter(
                models.EdgeAgentCamera.agent_id == agent.id,
                models.EdgeAgentCamera.user_id == current_user.id,
            )
            .all()
        )

        results.append({
            "id": agent.id,
            "name": agent.name,
            "status": agent.status,
            "last_seen_at": (
                agent.last_seen_at.isoformat()
                if agent.last_seen_at else None
            ),
            "created_at": agent.created_at.isoformat(),
            "revoked": agent.revoked_at is not None,
            "cameras": [
                {"id": camera.id, "name": camera.name}
                for _, camera in assignments
            ],
        })

    return {"total": len(results), "agents": results}


@router.post("/agents/{agent_id}/cameras/{camera_id}")
def assign_camera(
    agent_id: int,
    camera_id: int,
    current_user: models.User = Depends(require_client_paid),
    db: Session = Depends(get_db),
):
    agent = (
        db.query(models.EdgeAgent)
        .filter(
            models.EdgeAgent.id == agent_id,
            models.EdgeAgent.user_id == current_user.id,
            models.EdgeAgent.revoked_at.is_(None),
            models.EdgeAgent.status != "REVOKED",
        )
        .first()
    )

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent Edge introuvable")

    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == current_user.id,
        )
        .first()
    )

    if camera is None:
        raise HTTPException(status_code=404, detail="Caméra introuvable")

    existing = (
        db.query(models.EdgeAgentCamera)
        .filter(models.EdgeAgentCamera.camera_id == camera_id)
        .first()
    )

    if existing:
        if existing.agent_id == agent_id:
            return {"message": "Caméra déjà affectée à cet agent"}

        raise HTTPException(
            status_code=409,
            detail="Cette caméra est déjà affectée à un autre agent Edge",
        )

    assignment = models.EdgeAgentCamera(
        agent_id=agent.id,
        camera_id=camera.id,
        user_id=current_user.id,
    )

    db.add(assignment)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Conflit lors de l'affectation de la caméra",
        )

    return {
        "message": "Caméra affectée à l'agent Edge",
        "agent_id": agent.id,
        "camera_id": camera.id,
    }


@router.delete("/agents/{agent_id}/cameras/{camera_id}")
def unassign_camera(
    agent_id: int,
    camera_id: int,
    current_user: models.User = Depends(require_client),
    db: Session = Depends(get_db),
):
    assignment = (
        db.query(models.EdgeAgentCamera)
        .join(
            models.EdgeAgent,
            models.EdgeAgent.id == models.EdgeAgentCamera.agent_id,
        )
        .filter(
            models.EdgeAgentCamera.agent_id == agent_id,
            models.EdgeAgentCamera.camera_id == camera_id,
            models.EdgeAgentCamera.user_id == current_user.id,
            models.EdgeAgent.user_id == current_user.id,
        )
        .first()
    )

    if assignment is None:
        raise HTTPException(status_code=404, detail="Affectation introuvable")

    db.delete(assignment)
    db.commit()

    return {"message": "Caméra retirée de l'agent Edge"}


@router.delete("/agents/{agent_id}")
def revoke_agent(
    agent_id: int,
    current_user: models.User = Depends(require_client),
    db: Session = Depends(get_db),
):
    agent = (
        db.query(models.EdgeAgent)
        .filter(
            models.EdgeAgent.id == agent_id,
            models.EdgeAgent.user_id == current_user.id,
        )
        .first()
    )

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent Edge introuvable")

    if agent.revoked_at is not None:
        return {"message": "Agent déjà révoqué"}

    agent.revoked_at = datetime.utcnow()
    agent.status = "REVOKED"

    db.query(models.EdgeAgentCamera).filter(
        models.EdgeAgentCamera.agent_id == agent.id,
        models.EdgeAgentCamera.user_id == current_user.id,
    ).delete(synchronize_session=False)

    db.commit()

    return {"message": "Agent Edge révoqué", "agent_id": agent.id}


@router.post("/heartbeat")
def agent_heartbeat(
    agent: models.EdgeAgent = Depends(get_authenticated_agent),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    resync_required = False

    try:
        for attempt in range(3):
            current_status = (
                db.query(models.EdgeAgent.status)
                .filter(
                    models.EdgeAgent.id == agent.id,
                    models.EdgeAgent.revoked_at.is_(None),
                )
                .scalar()
            )

            if current_status is None:
                db.rollback()
                raise HTTPException(
                    status_code=401,
                    detail="Agent Edge non autorisé",
                )

            updated = (
                db.query(models.EdgeAgent)
                .filter(
                    models.EdgeAgent.id == agent.id,
                    models.EdgeAgent.revoked_at.is_(None),
                    models.EdgeAgent.status == current_status,
                )
                .update(
                    {
                        "last_seen_at": now,
                        "status": "ONLINE",
                    },
                    synchronize_session=False,
                )
            )

            if updated == 1:
                resync_required = current_status == "OFFLINE"
                db.commit()
                break

            db.rollback()

        else:
            raise HTTPException(
                status_code=409,
                detail="Impossible de synchroniser le statut de l'agent.",
            )

    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Heartbeat reçu",
        "agent_id": agent.id,
        "status": "ONLINE",
        "resync_required": resync_required,
        "server_time": now.isoformat(),
    }

@router.get("/config")
def get_agent_config(
    agent: models.EdgeAgent = Depends(get_authenticated_agent),
    db: Session = Depends(get_db),
):
    """
    Configuration des seules caméras affectées à cet agent.
    Les paramètres RTSP ne sont transmis qu'à l'agent authentifié.
    """
    from services.schedule_service import get_camera_ai_enabled

    assignments = (
        db.query(models.EdgeAgentCamera, models.Camera)
        .join(
            models.Camera,
            models.Camera.id == models.EdgeAgentCamera.camera_id,
        )
        .filter(
            models.EdgeAgentCamera.agent_id == agent.id,
            models.EdgeAgentCamera.user_id == agent.user_id,
            models.Camera.user_id == agent.user_id,
        )
        .order_by(models.Camera.id.asc())
        .all()
    )

    cameras = []

    for assignment, camera in assignments:
        try:
            zones = json.loads(camera.zones_json or "[]")
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=500,
                detail=f"Configuration des zones invalide pour la caméra {camera.id}",
            )

        if not isinstance(zones, list):
            raise HTTPException(
                status_code=500,
                detail=f"Format des zones invalide pour la caméra {camera.id}",
            )

        # Réutilise la logique officielle : contrôle manuel,
        # programme individuel, programme général, puis valeur par défaut.
        scheduled_ai_enabled = get_camera_ai_enabled(db, camera)
        ai_enabled = bool(camera.is_enabled and scheduled_ai_enabled)

        control = (
            db.query(models.CameraSurveillanceControl)
            .filter(
                models.CameraSurveillanceControl.camera_id == camera.id
            )
            .first()
        )

        schedule_source = "DEFAULT_BEHAVIOR"
        schedule = None

        individual_assignment = (
            db.query(models.CameraScheduleAssignment)
            .filter(
                models.CameraScheduleAssignment.camera_id == camera.id,
                models.CameraScheduleAssignment.user_id == agent.user_id,
            )
            .first()
        )

        if individual_assignment:
            schedule = (
                db.query(models.SurveillanceSchedule)
                .filter(
                    models.SurveillanceSchedule.id == individual_assignment.schedule_id,
                    models.SurveillanceSchedule.user_id == agent.user_id,
                )
                .first()
            )
            if schedule:
                schedule_source = "CAMERA"

        if schedule is None:
            schedule = (
                db.query(models.SurveillanceSchedule)
                .filter(
                    models.SurveillanceSchedule.user_id == agent.user_id,
                    models.SurveillanceSchedule.is_default.is_(True),
                )
                .order_by(models.SurveillanceSchedule.id.asc())
                .first()
            )
            if schedule:
                schedule_source = "DEFAULT"

        schedule_data = None
        if schedule:
            schedule_data = {
                "id": schedule.id,
                "name": schedule.name,
                "timezone": schedule.timezone,
                "is_active": schedule.is_active,
                "is_default": schedule.is_default,
                "rules": [
                    {
                        "weekday": rule.weekday,
                        "start_time": rule.start_time,
                        "end_time": rule.end_time,
                        "is_active": rule.is_active,
                    }
                    for rule in schedule.rules
                ],
            }

        cameras.append({
            "id": camera.id,
            "name": camera.name,
            "brand": camera.brand,
            "model": camera.model,
            "ip_address": camera.ip_address,
            "rtsp_url": camera.rtsp_url,
            "site_name": camera.site_name,
            "location": camera.location,
            "is_enabled": camera.is_enabled,
            "status": camera.status,
            "zones": zones,
            "ai_enabled": ai_enabled,
            "schedule_source": schedule_source,
            "schedule": schedule_data,
            "control": {
                "mode": control.mode if control else "AUTO",
                "expires_at": (
                    control.expires_at.isoformat()
                    if control and control.expires_at else None
                ),
            },
        })

    return {
        "agent_id": agent.id,
        "agent_name": agent.name,
        "config_time": datetime.utcnow().isoformat(),
        "total_cameras": len(cameras),
        "cameras": cameras,
    }


class CameraStatusUpdate(BaseModel):
    status: Literal["ACTIVE", "OFFLINE"]


@router.post("/cameras/{camera_id}/status")
def update_edge_camera_status(
    camera_id: int,
    payload: CameraStatusUpdate,
    agent: models.EdgeAgent = Depends(get_authenticated_agent),
    db: Session = Depends(get_db),
):
    # Vérifier que cette caméra est affectée à cet agent.
    assignment = (
        db.query(models.EdgeAgentCamera)
        .filter(
            models.EdgeAgentCamera.agent_id == agent.id,
            models.EdgeAgentCamera.camera_id == camera_id,
            models.EdgeAgentCamera.user_id == agent.user_id,
        )
        .first()
    )

    if assignment is None:
        raise HTTPException(
            status_code=404,
            detail="Caméra non affectée à cet agent Edge",
        )

    # Vérifier également la propriété réelle de la caméra.
    camera = (
        db.query(models.Camera)
        .filter(
            models.Camera.id == camera_id,
            models.Camera.user_id == agent.user_id,
        )
        .first()
    )

    if camera is None:
        raise HTTPException(
            status_code=404,
            detail="Caméra introuvable",
        )

    updated = update_camera_status(
        camera_id,
        payload.status,
    )

    if not updated:
        raise HTTPException(
            status_code=409,
            detail="Impossible de mettre à jour le statut de cette caméra",
        )

    return {
        "message": "Statut de la caméra mis à jour",
        "camera_id": camera_id,
        "status": payload.status,
        "updated_at": datetime.utcnow().isoformat(),
    }

@router.post("/incidents", status_code=201)
async def receive_edge_incident(
    metadata: str = Form(...),
    images: list[UploadFile] = File(...),
    agent: models.EdgeAgent = Depends(get_authenticated_agent),
    db: Session = Depends(get_db),
):
    """Reçoit les incidents et leurs preuves depuis VIDA EDGE."""

    MAX_IMAGES = 5
    MAX_IMAGE_SIZE = 5 * 1024 * 1024

    saved_paths = []

    try:
        # 1. Valider les métadonnées.
        if len(metadata) > 16 * 1024:
            raise HTTPException(
                status_code=413,
                detail="Les métadonnées dépassent la limite autorisée.",
            )

        try:
            data = json.loads(metadata)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=422,
                detail="Métadonnées JSON invalides.",
            )

        if not isinstance(data, dict):
            raise HTTPException(
                status_code=422,
                detail="Les métadonnées doivent être un objet JSON.",
            )

        camera_id = data.get("camera_id")
        # Identifiant stable généré par VIDA EDGE pour cette détection.
        edge_event_id = data.get("edge_event_id")

        if edge_event_id is not None:
            if not isinstance(edge_event_id, str):
                raise HTTPException(
                    status_code=422,
                    detail="Identifiant d'événement Edge invalide.",
                )
            try:
                edge_event_id = str(uuid.UUID(edge_event_id))
            except (ValueError, AttributeError):
                raise HTTPException(
                    status_code=422,
                    detail="Identifiant d'événement Edge invalide.",
                )
        timestamp = data.get("timestamp")
        persons_count = data.get("persons_count")
        zones = data.get("zones_triggered")

        if (
            not isinstance(camera_id, int)
            or isinstance(camera_id, bool)
            or camera_id <= 0
        ):
            raise HTTPException(
                status_code=422,
                detail="Identifiant de caméra invalide.",
            )

        if (
            not isinstance(timestamp, (int, float))
            or isinstance(timestamp, bool)
        ):
            raise HTTPException(
                status_code=422,
                detail="Horodatage invalide.",
            )

        try:
            incident_time = datetime.utcfromtimestamp(timestamp)
        except (ValueError, OverflowError, OSError):
            raise HTTPException(
                status_code=422,
                detail="Horodatage hors limites.",
            )

        if (
            not isinstance(persons_count, int)
            or isinstance(persons_count, bool)
            or not 1 <= persons_count <= 100
        ):
            raise HTTPException(
                status_code=422,
                detail="Nombre de personnes invalide.",
            )

        if (
            not isinstance(zones, list)
            or not zones
            or len(zones) > 20
            or any(
                not isinstance(zone, str)
                or not zone.strip()
                or len(zone) > 120
                for zone in zones
            )
        ):
            raise HTTPException(
                status_code=422,
                detail="Liste des zones invalide.",
            )

        confidence = data.get("best_confidence")
        if (
            not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or not 0 <= confidence <= 1
        ):
            raise HTTPException(
                status_code=422,
                detail="Confiance de détection invalide.",
            )

        # 3. Vérifier l'affectation de la caméra.
        assignment = (
            db.query(models.EdgeAgentCamera)
            .filter(
                models.EdgeAgentCamera.agent_id == agent.id,
                models.EdgeAgentCamera.camera_id == camera_id,
                models.EdgeAgentCamera.user_id == agent.user_id,
            )
            .first()
        )

        if assignment is None:
            raise HTTPException(
                status_code=404,
                detail="Caméra non affectée à cet agent Edge.",
            )

        # 4. Vérifier la propriété de la caméra.
        camera = (
            db.query(models.Camera)
            .filter(
                models.Camera.id == camera_id,
                models.Camera.user_id == agent.user_id,
            )
            .first()
        )

        if camera is None:
            raise HTTPException(
                status_code=404,
                detail="Caméra introuvable.",
            )

        user = (
            db.query(models.User)
            .filter(models.User.id == agent.user_id)
            .first()
        )

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Propriétaire de l'agent introuvable.",
            )

        # 5. Vérifier si cet événement a déjà été enregistré.
        if edge_event_id is not None:
            existing = (
                db.query(models.Incident)
                .filter(
                    models.Incident.edge_event_id == edge_event_id
                )
                .first()
            )

            if existing is not None:
                if (
                    existing.user_id != agent.user_id
                    or existing.camera_id != camera_id
                ):
                    raise HTTPException(
                        status_code=409,
                        detail="Cet identifiant d'événement est déjà utilisé.",
                    )

                existing_image_paths = [
                    image.image_path for image in existing.images
                ]

                return {
                    "message": "Incident déjà enregistré.",
                    "incident_id": existing.incident_id,
                    "database_id": existing.id,
                    "camera_id": existing.camera_id,
                    "images_count": existing.images_count,
                    "image_paths": existing_image_paths,
                }

        # 2. Vérifier le nombre d'images.
        if not 1 <= len(images) <= MAX_IMAGES:
            raise HTTPException(
                status_code=422,
                detail="L'incident doit contenir entre 1 et 5 images.",
            )

        # 5. Lire et valider les images JPEG.
        validated_images = []

        for upload in images:
            if upload.content_type != "image/jpeg":
                raise HTTPException(
                    status_code=415,
                    detail="Seules les images JPEG sont acceptées.",
                )

            content = await upload.read(MAX_IMAGE_SIZE + 1)

            if len(content) > MAX_IMAGE_SIZE:
                raise HTTPException(
                    status_code=413,
                    detail="Une image dépasse la limite de 5 Mo.",
                )

            if (
                len(content) < 4
                or not content.startswith(b"\xff\xd8\xff")
                or not content.endswith(b"\xff\xd9")
            ):
                raise HTTPException(
                    status_code=415,
                    detail="Fichier JPEG invalide.",
                )

            validated_images.append(content)

        # 6. Enregistrer les preuves avec des noms générés côté serveur.
        image_paths = []
        storage_root = get_storage_path("images", "placeholder.jpg").parent.parent

        for content in validated_images:
            filename = f"vida_{secrets.token_hex(16)}.jpg"
            destination = get_storage_path("images", filename)

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            # Enregistrer immédiatement le chemin pour pouvoir supprimer
            # le fichier même si l'écriture échoue en cours de route.
            with destination.open("xb") as image_file:
                saved_paths.append(destination)
                image_file.write(content)

            image_paths.append(str(destination.relative_to(storage_root)))

        # 7. Créer l'incident.
        incident_id = (
            f"VIDA-{int(timestamp)}-{secrets.token_hex(4)}"
        )

        incident = models.Incident(
            user_id=agent.user_id,
            camera_id=camera.id,
            incident_id=incident_id,
            edge_event_id=edge_event_id,
            timestamp=incident_time.isoformat(),
            client_name=user.email,
            site_name=camera.site_name,
            zone_name=", ".join(zones),
            alert_level="HIGH",
            persons_count=persons_count,
            intrusion_duration=0,
            image_path=image_paths[0],
            images_count=len(image_paths),
            videos_count=0,
            status="OPEN",
            start_time=incident_time.isoformat(),
            last_seen=incident_time.isoformat(),
            last_detection=int(timestamp),
            images=[
                models.IncidentImage(
                    image_path=image_path,
                    mime_type="image/jpeg",
                    size_bytes=len(content),
                )
                for image_path, content in zip(image_paths, validated_images)
            ],
        )

        db.add(incident)
        db.flush()
        db.commit()

        return {
            "message": "Incident reçu et enregistré.",
            "incident_id": incident.incident_id,
            "database_id": incident.id,
            "camera_id": camera.id,
            "images_count": len(image_paths),
            "image_paths": image_paths,
        }

    except HTTPException:
        db.rollback()
        for path in saved_paths:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        raise

    except IntegrityError:
        db.rollback()

        for path in saved_paths:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

        # Une autre requête a peut-être enregistré le même événement.
        if edge_event_id is not None:
            existing = (
                db.query(models.Incident)
                .filter(
                    models.Incident.edge_event_id == edge_event_id
                )
                .first()
            )

            if existing is not None:
                if (
                    existing.user_id != agent.user_id
                    or existing.camera_id != camera_id
                ):
                    raise HTTPException(
                        status_code=409,
                        detail="Cet identifiant d'événement est déjà utilisé.",
                    )

                return {
                    "message": "Incident déjà enregistré.",
                    "incident_id": existing.incident_id,
                    "database_id": existing.id,
                    "camera_id": existing.camera_id,
                    "images_count": existing.images_count,
                    "image_paths": [
                        image.image_path for image in existing.images
                    ],
                }

        raise HTTPException(
            status_code=500,
            detail="Erreur lors de l'enregistrement de l'incident.",
        )

    except Exception:
        db.rollback()
        for path in saved_paths:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        raise HTTPException(
            status_code=500,
            detail="Erreur lors de l'enregistrement de l'incident.",
        )
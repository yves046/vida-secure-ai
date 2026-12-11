from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from datetime import datetime

from database import Base



class User(Base):

    __tablename__ = "users"



    id = Column(Integer, primary_key=True, index=True)

    email = Column(String, unique=True, index=True, nullable=False)

    role = Column(String, nullable=False, default='client')

    password_hash = Column(String, nullable=False)

    stripe_customer_id = Column(String, nullable=True)

    paid = Column(Boolean, default=False)

    paid_until = Column(DateTime, nullable=True)

    trial_started_at = Column(DateTime, nullable=True)

    trial_until = Column(DateTime, nullable=True)



class Camera(Base):

    __tablename__ = "cameras"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(

        Integer,

        ForeignKey("users.id"),

        nullable=False

    )



    # Identification

    name = Column(String, nullable=False)



    brand = Column(String, nullable=True)

    model = Column(String, nullable=True)



    ip_address = Column(String, nullable=True)



    rtsp_url = Column(String, nullable=False)



    # Organisation

    site_name = Column(String, nullable=True)

    location = Column(String, nullable=True)



    # État administratif

    is_enabled = Column(Boolean, nullable=False, default=True)



    # État technique du flux

    status = Column(String, default="ACTIVE")



    description = Column(String, nullable=True)



    # Compatibilité V1

    zones_json = Column(String, nullable=True)



    created_at = Column(

        DateTime,

        default=datetime.utcnow

    )



    updated_at = Column(

        DateTime,

        default=datetime.utcnow,

        onupdate=datetime.utcnow

    )



class Payment(Base):

    __tablename__ = "payments"



    __table_args__ = (

        UniqueConstraint("reference", name="uq_payment_reference"),

    )



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(

        Integer,

        ForeignKey("users.id"),

        nullable=False,

        index=True

    )



    reference = Column(String, nullable=False, unique=True, index=True)



    amount = Column(Float, nullable=False)



    currency = Column(String, nullable=False, default="XOF")



    status = Column(String, nullable=False, default="pending")



    created_at = Column(DateTime, default=datetime.utcnow)



    processed_at = Column(DateTime, nullable=True)

    provider = Column(String, nullable=True)

    provider_session_id = Column(String, nullable=True, unique=True, index=True)

    plan = Column(String, nullable=True)

    provider_transaction_id = Column(String, nullable=True, unique=True, index=True)



class Alert(Base):

    __tablename__ = "alerts"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(Integer, nullable=True)  # 🔥 AJOUT CRUCIAL



    message = Column(String)

    video_url = Column(String)

    timestamp = Column(DateTime, default=datetime.utcnow)



class Incident(Base):



    __tablename__ = "incidents"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(Integer, nullable=True)

    camera_id = Column(Integer, nullable=True)



    incident_id = Column(String, nullable=True)
    edge_event_id = Column(String(36), nullable=True, unique=True, index=True)

    timestamp = Column(String, nullable=True)



    client_name = Column(String, nullable=True)

    site_name = Column(String, nullable=True)

    zone_name = Column(String, nullable=True)



    alert_level = Column(String, nullable=True)

    persons_count = Column(Integer, nullable=True)

    intrusion_duration = Column(Float, nullable=True)



    pdf_path = Column(String, nullable=True)

    image_path = Column(String, nullable=True)

    video_path = Column(String, nullable=True)



    status = Column(String, default="OPEN")



    start_time = Column(String, nullable=True)

    last_seen = Column(String, nullable=True)

    end_time = Column(String, nullable=True)



    images_count = Column(Integer, default=1)

    videos_count = Column(Integer, default=1)

    last_detection = Column(Integer, default=0)

    images = relationship(
        "IncidentImage",
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="IncidentImage.id",
    )


class IncidentImage(Base):
    __tablename__ = "incident_images"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(
        Integer,
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    image_path = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    mime_type = Column(String(100), nullable=False, default="image/jpeg")
    size_bytes = Column(Integer, nullable=True)

    incident = relationship("Incident", back_populates="images")


class Lead(Base):

    __tablename__ = "leads"



    id = Column(Integer, primary_key=True, index=True)

    full_name = Column(String(150), nullable=False)

    company_name = Column(String(150), nullable=False)

    email = Column(String(255), nullable=False, index=True)

    phone = Column(String(50), nullable=False)

    camera_count = Column(Integer, nullable=True)

    message = Column(String(2000), nullable=True)

    status = Column(String(30), nullable=False, default="new")

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)





class CameraHealthEvent(Base):

    __tablename__ = "camera_health_events"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(

        Integer,

        ForeignKey("users.id"),

        nullable=False,

        index=True

    )



    camera_id = Column(

        Integer,

        ForeignKey("cameras.id"),

        nullable=False,

        index=True

    )



    reason = Column(String, nullable=True)



    started_at = Column(

        DateTime,

        nullable=False,

        default=datetime.utcnow

    )



    resolved_at = Column(DateTime, nullable=True)



    duration_seconds = Column(Float, nullable=True)



    offline_notification_sent = Column(

        Boolean,

        nullable=False,

        default=False

    )



    restored_notification_sent = Column(

        Boolean,

        nullable=False,

        default=False

    )



    notifications_enabled = Column(

        Boolean,

        nullable=False,

        default=True

    )



# ==========================================

# PROGRAMMES HORAIRES DE SURVEILLANCE VIDA

# ==========================================



class SurveillanceSchedule(Base):

    __tablename__ = "surveillance_schedules"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(

        Integer,

        ForeignKey("users.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    name = Column(String(100), nullable=False)



    timezone = Column(

        String(64),

        nullable=False,

        default="Africa/Abidjan"

    )



    is_active = Column(Boolean, nullable=False, default=True)



    is_default = Column(Boolean, nullable=False, default=False)



    created_at = Column(

        DateTime,

        nullable=False,

        default=datetime.utcnow

    )



    rules = relationship(

        "SurveillanceScheduleRule",

        back_populates="schedule",

        cascade="all, delete-orphan"

    )



class SurveillanceScheduleRule(Base):

    __tablename__ = "surveillance_schedule_rules"



    id = Column(Integer, primary_key=True, index=True)



    schedule_id = Column(

        Integer,

        ForeignKey("surveillance_schedules.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    # 0 = lundi, 6 = dimanche

    weekday = Column(Integer, nullable=False)



    # Format HH:MM

    start_time = Column(String(5), nullable=False)



    # Format HH:MM

    end_time = Column(String(5), nullable=False)



    is_active = Column(Boolean, nullable=False, default=True)



    schedule = relationship(

        "SurveillanceSchedule",

        back_populates="rules"

    )



class CameraScheduleAssignment(Base):

    __tablename__ = "camera_schedule_assignments"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(

        Integer,

        ForeignKey("users.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    camera_id = Column(

        Integer,

        ForeignKey("cameras.id", ondelete="CASCADE"),

        nullable=False,

        unique=True,

        index=True

    )



    schedule_id = Column(

        Integer,

        ForeignKey("surveillance_schedules.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    created_at = Column(

        DateTime,

        nullable=False,

        default=datetime.utcnow

    )





class CameraSurveillanceControl(Base):

    __tablename__ = "camera_surveillance_controls"



    id = Column(Integer, primary_key=True, index=True)



    camera_id = Column(

        Integer,

        ForeignKey("cameras.id", ondelete="CASCADE"),

        nullable=False,

        unique=True,

        index=True

    )



    # AUTO, FORCE_ON ou FORCE_OFF

    mode = Column(

        String(20),

        nullable=False,

        default="AUTO"

    )



    expires_at = Column(DateTime, nullable=True)



    updated_at = Column(

        DateTime,

        nullable=False,

        default=datetime.utcnow,

        onupdate=datetime.utcnow

    )





# ==========================================

# VIDA EDGE — IDENTITÉ ET AFFECTATION CAMÉRAS

# ==========================================



class EdgeAgent(Base):

    __tablename__ = "edge_agents"



    id = Column(Integer, primary_key=True, index=True)



    user_id = Column(

        Integer,

        ForeignKey("users.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    name = Column(String(120), nullable=False)



    # Empreinte SHA-256 du secret : jamais le secret en clair.

    token_hash = Column(String(64), nullable=False, unique=True, index=True)



    status = Column(String(20), nullable=False, default="PENDING")



    last_seen_at = Column(DateTime, nullable=True)



    created_at = Column(

        DateTime,

        nullable=False,

        default=datetime.utcnow

    )



    revoked_at = Column(DateTime, nullable=True)





class EdgeAgentCamera(Base):

    __tablename__ = "edge_agent_cameras"



    __table_args__ = (

        UniqueConstraint(

            "camera_id",

            name="uq_edge_agent_camera_camera"

        ),

    )



    id = Column(Integer, primary_key=True, index=True)



    agent_id = Column(

        Integer,

        ForeignKey("edge_agents.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    camera_id = Column(

        Integer,

        ForeignKey("cameras.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    user_id = Column(

        Integer,

        ForeignKey("users.id", ondelete="CASCADE"),

        nullable=False,

        index=True

    )



    created_at = Column(

        DateTime,

        nullable=False,

        default=datetime.utcnow

    )


class HistoricalAlert(Base):
    """
    Archive des alertes provenant des anciennes bases VIDA.
    Distincte des incidents et alertes opérationnels actuels.
    """

    __tablename__ = "historical_alerts"

    __table_args__ = (
        UniqueConstraint(
            "source_db",
            "source_alert_id",
            name="uq_historical_alert_source_record"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    # Provenance de l'enregistrement historique
    source_db = Column(String(100), nullable=False)
    source_alert_id = Column(Integer, nullable=False)

    # Propriétaire actuel dans VIDA
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Ancien identifiant dans la base SQLite source
    source_user_id = Column(Integer, nullable=True)

    message = Column(String, nullable=True)
    source_video_url = Column(String, nullable=True)
    stored_video_path = Column(String, nullable=True)

    # NOT_CHECKED, FIRST_FRAME_OK, NO_VIDEO_STREAM,
    # MISSING_FILE ou NO_REFERENCE
    video_status = Column(
        String(30),
        nullable=False,
        default="NOT_CHECKED"
    )

    timestamp = Column(DateTime, nullable=True, index=True)

    imported_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    # NOT_CHECKED, FIRST_FRAME_OK, NO_VIDEO_STREAM,
    # MISSING_FILE, NO_REFERENCE ou UNVERIFIED_CONTENT
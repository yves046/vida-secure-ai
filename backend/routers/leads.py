from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

import models
from deps import get_db, get_current_admin


router = APIRouter(tags=["Sales Leads"])


class LeadRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    company_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=8, max_length=50)
    camera_count: int | None = Field(default=None, ge=1, le=10000)
    message: str | None = Field(default=None, max_length=2000)


@router.post("/leads", status_code=201)
def create_lead(
    data: LeadRequest,
    db: Session = Depends(get_db)
):
    try:
        lead = models.Lead(
            full_name=data.full_name.strip(),
            company_name=data.company_name.strip(),
            email=str(data.email).lower(),
            phone=data.phone.strip(),
            camera_count=data.camera_count,
            message=data.message.strip() if data.message else None,
            status="new",
            created_at=datetime.utcnow()
        )

        db.add(lead)
        db.commit()
        db.refresh(lead)

        return {
            "message": "Demande de démonstration enregistrée.",
            "lead_id": lead.id
        }

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Impossible d'enregistrer votre demande."
        )


# ================= ADMINISTRATION COMMERCIALE =================

class LeadStatusUpdate(BaseModel):
    status: str = Field(min_length=2, max_length=30)


@router.get("/leads")
def get_admin_leads(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_admin: models.User = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    query = db.query(models.Lead)
    total = query.count()

    leads = (
        query.order_by(models.Lead.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "leads": [
            {
                "id": lead.id,
                "full_name": lead.full_name,
                "company_name": lead.company_name,
                "email": lead.email,
                "phone": lead.phone,
                "camera_count": lead.camera_count,
                "message": lead.message,
                "status": lead.status,
                "created_at": lead.created_at.isoformat() if lead.created_at else None
            }
            for lead in leads
        ]
    }


@router.get("/leads/{lead_id}")
def get_admin_lead(
    lead_id: int,
    current_admin: models.User = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    lead = db.query(models.Lead).filter(
        models.Lead.id == lead_id
    ).first()

    if lead is None:
        raise HTTPException(status_code=404, detail="Prospect introuvable.")

    return {
        "id": lead.id,
        "full_name": lead.full_name,
        "company_name": lead.company_name,
        "email": lead.email,
        "phone": lead.phone,
        "camera_count": lead.camera_count,
        "message": lead.message,
        "status": lead.status,
        "created_at": lead.created_at.isoformat() if lead.created_at else None
    }


@router.patch("/leads/{lead_id}/status")
def update_admin_lead_status(
    lead_id: int,
    data: LeadStatusUpdate,
    current_admin: models.User = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    allowed_statuses = {
        "new",
        "contacted",
        "demo_scheduled",
        "client",
        "lost"
    }

    if data.status not in allowed_statuses:
        raise HTTPException(
            status_code=422,
            detail="Statut invalide."
        )

    lead = db.query(models.Lead).filter(
        models.Lead.id == lead_id
    ).first()

    if lead is None:
        raise HTTPException(status_code=404, detail="Prospect introuvable.")

    lead.status = data.status
    db.commit()
    db.refresh(lead)

    return {
        "message": "Statut du prospect mis à jour.",
        "lead_id": lead.id,
        "status": lead.status
    }

import os
import uuid
from decimal import Decimal
from typing import Literal

import requests
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, StrictInt
from sqlalchemy.orm import Session

import models
from deps import get_db, get_current_user

router = APIRouter(prefix="/payments", tags=["SasPay Payments"])

PLANS = {
    "essential": {
        "name": "VIDA Essential",
        "amount": Decimal("15000.00"),
        "currency": "XOF",
    },
    "professional": {
        "name": "VIDA Professional",
        "amount": Decimal("35000.00"),
        "currency": "XOF",
    },
}


class CheckoutRequest(BaseModel):
    camera_count: StrictInt | None = None
    plan: Literal["essential", "professional"] | None = None


def get_saspay_config():
    secret = os.getenv("SASPAY_SECRET_KEY")
    base_url = os.getenv("SASPAY_BASE_URL", "").rstrip("/")

    if not secret or not base_url:
        raise HTTPException(
            status_code=500,
            detail="Configuration SasPay incomplète."
        )

    return secret, base_url



@router.post("/checkout", status_code=status.HTTP_201_CREATED)
def create_checkout(
    payload: CheckoutRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(
            status_code=403,
            detail="Seuls les comptes clients peuvent souscrire."
        )

    if payload.camera_count is not None:
        camera_count = payload.camera_count

        if not 1 <= camera_count <= 10:
            raise HTTPException(
                status_code=400,
                detail="Le nombre de caméras doit être compris entre 1 et 10."
            )

        plan_code = f"cameras_{camera_count}"
        plan = {
            "name": f"VIDA - {camera_count} caméra(s)",
            "amount": Decimal("15000.00") + Decimal("10000.00") * (camera_count - 1),
            "currency": "XOF",
        }

    elif payload.plan in PLANS:
        plan_code = payload.plan
        plan = PLANS[plan_code]

    else:
        raise HTTPException(
            status_code=400,
            detail="Sélectionnez un nombre de caméras valide."
        )

    secret, base_url = get_saspay_config()
    payment_id = None
    reference = str(uuid.uuid4())

    # Phase 1 : réserver le paiement dans Neon.
    try:
        locked_user = (
            db.query(models.User)
            .filter(models.User.id == user.id)
            .with_for_update()
            .first()
        )

        if not locked_user:
            raise HTTPException(status_code=404, detail="Compte introuvable.")

        # Empêcher une souscription inférieure au nombre
        # de caméras déjà enregistrées sur ce compte.
        current_camera_count = (
            db.query(models.Camera)
            .filter(models.Camera.user_id == user.id)
            .count()
        )

        requested_camera_limit = (
            camera_count
            if payload.camera_count is not None
            else {"essential": 1, "professional": 3}[plan_code]
        )

        if current_camera_count > requested_camera_limit:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Votre compte possède déjà {current_camera_count} caméra(s). "
                    f"L'offre sélectionnée en couvre {requested_camera_limit}. "
                    "Choisissez une capacité au moins égale à votre équipement."
                )
            )

        pending = (
            db.query(models.Payment)
            .filter(
                models.Payment.user_id == user.id,
                models.Payment.provider == "saspay",
                models.Payment.status.in_([
                    "creating",
                    "pending",
                    "unknown",
                    "paid_pending_verification",
                ]),
            )
            .order_by(models.Payment.created_at.desc())
            .first()
        )

        if pending:
            raise HTTPException(
                status_code=409,
                detail="Un paiement précédent existe. Vérifiez son statut avant de créer une nouvelle session."
            )

        payment = models.Payment(
            user_id=user.id,
            reference=reference,
            amount=float(plan["amount"]),
            currency=plan["currency"],
            status="creating",
            provider="saspay",
            plan=plan_code,
        )

        db.add(payment)
        db.flush()
        payment_id = payment.id
        db.commit()

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Impossible de réserver le paiement dans la base de données."
        )

    # Phase 2 : appel SasPay sans verrou SQL ouvert.
    checkout_payload = {
        "amount": str(plan["amount"]),
        "currency": plan["currency"],
        "customer_email": user.email,
        "customer_name": user.email.split("@")[0],
        "description": f"{plan['name']} - abonnement mensuel VIDA",
        "metadata": {
            "vida_payment_reference": reference,
            "vida_user_id": str(user.id),
            "vida_plan": plan_code,
        },
    }

    return_url = os.getenv("SASPAY_RETURN_URL")
    if return_url:
        separator = "&" if "?" in return_url else "?"
        checkout_payload["return_url"] = (
            f"{return_url}{separator}reference={reference}"
        )

    try:
        response = requests.post(
            f"{base_url}/checkout-sessions/",
            json=checkout_payload,
            headers={
                "Authorization": f"Bearer {secret}",
                "Content-Type": "application/json",
            },
            timeout=20,
        )

        if 400 <= response.status_code < 500:
            db.query(models.Payment).filter(
                models.Payment.id == payment_id
            ).update({"status": "failed"})
            db.commit()
            raise HTTPException(
                status_code=502,
                detail="SasPay a refusé la création de la session."
            )

        response.raise_for_status()
        data = response.json().get("data") or {}
        session_id = data.get("id")
        checkout_url = data.get("checkout_url")

        if not session_id or not checkout_url:
            raise ValueError("Réponse Checkout incomplète.")

    except HTTPException:
        raise
    except (requests.RequestException, ValueError):
        db.query(models.Payment).filter(
            models.Payment.id == payment_id
        ).update({"status": "unknown"})
        db.commit()
        raise HTTPException(
            status_code=502,
            detail="Résultat de création incertain. Ne relancez pas le paiement avant vérification."
        )

    # Phase 3 : enregistrer la session dans une nouvelle transaction.
    try:
        saved_payment = (
            db.query(models.Payment)
            .filter(models.Payment.id == payment_id)
            .with_for_update()
            .first()
        )

        if not saved_payment:
            raise RuntimeError("Réservation de paiement introuvable.")

        saved_payment.provider_session_id = session_id
        saved_payment.status = "pending"
        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Session créée chez SasPay, mais enregistrement local incertain. Ne relancez pas le paiement."
        )

    return {
        "message": "Session de paiement créée.",
        "reference": reference,
        "checkout_url": checkout_url,
        "plan": plan_code,
        "amount": str(plan["amount"]),
        "currency": plan["currency"],
        "status": "pending",
    }


@router.get("/{reference}/status")
def verify_checkout(
    reference: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timedelta
    from decimal import Decimal
    from sqlalchemy.exc import IntegrityError

    secret, base_url = get_saspay_config()

    # Première lecture sans verrou.
    snapshot = (
        db.query(models.Payment)
        .filter(
            models.Payment.reference == reference,
            models.Payment.user_id == user.id,
            models.Payment.provider == "saspay",
        )
        .first()
    )

    if not snapshot:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")

    if snapshot.status == "paid":
        return {
            "status": "paid",
            "message": "Paiement déjà confirmé.",
            "plan": snapshot.plan,
        }

    session_id = snapshot.provider_session_id

    if not session_id:
        raise HTTPException(
            status_code=409,
            detail="Session SasPay indisponible. Vérification nécessaire."
        )

    # Appel réseau hors transaction SQL verrouillée.
    try:
        response = requests.get(
            f"{base_url}/checkout-sessions/{session_id}/status/",
            headers={"Authorization": f"Bearer {secret}"},
            timeout=15,
        )
        response.raise_for_status()
        remote = response.json().get("data") or {}
    except (requests.RequestException, ValueError):
        raise HTTPException(
            status_code=502,
            detail="Impossible de vérifier le paiement auprès de SasPay."
        )

    if remote.get("id") != session_id:
        raise HTTPException(
            status_code=502,
            detail="Identifiant de session SasPay incohérent."
        )

    # Vérification des données de montant si SasPay les fournit.
    remote_amount = remote.get("amount")
    remote_currency = remote.get("currency")

    if remote_amount is not None:
        if Decimal(str(remote_amount)) != Decimal(str(snapshot.amount)):
            raise HTTPException(
                status_code=409,
                detail="Le montant confirmé ne correspond pas au paiement enregistré."
            )

    if remote_currency is not None and remote_currency != snapshot.currency:
        raise HTTPException(
            status_code=409,
            detail="La devise confirmée ne correspond pas au paiement enregistré."
        )

    remote_status = remote.get("status")
    transaction_status = remote.get("transaction_status")

    # Libérer la transaction de lecture avant les verrous.
    db.rollback()

    # Toujours verrouiller User puis Payment.
    account = (
        db.query(models.User)
        .filter(models.User.id == user.id)
        .with_for_update()
        .first()
    )

    if not account:
        raise HTTPException(status_code=404, detail="Compte introuvable.")

    payment = (
        db.query(models.Payment)
        .filter(
            models.Payment.reference == reference,
            models.Payment.user_id == user.id,
            models.Payment.provider == "saspay",
        )
        .with_for_update()
        .first()
    )

    if not payment:
        db.rollback()
        raise HTTPException(status_code=404, detail="Paiement introuvable.")

    if payment.status == "paid":
        db.rollback()
        return {
            "status": "paid",
            "message": "Paiement déjà confirmé.",
            "plan": payment.plan,
        }

    if payment.provider_session_id != session_id:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="La session de paiement a changé. Nouvelle vérification nécessaire."
        )

    if remote_status != "PAID" or transaction_status != "SUCCESS":
        if remote_status in ("FAILED", "CANCELLED", "EXPIRED"):
            payment.status = "failed"
            db.commit()
            return {
                "status": "failed",
                "message": "Le paiement n'a pas été confirmé."
            }

        db.rollback()
        return {
            "status": "pending",
            "message": "Paiement en attente de confirmation."
        }

    transaction_id = remote.get("transaction_id")

    if not transaction_id:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Identifiant de transaction absent de la réponse SasPay."
        )

    existing = (
        db.query(models.Payment)
        .filter(
            models.Payment.provider_transaction_id == transaction_id,
            models.Payment.id != payment.id,
        )
        .first()
    )

    if existing:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cette transaction est déjà associée à un autre paiement."
        )

    try:
        now = datetime.utcnow()

        payment.status = "paid"
        payment.provider_transaction_id = transaction_id
        payment.processed_at = now

        account.paid_until = now + timedelta(days=30)
        account.paid = True

        db.commit()
        db.refresh(account)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Transaction déjà traitée ou référence en conflit."
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Erreur lors de l'activation de l'abonnement."
        )

    return {
        "status": "paid",
        "message": "Paiement confirmé et abonnement activé.",
        "plan": payment.plan,
        "paid_until": account.paid_until,
    }

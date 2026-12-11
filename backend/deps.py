from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from security import SECRET_KEY, ALGORITHM

from database import SessionLocal
import models

# ================= CONFIG =================

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

# ================= DB =================

def get_db():

    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()

# ================= CURRENT USER =================

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):

    credentials_exception = HTTPException(
        status_code=401,
        detail="Token invalide"
    )

    try:

        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise credentials_exception

    except JWTError:
        raise credentials_exception

    user = db.query(models.User).filter(
        models.User.id == int(user_id)
    ).first()

    if user is None:
        raise credentials_exception

    return user



# ================= ACCÈS ADMINISTRATEUR =================

def get_current_admin(
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Accès réservé aux administrateurs VIDA."
        )

    return current_user

# ================= ACCÈS AUTORISÉ =================

def require_paid(
    current_user: models.User = Depends(get_current_user)
):
    from datetime import datetime

    now = datetime.utcnow()

    # Vérification de l'abonnement payé
    if (
        current_user.paid is True
        and current_user.paid_until is not None
        and current_user.paid_until > now
    ):
        return current_user

    # Vérification de l'essai gratuit
    if (
        current_user.trial_until is not None
        and current_user.trial_until > now
    ):
        return current_user

    raise HTTPException(
        status_code=403,
        detail="Essai gratuit ou abonnement expiré. Veuillez souscrire à VIDA PRO."
    )


# ================= ACCÈS ESPACE CLIENT =================

def require_client(
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "client":
        raise HTTPException(
            status_code=403,
            detail="Accès réservé aux clients VIDA."
        )
    return current_user


def require_client_paid(
    current_user: models.User = Depends(require_client)
):
    return require_paid(current_user)

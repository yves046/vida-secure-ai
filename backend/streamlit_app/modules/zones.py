import streamlit as st
import requests
import cv2
import numpy as np
import json

API_URL = "http://127.0.0.1:8000"


def get_token():
    return st.session_state.get("token")


def get_camera_frame(camera):
    """
    Récupère une image réelle depuis le flux RTSP
    de la caméra.
    """

    cap = None

    try:
        cap = cv2.VideoCapture(camera["rtsp_url"])

        if not cap.isOpened():
            return None

        ok, frame = cap.read()

        if not ok or frame is None:
            return None

        frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        return frame

    except Exception:
        return None

    finally:
        if cap is not None:
            cap.release()


def render(camera):

    camera_id = camera["id"]

    st.title("🗺 Zones de sécurité")

    st.write(
        f"Caméra : **{camera['camera_name']}**"
    )

    st.divider()

    # ==========================================
    # RÉCUPÉRATION DU TOKEN
    # ==========================================

    token = get_token()

    if not token:
        st.error(
            "Session expirée. Veuillez vous reconnecter."
        )
        return

    # ==========================================
    # RÉCUPÉRATION DE L'IMAGE
    # ==========================================

    with st.spinner(
        "Récupération d'une image depuis la caméra..."
    ):

        frame = get_camera_frame(camera)

    if frame is None:

        st.error(
            "Impossible de récupérer une image "
            "depuis cette caméra."
        )

        return

    # ==========================================
    # AFFICHAGE
    # ==========================================

    st.subheader(
        "Définition de la zone interdite"
    )

    st.info(
        "Pour cette première version, nous allons "
        "d'abord afficher l'image de référence. "
        "Le dessin de la zone sera ajouté juste après."
    )

    st.image(
        frame,
        use_container_width=True
    )

    st.divider()

    # ==========================================
    # INFORMATIONS
    # ==========================================

    st.subheader("📐 Zone de sécurité")

    st.write(
        "La prochaine étape permettra de sélectionner "
        "des points directement sur cette image."
    )

    st.caption(
        "Les coordonnées seront ensuite enregistrées "
        "dans la caméra et utilisées par le moteur IA."
    )

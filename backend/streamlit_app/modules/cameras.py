import streamlit as st

from utils.api import (
    get_cameras,
    add_camera,
    delete_camera
)

from components.camera_card import (
    render_camera_card
)


def render():

    st.title("📹 Gestion des caméras")

    cameras = get_cameras()

    col1, col2 = st.columns([4, 1])

    with col2:

        if st.button(
            "➕ Ajouter une caméra",
            use_container_width=True
        ):
            st.session_state.show_add_camera = True

    st.divider()

    # ==========================================
    # FORMULAIRE AJOUT
    # ==========================================

    if st.session_state.get(
        "show_add_camera",
        False
    ):

        st.subheader("➕ Ajouter une caméra")

        with st.form("add_camera_form"):

            camera_name = st.text_input(
                "Nom de la caméra",
                placeholder="Caméra entrée principale"
            )

            rtsp_url = st.text_input(
                "URL RTSP",
                placeholder="rtsp://..."
            )

            site_name = st.text_input(
                "Site",
                placeholder="Maison / Bureau / Entrepôt"
            )

            location = st.text_input(
                "Emplacement",
                placeholder="Entrée principale"
            )

            description = st.text_area(
                "Description",
                placeholder="Description de la caméra"
            )

            col1, col2 = st.columns(2)

            with col1:
                submit = st.form_submit_button(
                    "Ajouter",
                    use_container_width=True
                )

            with col2:
                cancel = st.form_submit_button(
                    "Annuler",
                    use_container_width=True
                )

        if cancel:
            st.session_state.show_add_camera = False
            st.rerun()

        if submit:

            if not camera_name:
                st.error(
                    "Le nom de la caméra est obligatoire."
                )

            elif not rtsp_url:
                st.error(
                    "L'URL RTSP est obligatoire."
                )

            else:

                response = add_camera(
                    {
                        "camera_name": camera_name,
                        "rtsp_url": rtsp_url,
                        "site_name": site_name,
                        "location": location,
                        "description": description
                    }
                )

                if response.status_code == 200:

                    st.success(
                        "Caméra ajoutée avec succès."
                    )

                    st.session_state.show_add_camera = False

                    st.rerun()

                else:

                    try:
                        detail = response.json().get(
                            "detail",
                            "Erreur inconnue"
                        )
                    except Exception:
                        detail = response.text

                    st.error(
                        f"Impossible d'ajouter la caméra : {detail}"
                    )

    # ==========================================
    # LISTE DES CAMÉRAS
    # ==========================================

    if not cameras:

        st.info(
            "Aucune caméra enregistrée."
        )

        return

    st.subheader(
        f"Caméras enregistrées : {len(cameras)}"
    )

    for camera in cameras:

        render_camera_card(camera)
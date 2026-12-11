import streamlit as st
import requests

API_URL = "http://127.0.0.1:8000"


def render_camera_card(camera):

    camera_id = camera["id"]

    with st.container(border=True):

        # ==========================================
        # EN-TÊTE
        # ==========================================

        col1, col2 = st.columns([4, 1])

        with col1:
            st.markdown(
                f"### 📷 {camera['camera_name']}"
            )

        with col2:
            status = camera.get("status", "ACTIVE")

            if status == "ACTIVE":
                st.success("🟢 En ligne")
            else:
                st.error("🔴 Hors ligne")

        # ==========================================
        # INFORMATIONS
        # ==========================================

        st.write(
            f"**🏢 Site :** "
            f"{camera.get('site_name', 'Non défini')}"
        )

        st.write(
            f"**📍 Emplacement :** "
            f"{camera.get('location', 'Non défini')}"
        )

        # ==========================================
        # LIVE
        # ==========================================

        st.markdown(
            f"""
            <div style="
                width: 100%;
                background: #000;
                border-radius: 10px;
                overflow: hidden;
            ">
                <img
                    src="{API_URL}/video_feed/{camera_id}"
                    style="
                        width: 100%;
                        display: block;
                    "
                >
            </div>
            """,
            unsafe_allow_html=True
        )

        st.divider()

        # ==========================================
        # BOUTONS
        # ==========================================

        c1, c2, c3, c4, c5 = st.columns(5)

        # ------------------------------------------
        # LIVE
        # ------------------------------------------

        with c1:

            st.button(
                "👁 Live",
                key=f"live_{camera_id}",
                use_container_width=True
            )

        # ------------------------------------------
        # TESTER
        # ------------------------------------------

        with c2:
            if st.button(
                "🧪 Tester",
                key=f"test_{camera['id']}",
                use_container_width=True
            ):
                with st.spinner("Test du flux de la caméra..."):

                    try:
                        token = st.session_state.get("token")

                        if not token:
                            st.error("Session expirée. Veuillez vous reconnecter.")

                        else:
                            response = requests.post(
                                f"{API_URL}/cameras/{camera['id']}/test",
                                headers={
                                    "Authorization": f"Bearer {token}"
                                },
                                timeout=20
                            )

                            if response.status_code == 200:

                                result = response.json()

                                if result.get("success"):

                                    st.success(
                                        f"🟢 {result.get('message', 'Caméra fonctionnelle.')}"
                                    )

                                else:

                                    st.error(
                                        f"🔴 {result.get('message', 'Caméra inaccessible.')}"
                                    )

                            elif response.status_code == 401:

                                st.error(
                                    "Session expirée. Veuillez vous reconnecter."
                                )

                                st.session_state.token = None
                                st.rerun()

                            elif response.status_code == 404:

                                st.error(
                                    "Caméra introuvable."
                                )

                            else:

                                try:
                                    detail = response.json().get(
                                        "detail",
                                        "Erreur inconnue"
                                    )
                                except Exception:
                                    detail = response.text

                                st.error(
                                    f"Erreur lors du test : {detail}"
                                )

                    except requests.Timeout:

                        st.error(
                            "⏱️ Le test a dépassé le délai d'attente."
                        )

                    except requests.RequestException as e:

                        st.error(
                            f"Impossible de contacter le backend : {e}"
                        )

        # ------------------------------------------
        # ZONES
        # ------------------------------------------

        with c3:

            if st.button(
                "🗺 Zones",
                key=f"zones_{camera_id}",
                use_container_width=True
            ):

                st.session_state[
                    f"show_zones_{camera_id}"
                ] = True

                st.rerun()

        # ------------------------------------------
        # MODIFIER
        # ------------------------------------------

        with c4:

            if st.button(
                "⚙ Modifier",
                key=f"edit_{camera_id}",
                use_container_width=True
            ):

                st.session_state[
                    f"show_edit_{camera_id}"
                ] = True

                st.rerun()

        # ------------------------------------------
        # SUPPRIMER
        # ------------------------------------------

        with c5:

            if st.button(
                "🗑 Supprimer",
                key=f"delete_{camera_id}",
                use_container_width=True
            ):

                st.session_state[
                    f"confirm_delete_{camera_id}"
                ] = True

                st.rerun()

        # ==========================================
        # CONFIRMATION SUPPRESSION
        # ==========================================

        if st.session_state.get(
            f"confirm_delete_{camera_id}",
            False
        ):

            st.warning(
                "⚠️ Voulez-vous vraiment supprimer "
                "cette caméra ?"
            )

            d1, d2 = st.columns(2)

            with d1:

                if st.button(
                    "❌ Annuler",
                    key=f"cancel_delete_{camera_id}",
                    use_container_width=True
                ):

                    st.session_state[
                        f"confirm_delete_{camera_id}"
                    ] = False

                    st.rerun()

            with d2:

                if st.button(
                    "🗑 Confirmer",
                    key=f"delete_confirm_button_{camera_id}",
                    use_container_width=True
                ):

                    try:

                        response = requests.delete(
                            f"{API_URL}/cameras/{camera_id}",
                            headers={
                                "Authorization":
                                f"Bearer "
                                f"{st.session_state.token}"
                            },
                            timeout=10
                        )

                        if response.status_code == 200:

                            st.success(
                                "Caméra supprimée."
                            )

                            st.session_state[
                                f"confirm_delete_{camera_id}"
                            ] = False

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
                                f"Suppression impossible : "
                                f"{detail}"
                            )

                    except requests.RequestException as e:

                        st.error(
                            "Impossible de contacter "
                            "le backend."
                        )

                        st.caption(str(e))

        # ==========================================
        # FORMULAIRE MODIFICATION
        # ==========================================

        if st.session_state.get(
            f"show_edit_{camera_id}",
            False
        ):

            st.divider()

            st.subheader(
                f"⚙ Modifier : {camera['camera_name']}"
            )

            with st.form(
                f"edit_camera_form_{camera_id}"
            ):

                edit_name = st.text_input(
                    "Nom de la caméra",
                    value=camera.get(
                        "camera_name",
                        ""
                    )
                )

                edit_rtsp = st.text_input(
                    "URL RTSP",
                    value=camera.get(
                        "rtsp_url",
                        ""
                    )
                )

                edit_site = st.text_input(
                    "Site",
                    value=camera.get(
                        "site_name",
                        ""
                    )
                )

                edit_location = st.text_input(
                    "Emplacement",
                    value=camera.get(
                        "location",
                        ""
                    )
                )

                edit_description = st.text_area(
                    "Description",
                    value=camera.get(
                        "description",
                        ""
                    )
                )

                edit_enabled = st.checkbox(
                    "Activer la surveillance",
                    value=camera.get(
                        "is_enabled",
                        True
                    )
                )

                e1, e2 = st.columns(2)

                with e1:

                    save_edit = st.form_submit_button(
                        "💾 Enregistrer",
                        use_container_width=True
                    )

                with e2:

                    cancel_edit = st.form_submit_button(
                        "❌ Annuler",
                        use_container_width=True
                    )

            # ==========================================
            # GESTION DES ZONES
            # ==========================================

            if st.session_state.get(
                f"show_zones_{camera_id}",
                False
            ):

                st.divider()

                st.subheader(
                    f"🗺 Zones de surveillance — {camera['camera_name']}"
                )

                st.info(
                    "La définition graphique des zones sera disponible ici."
                )

                if st.button(
                    "❌ Fermer",
                    key=f"close_zones_{camera_id}",
                    use_container_width=True
                ):

                    st.session_state[
                        f"show_zones_{camera_id}"
                    ] = False

                    st.rerun()

            # --------------------------------------
            # ANNULER
            # --------------------------------------

            if cancel_edit:

                st.session_state[
                    f"show_edit_{camera_id}"
                ] = False

                st.rerun()

            # --------------------------------------
            # ENREGISTRER
            # --------------------------------------

            if save_edit:

                update_data = {
                    "camera_name": edit_name.strip(),
                    "rtsp_url": edit_rtsp.strip(),
                    "site_name": edit_site.strip(),
                    "location": edit_location.strip(),
                    "description": (edit_description or "").strip(),
                    "is_enabled": edit_enabled
                }

                if not update_data["camera_name"]:
                    st.error("Le nom de la caméra est obligatoire.")

                elif not update_data["rtsp_url"]:
                    st.error("L'URL RTSP est obligatoire.")

                else:
                    try:
                        response = requests.put(
                            f"{API_URL}/cameras/{camera['id']}",
                            json=update_data,
                            headers={
                                "Authorization": f"Bearer {st.session_state.token}"
                            },
                            timeout=15
                        )

                        if response.status_code == 200:

                            st.success(
                                "Caméra modifiée avec succès."
                            )

                            st.session_state[
                                f"editing_{camera['id']}"
                            ] = False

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
                                f"Impossible de modifier la caméra : {detail}"
                            )

                    except requests.RequestException as e:

                        st.error(
                            f"Impossible de contacter le backend : {e}"
                        )
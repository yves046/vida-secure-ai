import streamlit as st
import requests
import json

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
        # LIVE SÉCURISÉ
        # ==========================================

        token = st.session_state.get("token")

        if not token:
            st.warning("Session expirée. Veuillez vous reconnecter.")
        else:
            token_json = json.dumps(token)

            html = """
            <div style="
                width: 100%;
                height: 360px;
                background: #000;
                border-radius: 10px;
                overflow: hidden;
            ">
                <img id="vida-live" style="
                    width: 100%;
                    height: 100%;
                    object-fit: contain;
                ">

                <div id="vida-status" style="
                    color: white;
                    text-align: center;
                    padding: 8px;
                ">
                    Connexion à la caméra...
                </div>
            </div>

            <script>
            const token = __TOKEN__;
            const cameraId = __CAMERA_ID__;
            const image = document.getElementById("vida-live");
            const status = document.getElementById("vida-status");

            async function startStream() {
                try {
                    const response = await fetch(
                        "http://127.0.0.1:8000/video_feed/" + cameraId,
                        {
                            headers: {
                                "Authorization": "Bearer " + token
                            }
                        }
                    );

                    if (!response.ok) {
                        status.textContent =
                            "Accès refusé : " + response.status;
                        return;
                    }

                    status.textContent = "Caméra connectée";

                    const reader = response.body.getReader();
                    let buffer = new Uint8Array(0);

                    while (true) {
                        const { value, done } = await reader.read();

                        if (done) break;

                        const merged = new Uint8Array(
                            buffer.length + value.length
                        );

                        merged.set(buffer);
                        merged.set(value, buffer.length);
                        buffer = merged;

                        while (true) {
                            let start = -1;
                            let end = -1;

                            for (let i = 0; i < buffer.length - 1; i++) {
                                if (buffer[i] === 255 &&
                                    buffer[i + 1] === 216) {
                                    start = i;
                                    break;
                                }
                            }

                            if (start === -1) break;

                            for (let i = start + 2;
                                 i < buffer.length - 1; i++) {
                                if (buffer[i] === 255 &&
                                    buffer[i + 1] === 217) {
                                    end = i + 2;
                                    break;
                                }
                            }

                            if (end === -1) {
                                buffer = buffer.slice(start);
                                break;
                            }

                            const frame = buffer.slice(start, end);
                            buffer = buffer.slice(end);

                            const blob = new Blob(
                                [frame],
                                { type: "image/jpeg" }
                            );

                            const url = URL.createObjectURL(blob);
                            const previous = image.src;

                            image.src = url;

                            if (previous.startsWith("blob:")) {
                                URL.revokeObjectURL(previous);
                            }
                        }
                    }

                    status.textContent = "Flux interrompu";

                } catch (error) {
                    status.textContent = "Erreur de connexion";
                    console.error(error);
                }
            }

            startStream();
            </script>
            """

            html = html.replace("__TOKEN__", token_json)
            html = html.replace("__CAMERA_ID__", str(camera_id))

            st.components.v1.html(html, height=380)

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
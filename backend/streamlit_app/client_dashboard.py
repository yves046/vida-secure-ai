import streamlit as st

import cv2

import threading

import queue

import json

import requests

import time

from ultralytics import YOLO

from PIL import Image, ImageDraw



from components.sidebar import render_sidebar

from components.camera_card import render_camera_card

from modules.zones import render as render_zones



# -----------------

# Configuration page

# -----------------

st.set_page_config(page_title="Vida Secure AI Pro", layout="wide")



st.markdown("""

<style>

    .css-1d391kg {background-color: #0e1117;}

    .css-1v0mbdj {color: #ffffff;}

    h1 {color: #ff4b4b; text-align: center;}

</style>

""", unsafe_allow_html=True)



# -----------------

# Backend URL

# -----------------

API_URL = "http://127.0.0.1:8000"



# -----------------

# Chargement du modèle IA

# -----------------

model = YOLO("yolov8n.pt")



# -----------------

# Auth

# -----------------

if "token" not in st.session_state:

    st.session_state.token = None



if "email" not in st.session_state:

    st.session_state.email = ""



# -----------------

# Connexion

# -----------------

def login():

    st.title("Connexion")



    email_input = st.text_input("Email")

    password_input = st.text_input(

        "Password",

        type="password"

    )



    if st.button("Se connecter"):



        try:

            r = requests.post(

                f"{API_URL}/login",

                data={

                    "username": email_input,

                    "password": password_input

                },

                timeout=5

            )



            if r.status_code == 200:



                data = r.json()



                st.session_state.token = data["access_token"]

                st.session_state.email = email_input



                st.rerun()



            elif r.status_code == 401:



                st.error("Email ou mot de passe incorrect.")



            else:



                st.error(

                    f"Erreur du serveur : HTTP {r.status_code}"

                )



        except requests.exceptions.Timeout:



            st.error(

                "Le backend VIDA met trop de temps à répondre. "

                "Vérifie que FastAPI fonctionne sur le port 8000."

            )



        except requests.exceptions.ConnectionError:



            st.error(

                "Impossible de contacter le backend VIDA. "

                "Vérifie que FastAPI est lancé."

            )



        except requests.exceptions.RequestException as e:



            st.error(

                f"Erreur de connexion au backend : {e}"

            )





# -----------------

# Retour Paystack

# -----------------

payment = st.query_params.get("payment")

reference = st.query_params.get("reference")



if payment == "success" and reference:



    st.info("Vérification du paiement en cours...")



    try:

        r = requests.get(

            f"{API_URL}/payment-success",

            params={"reference": reference},

            timeout=15

        )



        if r.status_code == 200:



            data = r.json()



            if data.get("message") == "Paiement validé":



                st.success(

                    "Paiement confirmé. Votre abonnement est actif."

                )



                # Récupérer le nouveau token

                new_token = data.get("access_token")



                if new_token:



                    st.session_state.token = new_token



                    # Conserver l'email de l'utilisateur

                    # s'il existe déjà dans la session

                    st.session_state.payment_confirmed = True



                    # Nettoyer les paramètres Paystack

                    st.query_params.clear()



                    # Recharger Streamlit avec le nouveau token

                    st.rerun()



                else:

                    st.error(

                        "Paiement confirmé, mais aucun token "

                        "de connexion n'a été retourné."

                    )



                # IMPORTANT :

                # on ne fait PAS st.stop()

                # on laisse Streamlit continuer vers le dashboard



            else:

                st.error(

                    "Le paiement n'a pas été validé."

                )

                st.json(data)



                st.stop()



        else:

            st.error(

                f"Impossible de vérifier le paiement. "

                f"Code HTTP : {r.status_code}"

            )

            st.stop()



    except requests.RequestException as e:



        st.error(

            "Impossible de contacter le backend."

        )

        st.write(str(e))



        st.stop()





# -----------------

# Si pas connecté → login

# -----------------

if not st.session_state.token:

    login()

    st.stop()





page = render_sidebar()



from modules.cameras import render as render_cameras



# ==========================================

# NAVIGATION DES PAGES

# ==========================================



if page == "📹 Caméras":

    render_cameras()

    st.stop()



# -----------------

# Dashboard (après login)

# -----------------

if page == "🏠 Tableau de bord":



    st.markdown("""

    # 🛡️ VIDA Secure AI



    ### Surveillance intelligente 24h/24 • 7j/7

    """)



    # ⚠️ Si tu n'as pas de logo

    # st.image("assets/logo.png", width=200)



# -----------------

# Header autorisation

# -----------------

headers = {"Authorization": f"Bearer {st.session_state.token}"}

email = st.session_state.email



# -----------------

# Retour après paiement Paystack

# -----------------

payment_status = st.query_params.get("payment")

reference = st.query_params.get("reference")



if payment_status == "success" and reference:



    with st.spinner("Vérification de votre paiement..."):



        try:

            r_payment = requests.get(

                f"{API_URL}/payment-success",

                params={"reference": reference},

                timeout=15

            )



            if r_payment.status_code == 200:



                result = r_payment.json()



                if result.get("message") == "Paiement validé":

                    st.success("Paiement confirmé. Votre abonnement est actif.")

                    st.query_params.clear()

                    st.rerun()



                else:

                    st.warning(result)



            else:

                st.error(

                    f"Vérification du paiement impossible "

                    f"(HTTP {r_payment.status_code})"

                )

                st.json(r_payment.json())



        except requests.RequestException as e:

            st.error("Impossible de contacter le serveur VIDA.")

            st.write(str(e))



# -----------------

# Paiement Paystack

# -----------------

if st.button(

    "Payer mon abonnement avec Paystack",

    use_container_width=True

):

    with st.spinner("Préparation du paiement..."):

        try:

            r = requests.post(

                f"{API_URL}/init-payment",

                headers=headers,

                timeout=15

            )



            if r.status_code == 200:

                data = r.json()



                payment_url = data.get("data", {}).get(

                    "authorization_url"

                )



                if payment_url:

                    st.success("Paiement prêt.")

                    st.link_button(

                        "Ouvrir la page de paiement Paystack",

                        payment_url,

                        use_container_width=True

                    )

                else:

                    st.error("URL de paiement Paystack introuvable.")

                    st.json(data)



            else:

                st.error(

                    f"Erreur Paystack : HTTP {r.status_code}"

                )

                st.write(r.text)



        except requests.RequestException as e:

            st.error("Impossible de contacter le backend.")

            st.write(str(e))



# -----------------

# Récup caméras

# -----------------

r = requests.get(f"{API_URL}/cameras", headers=headers)

cameras = r.json() if r.status_code == 200 else []



# -----------------

# Statistiques VIDA

# -----------------



try:

    r_stats = requests.get(

        f"{API_URL}/stats",

        headers=headers,

        timeout=10

    )



    if r_stats.status_code == 200:

        stats = r_stats.json()

    else:

        stats = {}



except requests.RequestException:

    stats = {}





total_cameras = stats.get("cameras", len(cameras))

total_alerts = stats.get("alerts", 0)



active_cameras = sum(

    1 for camera in cameras

    if camera.get("status") == "ACTIVE"

)



offline_cameras = sum(

    1 for camera in cameras

    if camera.get("status") == "OFFLINE"

)



# -----------------

# En-tête système

# -----------------



st.markdown(

    "## Vue générale"

)



if offline_cameras == 0 and total_cameras > 0:

    st.success(

        "🟢 Surveillance opérationnelle"

    )

elif active_cameras > 0:

    st.warning(

        "🟠 Surveillance partiellement opérationnelle"

    )

else:

    st.error(

        "🔴 Aucune caméra opérationnelle"

    )



# -----------------

# Cartes statistiques

# -----------------



col1, col2, col3, col4 = st.columns(4)



with col1:

    st.metric(

        "📹 Caméras",

        total_cameras,

        f"{active_cameras} active(s)"

    )



with col2:

    st.metric(

        "🚨 Alertes",

        total_alerts

    )



with col3:

    st.metric(

        "🟢 Actives",

        active_cameras

    )



with col4:

    st.metric(

        "🔴 Hors ligne",

        offline_cameras

    )



# -----------------

# Aucune caméra

# -----------------



if not cameras:

    st.warning(

        "Aucune caméra n'est actuellement configurée."

    )

    st.stop()



# -----------------

# Alertes récentes

# -----------------



st.markdown("## 🚨 Alertes récentes")



try:

    r_alerts = requests.get(

        f"{API_URL}/alerts",

        headers=headers,

        timeout=10

    )



    if r_alerts.status_code == 200:

        alerts = r_alerts.json()

    else:

        alerts = []



except requests.RequestException:

    alerts = []





if not alerts:



    st.info(

        "Aucune alerte récente."

    )



else:



    for alert in alerts[:5]:



        alert_type = alert.get("type", "ALERTE")

        zone = alert.get("zone", "Zone inconnue")

        persons = alert.get("persons", 0)

        timestamp = alert.get("timestamp", "Date inconnue")



        with st.container(border=True):



            col1, col2, col3 = st.columns(

                [2, 4, 2]

            )



            with col1:

                st.markdown(

                    f"**🚨 {alert_type}**"

                )



            with col2:

                st.markdown(

                    f"**Zone :** {zone}"

                )



                st.caption(

                    f"👤 {persons} personne(s) • {timestamp}"

                )



            with col3:



                pdf = alert.get("pdf")



                if pdf:

                    st.markdown(

                        f"[📄 Rapport]({API_URL}{pdf})"

                    )



                image = alert.get("image")



                if image:

                    st.markdown(

                        f"[🖼️ Image]({API_URL}{image})"

                    )



                video = alert.get("video")



                if video:

                    st.markdown(

                        f"[🎥 Vidéo]({API_URL}{video})"

                    )



# ==========================================

# AFFICHAGE DES ZONES

# ==========================================



for cam in cameras:



    if st.session_state.get(

        f"show_zones_{cam['id']}",

        False

    ):



        render_zones(cam)



        st.divider()





# ==========================================

# AFFICHAGE DES CAMÉRAS

# ==========================================



num_cols = 1 if len(cameras) <= 1 else 2 if len(cameras) <= 4 else 3



cols = st.columns(num_cols)



for i, cam in enumerate(cameras):



    with cols[i % num_cols]:



        render_camera_card(cam)





# -----------------

# Vérif paiement

# -----------------

r_user = requests.get(f"{API_URL}/me", headers=headers)

user_data = r_user.json()



if not user_data.get("paid"):

    st.warning("Abonnement inactif")

    if st.button("Réactiver abonnement"):

        r = requests.post(f"{API_URL}/create-checkout", headers=headers)

        st.markdown(f"[Payer maintenant]({r.json()['url']})")

    st.stop()

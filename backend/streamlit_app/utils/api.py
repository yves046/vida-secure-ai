import requests
import streamlit as st


API_URL = "http://127.0.0.1:8000"


def get_headers():
    token = st.session_state.get("token")

    if not token:
        return {}

    return {
        "Authorization": f"Bearer {token}"
    }


def api_get(endpoint):
    response = requests.get(
        f"{API_URL}{endpoint}",
        headers=get_headers(),
        timeout=10
    )

    return response


def api_post(endpoint, data=None):
    response = requests.post(
        f"{API_URL}{endpoint}",
        json=data,
        headers=get_headers(),
        timeout=10
    )

    return response


def api_put(endpoint, data=None):
    response = requests.put(
        f"{API_URL}{endpoint}",
        json=data,
        headers=get_headers(),
        timeout=10
    )

    return response


def api_delete(endpoint):
    response = requests.delete(
        f"{API_URL}{endpoint}",
        headers=get_headers(),
        timeout=10
    )

    return response


def get_cameras():
    response = api_get("/cameras")

    if response.status_code == 200:
        return response.json()

    if response.status_code == 401:
        st.session_state.token = None
        st.rerun()

    return []


def add_camera(data):
    return api_post("/cameras", data)


def update_camera(camera_id, data):
    return api_put(
        f"/cameras/{camera_id}",
        data
    )


def delete_camera(camera_id):
    return api_delete(
        f"/cameras/{camera_id}"
    )


def get_stats():
    response = api_get("/stats")

    if response.status_code == 200:
        return response.json()

    return None


def get_alerts():
    response = api_get("/alerts")

    if response.status_code == 200:
        return response.json()

    return []
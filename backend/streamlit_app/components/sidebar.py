import streamlit as st

def render_sidebar():

    with st.sidebar:

        st.title("VIDA")

        st.markdown("---")

        page = st.radio(
            "Navigation",
            [
                "🏠 Tableau de bord",
                "📹 Caméras",
                "🚨 Incidents",
                "📄 Rapports",
                "⚙️ Paramètres",
                "👤 Mon compte"
            ]
        )

        st.markdown("---")

        if st.button(
            "🚪 Déconnexion",
            use_container_width=True
        ):
            st.session_state.token = None
            st.session_state.email = ""
            st.rerun()

    return page

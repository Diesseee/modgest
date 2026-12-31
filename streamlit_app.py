import streamlit as st

# Importa solo la logica/i modelli che ti servono dal progetto
# Assicurati che la cartella api/ sia caricata su GitHub!
from api.base import ConnectorResult, InboxEvent, ProjectItem

st.set_page_config(page_title="ModGest", layout="wide")
st.title("ModGest")
st.write("UI Streamlit matched to the proceess.")

# Esempio di interfaccia di base da sostituire con le tue funzioni
if st.button("Test start"):
  st.success("Streamlit is on.")

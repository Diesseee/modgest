import streamlit as st

# Importa solo la logica/i modelli che ti servono dal progetto
# Assicurati che la cartella api/ sia caricata su GitHub!
from api.base import ConnectorResult, InboxEvent, ProjectItem

st.set_page_config(page_title="ModGest / CreatorPulse Hub", layout="wide")
st.title("ModGest / CreatorPulse Hub")
st.write("Interfaccia Streamlit collegata al progetto.")

# Esempio di interfaccia di base da sostituire con le tue funzioni
if st.button("Test avvio"):
  st.success("Streamlit è attivo e il modulo api è stato importato correttamente!")

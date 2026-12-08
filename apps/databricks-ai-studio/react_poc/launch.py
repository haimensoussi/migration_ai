"""Lanceur des Apps du dossier : python -m react_poc.launch (commande de app.yaml).

Decision de l'utilisateur (2026-12-09) : Streamlit n'est plus servi. Toute App demarre l'interface React + FastAPI
(react_poc.api). Les sources Streamlit (app.py, views/) restent dans le depot comme reference, sans etre lancees.
"""
import os
import sys


def command_for(env) -> list[str]:
    return [sys.executable, "-m", "react_poc.api"]


if __name__ == "__main__":
    cmd = command_for(os.environ)
    print("DISCOVERY : demarrage", " ".join(cmd), flush=True)
    os.execvp(cmd[0], cmd)

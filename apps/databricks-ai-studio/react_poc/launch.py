"""Lanceur des Apps du dossier : python -m react_poc.launch (commande de app.yaml).

Decision de l'utilisateur (2026-12-09) : Streamlit n'est plus servi. Toute App demarre l'interface React + FastAPI
(react_poc.api). Les sources Streamlit (app.py, views/) restent dans le depot comme reference, sans etre lancees.
"""
import os
import sys


def command_for(env) -> list[str]:
    return [sys.executable, "-m", "react_poc.api"]


def frontend_line() -> str:
    """Etat du frontend precompile, journalise au demarrage (diagnostic dans les logs de l'App)."""
    try:
        from react_poc.api import frontend as FE
        s = FE.status()
    except Exception as e:  # noqa: BLE001 - le diagnostic ne bloque jamais le demarrage
        return f"DISCOVERY : etat du frontend illisible ({e})"
    if not s["present"]:
        return f"DISCOVERY : frontend ABSENT ({s['motif']}) : seule l'API repondra"
    etat = {True: "a jour", False: "NON A JOUR", None: "non verifiable"}[s["a_jour"]]
    return (f"DISCOVERY : frontend {etat} ; build {s['empreinte_build'] or '-'} ; sources {s['empreinte_sources'] or '-'}"
            + (f" ; {s['motif']}" if s["motif"] else ""))


if __name__ == "__main__":
    cmd = command_for(os.environ)
    print(frontend_line(), flush=True)
    print("DISCOVERY : demarrage", " ".join(cmd), flush=True)
    os.execvp(cmd[0], cmd)

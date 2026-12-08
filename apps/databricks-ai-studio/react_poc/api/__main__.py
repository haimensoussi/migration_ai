"""Lancement : python -m react_poc.api (port DATABRICKS_APP_PORT sur Databricks Apps, PORT sur Azure, 8000 en local)."""
import os

import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("DATABRICKS_APP_PORT") or os.environ.get("PORT") or 8000)
    host = os.environ.get("DISCOVERY_API_HOST", "0.0.0.0" if os.environ.get("DATABRICKS_APP_PORT") else "127.0.0.1")
    uvicorn.run("react_poc.api.main:app", host=host, port=port, reload=os.environ.get("DISCOVERY_API_RELOAD") == "1")

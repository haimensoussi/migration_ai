"""MIG06 — Job planifié HAKIM Enterprise Autopilot : appelle la route unique POST /api/tc/autopilot/tick de l'App.

Authentification : OAuth M2M d'un service principal dédié (aucun jeton personnel). Le client_id et le client_secret
sont lus dans un scope de secrets ; ils ne sont jamais affichés ni passés en paramètre. Le service principal doit :
  * avoir CAN_USE sur l'App databricks-ai-studio ;
  * figurer dans AI_STUDIO_AUTOPILOT_PRINCIPALS (app.yaml) ;
  * avoir SELECT sur les tables Sales lues et les droits sur les tables de l'App (eia_architectures, eia_events,
    actions, decisions, shared_artifacts) accordés par un administrateur.
Aucune logique métier ici : tout est dans le Core (autopilot.tick). Code de sortie non nul si l'appel échoue.

Paramètres (job parameters) : app_url, plan_ids (séparés par des virgules), job_id (facultatif), equipe_kpi,
secret_scope (défaut discovery-autopilot).
"""
import argparse
import json
import sys
import urllib.request


def _args(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--app_url", required=True)
    p.add_argument("--plan_ids", required=True)
    p.add_argument("--job_id", default="")
    p.add_argument("--equipe_kpi", default="sales")
    p.add_argument("--secret_scope", default="discovery-autopilot")
    return p.parse_args(argv)


def _headers(scope: str) -> dict:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.runtime import dbutils
    w0 = WorkspaceClient()
    w = WorkspaceClient(host=w0.config.host, client_id=dbutils.secrets.get(scope, "client_id"),
                        client_secret=dbutils.secrets.get(scope, "client_secret"), auth_type="oauth-m2m")
    return w.config.authenticate()


def main(argv):
    a = _args(argv)
    body = {"plan_ids": [x.strip() for x in a.plan_ids.split(",") if x.strip()], "equipe_kpi": a.equipe_kpi}
    if a.job_id.strip():
        body["job_id"] = int(a.job_id)
    req = urllib.request.Request(a.app_url.rstrip("/") + "/api/tc/autopilot/tick", data=json.dumps(body).encode(),
                                 headers={**_headers(a.secret_scope), "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        res = json.loads(r.read().decode())
    resume = [{k: x.get(k) for k in ("objectif", "statut", "raison", "erreur")} for x in res.get("resultats", [])]
    print(json.dumps({"declenche_le": res.get("declenche_le"), "par": res.get("par"),
                      "declenchement_utilisateur": res.get("declenchement_utilisateur"), "resultats": resume},
                     ensure_ascii=False))
    if any(x["statut"] == "erreur_technique" for x in resume):
        sys.exit(2)                       # erreur technique visible dans l'historique du job (distincte d'un écart métier)


if __name__ == "__main__":
    main(sys.argv[1:])

"""Outils Unity Catalog : exécutés en SQL avec l'identité de l'utilisateur (droits UC appliqués)."""
from __future__ import annotations

from backend.tool_registry import ToolContext, ToolError
from backend.providers.catalog import catalog_ops
from backend.providers.dialect import dialect_of
from tools.common import check_allowed, reader, split_name


def list_tables(ctx: ToolContext, catalog: str = "", schema: str = "") -> dict:
    """Sans catalogue ni schéma : zone de données de la plateforme (config.data_scope)."""
    from backend.config import data_scope
    dcat, dsch, prefix = data_scope()
    default = not (catalog or schema)
    if default:
        catalog, schema = dcat, dsch
    elif not (catalog and schema):
        raise ToolError("Indiquer le catalogue ET le schéma, ou aucun des deux pour la zone de données "
                        f"{dcat}.{dsch} (tables {prefix}*).")
    cat, sch = split_name(f"{catalog}.{schema}", 2)
    data_zone = (cat.lower(), sch.lower()) == (dcat.lower(), dsch.lower())
    dp = reader(ctx)
    names = [t["name"] for t in dp.list_tables(cat, sch)]   # R6 : contrat DataProvider (SHOW TABLES en couche 4)
    truncated, names = len(names) > 500, names[:500]
    allowed = {t.lower() for t in ctx.allowed_tables}
    tables = []
    for name in names:
        full = f"{cat}.{sch}.{name}"
        if data_zone and prefix and not str(name).lower().startswith(prefix.lower()):
            continue   # tables de configuration de la plateforme : non listées
        tables.append({"table": full, "autorisee_pour_agent": (not allowed) or full.lower() in allowed})
    out = {"schema": f"{cat}.{sch}", "nombre": len(tables), "tables": tables, "tronque": truncated}
    if data_zone:
        out["zone_de_donnees"] = f"{dcat}.{dsch} (tables {prefix}*)" + (" ; schéma par défaut" if default else "")
    return out


def describe_table(ctx: ToolContext, table: str) -> dict:
    items = split_name(table, 3)
    full = ".".join(items)
    check_allowed(ctx, full)
    dp = reader(ctx)
    ops = catalog_ops(dp)       # R8 (E1) : DESCRIBE TABLE EXTENDED dans la couche 4
    if ops is not None:
        d = ops.table_details(full)
        columns, details = d["columns"], d["details"]
    else:                       # fournisseur sans catalogue : colonnes du contrat, sans détails
        columns = [{"name": c["name"], "type": c.get("type"), "comment": c.get("comment")}
                   for c in dp.describe_table(full)]
        details = {}
    return {"table": full, "nombre_colonnes": len(columns), "colonnes": columns, "details": details}


def get_table_profile(ctx: ToolContext, table: str, max_columns: int = 30) -> dict:
    desc = describe_table(ctx, table)
    cols = desc["colonnes"][: max(1, min(int(max_columns), 60))]
    exprs = ["count(*) AS n_lignes"]
    for i, c in enumerate(cols):
        q = dialect_of(reader(ctx)).quote(c["name"])          # R8 (E1) : identifiant selon le dialecte
        exprs.append(f"count({q}) AS nn_{i}")
        exprs.append(f"{dialect_of(reader(ctx)).approx_distinct(q)} AS d_{i}")
    r = reader(ctx).query(f"SELECT {', '.join(exprs)} FROM {dialect_of(reader(ctx)).quote(*split_name(table, 3))}")
    row = r["rows"][0]
    n = int(row["n_lignes"] or 0)
    profil = []
    for i, c in enumerate(cols):
        nn = int(row[f"nn_{i}"] or 0)
        profil.append({"colonne": c["name"], "type": c["type"], "non_nuls": nn,
                       "taux_nuls": round(1 - nn / n, 4) if n else None,
                       "distincts_approx": int(row[f"d_{i}"] or 0)})
    return {"table": desc["table"], "n_lignes": n, "colonnes_profilees": len(cols),
            "colonnes_totales": desc["nombre_colonnes"], "profil": profil,
            "note": "Constats statistiques : ils ne constituent pas des règles métier validées."}

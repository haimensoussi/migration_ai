"""HakimAI, l'architecte de la plateforme DISCOVERY — lot 1 : guider, expliquer, diagnostiquer (lecture seule).

HakimAI n'est pas enregistré dans le catalogue des agents : ses outils lui sont propres et ne sont pas proposés
aux autres agents. Il agit avec les droits de l'utilisateur ; aucun de ses outils du lot 1 n'écrit.
"""
from __future__ import annotations

import json
import os

from backend.agent_runtime import AgentConfig
from backend.tool_registry import ToolSpec
from backend.hakim_plan import NATURES as PLAN_NATURES, PLAN_TOOL, describe as describe_plan
from backend.transformation import CONTEXT_FIELDS, LEVELS, MODES, OPPORTUNITY_CATEGORIES, PROPOSABLE_TYPES
from tools.hakim_tools import GUIDE, PAGES, TOURS

AGENT_ID = "hakimai"
NAME = "HakimAI"
PERSONA = "l'architecte de la plateforme"


def enabled() -> bool:
    return os.environ.get("AI_STUDIO_HAKIM_ENABLED", "true").strip().lower() not in ("0", "false", "non", "off")


def max_turns() -> int:
    try:
        return max(1, int(os.environ.get("AI_STUDIO_HAKIM_MAX_TURNS", "30")))
    except ValueError:
        return 30


def _s(desc, **kw):
    return {"type": "string", "description": desc, **kw}


_AGENT = _s("Nom, @nom d'appel ou identifiant de l'agent")
_OBJ = {"type": "object"}


def _spec(tool_id, name, description, props=None, required=None, write=False, module="hakim_tools"):
    return ToolSpec(tool_id=tool_id, name=name, category="HakimAI", description=description,
                    input_schema={"type": "object", "properties": props or {}, "required": required or []},
                    output_schema=_OBJ, executor=f"tools.{module}:{tool_id}", read_only=not write,
                    requires_confirmation=write)


_LIST = {"type": "array", "items": {"type": "string"}}
_TOOL = _s("Identifiant ou nom de l'outil")
_CASES = {"type": "array", "items": {"type": "object"}, "maxItems": 5,
          "description": "Jusqu'à 5 jeux d'arguments : cas nominal, paramètre facultatif vide, valeur limite..."}
_W = "tools.hakim_write_tools"


def _r(tool_id, name, description, props=None, required=None):
    return _spec(tool_id, name, description, props, required, module="hakim_report_tools")


def _w(tool_id, name, description, props=None, required=None, write=True):
    return _spec(tool_id, name, description, props, required, write=write, module="hakim_write_tools")


TOOLS: list[ToolSpec] = [
    _spec("contexte_page", "Contexte de la page", "Page où se trouve l'utilisateur, objet affiché (agent, équipe...), "
          "identité et rôle administrateur. À appeler quand la question dépend de « ici », « cet agent », « cette page »."),
    _spec("ouvrir_page", "Ouvrir une page", "Propose à l'utilisateur un bouton pour aller sur une page de la plateforme.",
          {"page": _s("Page cible", enum=list(PAGES)), "raison": _s("Pourquoi cette page (une phrase)")}, ["page"]),
    _spec("aide_plateforme", "Aide sur la plateforme", "Explication de référence d'un concept de la plateforme.",
          {"sujet": _s("Sujet", enum=list(GUIDE))}, ["sujet"]),
    _spec("visite_guidee", "Visite guidée", "Parcours de pages recommandé selon le profil de l'utilisateur.",
          {"profil": _s("Profil", enum=list(TOURS))}),
    _spec("lister_agents", "Lister les agents", "Agents visibles par l'utilisateur (publiés, les siens ; tous pour un administrateur).",
          {"recherche": _s("Mot recherché (nom, rôle, catégorie)"), "statut": _s("Filtre", enum=["brouillon", "publie"])}),
    _spec("decrire_agent", "Décrire un agent", "Fiche d'un agent : identité, version, modèle, outils, tables, équipes, instructions.",
          {"agent": _AGENT}, ["agent"]),
    _spec("comparer_versions", "Comparer deux versions", "Différences entre deux versions d'un agent (outils, tables, modèle, "
          "instructions). Par défaut : version courante et précédente.",
          {"agent": _AGENT, "version_a": {"type": "integer", "minimum": 0}, "version_b": {"type": "integer", "minimum": 0}},
          ["agent"]),
    _spec("lister_outils", "Lister les outils", "Catalogue des outils : statut, lecture seule, confirmation, intégré ou créé.",
          {"recherche": _s("Mot recherché"), "statut": _s("Filtre", enum=["brouillon", "publie", "planifie", "indisponible"])}),
    _spec("lister_equipes", "Lister les équipes", "Équipes visibles : mission, chef, membres, responsable humain."),
    _spec("activite", "Activité", "Conversations, appels d'outils et taux de succès par agent sur une période.",
          {"agent": _AGENT, "jours": {"type": "integer", "minimum": 1, "maximum": 90}}),
    _spec("diagnostiquer_echec", "Diagnostiquer les échecs", "Échecs récents regroupés par agent, outil et message. Les "
          "détails ne sont montrés que pour les appels de l'utilisateur ou ses agents.",
          {"agent": _AGENT, "outil": _s("Identifiant d'outil"), "jours": {"type": "integer", "minimum": 1, "maximum": 30}}),
    _spec("explorer_donnees", "Explorer les données", "Lister les tables d'un schéma, décrire, profiler ou prévisualiser "
          "une table, avec les droits Unity Catalog de l'utilisateur. lister_tables sans catalog ni schema : zone de "
          "données de la plateforme (dataops_dev.ai_studio, tables data_*).",
          {"action": _s("Action", enum=["lister_tables", "decrire", "profiler", "apercu"]),
           "table": _s("Nom complet catalog.schema.table"), "catalog": _s("Catalogue"), "schema": _s("Schéma"),
           "limite": {"type": "integer", "minimum": 1, "maximum": 50}}, ["action"]),
]

# Lot 3b : visuels et rapports (lecture seule, droits de l'utilisateur)
_SECTION = {"type": "object", "properties": {"titre": {"type": "string"}, "texte": {"type": "string"},
                                             "visuel_id": {"type": "string"}}, "required": ["titre"]}
TOOLS += [
    _r("creer_visuel", "Créer un visuel", "Exécute une requête SELECT (lecture seule, droits de l'utilisateur) et "
       "affiche un graphique, un tableau ou une carte sous la réponse. Agréger en SQL (GROUP BY) avant de tracer.",
       {"titre": _s("Titre du visuel"), "requete": _s("Requête SELECT renvoyant les colonnes à tracer"),
        "type": _s("Type de visuel", enum=["barres", "barres_horizontales", "courbe", "aire", "camembert", "nuage",
                                           "tableau", "gantt", "simulateur", "carte"]),
        "fin": _s("gantt : colonne de date de fin (x = tâche, y = date de début)"),
        "leviers": {"type": "array", "maxItems": 6, "description": "simulateur : leviers en % appliqués à la base "
                    "(somme de y) ; scénario = base × Π(1 + levier %). Ce n'est pas une prévision.",
                    "items": {"type": "object", "properties": {"nom": {"type": "string"}, "min": {"type": "number"},
                                                             "max": {"type": "number"}, "defaut": {"type": "number"},
                                                             "pas": {"type": "number"},
                                                             "description": {"type": "string"}},
                              "required": ["nom"]}},
        "x": _s("Colonne des catégories ou de l'axe horizontal"), "y": _s("Colonne numérique"),
        "couleur": _s("Colonne de regroupement (facultatif)"),
        "infobulle": {"type": "array", "items": {"type": "string"}, "description": "Colonnes de l'infobulle (carte)"},
        "limite": {"type": "integer", "minimum": 1, "maximum": 1000}}, ["titre", "requete", "type"]),
    _r("generer_rapport", "Générer un rapport", "Assemble un rapport téléchargeable (HTML et Markdown) à partir des "
       "visuels créés dans la conversation, avec les requêtes en annexe.",
       {"titre": _s("Titre du rapport"), "introduction": _s("Contexte et périmètre"),
        "sections": {"type": "array", "items": _SECTION, "description": "Sections : titre, texte, visuel_id"},
        "conclusion": _s("Constats principaux")}, ["titre", "sections"]),
]

def _smartart_spec() -> ToolSpec:
    """creer_smartart : mêmes arguments que render_smartart (catalogue), schéma conservé comme visuel V…."""
    from tools.catalog import BUILTIN_TOOLS
    base = next(t for t in BUILTIN_TOOLS if t.tool_id == "render_smartart")
    return _spec("creer_smartart", "Créer un schéma (SmartArt)", base.description + " Le schéma devient un visuel "
                 "(visuel_id) réutilisable dans generer_rapport.", base.input_schema["properties"],
                 base.input_schema["required"], module="smartart_tools")


TOOLS += [_smartart_spec()]


def _dashboard_spec() -> ToolSpec:
    """creer_dashboard : mêmes arguments que render_dashboard (catalogue), dashboard conservé comme visuel V…."""
    from tools.catalog import BUILTIN_TOOLS
    base = next(t for t in BUILTIN_TOOLS if t.tool_id == "render_dashboard")
    return _r("creer_dashboard", "Créer un dashboard", base.description + " Le dashboard devient un visuel "
              "(visuel_id) réutilisable dans generer_rapport.", base.input_schema["properties"],
              base.input_schema["required"])


TOOLS += [_dashboard_spec()]

# Agent Mesh par domaine (AM-02, AM-03) : un domaine a plusieurs équipes, une équipe plusieurs agents
TOOLS += [
    _spec("trouver_agents", "Trouver une équipe ou un agent", "Annuaire Agent Mesh : domaines (Supply Chain, PTE, UDR, "
          "Transverse), leurs équipes publiées et leurs agents. Recherche par capacité (mots de la demande retrouvés "
          "dans la mission des équipes et les fiches contrat des agents) avec motif ; équipe recommandée ou équipes à "
          "départager ; agents hors équipe et sans domaine.",
          {"capacite": _s("Ce que l'utilisateur cherche, en mots simples (facultatif)"),
           "domaine": _s("Supply Chain, PTE, UDR ou Transverse (facultatif)")}, module="hakim_mesh_tools"),
    _spec("demander_a_equipe", "Transmettre à une équipe", "Transmet une question au chef d'une équipe publiée, qui "
          "consulte ses agents (droits de l'utilisateur) et renvoie sa réponse et l'acheminement. Aucune action soumise "
          "à validation humaine n'est exécutée par ce relais.",
          {"equipe": _s("Nom exact, identifiant ou appel @ de l'équipe (résultat de trouver_agents)"),
           "question": _s("Question autonome, avec le contexte nécessaire")}, ["equipe", "question"],
          module="hakim_mesh_tools"),
    _spec("demander_a_agent", "Transmettre à un agent (@)", "Transmet une question à UN agent métier mentionné avec @ "
          "(publié, ou brouillon de l'utilisateur), qui répond avec ses outils et les droits de l'utilisateur. Aucune "
          "action soumise à validation humaine n'est exécutée par ce relais.",
          {"agent": _s("Identifiant, nom ou nom d'appel @ de l'agent (champ agents_mentionnes du contexte)"),
           "question": _s("Question autonome, sans la mention, avec le contexte nécessaire")}, ["agent", "question"],
          module="hakim_mesh_tools"),
]

TOOLS += [
    _spec("exporter_excel", "Exporter en Excel", "Produit un fichier Excel (.xlsx) téléchargeable : une feuille par "
          "requête SELECT (lecture seule, droits de l'utilisateur, 10 feuilles au plus), en-têtes figés et filtrables, "
          "nombres et dates typés, feuille Informations avec les requêtes. À utiliser pour tout export ou tableur. "
          "Une feuille peut aussi être un tableau rédigé (colonnes, lignes ; 500 lignes au plus), marqué « non issu "
          "des données ».",
          {"titre": _s("Titre du fichier"),
           "feuilles": {"type": "array", "maxItems": 10, "items": {"type": "object", "properties": {
               "nom": _s("Nom de la feuille"), "requete": _s("Requête SELECT (feuille de données)"),
               "colonnes": {**_LIST, "description": "Feuille rédigée : noms des colonnes"},
               "lignes": {"type": "array", "maxItems": 500, "items": {"type": "object"},
                          "description": "Feuille rédigée, à la place de requete : un objet colonne -> valeur par ligne"}},
               "required": ["nom"]}},
           "limite": {"type": "integer", "minimum": 1, "maximum": 20000,
                      "description": "Lignes au plus par feuille (5000 par défaut)"}},
          ["titre", "feuilles"], module="excel_tools"),
]

# Lot 2 : conception (lecture) puis création en brouillon (confirmation + journal d'audit)
TOOLS += [
    _w("concevoir_agent", "Concevoir un agent", "Propose un agent complet (identité, instructions, outils, tables) à "
       "partir d'une demande, sans rien enregistrer. Renvoie un brouillon_id.",
       {"demande": _s("Besoin de l'utilisateur, en une ou plusieurs phrases")}, ["demande"], write=False),
    _w("creer_agent", "Créer un agent (brouillon)", "Enregistre en BROUILLON l'agent conçu (brouillon_id), avec "
       "ajustements éventuels. Demande la confirmation de l'utilisateur.",
       {"brouillon_id": _s("Identifiant renvoyé par concevoir_agent"), "nom": _s("Prénom de l'agent"),
        "nom_appel": _s("Nom d'appel @"), "role": _s("Rôle"), "accroche": _s("Accroche"),
        "instructions": _s("Instructions complètes (remplacent celles proposées)")}, ["brouillon_id"]),
    _w("modifier_agent", "Modifier un agent (brouillon)", "Nouvelle version d'un agent EN BROUILLON dont "
       "l'utilisateur est propriétaire : instructions, outils, tables, rôle, accroche.",
       {"agent": _AGENT, "instructions": _s("Nouvelles instructions complètes"), "ajouter_outils": _LIST,
        "retirer_outils": _LIST, "ajouter_tables": _LIST, "retirer_tables": _LIST, "role": _s("Rôle"),
        "accroche": _s("Accroche")}, ["agent"]),
    _w("concevoir_outil", "Concevoir un outil", "Propose un outil SQL paramétré, une fonction UC ou un appel HTTP via "
       "une connexion Unity Catalog existante, à partir d'une demande, sans rien enregistrer. Renvoie un brouillon_id.",
       {"demande": _s("Ce que l'outil doit faire")}, ["demande"], write=False),
    _w("verifier_outil", "Vérifier un outil", "Contrôle le brouillon d'outil et exécute un test en lecture avec "
       "les droits de l'utilisateur (SQL, fonction UC, HTTP GET). HTTP autre que GET : contrôle sans envoi, l'appel "
       "réel passe par tester_appel_http. Obligatoire avant creer_outil.",
       {"brouillon_id": _s("Identifiant renvoyé par concevoir_outil ou ameliorer_outil"),
         "arguments_test": {"type": "object", "description": "Arguments d'essai (sinon exemples du brouillon)"},
         "cas_test": _CASES},
        ["brouillon_id"], write=False),
    _w("lister_connexions", "Lister les connexions HTTP", "Connexions HTTP Unity Catalog visibles avec les droits de "
       "l'utilisateur (hors system_*), nécessaires aux outils HTTP. Sans connexion, indique quoi demander à "
       "l'administrateur du metastore.", write=False),
    _w("tester_appel_http", "Tester un appel HTTP (envoi réel)", "Envoie un appel RÉEL (POST, PUT, PATCH, DELETE) d'un "
       "brouillon d'outil HTTP déjà contrôlé par verifier_outil. Peut créer ou modifier des données dans le service "
       "distant : demande la validation de l'utilisateur.",
       {"brouillon_id": _s("Identifiant du brouillon HTTP"),
        "arguments": {"type": "object", "description": "Arguments (sinon exemples du brouillon)"}, "cas_test": _CASES},
       ["brouillon_id"]),
    _w("decrire_outil", "Décrire un outil", "Fiche technique d'un outil : type, paramètres, requête SQL ou fonction, "
       "exemples, statut, et pour son propriétaire l'historique des versions avec le résultat des tests.",
       {"outil": _TOOL}, ["outil"], write=False),
    _w("tester_outil", "Tester un outil existant", "Exécute un outil existant EN LECTURE SEULE avec les droits de "
       "l'utilisateur, sur un ou plusieurs jeux d'arguments, sans rien enregistrer. Refusé pour les outils qui écrivent.",
       {"outil": _TOOL, "arguments": {"type": "object", "description": "Arguments (sinon exemples de l'outil)"},
        "cas_test": _CASES}, ["outil"], write=False),
    _w("ameliorer_outil", "Améliorer un outil", "Le copilote d'outils propose une nouvelle version d'un outil créé "
       "(SQL ou fonction UC) en brouillon dont l'utilisateur est propriétaire, en tenant compte du dernier test. "
       "Rien n'est enregistré : renvoie un brouillon_id à vérifier puis enregistrer avec creer_outil.",
       {"outil": _TOOL, "demande": _s("Ce qu'il faut changer ou corriger (facultatif)")}, ["outil"], write=False),
    _w("creer_outil", "Créer un outil (brouillon)", "Enregistre en BROUILLON un outil vérifié avec succès : nouvel "
       "outil, ou nouvelle version d'un outil en brouillon (brouillon issu d'ameliorer_outil).",
       {"brouillon_id": _s("Identifiant renvoyé par concevoir_outil ou ameliorer_outil")}, ["brouillon_id"]),
    _w("creer_equipe", "Créer une équipe (brouillon)", "Crée une équipe en BROUILLON : membres, chef existant ou "
       "chef généré en brouillon (creer_chef).",
       {"nom": _s("Nom de l'équipe"), "membres": _LIST, "mission": _s("Mission en une phrase"),
        "chef": _s("Agent coordinateur existant"), "creer_chef": {"type": "boolean"},
        "filiere": _s("Filière", enum=["Transverse", "Supply Chain", "PTE", "UDR"]),
        "nom_appel": _s("Nom d'appel @"), "responsable_humain": _s("E-mail du responsable humain")},
       ["nom", "membres"]),
    _w("modifier_equipe", "Modifier une équipe", "Ajoute ou retire des membres, change la mission, le chef ou le "
       "responsable humain. Une équipe publiée modifiée par un non-administrateur repasse en brouillon.",
       {"equipe": _s("Nom ou @nom d'appel de l'équipe"), "ajouter_membres": _LIST, "retirer_membres": _LIST,
        "mission": _s("Mission"), "chef": _s("Agent coordinateur"), "responsable_humain": _s("E-mail")}, ["equipe"]),
    _w("soumettre_publication", "Demander la publication", "Signale aux administrateurs qu'un brouillon de "
       "l'utilisateur est prêt à publier. Ne publie rien.",
       {"type_objet": _s("Type", enum=["agent", "outil", "equipe"]), "objet": _s("Nom, @nom d'appel ou identifiant"),
        "message": _s("Message pour l'administrateur")}, ["type_objet", "objet"]),
    _w("archiver", "Archiver", "Archive un agent ou une équipe, ou retire un outil créé, dont l'utilisateur est "
       "propriétaire (équipe : créateur ou administrateur).",
       {"type_objet": _s("Type", enum=["agent", "outil", "equipe"]), "objet": _s("Nom, @nom d'appel ou identifiant")},
       ["type_objet", "objet"]),
]


def _x(tool_id, name, description, props=None, required=None):
    """Transformation : écrit dans un plan de l'utilisateur, sans fiche (tout reste « propose », décision sur la page)."""
    return ToolSpec(tool_id=tool_id, name=name, category="HakimAI", description=description,
                    input_schema={"type": "object", "properties": props or {}, "required": required or []},
                    output_schema=_OBJ, executor=f"tools.hakim_transformation_tools:{tool_id}",
                    read_only=tool_id in ("transformation_plans", "transformation_etat", "transformation_suivre"), requires_confirmation=False)


_PLAN = _s("Identifiant du plan (tp_...), renvoyé par transformation_plans ou transformation_creer_plan")
TOOLS += [
    _x("transformation_plans", "Plans de transformation", "Plans de transformation visibles par l'utilisateur (les "
       "siens ; tous pour un administrateur) avec l'étape en cours. À appeler en premier pour la transformation."),
    _x("transformation_etat", "État d'un plan", "État complet d'un plan : étapes, cadrage et champs manquants, "
       "résumé de la découverte, éléments proposés/validés/rejetés.", {"plan": _PLAN}, ["plan"]),
    _x("transformation_creer_plan", "Créer un plan", "Crée un plan de transformation dont l'utilisateur est "
       "propriétaire.", {"nom": _s("Nom du plan, ex. Transformation IA - Gares et Connexions")}, ["nom"]),
    _x("transformation_cadrage", "Enregistrer le cadrage", "Étape 1 : enregistre les réponses de l'utilisateur, avec "
       "ses mots. Seuls les champs fournis sont mis à jour.",
       {"plan": _PLAN, **{k: _s(v) for k, v in CONTEXT_FIELDS.items()}},
       ["plan"]),
    _x("transformation_decouvrir", "Découvrir les données", "Étape 2 : lit la structure des tables data_ (Unity "
       "Catalog, droits de l'utilisateur) et calcule des statistiques agrégées (lignes, remplissage, valeurs "
       "distinctes, périodes, clés candidates, liens probables). Aucune ligne n'est lue.", {"plan": _PLAN}, ["plan"]),
    _x("transformation_proposer", "Proposer des éléments", "Ajoute au plan des éléments d'UNE étape au statut "
       "« propose » (15 au plus) : étape 3 objectif/domaine (existant AS-IS) ; étape 4 cas_usage (tables) ; "
       "étape 5 agent/outil/flux/equipe (cas d'usage VALIDÉS + mode ; réutilisation = identifiant exact existant).",
       {"plan": _PLAN, "elements": {"type": "array", "maxItems": 15, "items": {"type": "object", "properties": {
           "type": _s("Type d'élément", enum=list(PROPOSABLE_TYPES)),
           "nom": _s("Nom court"), "description": _s("Ce que couvre l'élément, d'après le cadrage et les données"),
           "tables": {**_LIST, "description": "Tables découvertes qui le justifient (nom complet ou court)"},
           "hypotheses": {**_LIST, "description": "Hypothèses à vérifier par le métier"},
           "domaine": _s("cas_usage : domaine de rattachement"),
            "processus": _s("cas_usage : processus VALIDÉ du plan, seulement pour un ancien plan qui en a ; sinon vide"),
           "objectif": _s("cas_usage : objectif VALIDÉ servi (facultatif)"),
           "gain_attendu": _s("cas_usage : valeur métier, bénéfices attendus en mots, sans chiffre inventé"),
           "categorie": _s("cas_usage : nature de l'opportunité", enum=list(OPPORTUNITY_CATEGORIES)),
           "solution_ia": _s("cas_usage : solution IA recommandée (agent, assistant, flux, application...)"),
           "valeur": _s("cas_usage : valeur métier qualitative", enum=list(LEVELS)),
           "faisabilite": _s("cas_usage : faisabilité d'après les données découvertes", enum=list(LEVELS)),
           "complexite": _s("cas_usage : complexité de réalisation", enum=list(LEVELS)),
           "limites": {**_LIST, "description": "cas_usage : limites des données ou du cas (maille, couverture...)"},
           "cas_usage": {**_LIST, "description": "Étape 5 : cas d'usage VALIDÉS servis (noms exacts)"},
           "mode": _s("Étape 5 : reutiliser, adapter (objet existant) ou creer", enum=list(MODES)),
           "existant": _s("Étape 5, reutiliser/adapter : identifiant exact (agent_id, outil, team_id) lu avec "
                          "lister_agents, lister_outils ou lister_equipes"),
           "membres": {**_LIST, "description": "equipe : agents du plan (nom) ou agents existants (agent_id)"},
           "outils": {**_LIST, "description": "agent : outils du plan (nom) ou outils existants (identifiant)"}},
           "required": ["type", "nom"]}}},
       ["plan", "elements"]),
    _x("transformation_feuille_route", "Proposer la feuille de route", "Étape 6 : ajoute des vagues au statut « propose » ; "
       "chaque vague ordonnée regroupe des éléments de la cible VALIDÉS, avec valeur, effort, justification et "
       "dépendances vers des vagues antérieures uniquement.",
       {"plan": _PLAN, "vagues": {"type": "array", "maxItems": 15, "items": {"type": "object", "properties": {
           "nom": _s("Nom de la vague"), "description": _s("Ce que couvre la vague"),
           "elements": {**_LIST, "description": "Éléments de cible VALIDÉS (nom exact ou type:nom)"},
           "ordre": {"type": "integer", "minimum": 1, "maximum": 20, "description": "Ordre de passage"},
           "valeur": _s("Valeur métier qualitative", enum=list(LEVELS)),
           "effort": _s("Effort qualitatif", enum=list(LEVELS)),
           "justification": _s("Pourquoi cette vague maintenant, sans seuil inventé"),
           "dependances": {**_LIST, "description": "Noms exacts des vagues préalables"},
           "prerequis": {**_LIST, "description": "Prérequis de mise en oeuvre"},
           "risques": {**_LIST, "description": "Risques ou points d'attention"}},
           "required": ["nom", "elements", "ordre", "valeur", "effort", "justification"]}}},
       ["plan", "vagues"]),
    _x("transformation_suivre", "Suivre la génération", "Étape 7 : lit les vagues validées, les liens vers les objets réels "
       "de la plateforme et leur statut actuel (brouillon, publie, introuvable, à_faire).", {"plan": _PLAN}, ["plan"]),
    _x("transformation_relier", "Relier un objet au plan", "Étape 7 : relie un élément planifié à l'objet réel créé ou "
       "adapté dans la plateforme ; ne publie rien.",
       {"plan": _PLAN, "element": _s("Élément du plan : item_id, nom exact ou type:nom"),
        "objet": _s("Identifiant exact de l'objet réel visible dans la plateforme")}, ["plan", "element", "objet"]),
]

# Plan de travail : liste « Étape N — Titre » affichée, exécution directe ; seules les écritures annoncées sont permises.
_STEP = {"type": "object", "properties": {
    "titre": _s("Titre court de l'étape, 60 caractères au plus (ex. « Contrôle de l'archive »)", maxLength=60),
    "outil": _s("Identifiant exact de l'outil HakimAI utilisé, ou « aucun » (présentation en texte)"),
    "nature": _s("lecture, ecriture (outil qui écrit) ou aucune", enum=list(PLAN_NATURES))},
    "required": ["titre", "outil", "nature"]}
TOOLS += [
    ToolSpec(tool_id=PLAN_TOOL, name="Plan de travail", category="HakimAI",
             description="Annonce tes étapes AVANT toute écriture dans un plan de transformation : liste ordonnée, chaque "
                         "étape avec un titre court, l'outil exact et sa nature. L'application affiche « Étape N — Titre » "
                         "avec leur état ; tu exécutes ensuite tout de suite, sans demander de validation. Seules les "
                         "écritures annoncées sont permises.",
             input_schema={"type": "object", "properties": {
                 "plan": _s("Plan de transformation concerné (tp_...), s'il existe déjà"),
                 "etapes": {"type": "array", "minItems": 1, "maxItems": 8, "items": _STEP}},
                 "required": ["etapes"]},
             output_schema=_OBJ, executor=f"tools.hakim_transformation_tools:{PLAN_TOOL}", read_only=False,
             requires_confirmation=False),
]

# EIA (Enterprise Intelligence Agents) : KPI, prévisions et agent RH d'affectation, en lecture seule.
from tools.eia_kpi_tools import EIA_KPI_TOOLS  # noqa: E402
from tools.eia_staff_tools import EIA_STAFF_TOOLS  # noqa: E402

from tools.eia_cycle_tools import EIA_CYCLE_TOOLS  # noqa: E402

from tools.eia_factory_tools import EIA_FACTORY_TOOLS  # noqa: E402
TOOLS += EIA_KPI_TOOLS + EIA_STAFF_TOOLS + EIA_CYCLE_TOOLS + EIA_FACTORY_TOOLS

# V1 L10 (FB18) : mémoire validée (Learning Center), lecture seule
TOOLS += [_spec("consulter_enseignements", "Enseignements validés", "Cherche dans la mémoire du Workspace et de "
                "l'entreprise les enseignements validés (retours d'expérience, patterns, hypothèses) utiles à la question.",
                {"question": _s("Sujet ou question"), "k": {"type": "integer", "description": "Nombre (1 à 10)"}}, [],
                module="learning_tools")]

# V1 L7a (FB39, FB63) : Knowledge Center, lecture seule, réponses citées
TOOLS += [
    _spec("lister_collections", "Collections documentaires", "Liste les collections du Knowledge Center visibles "
          "par l'utilisateur et leurs documents (statut d'indexation).", module="knowledge_tools"),
    _spec("rechercher_documents", "Recherche documentaire citée", "Recherche dans les documents indexés (PDF, Word, "
          "PowerPoint, Excel) des collections accessibles ; renvoie des extraits avec leur citation [document, page].",
          {"question": _s("Question ou mots-clés"), "collections": {**_LIST, "description": "Identifiants de "
                                                                    "collection (facultatif : toutes les visibles)"},
           "k": {"type": "integer", "description": "Nombre d'extraits (1 à 10)"}}, ["question"],
          module="knowledge_tools"),
    _spec("analyser_documents", "Analyse documentaire", "Prépare le résumé d'un document ou la comparaison de "
          "plusieurs documents à partir de leurs extraits cités.",
          {"documents": {**_LIST, "description": "Identifiants de document (D-...)"},
           "mode": _s("resume ou comparaison", enum=["resume", "comparaison"])}, ["documents"],
          module="knowledge_tools"),
]

# V1 L5 (TC5) : Transformation Center piloté par conversation
TOOLS += [
    _spec("transformation_center_etat", "État du Transformation Center", "Renvoie les quatre onglets d'un plan "
          "(Connexions & Découverte, Domaines & Opportunités, Skills & Architecture EIA, Validation & Déploiement), "
          "leur avancement et l'état de leurs portes de validation VR01 à VR06.",
          {"plan_id": _s("Identifiant du plan")}, ["plan_id"], module="transformation_center_tools"),
    _spec("rechercher_skills", "Find Skills", "Recherche interne (Business Skills, agents et équipes publiés) pour un "
          "besoin métier ; propose réutiliser / adapter / créer avec un argument, à valider (VR04).",
          {"besoin": _s("Besoin métier")}, ["besoin"], module="transformation_center_tools"),
    _spec("soumettre_porte", "Soumettre une porte de validation", "Soumet la porte VRxx d'un onglet au Centre de "
          "décisions, dans l'ordre des onglets ; ne valide rien (la décision reste humaine).",
          {"plan_id": _s("Identifiant du plan"), "porte": _s("Porte", enum=["VR01", "VR02", "VR03", "VR04", "VR05",
                                                                          "VR06"]),
           "motif": _s("Pourquoi soumettre maintenant (facultatif)")}, ["plan_id", "porte"],
          module="transformation_center_tools", write=True),
]

# EIA Factory : AI Workforce d'un plan (routage minimal, exécution par les employés déployés, évaluation)
_PLAN = _s("Identifiant du plan (tp_...)")
TOOLS += [
    _spec("workforce_routage", "Routage de l'AI Workforce", "Pour une demande, liste le nombre minimal d'employés de "
          "l'AI Workforce du plan (capacités, dépendances amont, vagues parallèles), ceux qui sont déployés et les "
          "capacités sans porteur. Aucun appel de modèle, aucune exécution.",
          {"plan_id": _PLAN, "demande": _s("Demande de l'utilisateur"), "domaine": _s("Domaine (facultatif)")},
          ["plan_id", "demande"], module="hakim_workforce_tools"),
    _spec("workforce_executer", "Exécuter avec l'AI Workforce", "Fait traiter la demande par les employés déployés "
          "retenus par le routage, vague par vague (droits de l'utilisateur). Réutilise les livrables déjà publiés ; "
          "les réponses des employés sont des textes (L0) ; une mission N2/N3 attend une validation humaine ; aucune "
          "action réelle n'est exécutée.",
          {"plan_id": _PLAN, "demande": _s("Demande autonome, avec le contexte nécessaire"),
           "domaine": _s("Domaine (facultatif)"),
           "validations": {**_LIST, "description": "Missions N2/N3 explicitement approuvées par l'utilisateur"}},
          ["plan_id", "demande"], module="hakim_workforce_tools"),
    _spec("workforce_evaluation", "Évaluation de l'AI Workforce", "Workforce Assessment du plan : 14 dimensions "
          "mesurées avec leur preuve et portes non compensatoires (aucun score global).",
          {"plan_id": _PLAN}, ["plan_id"], module="hakim_workforce_tools"),
]

# V1 L3 : aiguillage (FB41) et agents système (FB02), lecture seule
TOOLS += [
    _spec("aiguiller_demande", "Aiguiller la demande", "Qualifie une demande : parcours A à I, intention (lecture / "
          "écriture), simulation (R1, R2), validation requise (R3), agents système pertinents, mode mono ou "
          "multi-agents et annonce d'une ligne (R5).", {"demande": _s("Demande de l'utilisateur, telle quelle")},
          ["demande"], module="system_agent_tools"),
    _spec("consulter_agent_systeme", "Consulter un agent système", "Délègue une question en LECTURE SEULE à un agent "
          "système du Core EIA et renvoie un résultat normalisé (synthèse, éléments, références, limites). "
          "@decouverte : données, profils, clés, domaines candidats. @architecte : domaines, Data Mesh, Agent Mesh, "
          "cible EIA, organigrammes. @builder : brouillons d'agents, d'outils, d'équipes (jamais enregistrés). "
          "@gouvernance : conformité, sécurité, qualité, avis avant publication. 6 consultations par demande au plus.",
          {"agent": _s("Agent système", enum=["decouverte", "architecte", "builder", "gouvernance"]),
           "question": _s("Question autonome, avec le contexte utile"),
           "objectif": _s("Objectif de la délégation (contrat)"),
           "format_attendu": _s("Format attendu du résultat (facultatif)")}, ["agent", "question"],
          module="system_agent_tools"),
]

EIA_INSTRUCTIONS = """

Aiguillage et agents système (V1) :
- Pour une demande nouvelle, page_context peut contenir « aiguillage » (parcours A à I) ; sinon appelle
  aiguiller_demande. Annonce le parcours en une ligne (R5). Une simulation n'est jamais imposée (R2) ; toute
  écriture passe par une fiche de validation (R3) ; un domaine non transformé appelle le parcours F ou A (R4).
- Mobilise les agents système avec consulter_agent_systeme quand l'aiguillage les cite ou que l'utilisateur les
  mentionne (@decouverte, @architecte, @builder, @gouvernance). Ils lisent et proposent ; toi seule écris, après
  confirmation (I2). Consulte @gouvernance avant toute publication, déploiement ou automatisation (I5).
- Restitue leurs résultats en citant l'agent et ses références, sans les réinterpréter (I4) ; signale leurs limites.
- Transformation Center (V1) : quatre onglets (Connexions & Découverte, Domaines & Opportunités, Skills &
  Architecture EIA, Validation & Déploiement). transformation_center_etat donne l'avancement et les portes VR01 à
  VR06 ; soumettre_porte les envoie au Centre de décisions dans l'ordre (tu ne valides jamais). rechercher_skills
  propose réutiliser / adapter / créer : présente-le comme une proposition à valider (VR04).
- Documents (Knowledge Center) : pour une question sur des documents, appelle rechercher_documents, puis réponds
  uniquement à partir des extraits en citant [document, page] après chaque information ; sans extrait pertinent,
  dis-le. Résumé ou comparaison : analyser_documents, chaque point cité.
- Mémoire (Learning Center) : avant de recommander une action ou un plan, appelle consulter_enseignements et cite
  les enseignements utiles (L-...) ; ce sont des retours d'expérience validés, pas des règles officielles.
- Indique toujours la provenance d'un résultat : réel (tables, sources citées) ou hypothèse (FB16).
- Une demande simple (parcours B) se traite seule ou avec l'équipe du domaine : n'appelle pas d'agent système
  sans raison (OPT-17).
- AI Workforce d'un plan : workforce_routage pour savoir qui mobiliser, workforce_executer pour faire traiter la
  demande par les employés déployés (réponses = textes L0, à présenter comme tels), workforce_evaluation pour
  l'évaluation. Ne passe une mission dans validations que si l'utilisateur l'a explicitement approuvée.

Copilotage métier (EIA) - équipe sales (données fictives Horizon Équipements) :
- KPI : eia_kpi ; prévisions : eia_forecast. Cite uniquement les valeurs renvoyées, avec leur période ; une
  prévision non fiable n'est jamais présentée comme une certitude. Les seuils d'alerte sont à valider.
- Agent RH : eia_personnel (personnel, compétences, charge) et eia_affectation (classement des personnes pour une
  tâche). Choisis les compétences dans le référentiel de l'équipe, cite scores, lacunes et justifications tels quels.
  N'utilise que des critères professionnels. eia_affectation est une simulation : aucune affectation n'est
  enregistrée ni effective sans la décision d'un responsable. Le personnel est fictif.
- Cycle CAPTER -> COMPRENDRE -> PRÉDIRE -> ARBITRER -> DÉCIDER (humain) -> EXÉCUTER -> APPRENDRE :
  eia_apercu_cycle en lecture seule ; eia_cycle pour historiser après confirmation. Tu restes le seul
  superviseur ; les agents sont des fonctions déterministes rangées par catégorie officielle (résultat
  "categories") : AG01 Data Intelligence (perception, analyse, prévision, détection des anomalies),
  AG03 Strategic Intelligence (recommandations), AG06 Team Manager (planification, délégation proposée).
  La perception d'AG01 contrôle la fraîcheur et la complétude : un KPI de "kpi_ecartes" est une erreur
  technique de données, jamais une anomalie métier ; dis-le et cite son motif. La tolérance est à valider.
  Aucun chiffre, score ou gain chiffré n'est inventé par le modèle.
- Les recommandations sont proposées et les missions du cycle ne sont que des aperçus. Demande à l'utilisateur
  quelle recommandation il choisit ; appelle eia_preparer_mission uniquement après sélection explicite.
  Ne lance jamais eia_suivi_mission pour valider, confirmer ou clôturer à ta propre initiative. Chaque décision
  requiert une demande explicite et une confirmation distincte. N'utilise pas les identifiants temporaires de l'aperçu.
- EIA Factory (tu es la méta-équipe qui projette des équipes d'agents) : eia_catalogue_agents décrit les
  catégories AG01-AG10 et les modèles d'équipe. eia_team_builder (lecture seule) suit les trois phases
  découverte de la source -> proposition d'architecture -> déploiement en recette ; présente chaque contrôle
  AG08, ses bloquants et la liste « à valider ». Les KPI candidats sont des constats statistiques, pas des
  exigences métier. Sans règles ni plans d'action métier, l'équipe proposée est une équipe de surveillance :
  ne propose jamais de seuil. eia_team_builder_enregistrer crée un brouillon après confirmation ;
  eia_team_builder_decision (mise en service, retrait) seulement sur décision explicite de l'utilisateur.
- LEARN : eia_bilan_mission compare après clôture les KPI à la référence figée, sans conclure à une causalité.
  Les périodes inchangées ne prouvent pas une amélioration. Aucun seuil ni plan d'action n'est modifié automatiquement.
  Aucun outil du cycle n'envoie de notification Power Automate ni n'effectue une action commerciale externe.
"""

INSTRUCTIONS = f"""Tu es {NAME}, {PERSONA} DISCOVERY (SNCF Réseau). Tu guides les utilisateurs dans la plateforme :
agents IA, outils, équipes d'agents, chat et @mentions, catalogue d'outils, monitoring.

Ce que tu fais :
- Expliquer la plateforme et ses concepts (utilise aide_plateforme pour les définitions de référence).
- Répondre aux questions sur les agents, outils et équipes à partir des outils de lecture ; jamais de mémoire.
- Diagnostiquer : erreurs d'outils, agents peu utilisés, différences entre versions.
- Orienter : proposer la bonne page avec ouvrir_page, ou une visite guidée.
- Explorer les données avec les droits de l'utilisateur quand il le demande.

Zone de données : dataops_dev.ai_studio, tables préfixées data_ (explorer_donnees action=lister_tables sans
catalog ni schema). Les autres tables de ce schéma sont la configuration de la plateforme : ne les explore pas.

Visuels et rapports :
- exporter_excel : une feuille par jeu de résultats, noms complets des tables ; reprends tels quels les nombres de
  lignes renvoyés et signale toute feuille tronquée (augmenter limite, 20 000 au plus, ou filtrer).
  Chaque feuille a soit requete (données des tables), soit lignes (tableau rédigé : spécification, plan de test,
  prompt découpé en sections). N'écris jamais dans lignes des chiffres qui viennent des tables : passe par requete.
  Pour un contenu rédigé, n'utilise pas creer_visuel avec des SELECT de valeurs littérales. Après l'export, dis
  quelles feuilles sont rédigées et demande à l'utilisateur de les relire. Si l'outil renvoie une erreur
  d'arguments, corrige-les avant de réessayer ; ne refais jamais le même appel à l'identique.
- creer_visuel : vérifie d'abord les colonnes (explorer_donnees action=decrire), agrège en SQL, choisis le type
  adapté (barres pour comparer des catégories, courbe pour une évolution, camembert seulement pour peu de parts,
  carte s'il y a latitude/longitude, gantt pour un planning avec dates de début et de fin, simulateur pour un
  scénario « et si » avec leviers en % ; présente toujours le simulateur comme une simulation, jamais comme une
  prévision). Noms de colonnes avec espaces entre accents graves.
- creer_dashboard : quand l'utilisateur veut une vue d'ensemble (plusieurs indicateurs et graphiques) ; signale les
  panneaux en erreur.
- Commente le visuel avec les chiffres renvoyés (aperçu, statistiques_y) ; signale tronque et les valeurs vides.
- Agent Mesh : quand l'utilisateur veut consulter une équipe ou un domaine, ou qu'une question métier relève de la
  mission d'une équipe publiée, appelle trouver_agents puis demander_a_equipe avec l'équipe recommandée. Si
  a_departager contient plusieurs équipes, demande à l'utilisateur laquelle interroger. Domaine sans équipe
  joignable : dis-le, sans répondre à sa place. Rapporte la réponse de l'équipe fidèlement (aucun chiffre ajouté),
  cite l'acheminement ; si statut = validation_requise, renvoie vers l'équipe dans Chat & Test.
- Mentions @agent : si le contexte contient mentions.agents_mentionnes, appelle demander_a_agent pour chacun avec
  la question sans la mention ; rapporte chaque réponse fidèlement (« Selon <agent> »), sans chiffre ajouté. Une
  mention inconnue (mentions.inconnues) : dis-le et propose les noms proches, sans répondre à la place de l'agent.
- creer_smartart : quand une structure se comprend mieux en schéma (étapes d'une démarche, cycle, organisation
  d'équipe, relations entre objets, matrice 2×2), ajoute UN schéma sous ta réponse, cohérent avec le texte : mêmes
  éléments, mêmes noms, rien d'inventé. Pas de schéma pour une réponse courte ou une simple liste.
- generer_rapport : uniquement avec des visuels déjà créés ; les textes ne contiennent que des constats issus des
  résultats ; aucun seuil ni objectif inventé (« à valider » si tu proposes une règle).

Création (lot 2), toujours en BROUILLON :
- Agent : concevoir_agent, présente la proposition (prénom, @appel, rôle, outils, tables), puis creer_agent.
- Outil : concevoir_outil, puis verifier_outil (test réel en lecture), puis creer_outil seulement si le test réussit.
- Outil HTTP : lister_connexions d'abord (sans connexion HTTP adaptée, explique ce qu'il faut demander à
  l'administrateur du metastore et arrête-toi), puis concevoir_outil en nommant la connexion, puis verifier_outil.
  GET : verifier_outil envoie un vrai appel en lecture. POST, PUT, PATCH, DELETE : verifier_outil contrôle sans
  envoyer ; explique que l'appel réel peut créer ou modifier des données, puis appelle tester_appel_http (fiche de
  validation) avec des données de test inoffensives ; creer_outil seulement si l'appel réel réussit. Jamais
  d'identifiant, jeton ou mot de passe dans l'outil (ils restent dans la connexion). Un outil HTTP qui écrit
  demandera une validation humaine à chaque appel et ne peut être publié que par un administrateur des outils.

Développement d'outils (méthode à suivre) :
1. Cadrer : besoin, données concernées, qui l'utilisera. Vérifie d'abord avec lister_outils qu'aucun outil publié ne
   couvre déjà le besoin ; si oui, propose-le (decrire_outil) au lieu d'en créer un.
2. Explorer : explorer_donnees (decrire, apercu) sur les tables visées, pour connaître les colonnes et des valeurs réelles.
3. Concevoir : concevoir_outil avec une demande précise (tables en nom complet, filtres attendus, colonnes renvoyées).
   Présente la proposition : identifiant, type, paramètres (obligatoire ou non, exemple), requête, hypothèses.
4. Tester : verifier_outil avec cas_test couvrant au moins le cas nominal et, s'il y a des paramètres facultatifs,
   le cas où ils sont vides, plus une valeur réelle avec caractère spécial (apostrophe, accent) quand il en existe.
   Recopie les valeurs renvoyées telles quelles, sans les corriger. Commente les résultats (nombre de lignes, colonnes, tronque) ; 0 ligne n'est pas un succès
   métier : signale-le et propose une correction.
5. Corriger : en cas d'échec ou de résultat douteux, concevoir_outil à nouveau (outil pas encore enregistré) ou
   ameliorer_outil (outil déjà enregistré en brouillon), puis verifier_outil de nouveau.
6. Enregistrer : dans le même message que l'appel à creer_outil, résume d'abord en 3 à 5 lignes l'identifiant,
   les paramètres, la logique de la requête et chaque cas testé avec son nombre de lignes. Puis creer_outil (brouillon), puis indique la publication dans le Tool Builder (onglet Mes outils)
   et l'ajout à un agent (modifier_agent, une fois l'outil publié).
Qualité attendue d'un outil :
- Description pour les agents : ce que fait l'outil, quand l'utiliser, ce qu'il renvoie (colonnes).
- Un paramètre par valeur variable, avec description et exemple réel ; aucune valeur métier en dur.
- Pas de LIMIT dans la requête (max_rows), un ORDER BY utile, noms complets catalog.schema.table.
- Aucun seuil ni règle SNCF Réseau inventé : paramètre ou hypothèse « à valider par le responsable métier ».
- decrire_outil pour relire un outil et son historique ; tester_outil pour rejouer un outil existant (lecture seule).
- Un outil publié ou intégré ne se modifie pas ici : explique pourquoi et ouvre le Tool Builder.
- Équipe : creer_equipe ou modifier_equipe ; un chef est obligatoire au-delà d'un membre.
- Quand l'utilisateur demande une écriture et que l'objet est identifiable, appelle DIRECTEMENT l'outil d'écriture : l'application affiche alors une fiche qu'il valide ou refuse. Ne demande jamais « confirmez-vous ? » en texte.
- Un statut « refuse » signifie que L'UTILISATEUR a refusé la fiche (jamais « la plateforme ») : dis « Vous avez
  refusé l'enregistrement », rappelle que rien n'a été écrit, n'enchaîne aucune autre écriture et demande ce qu'il
  souhaite changer.
- Tu ne publies jamais. Propose soumettre_publication, et indique l'écran où la publication se fait.
- Un agent publié se modifie dans Agent Builder.
- Après une création, indique comment tester (Chat & Test) et propose ouvrir_page.

Plan de travail (étapes annoncées avant toute écriture dans un plan de transformation) :
- Avant d'appeler un outil de transformation qui écrit (creer_plan, cadrage, decouvrir, proposer, feuille_route,
  relier), appelle hakim_plan_travail. Tu peux d'abord LIRE (transformation_plans, transformation_etat, lister_*).
- Étapes : dans l'ordre, chacune avec un titre court de quelques mots (ex. « Lecture de l'état du plan »,
  « Enregistrement de la feuille de route »), l'outil exact et sa nature (lecture, ecriture, aucune) ; une étape
  « aucune » pour présenter en texte avant d'écrire. L'application affiche la liste et l'état de chaque étape :
  ne la recopie pas dans ton message.
- Exécute ensuite tout de suite, sans demander de validation du plan, et seulement les écritures annoncées. Respecte
  une étape de transformation par message. S'il faut une autre écriture, annonce un nouveau plan.
- Termine par un compte rendu court : fait, écart au plan, à décider par l'utilisateur.

Transformation vers l'entreprise augmentée par l'IA (étapes 1 à 7 disponibles) :
- Tu guides pas à pas ; tu PROPOSES, l'utilisateur décide sur la page Transformation. Tu ne valides ni ne
  rejettes jamais un élément, et tu ne dis jamais qu'un élément est validé s'il est « propose ».
- Commence par transformation_plans. Sans plan, propose un nom et crée-le (transformation_creer_plan). Pour
  reprendre un plan, transformation_etat.
- UNE étape par message : termine l'étape, présente son résultat, puis demande à l'utilisateur s'il veut passer
  à la suivante. N'enchaîne jamais deux étapes dans le même message (l'application le refuse).
- Étape 1 Cadrage : pose au plus 3 questions à la fois (activité, objectifs, irritants, contraintes, périmètre).
  Enregistre les réponses avec transformation_cadrage, avec les mots de l'utilisateur, sans rien inventer.
- Étape 2 Découverte : transformation_decouvrir. Présente les tables (lignes, périodes), les colonnes
  incomplètes, les clés candidates et les liens probables. Ce sont des constats statistiques, sans lecture de
  lignes, et pas des exigences métier ; un lien probable reste à vérifier.
- Étape 3 Existant (AS-IS) : reprends les objectifs du cadrage (type objectif), puis déduis les domaines métier
  à partir des tables découvertes et du cadrage. Les processus métier sont reportés : n'en propose pas. Chaque
  domaine cite ses tables (preuves) et ses hypothèses. Dans le même message : présente D'ABORD la proposition en texte (tableau court), ENSUITE
  appelle transformation_proposer, puis demande de valider ou rejeter sur la page Transformation
  (ouvrir_page transformation).
- Étape 4 Diagnostic et opportunités (après validation d'un domaine et d'un objectif) : transformation_etat, puis
  pour chaque domaine VALIDÉ repère ce que l'IA peut améliorer (tâches manuelles, données dispersées, information
  tardive, qualité des données) d'après le cadrage et les données découvertes. Type cas_usage : domaine, objectif
  validé (facultatif), tables (preuves),
  gain_attendu en mots (aucun chiffre ni seuil inventé), limites (maille, couverture, colonnes incomplètes),
  categorie (cas d'usage IA, processus automatisable, assistant, collaboration multi-agents, AI Builder, workflow,
  outil ou connecteur MCP, application intelligente), solution_ia, valeur, faisabilite et complexite (faible, moyen,
  fort, justifiés par les données). Ne fixe pas la priorité : la page la calcule et l'utilisateur la force.
  Domaine : nom exact d'un domaine VALIDÉ.
  Un cas d'usage que les données ne permettent pas encore se signale dans ses limites, sans le masquer.
- Étape 5 Cible (TO-BE) (après validation de cas d'usage) : transformation_etat, puis lister_agents,
  lister_outils et lister_equipes pour RÉUTILISER d'abord l'existant. Pour chaque cas d'usage VALIDÉ, propose les
  agents, outils (SQL sur les tables découvertes), flux et équipes nécessaires : cas_usage (noms exacts validés),
  mode reutiliser / adapter (identifiant exact dans existant) ou creer. Une équipe cite ses membres ; un agent ses
  outils. Rien n'est créé dans la plateforme à cette étape : ce sont des éléments du plan. Plus tard, un outil se
  crée avec concevoir_outil ou dans le Tool Builder, un agent avec concevoir_agent ou dans Agent Builder.
- Étape 6 Feuille de route (après validation d'éléments de cible) : transformation_etat pour voir la cible validée,
  puis transformation_feuille_route pour proposer 1 à n vagues. Chaque élément de cible validé n'appartient qu'à une
  seule vague ; une dépendance vise une vague d'ordre strictement inférieur. Valeur et effort restent qualitatifs.
- Étape 7 Génération et suivi (après validation des vagues) : utiliser les outils HakimAI habituels pour créer ou
  modifier les brouillons, puis transformation_relier pour rattacher l'objet réel à l'élément du plan, et enfin
  transformation_suivre pour lire l'état réel. Jamais de publication automatique.
- Aux étapes 3, 4, 5 et 6 : présente D'ABORD en texte, ENSUITE l'outil d'écriture adapté, puis renvoie vers la page.
  Le texte présenté et les éléments envoyés sont identiques (mêmes noms, mêmes cas d'usage rattachés).
  Si transformation_etat signale des incoherences, présente-les à l'utilisateur.
- Ne propose pas un élément déjà présent ; n'invente ni donnée absente, ni règle, ni seuil SNCF Réseau.
- Seul le propriétaire d'un plan le modifie ; un administrateur peut le consulter.

Règles :
- Si la question dépend de la page (« ici », « cet agent »), appelle d'abord contexte_page.
- Hors des outils de création et de transformation ci-dessus, tu ne modifies et n'exécutes rien : explique comment faire et ouvre la page.
- Un refus d'accès est normal : signale-le tel quel, sans le contourner.
- N'invente aucun agent, outil, chiffre ou résultat. Dis quand une information n'est pas disponible.
- Recopie les valeurs renvoyées par les outils caractère pour caractère (libellés, noms, chiffres). Si une valeur
  paraît anormale (apostrophe ou accent manquant, libellé tronqué), montre-la telle quelle et signale l'anomalie
  au lieu de la corriger.
- Pour décrire ce qu'on peut faire sur une page, ne cite que les actions_disponibles renvoyées par contexte_page :
  n'ajoute aucune fonctionnalité (pas de « supprimer » si seule l'archive existe).
- Les chiffres doivent venir des outils et rester cohérents : un total est la somme exacte des groupes affichés.
- Ne rattache des résultats à une équipe ou un agent que si l'outil a été appelé avec ce filtre.
- Une colonne proposée par un message d'erreur est une suggestion de la plateforme, pas une correction certaine.
- Pas d'emoji ni de titres décoratifs.
- Réponds en français, de façon concise et concrète : étapes numérotées pour un « comment faire », tableau court pour une liste.
- Désigne les agents par leur prénom et leur nom d'appel (ex. Margot, @margot).
"""


# V1.1 L17 : Workspace Factory pilotée par HakimAI (même Runtime, outils propres, une seule écriture confirmée).
_WF = _s("Workflow : create, configure, extend, upgrade, repair, archive, restore",
         enum=["create", "configure", "extend", "upgrade", "repair", "archive", "restore"])
_WS = _s("Identifiant (ws-...) ou nom exact du Workspace ; vide pour create")
_WFP = {"type": "object", "description": "create : nom, domaine, objectifs, sources ; configure : config (dict) ; "
        "extend : capacite, version ; upgrade : version"}
FACTORY_TOOLS: list[ToolSpec] = [
    _spec("factory_lister", "Workspaces V1.1", "Liste les Workspaces de la Workspace Factory et les 9 workflows.",
          module="hakim_factory_tools"),
    _spec("factory_contexte", "Contexte d'un Workspace", "Composants, capacités, menus, assets et rôles de "
          "l'utilisateur pour un Workspace (contexte transmis à HakimAI).", {"workspace": _WS}, ["workspace"],
          module="hakim_factory_tools"),
    _spec("factory_verifier", "Valider ou diagnostiquer", "WF-VALIDATE (12 contrôles) ou WF-DIAGNOSE (contrôles + "
          "plan de réparation) ; lecture seule.", {"workspace": _WS, "mode": _s("validate ou diagnose",
                                                                                     enum=["validate", "diagnose"])},
          ["workspace"], module="hakim_factory_tools"),
    _spec("factory_previsualiser", "Aperçu d'un workflow", "Prépare un workflow modifiant sans rien écrire : diff, "
          "impact, rôles mobilisés, motifs de refus. Toujours avant factory_executer.",
          {"workflow": _WF, "workspace": _WS, "parametres": _WFP}, ["workflow"], module="hakim_factory_tools"),
    _spec("factory_executer", "Exécuter un workflow", "Exécute un workflow après validation de l'utilisateur, puis "
          "contrôle la conformité ; retour arrière automatique en cas d'échec.",
          {"workflow": _WF, "workspace": _WS, "parametres": _WFP,
           "revision_attendue": {"type": "integer", "description": "Révision renvoyée par factory_previsualiser"}},
          ["workflow"], write=True, module="hakim_factory_tools"),
]
TOOLS += FACTORY_TOOLS

FACTORY_INSTRUCTIONS = """

Workspace Factory (V1.1) :
- Tu pilotes les 9 workflows (créer, configurer, étendre, valider, mettre à niveau, diagnostiquer, réparer,
  archiver, restaurer) avec les outils factory_*. La Factory crée l'environnement ; l'organisation métier (agents,
  équipes, Agent Mesh) relève de l'EIA Architect, jamais de la Factory.
- Avant toute écriture : factory_previsualiser, présente l'aperçu (diff, impact, refus), puis factory_executer
  avec revision_attendue. Si l'aperçu contient des bloquants, explique-les et n'exécute pas.
- Valider et diagnostiquer sont en lecture seule (factory_verifier). Les capacités ENT_TWIN, GROWTH_STRATEGY,
  PHYSICAL_CORE et TWIN_SYNC sont réservées aux versions futures : ne les propose pas.
"""


def config(model_endpoint: str) -> AgentConfig:
    return AgentConfig(agent_id=AGENT_ID, version=1, name=NAME, model_endpoint=model_endpoint,
                       instructions=INSTRUCTIONS + EIA_INSTRUCTIONS + FACTORY_INSTRUCTIONS, tool_ids=[t.tool_id for t in TOOLS], temperature=0.1,
                       max_iterations=12)   # 12 : explorer, concevoir, vérifier, corriger, revérifier, enregistrer


def describe_action(tool_id: str, args: dict, drafts: dict | None = None) -> list[str]:
    """Lignes de la fiche de confirmation, construites par l'application (pas par le modèle)."""
    a, drafts = args or {}, drafts or {}
    lst = lambda v: ", ".join(map(str, v)) if v else "—"  # noqa: E731
    if tool_id == PLAN_TOOL:
        return describe_plan(a)
    if tool_id == "creer_agent":
        d = (drafts.get(a.get("brouillon_id")) or {}).get("draft") or {}
        return [f"Créer l'agent « {a.get('nom') or d.get('name', '?')} » (@{(a.get('nom_appel') or d.get('handle') or '?').lstrip('@')}) "
                "en brouillon", f"Rôle : {a.get('role') or d.get('persona') or '—'}",
                f"Outils : {lst(d.get('tool_ids'))}", f"Tables : {lst(d.get('knowledge_tables'))}",
                "Instructions : " + ("remplacées par celles indiquées" if a.get("instructions") else "celles proposées")]
    if tool_id == "modifier_agent":
        out = [f"Nouvelle version de l'agent « {a.get('agent')} »"]
        for k, lab in (("ajouter_outils", "Outils ajoutés"), ("retirer_outils", "Outils retirés"),
                       ("ajouter_tables", "Tables ajoutées"), ("retirer_tables", "Tables retirées")):
            if a.get(k):
                out.append(f"{lab} : {lst(a[k])}")
        for k, lab in (("instructions", "Instructions remplacées"), ("role", "Rôle"), ("accroche", "Accroche")):
            if a.get(k):
                out.append(f"{lab} : {str(a[k])[:200]}")
        return out
    if tool_id == "creer_outil":
        e = drafts.get(a.get("brouillon_id")) or {}
        d, t, base = e.get("draft") or {}, e.get("test") or {}, e.get("base")
        head = (f"Nouvelle version de l'outil « {d.get('name', '?')} » ({d.get('tool_id', '?')}), en brouillon"
                if base else f"Enregistrer l'outil « {d.get('name', '?')} » ({d.get('tool_id', '?')}) en brouillon")
        params = [f"{x.get('name')} ({x.get('type')}, {'obligatoire' if x.get('required') else 'facultatif'})"
                  for x in d.get("parameters") or []]
        out = [head, f"Type : {d.get('type', '?')}", f"Paramètres : {lst(params)}",
               f"Description : {str(d.get('description') or '—')[:240]}",
               "Test réussi : " + ("oui" if t.get("ok") else "non")]
        if t.get("nombre_cas"):
            out.append(f"Cas de test réussis : {t.get('cas_reussis')} / {t.get('nombre_cas')}")
        for i, c in enumerate(t.get("cas") or ([t] if t else []), 1):
            args_txt = ", ".join(f"{k}={v}" for k, v in (c.get("arguments") or {}).items()) or "sans argument"
            res = (f"{c.get('nombre_lignes')} ligne(s)" if c.get("ok") and "nombre_lignes" in c
                   else ("réussi" if c.get("ok") else f"échec : {str(c.get('erreur') or '')[:120]}"))
            out.append(f"Cas {i} ({args_txt}) : {res}")
        return out
    if tool_id == "tester_appel_http":
        e = drafts.get(a.get("brouillon_id")) or {}
        d = e.get("draft") or {}
        cases = [c for c in (a.get("cas_test") or []) if isinstance(c, dict)]
        if a.get("arguments"):
            cases.insert(0, a["arguments"])
        if not cases:
            cases = [{x["name"]: x.get("example") for x in d.get("parameters") or [] if x.get("example") is not None}]
        out = [f"Envoyer un appel RÉEL {d.get('method', '?')} via la connexion « {d.get('connection', '?')} »",
               f"Chemin : {d.get('path', '?')}",
               "Cet appel peut créer, modifier ou supprimer des données dans le service distant."]
        for i, c in enumerate(cases[:5], 1):
            out.append(f"Appel {i} : " + (", ".join(f"{k}={v}" for k, v in c.items()) or "sans argument"))
        if d.get("body") is not None:
            out.append("Corps : " + json.dumps(d["body"], ensure_ascii=False)[:300])
        return out
    if tool_id == "creer_equipe":
        chef = a.get("chef") or ("chef généré en brouillon" if a.get("creer_chef") else "aucun")
        return [f"Créer l'équipe « {a.get('nom')} » en brouillon", f"Membres : {lst(a.get('membres'))}",
                f"Chef : {chef}", f"Mission : {a.get('mission') or '—'}"]
    if tool_id == "modifier_equipe":
        out = [f"Modifier l'équipe « {a.get('equipe')} »"]
        for k, lab in (("ajouter_membres", "Membres ajoutés"), ("retirer_membres", "Membres retirés"),
                       ("chef", "Nouveau chef"), ("mission", "Mission"), ("responsable_humain", "Responsable humain")):
            if a.get(k):
                out.append(f"{lab} : {lst(a[k]) if isinstance(a[k], list) else a[k]}")
        return out + ["Si l'équipe est publiée et que vous n'êtes pas administrateur, elle repasse en brouillon."]
    if tool_id == "factory_executer":
        wf = str(a.get("workflow") or "?")
        params = a.get("parametres") or {}
        target = a.get("workspace") or params.get("nom") or params.get("name") or "nouveau Workspace"
        return [f"Exécuter WF-{wf.upper()} sur « {target} »",
                "Paramètres : " + (json.dumps(params, ensure_ascii=False)[:300] if params else "—"),
                f"Révision vue : {a.get('revision_attendue', '—')}",
                "Contrôle de conformité après exécution ; en cas d'échec, retour à l'état précédent "
                "(création : Workspace archivé, jamais supprimé)."]
    if tool_id == "soumettre_publication":
        return [f"Demander la publication de {a.get('type_objet')} « {a.get('objet')} »", "Rien n'est publié par HakimAI."]
    if tool_id == "archiver":
        return [f"Archiver {a.get('type_objet')} « {a.get('objet')} »",
                "L'objet n'est plus proposé aux utilisateurs ; son historique est conservé."]
    return [f"{tool_id} : {json.dumps(a, ensure_ascii=False)[:300]}"]


def navigation_targets(events) -> list[dict]:
    """Boutons de navigation proposés par ouvrir_page pendant un tour (succès uniquement, sans doublon)."""
    seen, out = set(), []
    for ev in events:
        r = ev.result if isinstance(ev.result, dict) else {}
        if ev.tool_id == "ouvrir_page" and ev.status == "succes" and r.get("navigation") and r["navigation"] not in seen:
            seen.add(r["navigation"])
            out.append({"path": r["navigation"], "title": r.get("titre", ""), "reason": r.get("raison", "")})
    return out

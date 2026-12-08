"""DENF UX07 — Agent Mesh interactif (composant web limite : zoom, deplacement, selection, filtre, detail).

Seule limite Streamlit identifiee : un SVG statique ne se zoome ni ne se selectionne. Les donnees viennent de
backend.org_chart (organisation liee au Workspace) : aucun agent code en dur ; organisation vide -> render() renvoie False.
Texte injecte uniquement via textContent ; donnees serialisees en JSON ('</' neutralise).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

LAYERS_DEFAULT = ("managers", "agents")
FRONTEND = Path(__file__).parent / "denf_mesh_frontend"   # composant bidirectionnel (meme protocole que ui/voice_call)
# UX06 : page ouverte depuis un noeud selectionne (pages existantes ; outil : pas de fiche dediee)
NODE_PAGES = {"agent": ("views/agent_catalog.py", "Catalogue d'agents"), "manager": ("views/equipes.py", "\u00c9quipes"),
              "racine": ("views/equipes.py", "\u00c9quipes")}
_component = None


def payload(org: dict, layers=LAYERS_DEFAULT) -> dict:
    from backend import org_chart as OC

    t = OC.tree(org, layers)
    nodes = []
    for k, n in t["noeuds"].items():
        d: dict = {}
        if n["type"] != "outil":
            try:
                d = OC.detail(org, k)
            except ValueError:
                d = {}
        nodes.append({"id": k, "type": n["type"], "name": n["nom"], "role": n.get("role", ""), "level": n["niveau"],
                      "mission": d.get("mission", ""), "skills": list(d.get("skills") or []),
                      "tools": list(d.get("outils") or []), "tables": list(d.get("tables") or []),
                      "team": d.get("equipe", "")})
    return {"root": t["racine"], "nodes": nodes, "edges": [list(e) for e in t["liens"]]}


_JS = r"""
(function(){
const D=__DATA__, NS='http://www.w3.org/2000/svg', INK='#20251C', HAIR='#E3E5DF';
const BAR={racine:'#76B900',manager:'#76B900',agent:'#764BA2',outil:'#20251C'};
const LAB={racine:'Manager principal',manager:'Manager',agent:'Agent',outil:'Outil'};
const W=172,H=56,GX=24,GY=66,PAD=24;
const host=document.getElementById('mesh'), side=document.getElementById('side'), q=document.getElementById('q');
function el(n,a,p){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e;}
function cut(s,n){s=String(s||'');return s.length>n?s.slice(0,n-1)+'\u2026':s;}
if(!D.nodes.length){side.textContent='Aucune organisation g\u00e9n\u00e9r\u00e9e pour ce Workspace.';return;}
const lv={};D.nodes.forEach(n=>{(lv[n.level]=lv[n.level]||[]).push(n);});
const keys=Object.keys(lv).map(Number).sort((a,b)=>a-b);
const width=PAD*2+Math.max.apply(null,keys.map(k=>lv[k].length))*(W+GX)-GX, height=PAD*2+keys.length*(H+GY)-GY;
const pos={};
keys.forEach((k,i)=>{const row=lv[k],span=row.length*(W+GX)-GX,x0=(width-span)/2;
  row.forEach((n,j)=>{pos[n.id]={x:x0+j*(W+GX),y:PAD+i*(H+GY)};});});
const svg=el('svg',{width:'100%',height:'100%',role:'group','aria-label':'Agent Mesh'},host);
const vp=el('g',{},svg);
const edges=D.edges.map(e=>{const a=pos[e[0]],b=pos[e[1]];if(!a||!b)return null;
  const x1=a.x+W/2,y1=a.y+H,x2=b.x+W/2,y2=b.y,m=(y1+y2)/2;
  return {e:e,p:el('path',{d:'M'+x1+' '+y1+' V'+m+' H'+x2+' V'+y2,fill:'none',stroke:INK,'stroke-width':1.2,opacity:.55},vp)};}).filter(Boolean);
const nodeEls={};
D.nodes.forEach(n=>{const p=pos[n.id];
  const g=el('g',{transform:'translate('+p.x+','+p.y+')',tabindex:0,role:'button','aria-label':LAB[n.type]+' '+n.name,style:'cursor:pointer'},vp);
  const box=el('rect',{width:W,height:H,rx:10,fill:'#FFFFFF',stroke:HAIR,'stroke-width':1},g);
  el('rect',{width:W,height:3,rx:1.5,fill:BAR[n.type]||INK},g);
  const t1=el('text',{x:14,y:23,'font-size':13,'font-weight':600,fill:INK},g);t1.textContent=cut(n.name,22);
  const t2=el('text',{x:14,y:41,'font-size':11,fill:INK},g);t2.textContent=cut(n.role||LAB[n.type],26);
  g.addEventListener('click',()=>pick(n.id,true));
  g.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();pick(n.id,true);}});
  nodeEls[n.id]={g:g,box:box};});
let sel=null;
function row(label,val){const d=document.createElement('div');d.className='r';const b=document.createElement('b');b.textContent=label;
  const s=document.createElement('span');s.textContent=val&&val.length?(Array.isArray(val)?val.join(', '):val):'\u2014';d.appendChild(b);d.appendChild(s);side.appendChild(d);}
function pick(id,user){sel=id;const n=D.nodes.filter(x=>x.id===id)[0];
  Object.keys(nodeEls).forEach(k=>{nodeEls[k].box.setAttribute('stroke',k===id?INK:HAIR);nodeEls[k].box.setAttribute('stroke-width',k===id?2.5:1);});
  edges.forEach(x=>{const on=x.e[0]===id||x.e[1]===id;x.p.setAttribute('stroke-width',on?2.5:1);x.p.setAttribute('opacity',on?1:.35);});
  side.textContent='';const h=document.createElement('div');h.className='t';h.textContent=n.name;side.appendChild(h);
  row('Type',LAB[n.type]);row('R\u00f4le',n.role);row('\u00c9quipe',n.team);row('Mission',n.mission);
  row('Skills',n.skills);row('Outils',n.tools);row('Tables',n.tables);
  if(user&&typeof window!=='undefined'&&window.__dnPick)window.__dnPick(id);}
let k=1,tx=0,ty=0;
function apply(){vp.setAttribute('transform','translate('+tx+','+ty+') scale('+k+')');}
function fit(){const r=host.getBoundingClientRect?host.getBoundingClientRect():{width:width,height:height};
  k=Math.min(1,(r.width||width)/width,(r.height||height)/height);tx=((r.width||width)-width*k)/2;ty=8;apply();}
fit();
host.addEventListener('wheel',ev=>{ev.preventDefault();const f=ev.deltaY<0?1.1:0.9;k=Math.max(.3,Math.min(3,k*f));apply();});
let drag=null;
host.addEventListener('pointerdown',ev=>{drag={x:ev.clientX-tx,y:ev.clientY-ty};});
host.addEventListener('pointermove',ev=>{if(drag){tx=ev.clientX-drag.x;ty=ev.clientY-drag.y;apply();}});
['pointerup','pointerleave'].forEach(n=>host.addEventListener(n,()=>{drag=null;}));
document.getElementById('zi').addEventListener('click',()=>{k=Math.min(3,k*1.2);apply();});
document.getElementById('zo').addEventListener('click',()=>{k=Math.max(.3,k/1.2);apply();});
document.getElementById('zr').addEventListener('click',fit);
q.addEventListener('input',()=>{const v=q.value.trim().toLowerCase();
  D.nodes.forEach(n=>{const hit=!v||(n.name+' '+n.role).toLowerCase().indexOf(v)>=0;nodeEls[n.id].g.setAttribute('opacity',hit?1:.25);});});
pick(D.root);
})();
"""

_CSS = """*{box-sizing:border-box}body{margin:0;font-family:Inter,sans-serif;color:#20251C;background:#FFFFFF;font-size:13px}
.w{display:flex;height:__H__px;border:1px solid #E3E5DF;border-top:3px solid #764BA2;border-radius:12px;overflow:hidden}
.m{flex:1;position:relative;min-width:0}#mesh{position:absolute;inset:0;touch-action:none;cursor:grab}
.tb{position:absolute;top:8px;left:8px;z-index:2;display:flex;gap:6px;align-items:center}
.tb button,.tb input{font:inherit;color:#20251C;background:#FFFFFF;border:1px solid #E3E5DF;border-radius:8px;padding:4px 10px}
.tb button:focus-visible,.tb input:focus-visible{outline:2px solid #20251C}
#side{width:250px;border-left:1px solid #E3E5DF;padding:12px;overflow:auto}
.t{font-size:15px;font-weight:600;margin-bottom:8px}.r{margin:6px 0}.r b{display:block;font-size:11px;font-weight:600}
"""
_BODY = """<div class="w"><div class="m"><div class="tb"><button id="zi" aria-label="Zoom avant">+</button>
<button id="zo" aria-label="Zoom arri\u00e8re">\u2212</button><button id="zr">Ajuster</button>
<input id="q" placeholder="Filtrer" aria-label="Filtrer les agents"></div><div id="mesh"></div></div>
<div id="side" aria-live="polite"></div></div>"""


def parts(data: dict, height: int = 520) -> tuple[str, str, str]:
    """(css, balisage statique, js avec donnees JSON) : source unique du document autonome et du composant."""
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return _CSS.replace("__H__", str(int(height) - 8)), _BODY, _JS.replace("__DATA__", blob)


def html_doc(data: dict, height: int = 520) -> str:
    css, body, js = parts(data, height)
    return ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><style>' + css + "</style></head><body>"
            + body + "<script>" + js + "</script></body></html>")


def _get():
    global _component
    if _component is None:
        import streamlit.components.v1 as components
        _component = components.declare_component("denf_mesh", path=str(FRONTEND))
    return _component


def select(org: dict | None, layers=LAYERS_DEFAULT, height: int = 520, key: str = "dn_mesh"):
    """Affiche le mesh ; renvoie (donnees, id du noeud clique ou None). (None, None) si organisation absente."""
    if not org:
        return None, None
    try:
        data = payload(org, layers)
    except ValueError:
        return None, None
    css, body, js = parts(data, height)
    sig = hashlib.sha1(js.encode("utf-8")).hexdigest()[:16]   # meme signature : pas de redessin (zoom conserve)
    sel = _get()(css=css, body=body, js=js, sig=sig, height=height, key=key, default=None)
    return data, (sel if any(n["id"] == sel for n in data["nodes"]) else None)


def render(org: dict | None, layers=LAYERS_DEFAULT, height: int = 520) -> bool:
    """Compatibilite : affiche le mesh ; False si l'organisation est absente."""
    data, _ = select(org, layers, height)
    return data is not None

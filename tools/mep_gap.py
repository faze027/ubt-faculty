"""Per-room MEP provision vs ubt/services.py (prints a gap table)."""
import json, sys, collections
sys.path.insert(0, ".")
from ubt import services as SV
from ubt.agents.common import room_poly
E = json.load(open("out/model.json"))["elements"]
rooms = [e for e in E if e["type"] == "room"]
by = collections.defaultdict(lambda: collections.Counter())
seats = collections.Counter(); desks = collections.Counter()
for e in E:
    r = e["meta"].get("room")
    if not r: continue
    t = e["type"] + (":" + e["system"] if e.get("system") else "")
    by[r][t] += 1
    if e["type"] == "furniture":
        seats[r] += e["meta"].get("seats", 0) or 0
        if e["meta"]["kind"] in ("office desk",): desks[r] += 1
rows = []
for rm in rooms:
    p = room_poly(rm)
    n = SV.need(rm, seats[rm["id"]], desks[rm["id"]], p.length * 0.6)
    c = by[rm["id"]]
    have = dict(diff=c["diffuser:SA"], gr=c["grille:EA"], li=c["light:LTG"], rad=c["radiator:LTHW"], det=c["detector"])
    rows.append((rm["meta"]["name"][:26], n["type"], n["occ"], f'{have["diff"]}/{n["diffusers"]}', f'{have["gr"]}/{n["grilles"]}',
                 f'{have["li"]}/{n["lights"]}', f'{have["rad"]}/{n["radiators"]}', have["det"], n["sockets"], n["aps"]))
print("room | type | occ | SA diff have/need | EA grille | lights | radiators | det | sockets need | APs need")
for r in rows: print(" | ".join(map(str, r)))

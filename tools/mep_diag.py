import csv, json, sys, glob
sys.path.insert(0, ".")
from collections import defaultdict
from ubt.model import Model
from ubt.agents.room_services import room_need
d = json.load(open("out/model.json")); E = {e["id"]: e for e in d["elements"]}
class Mm: pass
m = Mm(); m.els = E
last = sorted(glob.glob("out/issues_round*.csv"))[-1]
per = defaultdict(lambda: defaultdict(list))
for e in E.values():
    if e["meta"].get("room"): per[e["meta"]["room"]][e["type"]].append(e)
for it in csv.DictReader(open(last, encoding="utf-8")):
    a = E.get(it["a"]); b = E.get(it["b"])
    if it["rule"] == "R25":
        n = room_need(m, a); p = per[a["id"]]
        sa = len([x for x in p["diffuser"] if x.get("system") == "SA"])
        print("R25", it["owner"], a["meta"]["name"], a["level"], f'SA {sa}/{n["diffusers"]} EA {len(p["grille"])}/{n["grilles"]} rad {len(p["radiator"])}/{n["radiators"]} lt {len(p["light"])}/{n["lights"]} ap {len(p["ap"])}/{n["aps"]} exit {len(p["exit sign"])}/{int(n["exit_sign"])} sk {len(p["socket"])+len(p["floorbox"])}/{n["sockets"]} wat {len(p["fixture"])}/{n["water"]}')
    else:
        print(it["rule"], it["owner"], a and (a["type"], a["meta"].get("kind"), E[a["meta"]["room"]]["meta"]["name"] if a["meta"].get("room") else ""), b and (b["type"], b["meta"].get("kind"), b["owner"]))

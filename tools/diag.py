import json, sys, csv
from collections import Counter
sys.path.insert(0, ".")
m = {e["id"]: e for e in json.load(open("out/model.json"))["elements"]}
rows = list(csv.DictReader(open(sys.argv[1])))
rules = sys.argv[2].split(",") if len(sys.argv) > 2 else None
n = int(sys.argv[3]) if len(sys.argv) > 3 else 6
seen = Counter()
for r in rows:
    if rules and r["rule"] not in rules: continue
    seen[r["rule"]] += 1
    if seen[r["rule"]] > n: continue
    a, b = m.get(r["a"]), m.get(r["b"])
    def d(e):
        if not e: return "-"
        return f'{e["id"]} {e["type"]} {e["zone"]}/{e["level"]} {e["system"]} {e["axis"]} {e["meta"].get("role")} bb={e["bb"]} blk={e["meta"].get("blocked")} host={e["meta"].get("host")}'
    print(r["rule"], r["owner"], r.get("escalated"), "\n   A:", d(a), "\n   B:", d(b))

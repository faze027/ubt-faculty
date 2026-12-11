"""Run the six agents on one shared model: tiered draft, then check -> route -> fix rounds until 0 open."""
import csv, json, sys, time
from collections import Counter, defaultdict
from ubt import brief as B
from ubt.model import Model
from ubt.checker import Checker
from ubt.agents import arch1, arch2, struct1, struct2, mep1, mep2
from ubt.agents.common import snap_to_ceilings
from ubt.agents.room_services import snap_terminals

AG = {"ARCH1": arch1, "ARCH2": arch2, "STRUCT1": struct1, "STRUCT2": struct2, "MEP1": mep1, "MEP2": mep2}
FIX_ORDER = ["ARCH1", "ARCH2", "MEP1", "MEP2", "STRUCT1", "STRUCT2"]
OUT = "out"


def main(max_rounds=15):
    m = Model()
    t = time.time()
    # ---- tiered drafting (the Notion method: frame first, fit-out, services, reactive structure last)
    struct1.draft(m); arch1.draft(m)              # tier 1
    arch2.draft(m); mep1.draft(m); mep2.draft(m)  # tier 2
    snap_to_ceilings(m, "MEP1"); snap_to_ceilings(m, "MEP2")
    struct2.draft(m)                              # tier 3
    print("draft", m.count_by_owner(), f"{time.time()-t:.1f}s")
    history = []
    for rnd in range(max_rounds + 1):
        print("terminals snapped flush:", snap_terminals(m)) if rnd == 0 else snap_terminals(m)
        issues = Checker(m).run()
        by_rule = Counter(i["rule"] for i in issues)
        by_owner = Counter(i["owner"] for i in issues)
        history.append(dict(round=rnd, open=len(issues), by_rule=dict(by_rule), by_owner=dict(by_owner),
                            counts=m.count_by_owner()))
        with open(f"{OUT}/issues_round{rnd:02d}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id", "rule", "desc", "owner", "level", "a", "b", "loc", "escalated"],
                               extrasaction="ignore")
            w.writeheader()
            w.writerows(issues)
        if rnd == 0:
            json.dump(issues, open(f"{OUT}/issues_round00.json", "w"))
            m.save(f"{OUT}/model_round00.json")
        print(f"round {rnd}: {len(issues)} open  {dict(by_rule)}  {dict(by_owner)}", flush=True)
        if not issues:
            break
        grouped = defaultdict(list)
        for i in issues:
            grouped[i["owner"]].append(i)
        for ag in FIX_ORDER:
            if grouped.get(ag):
                AG[ag].fix(m, grouped[ag])
            if ag == "ARCH2":
                snap_to_ceilings(m, "MEP1"); snap_to_ceilings(m, "MEP2")
        # STRUCT2 always follows the services that moved, even without its own issues
        if not grouped.get("STRUCT2"):
            struct2.fix(m, [])
    snap_terminals(m)                              # final state: every fitting in its ceiling / on its soffit
    m.save(f"{OUT}/model.json")
    json.dump(history, open(f"{OUT}/history.json", "w"), indent=1)
    print("final", m.count_by_owner(), sum(m.count_by_owner().values()), f"{time.time()-t:.1f}s")


if __name__ == "__main__":
    main()

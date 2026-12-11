"""STRUCT 2 - the reactive structure agent: slab openings at shafts, sleeves where services cross
fire walls / slabs / beams, hangers for every horizontal service. Runs last; follows everyone else."""
import numpy as np
from .. import brief as B
from ..model import lvl_z, overlap, overlap_matrix, arr, SERVICES

OWNER = "STRUCT2"
ROD = 0.03


def _soffit_above(m, e, pos):
    """Underside of whatever is above a point: beam soffit if a beam is there, else slab soffit."""
    z1 = (lvl_z(e["level"])[1] if e["level"] in B.LEVEL else B.AMPH_ROOF) - B.SLAB_T
    for b in m.els.values():
        if b["type"] == "beam" and b["zone"] == e["zone"] and (b["level"] == e["level"] or e["zone"] == "A"):
            if b["bb"][0] <= pos[0] <= b["bb"][3] and b["bb"][1] <= pos[1] <= b["bb"][4] and b["bb"][2] >= e["bb"][5] - 1e-6:
                z1 = min(z1, b["bb"][2])
    return z1


def hangers_for(m, e, smart=True):
    """Supports along a horizontal service at <= max spacing. Smart mode slides each rod
    (up to +-0.6 m) so it does not drop through another service."""
    for h in [h for h in m.els.values() if h["type"] == "hanger" and h["meta"].get("host") == e["id"]]:
        m.remove(h["id"])
    ax = 0 if e["axis"] == "x" else 1
    li = 1 - ax
    a0, a1 = e["bb"][ax], e["bb"][3 + ax]
    L = a1 - a0
    smax = B.SUPPORT_MAX[e["type"]]
    n = max(1, int(np.ceil((L - 0.4) / smax)) + 1) if L > 0.8 else 1
    lat = (e["bb"][li] + e["bb"][3 + li]) / 2
    others = [o for o in m.els.values() if o["type"] in SERVICES and o["zone"] == e["zone"] and
              o["id"] != e["id"] and o["level"] in (e["level"], "RISER")]
    O = arr(others)
    if L <= 0.8:
        cands = [(a0 + a1) / 2]
    else:
        cands = list(np.arange(a0 + 0.1, a1 - 0.1 + 1e-9, 0.05))
    def free(q):
        if not smart or not len(O):
            return True
        return not overlap_matrix(np.array([_rod_bb(m, e, ax, li, q, lat)]), O).any()
    if not smart:
        pos = [a0 + 0.2 + (L - 0.4) * (i / (n - 1) if n > 1 else 0.5) for i in range(n)] if L > 0.8 else cands
    else:
        ok = [q for q in cands if free(q)]
        pos, last = [], a0 - smax / 2      # first support within smax/2 of the end
        while True:
            if a1 - last <= smax / 2 + 1e-9 and pos:
                break
            reach = [q for q in ok if last < q <= last + smax + 1e-9]
            if reach:
                q = max(reach)
            else:                           # nothing free in reach: accept a blocked spot (checker will say)
                q = min(last + smax, a1 - 0.1) if L > 0.8 else cands[0]
            if pos and q <= pos[-1] + 1e-9:
                break
            pos.append(q)
            last = q
    made = 0
    for q in pos:
        rod = _rod_bb(m, e, ax, li, q, lat)
        kind = "threaded rod M10"
        if smart and len(O):
            hit = overlap_matrix(np.array([rod]), O)[0]
            if hit.any():
                # stacked support: clip to a shared bracket on the service directly above
                rod[5] = float(O[hit][:, 2].min())
                kind = "stacked bracket off service above"
        if rod[5] - rod[2] < 0.005:
            rod[5] = rod[2] + 0.01
        m.add(OWNER, "hanger", e["zone"], e["level"], rod, host=e["id"], kind=kind)
        made += 1
    return made


def _rod_bb(m, e, ax, li, pos, lat):
    pt = [0, 0]
    pt[ax], pt[li] = pos, lat
    top = _soffit_above(m, e, pt)
    bb = [0, 0, e["bb"][5], 0, 0, top]
    bb[ax], bb[3 + ax] = pos - ROD / 2, pos + ROD / 2
    bb[li], bb[3 + li] = lat - ROD / 2, lat + ROD / 2
    return bb


def web_openings_for(m, e):
    for o in [o for o in m.els.values() if o["type"] == "opening" and o["meta"].get("svc") == e["id"]
              and o["meta"].get("auto")]:
        m.remove(o["id"])
    if not e["meta"].get("through_beams"):
        return 0
    n = 0
    for b in list(m.els.values()):
        if b["type"] == "beam" and b["zone"] == e["zone"] and overlap(e["bb"], b["bb"]):
            bb = [max(e["bb"][i], b["bb"][i]) for i in range(3)] + [min(e["bb"][i], b["bb"][i]) for i in range(3, 6)]
            bb = [bb[0] - 0.05, bb[1] - 0.05, bb[2] - 0.05, bb[3] + 0.05, bb[4] + 0.05, bb[5] + 0.05]
            m.add(OWNER, "opening", e["zone"], e["level"], bb, host=b["id"], svc=e["id"], auto=True,
                  kind="beam web opening (engineer to confirm)")
            n += 1
    return n


def sleeves_for(m, e):
    for s in [s for s in m.els.values() if s["type"] == "sleeve" and s["meta"].get("host") == e["id"]]:
        m.remove(s["id"])
    n = 0
    for w in list(m.els.values()):
        if w["type"] == "wall" and w["meta"].get("fire") and w["zone"] == e["zone"] and w["level"] == e["level"]:
            if overlap(e["bb"], w["bb"]):
                bb = [max(e["bb"][i], w["bb"][i]) for i in range(3)] + [min(e["bb"][i], w["bb"][i]) for i in range(3, 6)]
                bb = [bb[0] - 0.05, bb[1] - 0.05, bb[2] - 0.05, bb[3] + 0.05, bb[4] + 0.05, bb[5] + 0.05]
                m.add(OWNER, "sleeve", e["zone"], e["level"], bb, host=e["id"], wall=w["id"], kind="fire-rated sleeve")
                n += 1
    return n


def draft(m):
    # slab openings at every shaft, every slab [one per shaft per floor]
    for zone, sh in list(B.SHAFT.items()) + [("C", B.ELEC_C)]:
        for lv in ("B", "G", "L1", "L2"):
            z1 = lvl_z(lv)[1]
            m.add(OWNER, "opening", zone, lv, [sh[0], sh[1], z1 - B.SLAB_T - 0.01, sh[2], sh[3], z1 + 0.01],
                  kind="slab opening", shaft=True)
    # sleeves for drainage stacks through slabs
    stacks = [e for e in m.els.values() if e["type"] == "pipe" and e["system"] == "DR"]
    for s in stacks:
        for lv in ("B", "G", "L1", "L2"):
            z1 = lvl_z(lv)[1]
            if s["bb"][2] < z1 - B.SLAB_T and s["bb"][5] > z1:
                m.add(OWNER, "sleeve", s["zone"], lv, [s["bb"][0] - 0.03, s["bb"][1] - 0.03, z1 - B.SLAB_T - 0.01,
                                                         s["bb"][3] + 0.03, s["bb"][4] + 0.03, z1 + 0.01],
                      host=s["id"], kind="slab sleeve + fire collar")
    # naive draft: hangers at fixed spacing (no look at other trades); sleeves where crossings are now
    for e in list(m.els.values()):
        if e["type"] in SERVICES and e["axis"] in ("x", "y"):
            hangers_for(m, e, smart=False)
            sleeves_for(m, e)


def fix(m, issues):
    done = 0
    redo = set()
    for it in issues:
        r = it["rule"]
        if r in ("R13", "R16"):
            redo.add(it["a"])
        elif r == "R14":
            h = m.els.get(it["a"])
            if h:
                redo.add(h["meta"]["host"])
        elif r == "R15":
            e = m.els.get(it["a"])
            lv = it["level"]
            z1 = lvl_z(lv)[1]
            m.add(OWNER, "sleeve", e["zone"], lv, [e["bb"][0] - 0.03, e["bb"][1] - 0.03, z1 - B.SLAB_T - 0.01,
                                                   e["bb"][3] + 0.03, e["bb"][4] + 0.03, z1 + 0.01],
                  host=e["id"], kind="slab sleeve")
            done += 1
        elif it.get("escalated") and it.get("beam"):
            # last resort: a web opening in the beam for a duct that cannot pass under it
            svc, beam = m.els.get(it["svc"]), m.els.get(it["beam"])
            if svc and beam:
                bb = [max(svc["bb"][i], beam["bb"][i]) for i in range(3)] + [min(svc["bb"][i], beam["bb"][i]) for i in range(3, 6)]
                bb = [bb[0] - 0.05, bb[1] - 0.05, bb[2] - 0.05, bb[3] + 0.05, bb[4] + 0.05, bb[5] + 0.05]
                m.add(OWNER, "opening", svc["zone"], svc["level"], bb, host=beam["id"], svc=svc["id"],
                      kind="beam web opening / core-drill (engineer to confirm)")
                svc["meta"].pop("blocked", None)
                done += 1
    # every service that moved this round is re-supported and re-sleeved
    for e in list(m.els.values()):
        if e["type"] in SERVICES and e["meta"].pop("moved", False):
            redo.add(e["id"])
    for eid in redo:
        e = m.els.get(eid)
        if e and e["axis"] in ("x", "y"):
            web_openings_for(m, e)
            hangers_for(m, e, smart=True)
            sleeves_for(m, e)
            done += 1
    # housekeeping: supports / sleeves whose host is gone
    for x in list(m.els.values()):
        if (x["type"] in ("hanger", "sleeve") and x["meta"].get("host") and x["meta"]["host"] not in m.els) or \
           (x["type"] == "opening" and x["meta"].get("svc") and x["meta"]["svc"] not in m.els):
            m.remove(x["id"])
    return done

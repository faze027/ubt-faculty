"""The checker: 23 deterministic rules on the 3D model. It never fixes anything - it finds where the
agents disagree and routes each issue to the agent that owns the element that has to change."""
import math
from collections import defaultdict
import numpy as np
from shapely.geometry import Polygon, box

from . import brief as B
from .model import SERVICES, STRUCT, overlap, overlap_matrix, arr, lvl_z

RULES = {
    "R01": "Duct clashes with structure", "R02": "Pipe clashes with structure",
    "R03": "Cable tray clashes with structure", "R04": "Duct x duct", "R05": "Duct x pipe",
    "R06": "Duct x cable tray", "R07": "Pipe x pipe", "R08": "Pipe x cable tray", "R09": "Tray x tray",
    "R10": "Service below ceiling", "R11": "Less than 25 mm between services",
    "R12": "No 150 mm access above cable tray", "R13": "Support spacing exceeded / support detached",
    "R14": "Hanger rod drops through another service", "R15": "Slab penetration without opening/sleeve",
    "R16": "Fire wall penetration without sleeve", "R17": "Sprinkler coverage short",
    "R18": "Smoke detector < 1.0 m from supply diffuser", "R19": "Lighting short of 1 fitting / 9 m2",
    "R20": "No occupancy/CO2 sensor in teaching/office/WC room", "R21": "Foreign service in stair/lift",
    "R22": "Upper floors not served by a passenger lift", "R23": "Furniture blocks a door swing", "R24": "Ceiling terminals overlap (two items on one tile)",
    "R25": "Room short of its services brief (air / heat / light / detection / Wi-Fi / power / exit / water)",
}
PAIR_RULE = {("duct", "duct"): "R04", ("duct", "pipe"): "R05", ("duct", "tray"): "R06",
             ("pipe", "pipe"): "R07", ("pipe", "tray"): "R08", ("tray", "tray"): "R09"}
STRUCT_RULE = {"duct": "R01", "pipe": "R02", "tray": "R03"}
OCC_REQUIRED = {"lecture", "office", "wc", "studio", "lab", "computer", "library"}


def rank(e):
    """Lower = more rigid. The more flexible element of a clashing pair is the one that moves."""
    if e["type"] in STRUCT:
        return -1
    if e["axis"] == "z":
        return 0.5
    t, s, role = e["type"], e["system"], e["meta"].get("role")
    if t == "duct":
        return {"main": 2, "branch": 3, "run": 4}.get(role, 3)
    if t == "pipe":
        if s == "DR":
            return 1
        if s == "LTHW":
            return 4.5 if role == "main" else 6.5
        if s in ("CW", "HW"):
            return 6 if role == "main" else 6.5
        if s == "SPR":
            return 7 if role == "main" else 8
    if t == "tray":
        return 5
    return 9


def _related(a, b):
    pa, pb = a["meta"].get("parent"), b["meta"].get("parent")
    if pa == b["id"] or pb == a["id"]:
        return True
    if pa and pa == pb and a["meta"].get("role") == b["meta"].get("role") == "branch" and a["axis"] == b["axis"]:
        return True                       # two branches teeing off the main at the same point
    if a["axis"] == "z" and b["axis"] == "z":
        return True
    for x, y in ((a, b), (b, a)):        # shaft connection stubs touch their riser
        if x["axis"] == "z" and y["meta"].get("role") == "branch" and not y["meta"].get("room"):
            return True
    return False


def _loc(e, bb=None):
    bb = bb or e["bb"]
    u, v, z = (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2, (bb[2] + bb[5]) / 2
    x, y = B.to_global(e["zone"], u, v)
    return [round(x, 2), round(y, 2), round(z, 2)]


class Checker:
    def __init__(self, m):
        self.m = m
        self.issues = []

    def add(self, rule, a, b, owner, level, loc, **kw):
        self.issues.append(dict(id=f"I{len(self.issues)+1:04d}", rule=rule, a=a, b=b, owner=owner,
                                level=level, loc=loc, desc=RULES[rule], **kw))

    def run(self):
        m = self.m
        els = list(m.els.values())
        by = defaultdict(list)
        for e in els:
            by[e["type"]].append(e)
        svc = [e for e in els if e["type"] in SERVICES]
        openings = [o for o in by["opening"] if o["meta"].get("host")]
        beam_ok = {(o["meta"]["svc"], o["meta"]["host"]) for o in openings if o["meta"].get("svc")}
        ceilings = by["ceiling"]
        ceil_poly = {c["id"]: Polygon(c["meta"]["pts"]) for c in ceilings}

        # -------- R01-R09, R11, R12: geometry clashes, per zone --------
        for zone in B.ZONES:
            S = [e for e in svc if e["zone"] == zone]
            T = [e for e in els if e["zone"] == zone and e["type"] in STRUCT]
            if not S:
                continue
            SA, TA = arr(S), arr(T)
            hard = overlap_matrix(SA, TA)
            for i, j in zip(*np.nonzero(hard)):
                s, t = S[i], T[j]
                if (s["id"], t["id"]) in beam_ok:
                    continue
                if s["axis"] == "z" and t["type"] == "beam":
                    continue          # risers live in shafts; slab/beam openings are R15
                bb = [max(s["bb"][k], t["bb"][k]) for k in range(3)] + [min(s["bb"][k], t["bb"][k]) for k in range(3, 6)]
                self._service_issue(STRUCT_RULE[s["type"]], s, t, bb, ceilings, ceil_poly, struct=True)
            hard = np.triu(overlap_matrix(SA, SA), 1)
            near = np.triu(overlap_matrix(SA, SA, B.CLEAR), 1) & ~hard
            for mat, kind in ((hard, "hard"), (near, "clear")):
                for i, j in zip(*np.nonzero(mat)):
                    a, b = S[i], S[j]
                    if _related(a, b):
                        continue
                    key = tuple(sorted((a["type"], b["type"])))
                    rule = PAIR_RULE[key] if kind == "hard" else "R11"
                    mover, other = (a, b) if rank(a) > rank(b) else (b, a)
                    bb = [max(a["bb"][k], b["bb"][k]) for k in range(3)] + [min(a["bb"][k], b["bb"][k]) for k in range(3, 6)]
                    self._service_issue(rule, mover, other, bb, ceilings, ceil_poly)
            # tray access zone
            for i, a in enumerate(S):
                if a["type"] != "tray" or a["axis"] == "z":
                    continue
                acc = list(a["bb"])
                acc[2], acc[5] = a["bb"][5], a["bb"][5] + B.TRAY_ACCESS
                for b in S:
                    if b["id"] != a["id"] and not _related(a, b) and overlap(acc, b["bb"]) and not overlap(a["bb"], b["bb"], B.CLEAR):
                        mover = a if rank(a) >= rank(b) else b
                        self.add("R12", mover["id"], (b if mover is a else a)["id"], mover["owner"], a["level"], _loc(a))

        # -------- R10: services below ceilings --------
        for s in svc:
            if s["axis"] == "z":
                continue
            fp = box(s["bb"][0], s["bb"][1], s["bb"][3], s["bb"][4])
            for c in ceilings:
                if c["zone"] != s["zone"] or c["level"] != s["level"]:
                    continue
                if s["bb"][2] < c["bb"][5] + 0.05 - 1e-6 and s["bb"][5] > c["bb"][2] - 1.0:
                    p = ceil_poly[c["id"]]
                    if p.intersects(fp) and p.intersection(fp).area > 1e-4:
                        self._service_issue("R10", s, c, s["bb"], ceilings, ceil_poly)
                        break

        # -------- R13 / R14: supports --------
        hang = defaultdict(list)
        for h in by["hanger"]:
            hang[h["meta"]["host"]].append(h)
        for s in svc:
            if s["axis"] not in ("x", "y"):
                continue
            ax = 0 if s["axis"] == "x" else 1
            li = 1 - ax
            a0, a1 = s["bb"][ax], s["bb"][3 + ax]
            smax = B.SUPPORT_MAX[s["type"]]
            pos = []
            for h in hang.get(s["id"], []):
                hc = (h["bb"][li] + h["bb"][3 + li]) / 2
                hp = (h["bb"][ax] + h["bb"][3 + ax]) / 2
                if abs(h["bb"][2] - s["bb"][5]) < 0.01 and s["bb"][li] - 1e-3 <= hc <= s["bb"][3 + li] + 1e-3 and a0 - 1e-3 <= hp <= a1 + 1e-3:
                    pos.append(hp)
            pos.sort()
            ok = bool(pos)
            if ok:
                gaps = [pos[0] - a0, a1 - pos[-1]] + [q - p for p, q in zip(pos, pos[1:])]
                ok = max(gaps[2:] or [0]) <= smax + 1e-6 and max(gaps[:2]) <= smax / 2 + 0.05
            if not ok:
                self.add("R13", s["id"], None, "STRUCT2", s["level"], _loc(s))
        SA = arr(svc)
        H = by["hanger"]
        if H:
            mat = overlap_matrix(arr(H), SA)
            for i, j in zip(*np.nonzero(mat)):
                h, s = H[i], svc[j]
                if s["id"] == h["meta"]["host"] or s["zone"] != h["zone"] or _related(m.els.get(h["meta"]["host"], s), s):
                    continue
                self.add("R14", h["id"], s["id"], "STRUCT2", h["level"], _loc(h))

        # -------- R15: slab penetrations --------
        pen = [o for o in by["opening"] + by["sleeve"]]
        for s in svc:
            if s["axis"] != "z":
                continue
            for lv in ("B", "G", "L1", "L2"):
                z1 = lvl_z(lv)[1]
                if s["bb"][2] < z1 - B.SLAB_T and s["bb"][5] > z1:
                    cover = any(o["zone"] == s["zone"] and o["bb"][0] <= s["bb"][0] + 1e-3 and o["bb"][1] <= s["bb"][1] + 1e-3
                                and o["bb"][3] >= s["bb"][3] - 1e-3 and o["bb"][4] >= s["bb"][4] - 1e-3
                                and o["bb"][2] <= z1 - B.SLAB_T + 0.005 and o["bb"][5] >= z1 - 0.005 for o in pen)
                    if not cover:
                        self.add("R15", s["id"], None, "STRUCT2", lv, _loc(s, [s["bb"][0], s["bb"][1], z1, s["bb"][3], s["bb"][4], z1]))

        # -------- R16: fire walls --------
        fire = [w for w in by["wall"] if w["meta"].get("fire")]
        sleeves = defaultdict(list)
        for sv in by["sleeve"]:
            sleeves[sv["meta"].get("host")].append(sv)
        for s in svc:
            if s["axis"] == "z":
                continue
            for w in fire:
                if w["zone"] != s["zone"] or w["level"] != s["level"] or not overlap(s["bb"], w["bb"]):
                    continue
                ib = [max(s["bb"][k], w["bb"][k]) for k in range(3)] + [min(s["bb"][k], w["bb"][k]) for k in range(3, 6)]
                ok = any(all(sv["bb"][k] <= ib[k] + 1e-3 for k in range(3)) and all(sv["bb"][k] >= ib[k] - 1e-3 for k in range(3, 6))
                         for sv in sleeves.get(s["id"], []))
                if not ok:
                    self.add("R16", s["id"], w["id"], "STRUCT2", s["level"], _loc(s, ib))

        # -------- room rules --------
        per_room = defaultdict(lambda: defaultdict(list))
        for e in els:
            r = e["meta"].get("room")
            if r:
                per_room[r][e["type"]].append(e)
        for e in els:
            for rid_ in e["meta"].get("serves", []):
                per_room[rid_][e["type"]].append(e)
        for r in by["room"]:
            t, area, rid = r["meta"]["rtype"], r["meta"]["area"], r["id"]
            if (r["level"] == "B" and t != "stair") or t == "amph":
                if len(per_room[rid]["sprinkler"]) < math.ceil(area / B.SPRINKLER_AREA):
                    self.add("R17", rid, None, "MEP1", r["level"], _loc(r))
            for d in per_room[rid]["detector"]:
                dc = ((d["bb"][0] + d["bb"][3]) / 2, (d["bb"][1] + d["bb"][4]) / 2)
                for f in per_room[rid]["diffuser"]:
                    fc = ((f["bb"][0] + f["bb"][3]) / 2, (f["bb"][1] + f["bb"][4]) / 2)
                    if math.dist(dc, fc) < 1.0:
                        self.add("R18", d["id"], f["id"], "MEP2", r["level"], _loc(d))
                        break
            if len(per_room[rid]["light"]) < math.ceil(area / B.LIGHT_AREA):
                self.add("R19", rid, None, "MEP2", r["level"], _loc(r))
            if t in OCC_REQUIRED and not per_room[rid]["sensor"]:
                self.add("R20", rid, None, "MEP2", r["level"], _loc(r))
        # -------- R24 ceiling terminals on top of each other / R25 room services brief --------
        from . import services as SV
        from .agents.room_services import room_need, CEIL_T
        for r in by["room"]:
            rid = r["id"]
            ct = [e for k in CEIL_T for e in per_room[rid][k] if e["type"] != "sprinkler"]
            for i, a_ in enumerate(ct):
                for b_ in ct[i + 1:]:
                    if (a_["bb"][0] < b_["bb"][3] - 0.01 and b_["bb"][0] < a_["bb"][3] - 0.01 and a_["bb"][1] < b_["bb"][4] - 0.01
                            and b_["bb"][1] < a_["bb"][4] - 0.01 and abs(a_["bb"][5] - b_["bb"][5]) < 0.3):   # same ceiling plane
                        mover = a_ if a_["owner"] == "MEP2" else b_
                        self.add("R24", mover["id"], (b_ if mover is a_ else a_)["id"], mover["owner"], r["level"], _loc(mover))
            n = room_need(m, r)
            pr = per_room[rid]
            short1 = (len([d for d in pr["diffuser"] if d.get("system") == "SA"]) < n["diffusers"] or len(pr["grille"]) < n["grilles"]
                      or len(pr["radiator"]) < n["radiators"] or (n["water"] and not pr["fixture"]))
            if r["meta"]["rtype"] == "amph":
                short1 = sum(25 if "under-seat" in (d["meta"].get("kind") or "") else 0 for d in pr["diffuser"]) < n["supply_ls"] or len(pr["grille"]) < n["grilles"]
            if r["meta"]["rtype"] == "amph":
                short1 = short1 or len(pr["radiator"]) < n["radiators"]
            if n["water"] and not ({p_["system"] for p_ in pr["pipe"]} >= {"CW", "HW", "DR"} or r["zone"] == "C"):
                short1 = True
            if short1:
                self.add("R25", rid, None, "MEP1", r["level"], _loc(r), what="air/heat/water")
            short2 = (len(pr["light"]) < n["lights"] or len(pr["ap"]) < n["aps"] or (n["exit_sign"] and not pr["exit sign"])
                      or (n["sockets"] and len(pr["socket"]) + 4 * len(pr["floorbox"]) < n["sockets"])
                      or (r["meta"]["rtype"] in ("lecture", "computer", "studio", "lab", "library", "office", "wc", "kitchen", "amph") and not pr["sensor"]))
            if not short2:                                    # BS 5839-1: no point > 7.5 m from a detector
                from .model import grid_pts as _gp
                from .agents.common import room_poly as _rp
                _poly = _rp(r)
                _d = [((d["bb"][0] + d["bb"][3]) / 2, (d["bb"][1] + d["bb"][4]) / 2) for d in pr["detector"]]
                _s = _gp(_poly, 1.0, margin=0.3) or [(_poly.centroid.x, _poly.centroid.y)]
                short2 = max(min([math.hypot(a - u, b - v) for u, v in _d] or [99]) for a, b in _s) > SV.DET_RADIUS
            if short2:
                self.add("R25", rid, None, "MEP2", r["level"], _loc(r), what="light/power/data/exit")
        # -------- R21 stairs / lifts --------
        cores = by["stair"] + by["lift"]
        for s in svc:
            if s["system"] == "SPR":
                continue
            for c in cores:
                if c["zone"] == s["zone"] and overlap(s["bb"], c["bb"]):
                    self.add("R21", s["id"], c["id"], s["owner"], c["level"], _loc(s))
        # -------- R22 lift --------
        if not by["lift"]:
            self.add("R22", None, None, "ARCH1", "G", _loc(m.q(type="room", zone="C", level="G")[0]))
        # -------- R23 door swings --------
        doors = by["door"]
        for f in by["furniture"]:
            for d in doors:
                if d["zone"] == f["zone"] and d["level"] == f["level"] and overlap(f["bb"], d["meta"]["swing"]):
                    self.add("R23", f["id"], d["id"], "ARCH2", f["level"], _loc(f))
                    break
        return self.issues

    def _service_issue(self, rule, s, other, bb, ceilings, ceil_poly, struct=False):
        """Route to the owner - or escalate if the owner already reported it is boxed in."""
        if s["meta"].get("blocked"):
            fp = box(s["bb"][0], s["bb"][1], s["bb"][3], s["bb"][4])
            under = [c for c in ceilings if c["zone"] == s["zone"] and c["level"] == s["level"]
                     and ceil_poly[c["id"]].intersects(fp) and ceil_poly[c["id"]].intersection(fp).area > 1e-4]
            if any(not c["meta"].get("at_min") for c in under):
                self.add("R10", s["id"], other["id"], "ARCH2", s["level"], _loc(s, bb), escalated=True, svc=s["id"])
                return
            if struct and other["type"] == "beam":
                self.add(rule, s["id"], other["id"], "STRUCT2", s["level"], _loc(s, bb), escalated=True,
                         svc=s["id"], beam=other["id"])
                return
        self.add(rule, s["id"], other["id"], s["owner"], s["level"], _loc(s, bb))

"""Room-by-room MEP brief: what every room must have, from public standards (all free to consult).

  [EN16798]  EN 16798-1:2019 Cat. II, low-polluting building: 7 l/s per person + 0.7 l/s per m2 (supply)
  [EN12464]  EN 12464-1:2021 maintained illuminance per task (lux)
  [EN12831]  EN 12831-1:2017 design heat load, Kosovo design outdoor temp -17 C (Prishtina), indoor 20 C
  [BS5839]   BS 5839-1:2017 smoke detector: no point further than 7.5 m from a detector
  [EN1838]   EN 1838:2013 / EN 50172: emergency lighting + exit signs on escape routes, rooms > 60 m2
  [BS6465]   BS 6465-1:2006 sanitary provision (WC / basin counts)
  [S]        designer's standard assumption, stated
Every number used by the agents and by the L7 audit comes from this file."""
import math

# ---- equipment ratings (catalogue-typical, [S]) ----
DIFFUSER_LS = 140        # 600x600 four-way swirl diffuser at NR30
GRILLE_LS = 160          # 600x600 egg-crate extract grille
PANEL_LM = 4400          # 600x600 LED panel 36 W, 4000 K, UGR<19
UF, MF = 0.70, 0.80      # utilisation (white ceiling/walls, 3 m room) / maintenance factor
RAD_W = 1300             # type-22 panel radiator 1200x600 at LTHW 55/45 C
DT = 37.0                # 20 C inside, -17 C outside [EN12831, Prishtina]
HR = 0.75                # AHU heat recovery efficiency [S]

# per room type: lux, persons per m2 (if no seats), supply l/s/p, extra extract l/s/m2,
# fabric W/m2, sockets rule, data rule, water fixtures
ROOM = {
    #            lux  dens   ext   fabric  sockets               data
    "lecture":  (500, None,  0.0,  45, ("wall", 4.0, 4),       ("ap", 30)),
    "computer": (500, None,  0.0,  45, ("seat", 1.0, 4),       ("seat", 1)),
    "studio":   (750, None,  0.0,  45, ("wall", 4.0, 4),       ("ap", 30)),
    "lab":      (500, 0.10,  2.0,  45, ("wall", 2.5, 4),       ("ap", 30)),
    "library":  (500, None,  0.0,  45, ("wall", 4.0, 2),       ("ap", 30)),
    "office":   (500, 0.10,  0.0,  50, ("desk", 4.0, 2),       ("desk", 2)),
    "buffet":   (200, None,  0.0,  45, ("wall", 6.0, 2),       ("ap", 50)),
    "kitchen":  (500, 0.10, 15.0,  45, ("wall", 1.5, 6),       ("ap", 999)),
    "amph":     (500, None,  0.0,  40, ("wall", 6.0, 4),       ("ap", 50)),
    "lobby":    (200, 0.05,  0.0,  55, ("wall", 10.0, 2),      ("ap", 50)),
    "corridor": (100, 0.0,   0.0,  0, ("wall", 12.0, 1),      ("ap", 999)),
    "wc":       (200, 0.0,   0.0,  35, ("none", 0, 0),         ("none", 0)),
    "stair":    (150, 0.0,   0.0,  30, ("none", 0, 0),         ("none", 0)),
    "plant":    (200, 0.0,   0.0,  0,  ("wall", 6.0, 2),       ("none", 0)),
    "store":    (150, 0.0,   0.0,  0,  ("wall", 10.0, 1),      ("none", 0)),
}
SUPPLY_PP, SUPPLY_PM2 = 7.0, 0.7                   # [EN16798] Cat II
WC_EXTRACT_PAN = 15.0                               # l/s per WC / urinal [EN16798 Annex B]
SPECIAL_EXTRACT = {"wc", "kitchen", "lab"}          # extract-led rooms
NO_SUPPLY = {"wc", "stair", "plant", "store", "corridor"}
DET_RADIUS = 7.5                                    # [BS5839]
EXIT_SIGN_AREA = 60.0                               # [EN1838] rooms > 60 m2 get exit sign + emergency light
WATER = {   # fixtures per room type [BS6465] / [S]
    "wc": "pans+basins", "kitchen": "sink x2 + dishwasher", "lab": "lab sink x2", "studio": "clay/model sink x1",
}


def occupants(rm, seats):
    rtype = rm["meta"]["rtype"]
    if seats:
        return seats
    dens = ROOM.get(rtype, (0, 0.0))[1] or 0.0
    return int(math.ceil(rm["meta"]["area"] * dens))


def need(rm, seats=0, desks=0, perim=0.0, wc_pans=0):
    """Required provision for one room (dict). seats/desks from ARCH2 furniture; perim = usable wall length."""
    t = rm["meta"]["rtype"]
    A = rm["meta"]["area"]
    lux, _, ext_m2, fabric, sk, dt = ROOM.get(t, ROOM["store"])
    occ = occupants(rm, seats)
    r = {"type": t, "area": round(A, 1), "occ": occ, "lux": lux}
    # air
    sup = 0.0 if t in NO_SUPPLY else occ * SUPPLY_PP + A * SUPPLY_PM2
    ext = sup * 0.9 + A * ext_m2 + (wc_pans * WC_EXTRACT_PAN if t == "wc" else 0.0)
    if t == "wc":
        ext = max(ext, A * 3.0)
    r["supply_ls"], r["extract_ls"] = round(sup), round(ext)
    r["diffusers"] = math.ceil(sup / DIFFUSER_LS) if sup else 0
    r["grilles"] = math.ceil(ext / GRILLE_LS) if ext and t not in ("corridor", "stair", "plant", "store") else 0
    # light (lumen method)
    r["lights"] = math.ceil(lux * A / (PANEL_LM * UF * MF))
    # heat: room emitters cover fabric + infiltration; ventilation air arrives tempered by the AHU coil
    q = A * fabric
    r["heat_w"] = round(q)
    r["ahu_coil_w"] = round(sup * 1.2 * DT * (1 - HR))
    r["radiators"] = math.ceil(q / RAD_W) if q > 400 and t not in ("stair", "plant", "store") else 0
    # power
    kind, val, extra = sk
    if kind == "wall":
        r["sockets"] = int(perim // val) + extra
    elif kind == "seat":
        r["sockets"] = seats + extra
    elif kind == "desk":
        r["sockets"] = max(desks, 1) * int(val) // 2 + extra   # double sockets
    else:
        r["sockets"] = 0
    # data
    k, v = dt
    r["aps"] = max(1, math.ceil(occ / v)) if k == "ap" and (occ or A > 30) else 0
    r["data"] = seats if k == "seat" else (max(desks, 1) * v if k == "desk" else 0)
    # fire / life safety
    r["detectors_cover"] = DET_RADIUS
    r["exit_sign"] = A > EXIT_SIGN_AREA or occ > 60 or t in ("corridor", "stair", "lobby")
    r["water"] = WATER.get(t)
    return r

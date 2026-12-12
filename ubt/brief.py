"""
UBT Faculty of Architecture and Civil Engineering - shared design brief.

Source: Dardan Nila, "Fakulteti i Arkitektures dhe Ndertimtarise", UBT bachelor thesis,
Dec 2016, mentor Dr. Lulzim Beqiri (UBT Knowledge Center etd/504), 26 pages.
Site: UBT campus, Prishtina-Ferizaj highway km 16, Konjuh, Lipjan. Plot 34,780 m2.

Tags on every value:
  [T] thesis text        [D] thesis drawing (dimension string / level mark)
  [M] measured off the thesis drawing (+-0.5 m)        [A] assumed (no document)

Units: metres. Z = absolute, +-0.00 = external ground. Each wing is its own ZONE with
its own orthogonal frame (u = along the wing, v = across), because the three blocks
sit at different angles [M]. Services run orthogonally inside their zone.
"""
import math

PROJECT = {
    "name": "UBT FACULTY OF ARCHITECTURE & CIVIL ENGINEERING",
    "short": "UBT-FAN",
    "site": "UBT campus, Prishtina-Ferizaj road km 16, Konjuh, Lipjan, Kosovo",
    "source": "D. Nila, UBT bachelor thesis, Dec 2016 (mentor Dr. L. Beqiri)",
    "storeys": "B+G+2 (amphitheatre single storey)",              # [T] p16
    "students": "600-700",                                         # [T] p11
    "status": "Concept rebuild from thesis - not for construction",
}

# ---------------- Zones: origin (global x,y), angle of u-axis (deg), length u, width v
# Measured off the roof plan (p21) at 12.79 px/m, checked against dimension strings.
ZONES = {
    "W": dict(name="West wing", origin=(0.0, 0.0), angle=-4.0, L=32.38, Wd=16.25),     # [D] 3238 x 1625
    "C": dict(name="Gallery block", origin=(32.414, -15.315), angle=60.0, L=29.30, Wd=14.10),  # [D] 1410 wide; [M] origin
    "E": dict(name="East wing", origin=(59.27, -12.77), angle=125.0, L=24.35, Wd=16.25),  # [D] 2435 x 1625
    "A": dict(name="Amphitheatre", origin=(-18.84, -3.36), angle=9.5, L=19.95, Wd=17.45),  # [D] hall 1745 + foyer 250
}
C_CANTILEVER = 10.0          # [T] p22 "konzoll deri ne 10 m" - L2 only, prestressed beams
C_GROUND_U0 = 8.0            # [M] glazed front of the gallery block at B/G/L1 (p17-19)

# ---------------- Levels [D] level marks on sections p22-24 ----------------------
LEVELS = [
    {"name": "B",  "ffl": -3.20, "h": 3.80, "use": "labs + lecture"},     # [D] -320 / +60
    {"name": "G",  "ffl": 0.60,  "h": 3.20, "use": "public + admin"},     # [D] +60 / +380
    {"name": "L1", "ffl": 3.80,  "h": 3.80, "use": "group work"},         # [D] +380 / +760
    {"name": "L2", "ffl": 7.60,  "h": 3.80, "use": "lecture + library"},  # [D] +760 / +1140
]
LEVEL = {l["name"]: l for l in LEVELS}
ROOF = 11.40                 # [D] +1140
GALLERY_ROOF = 13.55         # [D] +1355 steel trusses H=60 + sandwich panel 8 cm
PARAPET_WING = 0.80          # [T] p21
PARAPET_CENTRE = 1.20        # [T] p21
AMPH_FLOOR = (-3.20, 0.60)   # [T] p18 amph is below ground, entered by stairs; stepped
AMPH_ROOF = 7.60             # [A]
SLAB_T = 0.20                # [D] "Pllaka t=20 cm"

# Documented gross floor areas [T] p16-20 - used to validate the rebuild
DOC_AREA = {"B": 1030, "G": 1038, "L1": 939, "L2": 1065}

# ---------------- Wing cross-section [D] "25 635 25 255 25 635 25" -------------------
BAND_S = (0.25, 6.60)
CORR = (6.85, 9.40)          # 2.55 m corridor
BAND_N = (9.65, 16.00)
WALL_CORR = (6.725, 9.525)   # corridor wall centre lines

# ---------------- Structure [T] RC frame, isolated pad footings; [D] bays ------------
GRID = {
    "W": {"u": [0.3, 8.125, 16.375, 24.375, 28.79, 32.0], "v": [0.3, 6.725, 9.525, 15.95]},  # [D] 775/775/775/454/290
    "E": {"u": [0.3, 8.125, 16.375, 24.05], "v": [0.3, 6.725, 9.525, 15.95]},             # [M]
    "C": {"u": [0.3, 8.3, 15.25, 23.325, 29.0], "v": [0.3, 2.95, 10.85, 13.8]},         # [M] columns frame the void
    "A": {"u": [0.3, 8.725, 17.15], "v": [0.3, 8.725, 17.15]},                         # [D] 838+25+838
}
COL = 0.40                   # [A] perimeter columns sit inside the 250 wall build-up (face 100 mm in)
BEAM_W, BEAM_D = 0.30, 0.55  # [A] overall depth incl. slab
PT_BEAM_D = 0.80             # [A] prestressed cantilever beams, C at L2
GALLERY_VOID = (9.4, 21.2, 3.05, 10.75)   # [M] C local u0,u1,v0,v1 - L2 floor + roof lantern (p20)
GALLERY_VOID_L1 = (8.0, 21.2, 3.05, 10.75)  # [M] L1 floor: void runs out to the glazed front (p19)
C_L2_FRONT = ((-2.0, 0.0), (0.3, 14.10))     # [D] slanted library front "1435" (p20)


def void(level):
    """Opening in the slab that forms the floor of `level` (gallery atrium)."""
    return GALLERY_VOID_L1 if level == "L1" else GALLERY_VOID


# ---------------- Stairs [D] core: two stacked dog-leg stairs, open to the hall -------------------
STAIR_CORES = ((25.4, 0.25, 29.05, 3.15), (25.4, 10.85, 29.05, 13.85))   # C local u0, v0, u1, v1 of the stair rooms
STAIR_TOP = "L2"              # [A] the stairs serve B-L2; the roof is reached by a maintenance hatch, not a flight
STAIR_GOING, STAIR_LAND, STAIR_HEADROOM = 0.30, 1.40, 2.20   # [A] going, half landing, clear headroom (incl. 0.2 m soffit)


def stair_plan(bb, H):
    """Plan of one dog-leg flight pair inside stair bb (u0, v0, z0, u1, v1, z1): flight 1 rises along +u on the
    low-v half to a full-width half landing at u1, flight 2 returns along -u on the high-v half. With 22 risers the
    run is 4.7 m, so the flights start ~1.2 m out in the hall (the stair is open to it [D])."""
    n = max(2, round(H / 0.172))
    n1 = n // 2
    r = H / n
    mid = (bb[1] + bb[4]) / 2
    u_land = bb[3] - STAIR_LAND
    u_start = u_land - n1 * STAIR_GOING              # foot of flight 1
    u_top = u_land - (n - n1) * STAIR_GOING          # head of flight 2 (arrival on the floor above)
    u_head = u_start + (H - STAIR_HEADROOM) / r * STAIR_GOING   # over flight 1 beyond this, the slab above is too low
    return dict(n=n, n1=n1, r=r, mid=mid, u_land=u_land, u_start=u_start, u_top=u_top, u_head=u_head)


def stair_bb(core, level):
    u0, v0, u1, v1 = core
    z0 = LEVEL[level]["ffl"]
    return [u0 + 0.1, v0 + 0.1, z0, u1 - 0.1, v1 - 0.1, z0 + LEVEL[level]["h"]]


def stair_well(level):
    """Openings (C local boxes u0, v0, u1, v1) in the slab over `level` for the stairs rising from it: the whole
    upper flight + landing, and flight 1 where the soffit would be below head height. None over the top floor."""
    if level not in LEVEL or level == STAIR_TOP:
        return []
    out = []
    for core in STAIR_CORES:
        b = stair_bb(core, level)
        p = stair_plan(b, b[5] - b[2])
        out.append((p["u_top"], p["mid"], b[3], b[4]))            # flight 2 + landing
        out.append((p["u_head"], b[1], b[3], p["mid"]))           # flight 1 under the low slab + landing
    return out

def stair_zone(level):
    """Whole plan of each stair rising from `level` (both flights + landing, 0.3 m round the foot): no suspended ceiling
    over it, so walking down you never look onto the top of a ceiling tile hanging beside the flight."""
    if level not in LEVEL or level == STAIR_TOP:
        return []
    out = []
    for core in STAIR_CORES:
        b = stair_bb(core, level)
        p = stair_plan(b, b[5] - b[2])
        out.append((min(p["u_start"], p["u_top"]) - 0.3, b[1], b[3], b[4]))
    return out

# ---------------- Ceilings [D] section: "300" clear in B/L1/L2, void 50+10 cm -------
CEIL = {"B": 3.00, "G": 2.60, "L1": 3.00, "L2": 3.00}      # G is [A]: 3.20 f-t-f is tight
CEIL_CORR = {"B": 2.80, "G": 2.40, "L1": 2.80, "L2": 2.80}  # [A]
CEIL_MIN = {"corridor": 2.30, "room": 2.50}

# ---------------- Shafts [A] (thesis shows none - added by MEP) ----------------------
SHAFT = {"W": (22.0, 9.65, 23.6, 12.0), "E": (16.7, 9.65, 18.3, 12.0),   # kept clear of beam lines
         "C": (16.0, 0.25, 17.6, 1.9)}       # moved off the stair foot (was 21.4-23.0): the stairs open onto the hall
ELEC_C = (16.0, 12.2, 17.6, 13.85)   # moved off stair 2 (was 21.4-23.0)

GENERAL_NOTES = [
    "Dimensions in mm, levels in m above external ground (+-0.00).",
    "Architecture, levels and structure from the 2016 UBT thesis (Nila).",
    "MEP is not in the thesis: designed here, concept level only.",
    "Services run orthogonally inside each wing, below beam soffit.",
    "Stair and corridor walls are fire walls: services pass in sleeves.",
]

SPRINKLER_AREA = 12.0
LIGHT_AREA = 9.0
SUPPORT_MAX = {"duct": 3.0, "pipe": 2.5, "tray": 1.5}
CLEAR = 0.025
TRAY_ACCESS = 0.15

AGENTS = {
    "ARCH1":   {"color": "#1f2933", "scope": "walls, glazing, doors, stairs, rooms"},
    "ARCH2":   {"color": "#a8692b", "scope": "ceilings, furniture, finishes"},
    "STRUCT1": {"color": "#5b6577", "scope": "footings, columns, beams, slabs, trusses"},
    "STRUCT2": {"color": "#c2185b", "scope": "openings, sleeves, hangers"},
    "MEP1":    {"color": "#1e40d8", "scope": "ventilation, heating, water, drainage, sprinkler"},
    "MEP2":    {"color": "#0f8b7d", "scope": "power, cable tray, lighting, data, detection"},
}
SYSTEM_COLOR = {
    "SA": "#2f5bff", "EA": "#8a4dff", "LTHW": "#e8590c", "CW": "#00a5d6", "HW": "#e23d3d",
    "DR": "#7a5230", "SPR": "#d0122f", "PWR": "#0f8b7d", "DATA": "#d9a300",
}


# ---------------- frame transforms ----------------
def to_global(zone, u, v):
    z = ZONES[zone]
    a = math.radians(z["angle"])
    ox, oy = z["origin"]
    return ox + u * math.cos(a) - v * math.sin(a), oy + u * math.sin(a) + v * math.cos(a)


def to_local(zone, x, y):
    z = ZONES[zone]
    a = math.radians(z["angle"])
    dx, dy = x - z["origin"][0], y - z["origin"][1]
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)

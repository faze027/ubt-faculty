"""Turn each furniture element (a unit: desk + its chairs, a board, a shelf ...) into real parts, sized to
ubt/finishes.py. Every part is a box in the unit's own frame: x = across (to the right of a seated user),
y = forward (the way the user faces), z = up from the unit's floor. Output is in viewer coordinates."""
import math
import random
from collections import defaultdict
from . import brief as B
from . import finishes as F

BOOKS = ["#8c2f2f", "#2f4f8c", "#d9a441", "#3f7a4f", "#e6e1d3", "#6b3f7a", "#c2562d", "#24323f", "#a8b8c8", "#9c8b6e"]


class Parts:
    def __init__(self):
        self.out = defaultdict(list)     # (mat colour, level, owner) -> [[x, y, z, sx, sy, sz, rot, col?]]
        self.tip = defaultdict(list)

    def unit(self, e):
        f = F.FURNITURE.get(e["meta"]["kind"])
        if f is None:
            return 0
        th = e["meta"].get("rot", 0.0)
        b = e["bb"]
        du, dv = b[3] - b[0], b[4] - b[1]
        along_u = abs(math.cos(math.radians(th))) > 0.5          # forward axis is u
        W, D = (dv, du) if along_u else (du, dv)
        cu, cv, z0 = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, b[2]
        Fw = (math.cos(math.radians(th)), math.sin(math.radians(th)))
        R = (Fw[1], -Fw[0])
        za = B.ZONES[e["zone"]]["angle"]
        rot = math.radians(za + th - 90.0)
        tip = f'{e["id"]} {e["meta"]["kind"]}' + (f' ({e["meta"]["seats"]} seats)' if e["meta"].get("seats") else "") + f' - {f["src"]}'
        n0 = sum(len(v) for v in self.out.values())

        def box(mat, x, y, z, sx, sy, sz, col=None):
            u, v = cu + x * R[0] + y * Fw[0], cv + x * R[1] + y * Fw[1]
            gx, gy = B.to_global(e["zone"], u, v)
            row = [round(gx, 3), round(z0 + z, 3), round(-gy, 3), round(sx, 3), round(max(sz, 0.005), 3), round(sy, 3), round(rot, 4)]
            if col:
                row.append(col)
            k = (mat, e["level"], e["owner"])
            self.out[k].append(row)
            self.tip[k].append(tip)

        def model(name, x, y, z=0.0, flip=False, col=None):
            """One detailed instanced model (built in the viewer) placed at (x, y, z) in the unit frame."""
            u, v = cu + x * R[0] + y * Fw[0], cv + x * R[1] + y * Fw[1]
            gx, gy = B.to_global(e["zone"], u, v)
            k = ("@" + name + (":" + col if col else ""), e["level"], e["owner"])
            self.out[k].append([round(gx, 3), round(z0 + z, 3), round(-gy, 3), 1, 1, 1, round(rot + (math.pi if flip else 0.0), 4)])
            self.tip[k].append(tip)

        box.model = model
        KIND[e["meta"]["kind"]](box, e, f, W, D)
        return sum(len(v) for v in self.out.values()) - n0


# ---------------------------------------------------------------- everyday clutter (deterministic per unit id)
MUGS = ["#f4f2ee", "#1f2a3a", "#b5452f", "#e6c35c", "#3f6f5a", "#ffffff"]
BOTTLES = ["#2f6db5", "#9aa3ab", "#1d1f22", "#c8423a", "#3f8f6b"]
COVERS = ["#1f2a3a", "#8c2f2f", "#d9a441", "#2f4f8c", "#3f7a4f", "#24323f", "#e6e1d3"]


def paper(box, x, y, h, n=1, w=0.21, d=0.297, col="#f7f6f2"):
    for i in range(n):                                    # a loose stack, each sheet nudged
        box(col, x + 0.006 * i, y - 0.004 * i, h + 0.0012 + i * 0.0012, w, d, 0.001)


def notebook(box, rnd, x, y, h):
    box(rnd.choice(COVERS), x, y, h + 0.007, 0.17, 0.24, 0.012)               # A5 hardback
    box("#f1efe8", x + 0.003, y, h + 0.007, 0.16, 0.235, 0.010)                # page block
    box("#202124", x + 0.1, y + 0.02, h + 0.004, 0.008, 0.14, 0.008)           # pen beside it


def books(box, rnd, x, y, h, n=3):
    z = h
    for _ in range(n):
        t = rnd.uniform(0.02, 0.045)
        box(rnd.choice(BOOKS), x + rnd.uniform(-0.01, 0.01), y + rnd.uniform(-0.01, 0.01), z + t / 2,
            rnd.uniform(0.16, 0.24), rnd.uniform(0.22, 0.30), t)
        z += t


def open_book(box, rnd, x, y, h):
    c = rnd.choice(BOOKS)
    for sx in (-1, 1):
        box(c, x + sx * 0.11, y, h + 0.002, 0.22, 0.25, 0.004)                 # cover
        box("#f3f0e6", x + sx * 0.105, y, h + 0.011, 0.205, 0.235, 0.014)        # pages


def clutter(box, rnd, x, y, h, kind, w=0.6):
    """A plausible spread for one seat / one desk. x, y = seat centre on the desk top; h = desk height."""
    m = box.model
    if kind == "student":
        r = rnd.random()
        if r < 0.28:
            m("laptop", x, y - 0.02, h, col=str(rnd.randrange(4)))
        elif r < 0.6:
            notebook(box, rnd, x - 0.05, y - 0.05, h)
        elif r < 0.75:
            paper(box, x, y - 0.03, h, n=rnd.randint(2, 6))
        if rnd.random() < 0.3:
            m("bottle", x + w * 0.36, y + 0.12, h, col=rnd.choice(BOTTLES))
        elif rnd.random() < 0.15:
            m("mug", x - w * 0.36, y + 0.1, h, col=rnd.choice(MUGS))
    elif kind == "pc":                                    # keyboard spans x +-0.22, mouse at +0.29: keep clear
        if rnd.random() < 0.35:
            m("mug", x + 0.36, y + 0.22, h, col=rnd.choice(MUGS))
        if rnd.random() < 0.3:
            notebook(box, rnd, x - 0.37, y - 0.02, h)
        elif rnd.random() < 0.25:
            m("bottle", x - 0.36, y + 0.24, h, col=rnd.choice(BOTTLES))
    elif kind == "drafting":
        if rnd.random() < 0.75:
            paper(box, x, y - 0.05, h, n=rnd.randint(1, 3), w=0.594, d=0.42, col="#fbfaf6")   # A2 sheets
            box("#d8dde3", x - 0.12, y - 0.12, h + 0.006, 0.6, 0.032, 0.004)                   # steel rule
        if rnd.random() < 0.45:
            m("pencup", x + w * 0.38, y + 0.18, h)
        if rnd.random() < 0.3:
            m("mug", x - w * 0.38, y + 0.15, h, col=rnd.choice(MUGS))
        if rnd.random() < 0.35:
            m("lamp", x + w * 0.42, y + 0.25, h)
    elif kind == "office":
        m("lamp", x - 0.6, y + 0.22, h)
        m("mug", x + 0.42, y - 0.05, h, col=rnd.choice(MUGS))
        m("pencup", x - 0.45, y - 0.02, h)
        paper(box, x - 0.1, y - 0.12, h, n=rnd.randint(3, 9))
        books(box, rnd, x + 0.55, y + 0.18, h, n=rnd.randint(2, 4))
        if rnd.random() < 0.6:
            m("plant", x + 0.62, y - 0.18, h)
    elif kind == "lecturer":
        m("laptop", x - 0.35, y - 0.05, h, col=str(rnd.randrange(4)))
        paper(box, x + 0.3, y - 0.05, h, n=rnd.randint(4, 12))
        m("bottle", x + 0.6, y + 0.15, h, col=rnd.choice(BOTTLES))
    elif kind == "reading":
        if rnd.random() < 0.7:
            open_book(box, rnd, x, y, h)
        if rnd.random() < 0.5:
            books(box, rnd, x + 0.32, y + 0.12, h, n=rnd.randint(1, 3))
        if rnd.random() < 0.35:
            m("laptop", x - 0.3, y - 0.02, h, col=str(rnd.randrange(4)))
    elif kind == "cafe":
        for _ in range(rnd.randint(0, 3)):
            m("mug", x + rnd.uniform(-0.25, 0.25), y + rnd.uniform(-0.2, 0.2), h, col=rnd.choice(MUGS))
        if rnd.random() < 0.4:
            m("plate", x + rnd.uniform(-0.2, 0.2), y + rnd.uniform(-0.15, 0.15), h)
    elif kind == "lab":
        for _ in range(rnd.randint(1, 4)):
            m("beaker", x + rnd.uniform(-w / 2 + 0.1, w / 2 - 0.1), y + rnd.uniform(-0.2, 0.2), h)
        paper(box, x - 0.2, y - 0.2, h, n=rnd.randint(1, 4))


# ---------------------------------------------------------------- part builders
def chair(box, x, y, col, frame="#26282b", face=0):
    """Plastic shell chair facing +y (face=0) or -y (face=1)."""
    box.model("chair", x, y, flip=bool(face), col=col)             # polypropylene shell, 4 steel legs


def stool(box, x, y, col, frame="#7d838a"):
    box.model("stool", x, y, col=col)                               # gas-lift studio stool


def desk(box, f, w, d, y, h=None, legs="sled"):
    h = h or f["h"]
    box(f["top"], 0, y, h - 0.0125, w, d, 0.025)
    for sx in (-1, 1):
        box(f["frame"], sx * (w / 2 - 0.04), y, (h - 0.025) / 2, 0.04, d - 0.06, h - 0.025)
    box(f["frame"], 0, y + d / 2 - 0.03, h - 0.22, w - 0.1, 0.015, 0.30)        # modesty panel


def k_lecture(box, e, f, W, D):
    y = D / 2 - f["d"] / 2
    desk(box, f, min(W, f["w"]), f["d"], y)
    rnd = random.Random(e["id"] + "c")
    for i in range(f["seats"]):
        x = (i + 0.5) * W / f["seats"] - W / 2
        chair(box, x, y - f["d"] / 2 - 0.18, f["chair"])
        clutter(box, rnd, x, y - 0.06, f["h"], "student", w=W / f["seats"])


def k_pc(box, e, f, W, D):
    y = D / 2 - f["d"] / 2
    desk(box, f, min(W, f["w"]), f["d"], y)
    for i in range(f["seats"]):
        x = (i + 0.5) * W / f["seats"] - W / 2
        box.model("monitor", x, y + f["d"] / 2 - 0.18, f["h"])                        # 24" monitor on stand
        box.model("keyboard", x, y - 0.05, f["h"])
        chair(box, x, y - f["d"] / 2 - 0.26, f["chair"])
        clutter(box, random.Random(f'{e["id"]}c{i}'), x, y - 0.1, f["h"], "pc")


def k_drawing(box, e, f, W, D):
    y = D / 2 - f["d"] / 2
    w = min(W, f["w"])
    box(f["top"], 0, y, f["h"] - 0.015, w, f["d"], 0.03)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(f["frame"], sx * (w / 2 - 0.05), y + sy * (f["d"] / 2 - 0.05), (f["h"] - 0.03) / 2, 0.035, 0.035, f["h"] - 0.03)
    rnd = random.Random(e["id"])
    if rnd.random() < 0.55:                                          # white massing models (UBT studio photos)
        for _ in range(rnd.randint(2, 5)):
            sx_, sy_, sz_ = rnd.uniform(0.08, 0.3), rnd.uniform(0.08, 0.3), rnd.uniform(0.05, 0.35)
            box("#fbfbf8", rnd.uniform(-w / 2 + 0.2, w / 2 - 0.2), y + rnd.uniform(-0.25, 0.25), f["h"] + sz_ / 2, sx_, sy_, sz_)
    for i in range(f["seats"]):
        x = (i + 0.5) * w / f["seats"] - w / 2
        stool(box, x, y - f["d"] / 2 - 0.28, f["chair"])
        clutter(box, random.Random(f'{e["id"]}c{i}'), x, y, f["h"], "drafting", w=w / f["seats"])


def k_lab(box, e, f, W, D):
    w, d = f["w"], f["d"]
    box(f["top"], 0, 0, f["h"] - 0.02, w, d, 0.04)
    box("#e4e6e8", 0, 0, (f["h"] - 0.04) / 2, w - 0.1, d - 0.1, f["h"] - 0.04)       # base cabinets
    for sy in (-1, 1):
        for x in (-w / 4, w / 4):
            stool(box, x, sy * (d / 2 + 0.3), f["chair"])
    clutter(box, random.Random(e["id"] + "c"), 0, 0, f["h"], "lab", w=w)


def k_buffet(box, e, f, W, D):
    box(f["top"], 0, 0, f["h"] - 0.015, f["w"], f["d"], 0.03)
    box(f["frame"], 0, 0, (f["h"] - 0.03) / 2, 0.07, 0.07, f["h"] - 0.03)
    box(f["frame"], 0, 0, 0.01, 0.5, 0.5, 0.02)
    for (x, y, rot) in ((0, f["d"] / 2 + 0.25, 1), (0, -f["d"] / 2 - 0.25, 0)):
        chair(box, x, y, f["chair"], face=rot)
    for x in (-f["w"] / 2 - 0.25, f["w"] / 2 + 0.25):                # side chairs: seat + back only
        box.model("chair_side" + ("R" if x > 0 else "L"), x, 0, col=f["chair"])
    clutter(box, random.Random(e["id"] + "c"), 0, 0, f["h"], "cafe")


def k_reading(box, e, f, W, D):
    box(f["top"], 0, 0, f["h"] - 0.015, f["w"], f["d"], 0.03)
    for sx in (-1, 1):
        box(f["frame"], sx * (f["w"] / 2 - 0.15), 0, (f["h"] - 0.03) / 2, 0.06, 0.06, f["h"] - 0.03)
    for x in (-f["w"] / 4, f["w"] / 4):
        chair(box, x, f["d"] / 2 + 0.25, f["chair"], face=1)
        chair(box, x, -f["d"] / 2 - 0.25, f["chair"])
        rnd = random.Random(f'{e["id"]}c{x:.2f}')
        clutter(box, rnd, x, -f["d"] / 4, f["h"], "reading")
        clutter(box, rnd, x, f["d"] / 4, f["h"], "reading")


def k_office(box, e, f, W, D):
    y = D / 2 - f["d"] / 2
    desk(box, f, f["w"], f["d"], y)
    box.model("monitor", 0, y + f["d"] / 2 - 0.2, f["h"])
    box("#d9dadb", f["w"] / 2 - 0.3, y, 0.3, 0.42, 0.55, 0.58)                       # pedestal
    chair(box, 0, y - f["d"] / 2 - 0.28, f["chair"])
    clutter(box, random.Random(e["id"] + "c"), 0, y - 0.05, f["h"], "office")
    if random.Random(e["id"] + "p").random() < 0.6:
        box.model("floorplant", -f["w"] / 2 - 0.3, y + f["d"] / 2 - 0.25, 0)          # big plant beside the desk


def k_lecturer(box, e, f, W, D):
    desk(box, f, f["w"], f["d"], 0)
    box.model("monitor", 0, f["d"] / 2 - 0.15, f["h"])
    chair(box, 0, -f["d"] / 2 - 0.3, f["chair"])
    clutter(box, random.Random(e["id"] + "c"), 0, -0.05, f["h"], "lecturer")


def k_lectern(box, e, f, W, D):
    box(f["top"], 0, 0, 0.53, 0.55, 0.42, 1.06)
    box("#e9edf3", 0, -0.02, 1.10, 0.6, 0.48, 0.03)
    box("#ffffff", 0, 0.215, 0.75, 0.22, 0.005, 0.22)                                 # UBT logo plate


def k_board(box, e, f, W, D):
    z = 0.0
    h = e["bb"][5] - e["bb"][2]
    y = -D / 2 + 0.02
    box(f["frame"], 0, y, z + h / 2, W, 0.02, h)
    box("woodpanel" if e["meta"]["kind"] == "pinboard" else f["top"], 0, y + 0.012, z + h / 2, W - 0.06, 0.012, h - 0.06)
    if e["meta"]["kind"] == "whiteboard":
        box(f["frame"], 0, y + 0.05, z + 0.02, W - 0.2, 0.08, 0.025)                  # marker tray


def k_feature(box, e, f, W, D):
    box("feature", 0, -D / 2 + 0.006, (e["bb"][5] - e["bb"][2]) / 2, W, 0.012, e["bb"][5] - e["bb"][2])


def k_bookcase(box, e, f, W, D):
    rnd = random.Random(e["id"])
    h = f["h"]
    for sx in (-1, 1):
        box(f["frame"], sx * (W / 2 - 0.01), 0, h / 2, 0.02, D, h)
    box(f["frame"], 0, 0, h / 2, W - 0.04, 0.015, h)                                  # central spine
    shelves = 6
    for i in range(shelves):
        z = 0.08 + i * (h - 0.1) / (shelves - 1)
        box(f["frame"], 0, 0, z, W - 0.04, D, 0.02)
        if i == shelves - 1:
            continue
        for side in (-1, 1):
            x = -W / 2 + 0.03
            while x < W / 2 - 0.06:
                bw = rnd.uniform(0.025, 0.05)
                bh = rnd.uniform(0.2, 0.29)
                box("books", x + bw / 2, side * (D / 4 + 0.01), z + 0.01 + bh / 2, bw, D / 2 - 0.05, bh, rnd.choice(BOOKS))
                x += bw + 0.002


def k_seat_row(box, e, f, W, D):
    n = max(1, int(W // 0.55))
    for i in range(n):
        x = -W / 2 + 0.275 + i * 0.55
        box(f["top"], x, 0.02, 0.45, 0.48, 0.46, 0.09)                                # cushion
        box(f["top"], x, -0.22, 0.78, 0.48, 0.07, 0.56)                                # back
        box(f["frame"], x, -0.26, 0.78, 0.5, 0.02, 0.58)                               # beech shell
        box(f["frame"], x - 0.27, 0.0, 0.33, 0.05, 0.5, 0.66)                          # arm / standard
    box(f["frame"], W / 2 - 0.01, 0.0, 0.33, 0.05, 0.5, 0.66)


def k_block(box, e, f, W, D):
    h = e["bb"][5] - e["bb"][2]
    box(f["frame"], 0, 0, (h - 0.04) / 2, W, D, h - 0.04)
    box(f["top"], 0, 0, h - 0.02, W + 0.02, D + 0.02, 0.04)


KIND = {"lecture desk": k_lecture, "pc desk": k_pc, "drawing table": k_drawing, "lab bench": k_lab,
        "buffet table": k_buffet, "reading table": k_reading, "office desk": k_office, "lecturer desk": k_lecturer,
        "lectern": k_lectern, "whiteboard": k_board, "screen": k_board, "pinboard": k_board,
        "feature wall": k_feature, "bookcase": k_bookcase, "auditorium seat row": k_seat_row,
        "kitchen counter": k_block, "serving counter": k_block, "stage": k_block}

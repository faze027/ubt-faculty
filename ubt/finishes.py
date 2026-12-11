"""Finish, colour and furniture specification - one entry per thing that is rendered, each with its source.

Sources
  [T] the thesis itself (D. Nila 2016): p25 facade materials, p16-20 room capacities, sections p22-24 "Dysheme Epox"
  [U] UBT's own photos of its existing teaching rooms (ubt-uni.net "Infrastructure" / events galleries, Lipjan +
      Prishtina campuses): white walls, light grey floor, beech-laminate desks on black frames, black plastic chairs,
      wall whiteboard + ceiling projector + screen, square LED panels, blue UBT lectern, patterned feature wall,
      red upholstered auditorium seats.
  [S] standard / assumed (no source shows it) - flagged so it is never mistaken for documented fact.
The thesis is an unbuilt design: no photograph of THIS building exists, so [U] means "as UBT furnishes its rooms".
"""

# ---------------------------------------------------------------- surfaces
SURFACES = {
    # exterior (thesis p25: "Panel Kompozit (teksture druri) ~70 %, Xham, Llamarine")
    "panel":        dict(color="#c9a36a", tex="tex_wood_panel.jpg", src="[T] p25 Fig 16 - wood-texture composite panel, ~70 % of facade"),
    "glass":        dict(color="#5f7f90", src="[T] p25 - glass: main entrance (east front) + L2 library"),
    "metal":        dict(color="#a3a9af", src="[T] p25 - 'llamarine' sheet: amphitheatre, economic entrance, emergency stair"),
    "frame":        dict(color="#2f3236", src="[S] anthracite aluminium window frames (RAL 7016)"),
    "concrete":     dict(color="#b8b5ae", src="[T] p22 - RC basement walls below ground"),
    "coping":       dict(color="#6f757b", src="[S] metal parapet coping"),
    # interior
    "wall_paint":   dict(color="#f4f3ef", src="[U] white painted walls in every UBT teaching room"),
    "feature_wall": dict(color="#dfe6ef", tex="pattern", src="[U] patterned feature wall (blue-grey geometric) seen in UBT classroom photo"),
    "green_wall":   dict(color="#5f8f3e", src="[T] p19 - 'mur gjelbrues' between WCs and hall"),
    "floor_epoxy":  dict(color="#c9cbcc", src="[T] sections p22-24 'Dysheme Epox'; light grey colour [U]"),
    "floor_tile":   dict(color="#dcdedd", src="[S] ceramic tile in WCs / kitchen"),
    "floor_carpet": dict(color="#4b4f55", src="[S] dark grey carpet, amphitheatre"),
    "floor_conc":   dict(color="#b9b7b0", src="[S] sealed concrete, plant + store"),
    "ceiling":      dict(color="#f3f2ee", tex="grid600", src="[U] white 600x600 mineral tile ceiling with square LED panels"),
    "led_panel":    dict(color="#fffbe8", src="[U] 600x600 LED panels (MEP2 positions)"),
    "door_leaf":    dict(color="#c7b08a", src="[S] light oak HPL door leaf, aluminium frame"),
}

# ---------------------------------------------------------------- furniture types
# w = across (m), d = depth (m), h = height; seats = students per unit. Colours are the parts' finishes.
FURNITURE = {
    "lecture desk":   dict(w=1.40, d=0.50, h=0.74, seats=2, top="#cfa36f", frame="#26282b", chair="#1e2023",
                           src="[U] continuous beech-laminate desks on black frames, black plastic chairs"),
    "pc desk":        dict(w=1.60, d=0.75, h=0.74, seats=2, top="#ecebe6", frame="#26282b", chair="#1e2023",
                           src="[U] UBT computer labs: white desks, black task chairs, 2 PCs per desk"),
    "drawing table":  dict(w=1.40, d=0.90, h=0.80, seats=2, top="#f1f0ec", frame="#7d838a", chair="#1e2023",
                           src="[U] white studio tables with models (UBT architecture studio photos), stools [S]"),
    "lab bench":      dict(w=2.40, d=0.90, h=0.90, seats=4, top="#f1f1ef", frame="#c8ccd0", chair="#f4f4f2",
                           src="[U] white lab benches + white stools (UBT Laboratories / microbiology lab photos)"),
    "buffet table":   dict(w=0.75, d=0.75, h=0.74, seats=4, top="#f2f1ed", frame="#26282b", chair="#c9a36a",
                           src="[S] 4-seat cafe tables, wood-look chairs to match the facade"),
    "reading table":  dict(w=1.60, d=0.80, h=0.74, seats=4, top="#f4f4f2", frame="#26282b", chair="#1e2023",
                           src="[U] white tables + black chairs (UBT Library gallery)"),
    "office desk":    dict(w=1.60, d=0.80, h=0.74, seats=1, top="#cfa36f", frame="#26282b", chair="#1e2023",
                           src="[S] office desk + task chair + mobile pedestal"),
    "lecturer desk":  dict(w=1.40, d=0.70, h=0.74, seats=1, top="#cfa36f", frame="#26282b", chair="#1e2023",
                           src="[U] lecturer desk at the front"),
    "lectern":        dict(w=0.60, d=0.50, h=1.15, seats=0, top="#1f4e9c", frame="#1f4e9c", chair=None,
                           src="[U] blue UBT lectern"),
    "whiteboard":     dict(w=3.00, d=0.03, h=1.20, seats=0, top="#fafbfb", frame="#b9bec4", chair=None, z=0.90,
                           src="[U] wall whiteboard, aluminium frame, 0.90-2.10 m"),
    "screen":         dict(w=2.40, d=0.03, h=1.60, seats=0, top="#fbfbfb", frame="#1d1d1d", chair=None, z=1.05,
                           src="[U] projection screen beside the board, ceiling projector"),
    "pinboard":       dict(w=4.00, d=0.02, h=1.20, seats=0, top="#b98f5e", frame="#c3c7cb", chair=None, z=0.90,
                           src="[T] p25 Fig 16 wood-composite boards as pin-up wall in group-work halls"),
    "bookcase":       dict(w=0.90, d=0.35, h=2.00, seats=0, top="#efefea", frame="#efefea", chair=None,
                           src="[U] white floor-to-ceiling shelving, colourful books (UBT Library gallery)"),
    "auditorium seat row": dict(w=0.55, d=0.60, h=0.45, seats=1, top="#9b2a2a", frame="#cfa36f", chair="#9b2a2a",
                           src="[U] red upholstered auditorium seats, beech arm/back"),
    "kitchen counter": dict(w=1.0, d=0.70, h=0.90, seats=0, top="#d9dcdf", frame="#d9dcdf", chair=None,
                           src="[S] stainless kitchen line"),
    "serving counter": dict(w=1.0, d=0.60, h=1.05, seats=0, top="#d9dcdf", frame="#c9a36a", chair=None,
                           src="[S] buffet serving counter"),
    "stage":          dict(w=1.0, d=1.0, h=0.60, seats=0, top="#6b4f39", frame="#6b4f39", chair=None,
                           src="[S] timber stage"),
    "feature wall":   dict(w=1.0, d=0.01, h=2.80, seats=0, top="#dfe6ef", frame="#dfe6ef", chair=None, z=0.0,
                           src="[U] patterned feature wall"),
}

# ---------------------------------------------------------------- documented capacities (thesis text)
CAPACITY = {  # (zone set, level, room types) -> (min, max) students, source
    "B lecture halls":    (("W", "E"), "B", ("lecture",), (170, 190), "[T] p18 '3 salla te medha ... (170-190 studenta)'"),
    "G computer labs":    (("E",), "G", ("computer",), (90, 100), "[T] p16 'kabinetet per aplikim te kompjuterve (90-100 studenta)'"),
    "L1 group-work halls": (("W", "E"), "L1", ("studio",), (290, 320), "[T] p19 '2 salla te medha ... (290-320 studenta)'"),
    "G buffet":           (("W",), "G", ("buffet", "corridor"), (70, 80), "[T] p16 'kuzhina me byfe (70-80 studenta)'"),
}

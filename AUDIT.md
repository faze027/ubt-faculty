# Audit: rev 06 model vs thesis plans and the Notion reference

Method: the model is overlaid on the thesis plans p17–p20. Each page is registered automatically (`tools/register.py`, best fit of the west-wing outline to the dark wall lines). Each block's local metre grid is drawn over the plans (`tools/uvgrid.py`) so walls can be read in model coordinates. The crops are in `source/crops/uv_*.png`.

## Geometry errors found

| # | Where | Rev 06 | Thesis | Fix |
|---|---|---|---|---|
| G1 | East wing origin | ~1 m off in u and v | Outer wall faces on the grid | Origin moved to (59.27, −12.77) |
| G2 | Gallery block front at B/G/L1 | u = 10 | u = 8.0 (glazed front) | `C_GROUND_U0 = 8` |
| G3 | L2 library front | Square to the block | Slanted: u −1.9 at v 0 to u 0 at v 15.5; library u −1.9…8 | Slanted front |
| G4 | Gallery void | u 12–21, v 4–11.5 | u 9–21, v 4.5–12.3 (L1/L2); G strip u 9.3–21 | Corrected |
| G5 | East wing corridor | v 6.85–9.40 | v 6.40–9.15 | Per-wing corridor |
| G6 | Stairs | u 23.45–29.05 (5.6 m deep) | u 25.8–29.05; WCs u 23–29.05 | Corrected |

## Layout errors found (what "looks really bad")

- **Every wing end room spans the full width**, with no corridor past u ≈ 7.7. This applies at B/G/L2 in both wings. Rev 06 ran the corridor to the end wall.
- **L1 group-work halls are U-shaped around a closed corridor "tube".** Rev 06 had two separate halls.
- **G west wing:**
  - The buffet is one open hall (u 0.25–24, v 6.85–16) with no corridor walls.
  - The kitchen block is at u 8.3–16, v 11.5–16, with a serving counter in front of it.
  - Offices run along the south side, split at u 3.9 / 8 / 16 / 24.
  - The east end (u > 24) is part of the entrance hall, and the reception desk is there (L-shape, u 25–30).
- **G gallery block:**
  - An open hall with the glazed vestibule protruding at u 6–8.
  - Two indoor trees at the front.
  - A reception desk on the atrium strip.
  - A green wall at u 21 in front of the WCs.
- **B gallery block:** three rooms at u 8–15.5 (plant / generator / model store). Hall u 15.5–23.
- **Amphitheatre:**
  - The foyer is a 2 m strip outside the hall.
  - A link connects it to the west wing at v 7.5–10.5.
  - An external stair descends at the west corner.
- **Lecture rooms at L2:** seven (thesis "7 salla"). Rev 06 had them in the wrong bays.
- **Missing completely:**
  - Exterior walls
  - Windows
  - Curtain walls with mullions
  - Parapets (0.8 / 1.2 m)
  - The raised gallery roof with clerestory
  - The entrance plateau and ramp
  - The basement light-well excavation
  - Stairs with flights
  - The green wall

## Facade (thesis §1.6, p25)

- **70% wood-texture composite panel.** The thesis includes a photo of the actual panel; it is used as the texture.
- **Glass** at the main entrance front and the L2 library.
- **Metal sheet (llamarinë)** at the amphitheatre roof and cladding, the service entrance and the emergency stairs.
- **"Play of openings" on the long facades:** vertical window strips of varying width. They are visible as tall grey slots in section B-B.

## Drawing style vs Notion C-301

- Ducts were drawn as translucent blobs. The reference uses thin double-line outlines with a light fill, diffusers as squares with an X, and lights as small circles.
- Labels were boxed mixed-case text. The reference uses small uppercase labels with the area underneath.
- There were no exterior walls or windows. The reference draws a thick perimeter with mullions.
- The grid had bubbles on one side only and no dimension strings. The reference has bubbles on both sides, bay dimensions and a key plan.
- The 3D view used flat colour boxes. The reference uses a light Blender-style render with soft shadows, glass facades and white walls. Its exploded view has three labelled layers (Structure / MEP / Architecture) plus the stats card.

## Thesis conflicts kept (reported, not "fixed")

- The level marks (+0.60 / +3.80) give the ground floor 3.20 m floor-to-floor, but the drawing and its dimension chains suggest 3.80 m. The level marks are kept, so the ground-floor ceiling void stays tight.
- There is no passenger lift, only a stair platform lift. A lift is added (rule R22) at the west wing / gallery junction.

## Rev 07: interiors, materials and walk mode

### Audit layers (`python tools/audit.py`), result: FAIL 0, WARN 2
| Layer | Checks | Result |
|---|---|---|
| L1 coordination | R01–R23 clash and clearance rules, 6 agents | 0 open (round 4) |
| L2 thesis trace | every wall vs the thesis plan lines (0.30 m tolerance) | 2 WARN: kitchen walls WL-00026/27 (kept, see above) |
| L3 dimensions / GFA | grid, storey heights, C width 14.10 m, GFA | pass |
| L4 architecture | doors, stairs, rooms reachable, windows | pass |
| L5 interiors (new) | seat counts vs thesis text, furniture sizes vs spec (2 cm), furniture inside its room, no furniture–furniture or furniture–wall overlap, a whiteboard in every teaching room, source tag on every finish, wood colour ΔE ≤ 8 vs photo | pass |

### Seats vs thesis
| Group | Thesis | Model |
|---|---|---|
| B lecture halls (p18) | 170–190 | 178 |
| G computer labs (p16) | 90–100 | 96 |
| L1 group-work halls (p19) | 290–320 | 290 |
| G buffet (p16) | 70–80 | 76 |

### Fixes in this revision
- **Seam walls:** 14 partitions added where the wing rooms meet the central hall. These were missing, so you could see from Lecture 2-4 into the library. The G walls are shifted 0.62 m to sit on the thesis line.
- **Exterior walls:** now two layers. Timber cladding is on the outside and a white plastered inner leaf is on the inside, so window reveals read correctly from both sides.
- **Wood cladding:** the stitched photo crops are gone. The cladding is now one procedural texture (`tools/make_wood.py`):
  - 400 mm boards, end joints staggered every 1.2 m, continuous grain
  - calibrated to the median colour of the UBT photo (ΔE 3.4)
- **Furniture:** rows were clipped to their rooms and kept clear of door swings. Lecturer desks and lecterns no longer overlap, and studios have no lecturer desk.
- **Feature walls** were drawn at ground level, a viewer bug. They now hang on their walls.
- **Amphitheatre:**
  - The tiers are now walkable carpeted steps.
  - The site paving no longer covers the sunken hall.
  - The walk spot is the top row, looking at the stage.

Source tags: [T] thesis, [U] UBT photos (see `source/INTERIOR_REFERENCES.md`), [S] standard or assumed. No photos were found of the cafeteria, the offices or the WCs, so those rooms are [S].

## Rev 08: photoreal pass, MEP room by room

### Photoreal
- **Materials.** All are free CC0 PBR textures from Poly Haven: plaster, concrete, terrazzo, oak, carpet, metal and fabric, with albedo, normal and roughness maps. `tools/make_pbr.py` calibrates their colours to `finishes.py`. Sources are listed in `out/assets/SOURCES.md`.
- **Lighting.** The sky is an HDRI, and the sun comes from the HDRI's own brightest pixel. Shadows are soft and follow you in walk mode, and GTAO adds ambient occlusion. Interiors switch to a neutral room environment, so the white walls don't pick up a blue tint from the sky.
- **Furniture.** Chairs, stools, monitors and keyboards are now detailed models at real product size. **L6** measures them in the running viewer against data-sheet dimensions (±3 cm):
  - Monitor: P2422H class, 538 × 166 × 490 mm, with a cable-hole stand and a vented back. Screens show CAD, a desktop or a browser, and some are switched off.
  - Keyboard: KB216 class, 104 keycaps with legends, plus a mouse.
- **Chair fix.** The chair back used to start its outline from the origin, which made a 0.6 m solid wedge that went through the desks. That is fixed, the chairs are tucked in, and L5 now reports 0 chair backs through desks.
- **Wood v2.** `tools/make_wood.py` now produces:
  - six board tones taken from the Fig 16 photo (honey, straw, olive, amber, grey-brown, gold)
  - an embossed cathedral figure in a real normal map, plus a roughness map
  - knots and 5 mm shadow gaps

  The studio pin-up walls now use the same wood-composite boards.
- **Site.** The ground is plain grey (client request).

### MEP: every room has its own services (L7)
The Notion method splits services into MEP1 (air, heat, water) and MEP2 (power, light, data, life safety). Both now design every room from `ubt/services.py`. Each rule there cites its source standard:

| Service | Rule | Source |
|---|---|---|
| Fresh air | 7 l/s per person + 0.7 l/s per m², 140 l/s per diffuser; WC/kitchen/lab extract-led | EN 16798-1 Cat II |
| Light | 500 lx teaching/lab, 750 lx studios, 200 lx halls and WCs; lumen method with 4400 lm panels, UF 0.7, MF 0.8 | EN 12464-1 |
| Heat | fabric load at -17 °C (Prishtina); 1.3 kW type-22 radiators, or trench convectors in glazed halls; amphitheatre gets tier convectors | EN 12831-1 |
| Smoke detection | no point more than 7.5 m from a detector; at least 1 m from supply diffusers | BS 5839-1 |
| Emergency | exit signs over the exits; emergency luminaires on escape routes and in rooms over 60 m² | EN 1838 |
| Presence + CO2 | in every enclosed occupied room (demand-controlled ventilation) | EN 16798 |
| Power / data | wall double sockets by perimeter, floor boxes (4P+4D) under every computer seat, Wi-Fi 6 at 1 AP per 30 users | [S] |
| Water | WC pans, urinals and basins; kitchen sinks and dishwasher; lab and model sinks on the corridor wet wall; CW+HW branches from the riser; 110 mm drainage stacks in the wet wall; pumped sumps in the basement labs | BS 6465, EN 12056 |

- **Checker rules.** Two new rules feed the agents' fix loop:
  - R24: two ceiling terminals sharing one 600 mm tile.
  - R25: a room short of its brief.
- **Independent audit.** **L7** recounts every room from the model alone and writes `out/MEP_ROOMS.md` and `out/mep_rooms.csv`: 66 rooms × 12 checks.
- **Gaps L7 found that the agents' checker had missed**, now fixed:
  - unconnected sinks
  - offices short of sockets
  - an unheated amphitheatre
  - no sensors in the kitchen and amphitheatre
  - a foyer detector moved out of coverage by the 1 m rule
- **Result.** Coordination closes at 0 open issues, and L7 has 0 shortfalls.
- **Ceiling and finishes.**
  - All ceiling terminals are snapped flush into their room's ceiling plane by `snap_terminals` in `run.py`. Previously some sat 0.7 m below the ceiling.
  - Doors are oak veneer.
  - Sockets, sensors, Wi-Fi points and emergency lights are white.
  - Exit signs are lit green.
  - Sanitaryware is glazed ceramic; the kitchen sinks and dishwasher are stainless steel.

### Rev 08b: closed shell, no floating fittings (L8)
These are fixes for the client's screenshots: holes in the wall, being able to see through the floor, and floating lights. **L8** checks the *rendered* geometry from `out/viewer.html`, not just the model data:
- **a) Outer walls.** Every metre of every floor's outer edge must be closed by facade geometry at sill, mid and head height (`tools/envelope.py`).
  - Found a 4.74 m open stretch on G at the west-wing end. The amphitheatre plate touched the wing there, so the envelope routine assumed the amphitheatre closed the wall, but the hall's walls only enclose the 17 × 17 m hall. Its foyer link had no end walls.
  - Fix: the wings never rely on the amphitheatre for their own envelope. The foyer link is now glazed on its open edges.
- **b) Slabs in one plane.** No two slab faces may share a plane. The wing and gallery slabs overlapped by about 200 m² per floor, which showed as flickering white seams on the roof and floors. The viewer now clips them, so the gallery slab wins the seam.
- **c) Fittings.** Every ceiling fitting must touch its ceiling (±3 cm). Where a room has no ceiling, it must sit on the concrete soffit.
  - Found 354 fittings floating, from two causes:
    - Rooms without a ceiling (amphitheatre, foyer, stairs, plant rooms, store) placed fittings at floor + 2.8 m.
    - An older snapping routine hung every fitting below its ceiling and lifted the amphitheatre's under-seat diffusers out of the tiers.
  - Fixes:
    - The amphitheatre and foyer now have an acoustic ceiling, 1.7 m under the roof beams and clear of the mains.
    - Stairs, plant rooms and the store have surface-mounted fittings on the soffit.
    - One rule now applies everywhere (`snap_terminals`): recessed and flush with the ceiling, or surface-mounted on the soffit.
  - In the viewer, ceiling fittings move with the ceiling in the exploded view and hide when ceilings are switched off.
- **Other fixes:**
  - Room floors are now solid from both sides.
  - The wood facade is matte (roughness about 0.85), so it no longer mirrors the sky at street level.
- **Result:**
  - coordination: 0 open
  - L8: 0 outer-wall gaps, 0 m² slab overlap, 0 floating fittings
  - audit: FAIL 0, WARN 2 (the known kitchen walls)

### Rev 08c: closed risers, recessed emergency lights, all views re-rendered
- **Open riser shafts:** the studio had a black strip in the ceiling. It was the W-wing service riser, a 1.6 × 2.35 m notch cut out of the room and ceiling with no walls, so you could see up into the shaft. No riser on any floor (W, E, C electrical) had walls.
  - ARCH1 now encloses each riser in 100 mm EI60 blockwork on every side not already closed.
  - STRUCT2 added 57 fire sleeves where ducts leave the shafts.
  - New check **L8 d**: every riser must be walled on all four sides on every floor. Result: 0 open.
  - Riser walls are left out of the L2 thesis-trace check, because the thesis does not draw them at that scale.
- **"Hanging boxes" in the computer lab:** these were 300 × 300 × 40 mm emergency luminaires sitting edge to edge. They are now 160 mm recessed emergency downlights, drawn flush with the ceiling like the other fittings.
- **Orange pieces in the exploded view:** these are the LTHW radiators and convectors in the heating-water colour. They lift with the MEP layer as intended, so no change.
- **Result:**
  - coordination: 0 open, 5,754 elements
  - audit: FAIL 0, WARN 2 (the kitchen partitions, now numbered WL-00058/59)
  - L8: 0 envelope gaps, 0 slab overlap, 0 floating fittings, 0 open risers

### Rev 08d: roof lines, ground, exploded view, realism pass
- **Roof "glitch" lines:** on the top floor, 37 interior walls and the white inner lining of the facade stopped at exactly the roof-slab top (11.40 m). Two surfaces in one plane flicker, and the white wall tops showed through as lines. The amphitheatre's metal cladding did the same at 7.60 m.
  - Fix: inner leaves and partitions now stop at the slab soffit, and the outer cladding rises 5 mm past the slab.
  - New check **L8 e**: no wall, lining or cladding top may lie flush with a slab top it overlaps. Result: 0.
- **Ground holes:** the ground was cut to the whole building outline, including the 125 m² first-floor overhang at the entrance, where there is no ground floor, so you could see under the world.
  - Fix: the ground is now cut only to the ground-floor footprint.
  - New surfaces: a 7 m grey paver apron with a concrete kerb, then weathered grey concrete beyond. Both use CC0 Poly Haven textures already in `out/assets`.
  - New check **L8 f**: the ground may have no holes outside the ground-floor footprint. Result: 0 m².
- **Roof finish:** grey gravel ballast (CC0 texture) instead of a bare white slab.
- **Exploded view:**
  - It now shows all floors of all disciplines at once: structure on top, MEP in the middle, architecture below, with each floor opened up.
  - It uses realistic materials on a neutral studio backdrop. A slider in the panel controls how far it pulls apart.
- **Realistic services (realistic style):**
  - galvanised ductwork and cable trays
  - copper cold-water pipes
  - white-lagged hot-water pipes
  - foil-insulated heating pipes
  - grey uPVC drains
  - red-painted sprinkler pipe
  - Pipes are drawn round instead of as boxes, and clash markers (openings, sleeves) appear only in the Coordination style.
- **Camera look:**
  - a subtle bloom on genuinely bright things (light panels, glints)
  - a grade pass: gentle contrast, split tone, lens vignette, fine film grain
  - aerial haze at distance
- **Result:**
  - audit: FAIL 0, WARN 2
  - L8: 0 envelope gaps, 0 slab overlap, 0 floating fittings, 0 open risers, 0 flush tops, 0 m² of ground holes

### Rev 09: photoreal stills in Blender Cycles (free)
- **Blender 5.3.1:** installed from download.blender.org (GPL, free). The installer hash was verified by winget.
- **Pipeline:** `viewer.html?export` → `tools/glb_slim.py` → `tools/blender_render.py`. The model is the same one the viewer shows, so every audit result above holds for the renders.
- **Renders:** 9 views at 1920×1080 on the RTX 4050 (OptiX), about 14 min for the full set. Images are in `out/renders/blender/` and the scene is in `out/blender/ubt_faculty.blend`.
- **Cost:** EUR 0. Blender (GPL), the CC0 Poly Haven textures and HDRI, and three.js (MIT) are all free.

## Rev 10 — furniture detail + landscape (grass, trees)

- **Desk clutter** (`ubt/furnish3d.py` `clutter()`, deterministic per element id): laptops, notebooks + pens, paper stacks,
  mugs, steel bottles, pen pots, architect's lamps, A2 sheets + steel rules (studio), open books (library), plates (buffet),
  beakers (lab), desk and floor snake plants (offices). Furniture parts 9,677 → 12,521.
- New viewer models: laptop, mug, bottle, pencup, lamp, plant, floorplant, plate, beaker. **L6 now measures all of them**
  against real product envelopes (±3 cm); the floor plant was 1.38 m vs 1.25 m and was cut down.
- **Landscape** (`viewer.py` `site_data`): lawn to the horizon (CC0 grass texture), 5 m main path on the street-view axis,
  a 3 m campus loop 17 m off the facade, west footpath, a tree avenue (11 m centres, 7.5 m off the path axis) + 70 trees in
  groups 13–48 m from the building, 138 shrubs in a bed along the apron edge, 6 benches, 6 bins, 20 path lamps.
- Viewer trees/shrubs are smooth lumpy proxies; `views.json` carries the site plan so Blender swaps them for real
  CC0 Poly Haven models (`tools/get_polyhaven.py`) and scatters 3D grass with geometry nodes, denser near the building.
- Checks: run.py 0 open; audit FAIL 0 (WARN 2: WL-00058/59 kitchen partitions); L5 chair backs through desks 0;
  L8 all zero.

## Rev 10b — real CC0 trees / shrubs / street furniture, facade panel 1:1 with Fig 16

- **Poly Haven CC0 models downloaded** (user approved): 16 models, 183 MB, `out/assets/polyhaven/` via `tools/get_polyhaven.py`.
- **Packs split into variants**: footprints must really overlap (> 25 % of the smaller) to merge — `shrub_02` had been
  merged into one 6.5 m hedge. Kits (`modular_street_seating`, `metal_trash_can`) are built from named parts: one straight
  bench with back + armrests, one bin with handles (the round connector plates and lids were showing as discs).
- **Shrubs**: Poly Haven `shrub_02` is a sparse sapling (looked like weeds). Dense broadleaf shrubs are now built from the
  tree's own leaf sprays (`tools/ph_bush.py`): 1,500 leaves packed in a 1.4 x 1.25 m rounded mass, 3 variants, 201 bushes
  planted at 1.1-1.7 m centres along the apron edge.
- **Viewer** now shows the real models too: `tools/make_site_lod.py` (Blender) writes `out/assets/site_lod.glb` (38 MB):
  trees thinned to 10-14 % of leaf clusters (enlarged to keep the crown full) and decimated to 80k triangles
  (from 2.0 M / 1.1 M), bushes 24k. Leaves use alpha-test 0.22 so they survive mip-mapping at distance.
  Blender keeps the full-detail originals.
- **Blender**: 3D grass (mown, 0.12-0.4 m tufts, ~45 per m² near the building), lawn texture toned to a late-summer
  olive, a 260-tree belt at 95-240 m to break the horizon.
- **Facade wood (v3, `tools/make_wood.py`)**: the thesis photo shows stack-bonded tall panels of ONE sand colour with a
  deep pressed figure and hairline joints. Was: a 2.4 m tile of 6 staggered boards in 6 tones (visible repeat ~12x along a
  30 m facade). Now: a 9.6 x 4.8 m sheet of 100 unique 0.48 x 0.96 m panels, +-3 % tone, mean colour = photo
  (L5 dE check passes). Cladding pieces overlap 12 mm so no slits show the lining behind.
- Checks: audit FAIL 0 (WARN 2, kitchen partitions); L8 all zero.

## Rev 10c — building base sits on the ground

- Basement windows (1.95 m below to 0.10 m above ground) were cut by the paving. Each now has a 2 m deep light well
  with a flush galvanised 30 mm grating (1.0 m out, window width + 0.3 m), 84 wells in all.
- 350 mm gravel drainage strip with steel edging along every basement wall: a clear contact line at the plinth.
- Fair-faced concrete toned warmer / darker (#b9b3a8) so the plinth reads heavier than the paving instead of floating.
- Audit FAIL 0; L8 all zero. Full Blender set re-rendered (9 views, 1920x1080).

## Rev 10d — every door walkable, modern street lights

**Doors.** All 55 doors (single, double, fire and sliding glass) can now be walked through in walk mode (WASD).
- **What was wrong:** interior walls and glazed screens were drawn as solid boxes, with the open door leaf placed inside them. Walk mode's collision hit the wall behind every door.
- **Fix in the viewer** (`viewer.py`: `map_doors` / `cut_box` / `seg_span`):
  - each door finds the wall or glass screen it sits in
  - the opening is cut out of that element, leaving a pier each side and a lintel above
  - glass screens get door jambs and a head frame
  - doors in the exterior wall cut the cladding the same way
- **Fixes in the model** (`ubt/agents/arch1.py`):
  - **Amphitheatre double door:** moved from v 8.2 to v 7.2. Column A/16.95,8.525 stood in the middle of the doorway.
  - **Basement fire door** (boiler room): moved from v 2.0 to v 1.4. Column C/15.05,2.75 half-blocked it.
- **Amphitheatre landing:** the doors opened onto a 3.8 m drop, because the top tier stopped 1.2 m short of the wall. A carpeted top cross-aisle landing at foyer level now runs through to the door thresholds.
- **Check:** drove the real walk-mode step function (`walkStep`, 0.3 m body radius, 0.45 m step limit) through each doorway from both sides. 55 of 55 pass. The coordination loop still closes at 0 open issues.

**Street lights.** Poly Haven only has Victorian lamps (`street_lamp_01` and `street_lamp_02`, a wall bracket). The 20 site lights are now a modern LED column modelled in `tools/modern_lamp.py`, which needs no download and no licence. It is used both in the viewer LOD (`modern_lamp__0`) and in the Blender renders:
- 5.2 m tapered anthracite steel column, with root sleeve, flange plate and service door
- side arm with a 5° up-tilt
- 620 × 280 × 70 mm flat head with a glowing LED lens
- 624 triangles

Audit: FAIL 0, WARN 2 (WL-00058/59, unchanged).

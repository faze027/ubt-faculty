# UBT Faculty of Architecture & Civil Engineering: six-agent coordinated model

**Live 3D model:** https://faze027.github.io/ubt-faculty/  (orbit, section by level, jump to any room from the Visit list, walk with WASD)  
**Renders:** [`docs/renders/`](docs/renders/)

A rebuild of **Dardan Nila's 2016 UBT bachelor thesis** (*Fakulteti i Arkitekturës dhe Ndërtimtarisë*, UBT Lipjan campus, km 16 Konjuh), using the method from the Notion case study *From Six AI Agents to One Coordinated Office Fit-Out*:

- Six discipline agents write into **one shared model**.
- A deterministic **checker** (23 rules) finds where they disagree and routes each issue to the owner of the element that must move.
- The agents fix their own elements in **rounds until zero issues are open**.
- **Every output** is generated from that same model: sheets, section, cross-check, 3D view and quantities.

> Concept rebuild, not for construction. The architecture, levels and structure come from the thesis. The thesis has no MEP drawings, so all MEP here is designed at concept level.

## Result

| | |
|---|---|
| Elements in the model | **3,690** (ARCH1 108 · ARCH2 528 · STRUCT1 338 · STRUCT2 1,326 · MEP1 590 · MEP2 800) |
| Issues found in round 0 | **624** |
| Open issues by round | 624 → 51 → 51 → 12 → 2 → 2 → **0** (6 fix rounds) |
| Net room area | 4,250 m² |
| Ducts / pipes / cable tray | 1,313 m / 813 m / 526 m |
| Seats and workplaces | 932 |
| Lights / sprinkler heads / detectors / occupancy sensors | 625 / 120 / 65 / 35 |

Net room area per level compared with the thesis areas (rooms only, without walls):

| Level | Model | Thesis | Δ |
|---|---|---|---|
| B −3.20 | 960 m² | 1,030 m² | −7 % |
| G +0.60 (excl. amphitheatre) | ~977 m² | 1,038 m² | −6 % |
| L1 +3.80 | 945 m² | 939 m² | +1 % |
| L2 +7.60 | 1,085 m² | 1,065 m² | +2 % |

## What the coordination found (worth reading before anything else)

1. **The ground floor is too low for its services.** The thesis level marks (+0.60 / +3.80) give a **3.20 m** floor-to-floor height. Its own section quotes 3.60 m clear, which contradicts those marks. To reach 0 open issues, the agents had to:
   - lower 16 ceilings (rooms to 2.50 m, corridors to 2.30 m),
   - flatten ducts,
   - and add **56 beam web openings** for small services (≤ 200 mm).

   A structural engineer must confirm those openings. The cleaner fix is to raise G to 3.80 m, as on the other floors.
2. **There is no passenger lift.** The thesis shows only a stair platform lift. Rule R22 sent this to ARCH1, which added a lift in the gallery-block core. This is a **design change** to the thesis.
3. **Stacked pipes:** 11 supports had to become shared brackets clipped to the service above, because no free rod position existed.

## Outputs (`out/`)

| File | What it is |
|---|---|
| `C-300_B.png` … `C-303_L2.png` | Coordinated plan per level: all six agents, title block, agent key with counts, notes, symbols, open issues by round |
| `C-901_crosscheck.png` | Round-0 drafts in grey with a red circle on every one of the 624 issues, broken down by rule and by owner |
| `C-501_section.png` | Section A-A through the west wing, with a detail of the cramped ground-floor ceiling void |
| `UBT-FAN_coordination_set.pdf` | All sheets above in one PDF |
| `viewer.html` | three.js viewer with five views: 2D plan, lift to 3D, above the ceiling, exploded by discipline, round-0 cross-check. Also level filter, agent toggles, explode slider and hover IDs |
| `stats_card.png` | Summary card |
| `model.json`, `model_round00.json` | The shared model, final and as first drafted |
| `issues_round00.csv` … `issues_round06.csv` | Every issue in every round, with rule, owner, elements and location |
| `history.json`, `quantities.json` | Round history and quantities |

To open the viewer, serve the folder and open `http://localhost:8765/viewer.html`. It loads three.js from a CDN.

```powershell
python -m http.server 8765 --directory out
```

## How it is built

```
ubt/brief.py        everything taken from the thesis, tagged [T] text / [D] drawing / [M] measured / [A] assumed
ubt/model.py        the shared model, zone frames, floor plates, clash maths, relocation search
ubt/checker.py      23 rules + owner routing + escalation
ubt/agents/         arch1 struct1 (tier 1), arch2 mep1 mep2 (tier 2), struct2 (tier 3, reactive)
run.py              draft in tiers -> check -> route -> fix, until 0
sheets.py           sheets, section, cross-check, stats card
viewer.py           3D viewer
```

Regenerate everything:

```powershell
python run.py; python sheets.py; python viewer.py
```

**Geometry.** The building has four rotated blocks: the west wing (−4°), the gallery block (60°), the east wing (125°) and the amphitheatre (9.5°). Each block stores its elements in its own orthogonal frame (u along, v across), so checking and fixing stay axis-aligned. Drawings and 3D transform those coordinates to site coordinates. The wings are clipped by the gallery block exactly as on the thesis roof plan (measured at 12.79 px/m and cross-checked against the dimensioned lengths).

**Rules.**

| Rules | Check |
|---|---|
| R01–R09 | Hard clashes between structure, ducts, pipes and trays |
| R10 | Service below the ceiling |
| R11 | 25 mm clearance between services |
| R12 | 150 mm access above trays |
| R13 | Support spacing |
| R14 | Hanger rod through another service |
| R15 | Slab penetration |
| R16 | Fire-wall sleeve |
| R17 | Sprinkler coverage |
| R18 | Detector at least 1 m from a supply diffuser |
| R19 | Lighting density |
| R20 | Occupancy sensors |
| R21 | Foreign services in a stair or lift |
| R22 | Lift |
| R23 | Furniture blocking a door swing |

**Routing.** Each issue goes to the more flexible element. The order, from most rigid to most flexible, is: structure > drainage > duct mains > trays > pipes > sprinkler.

**Escalation.** When a service can't move after its owner reports it boxed in:
1. ARCH2 lowers the ceiling, but not below the minimum height.
2. If that isn't enough, STRUCT2 adds a beam web opening.

## Provenance and limits

- **From the thesis:**
  - levels, slab thickness, block sizes and bay dimensions, structural grid, gallery void and 10 m prestressed cantilever, steel gallery trusses at +13.55
  - room programme and floor areas
  - plant rooms (boiler, generator)
  - facade materials
- **Assumed:**
  - column and beam sizes
  - ceiling heights at G
  - the shaft positions
  - all MEP routing and sizes
  - sprinklers in the basement and amphitheatre
  - furniture layouts beyond what the plans show
- **Not modelled:** facade wall build-ups, the exact sizing of the amphitheatre rake, external works.

Checks are box-based (AABB), like a first-pass Navisworks run. A Revit or IFC model of this would need real family geometry.

## Walking inside (rev 07)
1. Serve the parent folder:
   ```
   python -m http.server 8765
   ```
2. Open `http://localhost:8765/viewer.html`.
3. Click **8 - Walk inside**, or choose a room from **Go to a room…**.
4. Controls:
   - **W A S D** to move
   - speed: **1 2 3 4** keys, **+ / -**, or the Speed bar: 1× walk (1.4 m/s), 2×, 4×, 8× (11 m/s); **Shift** doubles it
   - drag or click to look around
   - **Esc** to exit

Walls, furniture and glass block you at every speed: fast movement is split into 0.2 m steps, each one collision-checked. You can climb stairs and the amphitheatre tiers.

**Stairs and lights (rev 11).**
- The stairs are open between the two flights. The solid wall between the up and down flights is gone. Each flight has a frameless glass guard on its inner edge.
- Each step is a white body with an oak tread and a 25 mm nosing.
- Continuous sloped steel handrails run along both edges of each flight, 0.9 m above the nosings.
- Ceiling lights that hung in mid-air are fixed. A pendant with a gap above it now hangs from two thin steel cables. A fitting with no ceiling within 1.6 m (over the atrium and stair voids) is removed (6 hung on cables, 40 removed).
- With `--game`, the scene renders lighter: a pixel ratio of up to 1, no ambient occlusion, 3 indoor spotlights instead of 8, and a 2048 sun shadow map.

**Game (rev 10).** The game *For My Lashes* is built on this scene, in its own repo: https://github.com/faze027/for-my-lashes (play: https://faze027.github.io/for-my-lashes/).
- `python viewer.py --game <path>/index.html` writes the same scene with the viewer UI off and a hook (`window.G3`, `GAME_TICK`) for the game code.
- `GUARD_ONLY=1 blender -b --factory-startup -P tools/make_people.py -- ../assets_dl <out>` builds its camera-head guard: the CC0 male figure, beheaded, with run and punch animations.

**People (rev 09).** About 40 people are in the building in the realistic style:
- 17 seated on real desk, buffet and library chairs, some talking to their neighbour;
- 15 standing and talking in small groups in the hall, galleries, buffet and library;
- 6 walking back and forth along one side of corridors and halls.

How they're placed:
- Placement is computed from the model in `ubt/people.py`. Groups stand 0.8–2 m off a wall, at least 2.5 m from any door, and clear of furniture, columns, stairs and stairwells. Chairs touching a wall or column are skipped.
- People are not solid, so they can never block a route. A walker also stops when you stand in front of them.
- Each person has a soft contact shadow instead of a sun shadow, to keep the frame rate up.
- Clothes, hair, skin tone and height vary per person.

Where the figures come from:
- The source is two CC0 (public domain) packs by Quaternius: Universal Base Characters and Universal Animation Library. See `out/assets/PEOPLE_SOURCES.md`.
- The free bodies are base meshes. `tools/make_people.py` (Blender) dresses them: top, sleeves, trousers, shoes, smoothed anatomy, a slimmer build and three hairstyles each. It keeps six animations: idle, talking, walking (2), sitting and sitting-talking.
- To rebuild: `blender -b --factory-startup -P tools/make_people.py -- ../assets_dl out/assets`. The downloaded zips stay in `../assets_dl`, outside the repo.

**Getting everywhere (rev 08).**
- The C-block slabs now have real stairwell openings (`brief.stair_well`). Both dog-leg stairs run B → G → L1 → L2. The L2 landing has a glass guard and handrail around the well.
- Emergency lights in the stair rooms are wall-mounted, because the ceiling over the well is gone.
- The glazed entrance lobby has its inner sliding door into the hall.
- A short glazed link, a design change, joins the end of the west-wing G corridor to the amphitheatre foyer. The thesis shows the two blocks touching at 13.5°, with solid walls on both sides.
- `tools/walk_test.js` checks this with the viewer's own walk code. Run it from the page console: `await import('./walk_test.js'); await WTEST.all()`. It needs `out/walk_test.json`, made by `python tools/walk_check_data.py`. Last result:
  - 12/12 flights up and down.
  - All 59 rooms reachable from the entrance, and back.

**Deep links:**
- `#walk=N` opens at room spot N.
- `?clean` hides the side panel.

Interior finishes and furniture are listed in `ubt/finishes.py`, with sources. The photo references are in `source/INTERIOR_REFERENCES.md`. Renders are in `out/renders/`.

## Rev 08: photoreal + MEP per room
- `out/viewer.html` (serve `out/` over http): PBR materials, HDRI sky, soft shadows, AO, real-size chairs/monitors/keyboards, wood v2.
- `out/MEP_ROOMS.md` / `out/mep_rooms.csv`: what every room gets (air l/s, lux, kW, detectors, sockets, Wi-Fi, exits, water) and whether it meets its standard.
- **Audit layers:** L1 coordination, L2 thesis trace, L3 dimensions, L4 architecture, L5 interiors (chair backs vs desks), L6 real model sizes measured in the viewer, L7 MEP per room, L8 closed shell + no floating fittings (rendered geometry).
- **Free assets only:** Poly Haven CC0 textures + HDRI (listed in `out/assets/SOURCES.md`), three.js (MIT); everything else is procedural. The ground is plain grey (no grass/trees).
- Rebuild: `python run.py && python viewer.py && python tools/audit.py` (the L6 self-test needs the preview server on :8765).

## Rev 11: realism + speed (viewer)
- **Light:** Khronos PBR Neutral tone mapping (photographic contrast, true colour); indoors, eight 4000 K downlights follow you and sit in the nearest real ceiling fittings, so desks get pools of light and rooms fall off naturally instead of a flat fill; stronger contact shadows (GTAO).
- **Landscape:** the lawn no longer ends in a hard line: low hills, a belt of ~320 distant trees (cards rendered from the real tree models) and exponential haze; the lawn has drier and greener patches.
- **Speed:** collision checks only the triangles within 8 m of you (69 ms to 2 ms per step); site trees 13x lighter; shadows redrawn only when something changes; glass no longer re-renders the scene; resolution adapts to hold the frame rate on laptop GPUs and goes back to full sharpness when you stop.

## Photoreal stills in Blender (free)
Everything here is free: Blender (GPL), Cycles, the CC0 Poly Haven textures and HDRI, and three.js (MIT).
1. **Export.** Start the helper server: `python tools/export_server.py` (port 8766, localhost only). Then open `http://localhost:8766/viewer.html?export`.
   - The page writes `out/blender/model.glb` and `out/blender/views.json`.
   - views.json holds the exact camera of each standard view: exterior, street, roof, lecture 2-4, studio, computer lab, library, amphitheatre and entrance.
2. **Slim.** Run `python tools/glb_slim.py out/blender/model.glb`. It drops duplicate textures and stores photos as JPEG (337 MB → 15 MB, geometry unchanged). It writes `model_slim.glb`; rename that to `model.glb`.
3. **Render.** Run `blender -b -P tools/blender_render.py -- [--views 04_studio,...] [--preview]`.
   - Uses Cycles on the GPU (OptiX on the RTX 4050), the same sky as the viewer plus a matching sun, real glass, and LED panels as actual light sources. Tone mapping is AgX with medium-high contrast, and images are denoised.
   - Output goes to `out/renders/blender/*.png`, plus `out/blender/ubt_faculty.blend`, which you can open in Blender to orbit, move cameras or re-light.
   - `--preview` renders at 960×540 with 64 samples, in about 20 s per view.
   - A full render is 1920×1080, with 192 samples for exteriors and 384 for interiors.

### Real trees and grass (optional, free)

`python tools/get_polyhaven.py` downloads ~183 MB of CC0 models from Poly Haven (trees, shrubs, grass clumps,
benches, bins) into `out/assets/polyhaven/`. `tools/blender_render.py` picks them up automatically (full detail);
`blender -b -P tools/make_site_lod.py` writes the light versions the browser viewer loads (`out/assets/site_lod.glb`).
Dense shrubs are built from the tree's leaf sprays (`tools/ph_bush.py`). Street lights are a modern LED column modelled in
`tools/modern_lamp.py` (Poly Haven only has Victorian ones). Without the downloads everything still works
with simple proxy trees.


**Walk mode:** every door is drawn open, and its opening is cut out of the wall, so you can walk through any doorway with WASD.

To update the live site: `python viewer.py && python tools/publish_site.py`, then commit and push `docs/`.

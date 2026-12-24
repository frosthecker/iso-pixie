# Pixel Traks iso farm generator — working notes

Deliverable: `/home/mknav/Projects/pixel-traks-source/iso_farm_generator.py` (+ `test_barn.png`).
Working/preview artifacts: `/home/mknav/Projects/iso_farm_work/`.

## Done

### Step 1 — native 128px (zoom=2) renderer
- Exact 2:1 projection (`screen_x = x - y`, `screen_y = (x + y) // 2 - z`) with
  internal `zoom=2` on 128x128 canvases so details/outlines are true 1px.
- `IsoCanvas._inv()` inverse screen-to-design mapping; surface rasterizers,
  ground discs, ring walls, cylinders, wheels, pumpkins scaled for zoom.
- Automatic top-light shading, 1px dark silhouette outline, dithered
  transparent-only ground shadows, NEAREST save.
- `test_barn.png` regenerated and verified crisp 128x128 RGBA
  (`sha256 c6961c74...`).

### Step 2.1 — 2D sub-sprites rewritten at native detail
- `draw_chicken` (~14x12px), `draw_sheep` (tufts + dark face), `draw_pig`
  (compact 13x10px) + new `draw_piglet` (10x7px), dithered `smoke_puff`.
- `draw_arch_door`, `draw_root_cellar` (dome, grass/wildflowers, window, vent).
- `draw_crop_plant` rewritten for all 14 crops x 4 growth stages.
- `draw_sheaf`, `draw_corn_shock`, `draw_sack`, `draw_apple_crate`.
- Smokehouse puffs scaled with zoom plus extra wisp.

### Step 2.2 — building differentiation (13 buildings)
- Barn: golden thatch (reference look).
- Hay Barn: weathered timber, weathered thatch, golden bales inside, loose
  golden bale outside front-left + shadow.
- Chicken Coop: cream plaster walls with timber framing, terracotta tile roof.
- Pigsty: pale timber shelter, weathered terracotta tiles, piglet + 2 sows,
  reordered trough.
- Cowshed: plaster walls, mossy turf roof with tufts + wildflowers.
- Sheepfold: weathered timber/thatch shelter, hay pile, 4 sheep respread;
  lighter dry-stone ring split into back/front arcs (`iso_ring_wall(..., arc=...)`)
  so the flock sits properly inside the wall.
- Granary: terracotta tiles, cream plaster, 2 burlap sacks front-left with
  muted wheat-ear stencil.
- Corn Crib: weathered timber/thatch, golden corn bands between slats,
  vertical + horizontal slats.
- Oast House: dark slate shingle pyramid + cowl.
- Smokehouse: stone + terracotta tiles + chimney/smoke.
- Root Cellar: turf dome.
- Tool Shed: slate shingle roof.
- Bee House: pale wood shingle roof; grass patch with 2 outlined straw skep
  hives + 3 wildflowers; stacked 3-super box hive with metal lid, dark entry
  slots, landing board; compact striped bees; stacked golden boxes under
  verandah.

### Step 2 verification
Rendered and inspected `buildings.png`, `looks.png`, `crops.png`,
`growth.png`, `field.png` plus 6-12x zooms. All 13 buildings read as distinct
silhouettes/materials; 14 crops + 4 growth stages are clean.

### Step 3 — remaining 19 props implemented (30 total)
- `hay_wagon`: plank bed, spoked near/far wheels, twin shafts, heaped hay.
- `milk_churns`: 3 metal churns with bands/lids/lug handles on stone slab.
- `milking_stool`: splayed 3-leg stool with rope grip + milk pail.
- `butter_churn`: hooped barrel churn, dasher T-grip, side crank, butter pat.
- `cider_press`: grey deck, dark frame posts, pale apple basket with red mash
  + pressing plate, threaded screw, lever, amber juice barrel, loose apples.
- `pumpkin_pile`: 4 pumpkins/squash on straw bed.
- `apple_crates`: 2 stacked crates + front crate + loose apples.
- `seed_sacks`: 5 burlap sacks, spilled grain, tin scoop.
- `feed_trough`: legs, raised ends, grain/fodder heap, iron centre strap.
- `hay_rack`: slatted posts/rails with hay packed inside.
- `chicken_feeder`: wooden grain dish, metal hopper with red band + knob.
- `egg_baskets`: 2 wicker baskets (dark + pale) with contrast eggs + windfall.
- `cold_frame`: timber frame, soil bed with seedling rows, propped glass lid.
- `watering_cans`: galvanised + teal cans, spouts/roses, handles, droplets/puddles.
- `vine_trellis`: lattice trellis, leafy grape vines, 5 purple clusters.
- `weathervane`: stone plinth, post, compass bars, arrow, iron rooster.
- `farm_sign`: post with painted heart + pumpkin board, lower plank, rocks/grass.
- `sheep_hurdles`: 3 woven wattle hurdles in pen corner + wool tufts.
- `rabbit_hutch`: legged timber hutch, wire mesh, hay doorway, shingle roof,
  pixel rabbit.
- `draw_apple_crate` gained optional `colors` ramp for crate variety.
- Cleaned dead code in `draw_prop_hand_pump` and `draw_prop_bale_stack`.

### Step 4 — barn looks + full pack generation
- `BARN_LOOKS = ("new", "weathered", "snowy")`.
- `generate_pack(out_dir)` writes:
  - `test_barn.png`
  - `buildings/` (13 files; `barn.png` = new + 12 others)
  - `barn_looks/` (`barn_new.png`, `barn_weathered.png`, `barn_snowy.png`)
  - `crops/` (14 mature) and `crops/stages/` (56 stages)
  - `props/` (30)
  - `fields/field_demo.png` (496x280)
  - `sheets/`: `buildings.png`, `barn_looks.png`, `crops.png`,
    `growth_stages.png`, `props.png`, `field_demo.png`
- CLI keeps `--out-dir` and `--test-only`; `test-only` writes only
  `test_barn.png`.
- Verified full pack: 13 buildings, 3 barn looks, 14 crops, 56 stages, 30
  props, 6 sheets; all sprites 128x128 RGBA; repo `test_barn.png` hash matches
  regenerated output.

## Working commands
- Verification sheets: `python3 /home/mknav/Projects/iso_farm_work/render_sheets.py`
  -> `~/Projects/iso_farm_work/sheets/`
- Full pack into work dir:
  `python3 iso_farm_generator.py --out-dir /home/mknav/Projects/iso_farm_work/pack`
  (run from `/home/mknav/Projects/pixel-traks-source`)
- Test sprite only:
  `python3 iso_farm_generator.py --out-dir <dir> --test-only`

## Notes
- Repo root should contain only the deliverable `iso_farm_generator.py` and
  `test_barn.png` from this task; all previews/pack outputs live under
  `~/Projects/iso_farm_work/`.
- Unrelated pre-existing Godot edits in the repo were left untouched.

### Step 5 — full 2:1 terrain tileset, manifest & pack integration
- Added complete terrain kit in `iso_farm_generator.py` (shared 64x96 canvas,
  top-diamond anchor `(32, 40)`, zoom=2, 16-unit footprint):
  - `terrain/base/` (26): grass base + 5 variations, soil/farmland, sand,
    paths/floors, deep/shallow water x3 frames, lily-pads/reeds.
  - `terrain/transitions/` (282 = 6 sets x 47 Blob-47 masks): dirt path, cobble,
    plowed soil and sand shore over grass; water shore over sand/grass with
    shoreline foam; bit order N=1..NW=128 clockwise, reduced masks asserted 47.
  - `terrain/cliffs/` (32): level 1/2 tops, straight edges NE/NW/SE/SW, outer
    corners N/E/S/W, inner corners N/E/S/W, sea walls SW/SE/S.
  - `terrain/ramps/` (16): grass ramps, dirt ramps, stone steps, wood stairs in
    NE/NW/SE/SW (high-side direction).
  - `terrain/bridges/` (12): wood/stone x NE_SW/NW_SE x left_end/middle/right_end.
  - `terrain/fences/` (48): 16 cardinal masks each (N=1,E=2,S=4,W=8) for wooden
    post-and-rail fence, stone low wall and trimmed hedge.
- `generate_terrain_pack()` writes all 416 PNGs, `terrain_manifest.json`
  (tile name/category/bitmask, bitmask systems, grid/anchor/projection and
  Godot metadata), 11 terrain contact sheets and 7 terrain demo scenes under
  `sheets/` (`terrain_base`, `terrain_blob_*` x6, `terrain_cliffs`,
  `terrain_ramps`, `terrain_bridges`, `terrain_fences`, `terrain_demo_*`).
- `generate_pack()` now also emits terrain; CLI adds `--terrain-only`;
  `--test-only` still writes only `test_barn.png`.
- Verified full pack in `~/Projects/iso_farm_work/pack`: 13 buildings, 3 barn
  looks, 14 crops, 56 stages, 30 props, 416 terrain tiles, 24 sheets; all
  terrain PNGs RGBA 64x96; manifest paths match disk 1:1; `test_barn.png`
  sha256 still `c6961c74...efeba2`; repo root clean (no `__pycache__`).

### Step 6 — true multi-level cliff / ramp / stair elevation revision
- Reworked `render_terrain_cliff()` to system A: every elevated tile carries
  its own raised grass top at `z = H` (world H=8 -> 16px screen at zoom=2 for
  level 1; H=16 -> 32px for level 2) directly above its vertical earth face.
  `straight_SW/SE` = visible front-left/front-right walls, `straight_NE/NW` =
  back-edge rims, `outer_S/W/E` = raised convex corners with walls + rims,
  `outer_N` = back rims only, sea walls add the existing water apron.
- Inner corners are solid L-shaped raised plateau tiles: elevated top at
  `z = H` with the cut-out quadrant as low grass at `z = 0`, exterior raised
  faces + interior notch walls from `0..H`, and 1px outlines on all faces.
- Rewrote `_cliff_face_color()`: replaced horizontal plank stripes with
  multi-scale mottled earth clusters, subtle warped strata, segmented wandering
  vertical root crevices, jittered periodic boulders/fieldstones and 14
  wrapped pebbles. Added jagged turf overhang (`_cliff_grass_lip_depth()`:
  ~0.78–1.52 world units = 2–3px screen) with a 1px dark shadow beneath it.
- Ramps/stairs now use `fringe=True` side skirts so the grass lip follows the
  earth skirt (grass + dirt ramps); ramp height stays `RAMP_HEIGHT = 8.0`
  (16px screen) and `STAIR_STEPS = 4`, high edges flush at `z = 8` with
  level-1 plateau tops in the 2:1 projection (verified with isolated and
  in-map junction composites for grass ramp, dirt ramp, stone steps, wood
  stairs).
- Fixed demo scene clipping: `_terrain_scene()` now auto-fits full 64x96 tile
  canvases (including raised cliff overlays and sea-wall aprons) with padding;
  `origin` kept for signature compatibility but ignored. Updated
  `_terrain_demo_cliffs()` to system A with automatic cliff-kind selection and
  ramps/stairs overlaid on grass base at low cells.
- Re-verified inner corner composites (N/E/S/W) in elevated maps: no
  background gaps or outline seams.
- Regenerated full pack in `~/Projects/iso_farm_work/pack`: still 13 buildings,
  3 barn looks, 14 crops, 56 stages, 30 props, 416 terrain tiles (26 base,
  282 transitions, 32 cliffs, 16 ramps, 12 bridges, 48 fences), 24 sheets;
  manifest paths match disk 1:1; all terrain PNGs RGBA 64x96; `test_barn.png`
  sha256 unchanged `c6961c74abb6df26bef5695e10e6289812bd9dc266e3719260469a2c77efeba2`;
  repo root has no `__pycache__`.
- Dev previews for this revision live in
  `~/Projects/iso_farm_work/terrain_dev/` (`cliff_v2_x3.png`,
  `demo_cliffs_v2.png`, junction crops `j_*_x4.png`, `iso_map_*`, etc.).

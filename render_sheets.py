"""Render verification sheets for iso_farm_generator.py.

Run:  python3 /home/mknav/Projects/iso_farm_work/render_sheets.py
Writes contact sheets and zoomed previews into ./sheets/.
"""
import sys
from pathlib import Path

REPO = "/home/mknav/Projects/pixel-traks-source"
sys.path.insert(0, REPO)
import iso_farm_generator as g
from PIL import Image

OUT = Path(__file__).resolve().parent / "sheets"
OUT.mkdir(parents=True, exist_ok=True)

# 13 buildings
items = [(g.BUILDING_LABELS[kind], g.render_building(kind)) for kind in g.BUILDING_DRAWERS]
g.make_contact_sheet(items, cols=5, title="FARM BUILDINGS", path=OUT / "buildings.png")

# barn looks
looks = [("NEW BARN", g.render_barn("new")),
         ("WEATHERED BARN", g.render_barn("weathered")),
         ("SNOWY BARN", g.render_barn("snowy"))]
g.make_contact_sheet(looks, cols=3, title="BARN LOOKS", path=OUT / "looks.png",
                     cell_w=164, cell_h=160)

# crops
crops = [(g.CROP_LABELS[c], g.render_crop(c, 3)) for c in g.CROPS]
g.make_contact_sheet(crops, cols=5, title="CROPS", path=OUT / "crops.png")

# growth stages
growth = []
for crop in g.GROWTH_CROPS:
    for st in g.CROP_STAGES:
        growth.append((f"{crop.upper()} {st.upper()}",
                       g.render_crop(crop, g.CROP_STAGES.index(st))))
g.make_contact_sheet(growth, cols=4, title="GROWTH STAGES", path=OUT / "growth.png",
                     cell_w=142, cell_h=150)

# props (all 30)
props = [(g.PROP_LABELS[name], g.render_prop(name)) for name in g.PROP_DRAWERS]
g.make_contact_sheet(props, cols=6, title="FARM PROPS", path=OUT / "props.png",
                     cell_w=150, cell_h=150)

# field
field = g.render_field(g.FIELD_LAYOUT)
field.save(OUT / "field.png")

# big upscaled individual previews (3x)
for kind in g.BUILDING_DRAWERS:
    g.render_building(kind).resize((384, 384), resample=Image.NEAREST).save(OUT / f"b_{kind}.png")
for crop in g.CROPS:
    g.render_crop(crop, 3).resize((384, 384), resample=Image.NEAREST).save(OUT / f"c_{crop}.png")
for name in g.PROP_DRAWERS:
    g.render_prop(name).resize((384, 384), resample=Image.NEAREST).save(OUT / f"p_{name}.png")

# nearest-neighbour zoomed crops for pixel-level inspection
for kind in ("bee_house", "sheepfold", "granary", "cowshed"):
    img = g.render_building(kind)
    bbox = img.getbbox()
    crop = img.crop(bbox)
    scale = max(1, 520 // max(crop.width, crop.height))
    crop.resize((crop.width * scale, crop.height * scale), resample=Image.NEAREST).save(
        OUT / f"zoom_{kind}.png")

bee = g.render_building("bee_house")
bee.crop((28, 88, 70, 118)).resize((42 * 12, 30 * 12), resample=Image.NEAREST).save(
    OUT / "zoom_bee_hives.png")

new_props = ["hay_wagon", "milk_churns", "milking_stool", "butter_churn", "cider_press",
             "pumpkin_pile", "apple_crates", "seed_sacks", "feed_trough", "hay_rack",
             "chicken_feeder", "egg_baskets", "cold_frame", "watering_cans", "vine_trellis",
             "weathervane", "farm_sign", "sheep_hurdles", "rabbit_hutch"]
for name in new_props:
    img = g.render_prop(name)
    crop = img.crop(img.getbbox())
    scale = max(2, 420 // max(crop.width, crop.height))
    crop.resize((crop.width * scale, crop.height * scale), resample=Image.NEAREST).save(
        OUT / f"zoom_{name}.png")

print("sheets written to", OUT)

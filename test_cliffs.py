import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
out.mkdir(parents=True, exist_ok=True)
items = []
for name, kind, lvl in g.CLIFF_TILE_SPECS:
    img = g.render_terrain_cliff(kind, lvl)
    img.save(out / f"{name}.png")
    items.append((name.replace("cliff_", "").replace("_", " ").upper(), img))
g.make_contact_sheet(items, cols=8, title="CLIFF TILES", path=out / "cliff_sheet.png",
                     cell_w=76, cell_h=92, margin_x=12, margin_top=36, margin_bottom=12, label_scale=1)
# zoomed sheet of key tiles
keys = ["cliff_top_1", "cliff_top_2", "cliff_straight_NE_1", "cliff_straight_SW_1",
        "cliff_outer_S_1", "cliff_outer_S_2", "cliff_inner_S_1", "cliff_seawall_SW_1", "cliff_seawall_S_1"]
zitems = []
for n in keys:
    im = Image.open(out / f"{n}.png")
    bb = im.getbbox()
    crop = im.crop(bb)
    zitems.append((n.replace("cliff_", "").replace("_", " ").upper(),
                   crop.resize((crop.width * 3, crop.height * 3), Image.NEAREST)))
g.make_contact_sheet(zitems, cols=3, title="CLIFF ZOOM X3", path=out / "cliff_zoom.png",
                     cell_w=230, cell_h=220, margin_x=12, margin_top=36, margin_bottom=12, label_scale=1)
print("ok")

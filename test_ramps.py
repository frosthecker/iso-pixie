import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
items = []
zitems = []
for name, kind, d in g.RAMP_TILE_SPECS:
    img = g.render_terrain_ramp(kind, d)
    img.save(out / f"{name}.png")
    label = f"{kind.replace('_',' ')} {d}".upper()
    items.append((label, img))
    bb = img.getbbox()
    crop = img.crop(bb)
    zitems.append((label, crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST)))
    print(name, img.size, bb)
g.make_contact_sheet(items, cols=4, title="RAMPS & STAIRS", path=out / "ramp_sheet.png",
                     cell_w=80, cell_h=94, margin_x=14, margin_top=36, margin_bottom=12, label_scale=1)
g.make_contact_sheet(zitems, cols=4, title="RAMPS & STAIRS X2", path=out / "ramp_zoom.png",
                     cell_w=150, cell_h=160, margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)

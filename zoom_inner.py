import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
keys = ["cliff_inner_N_1","cliff_inner_E_1","cliff_inner_S_1","cliff_inner_W_1",
        "cliff_outer_N_1","cliff_outer_E_1","cliff_outer_W_1","cliff_straight_NE_1"]
items = []
for n in keys:
    im = Image.open(out / f"{n}.png")
    items.append((n.replace("cliff_","").replace("_"," ").upper(), im.resize((im.width*3, im.height*3), Image.NEAREST)))
g.make_contact_sheet(items, cols=4, title="INNER/OUTER X3", path=out / "inner_zoom.png",
                     cell_w=200, cell_h=300, margin_x=8, margin_top=36, margin_bottom=8, label_scale=1)

import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
out.mkdir(parents=True, exist_ok=True)
items = []
for name, cat in g.BASE_TERRAIN_TILES:
    img = g.render_terrain_base(name)
    img.save(out / f"{name}.png")
    items.append((name.replace("_", " ").upper(), img))
    print(name, img.size, img.getbbox())
g.make_contact_sheet(items, cols=6, title="BASE TERRAIN", path=out / "base_sheet.png", cell_w=96, cell_h=106, margin_x=20, margin_top=40, margin_bottom=18)
# tiling test: 6x6 grass tiles at 32/16 offsets, on dark bg to see gaps
tw, th = 64, 96
W, H = 64*4, 96 + 16*6 + 40
im = Image.new("RGBA", (W, H), (60, 70, 110, 255))
base = g.render_terrain_base("grass_base")
for j in range(5):
    for i in range(5):
        x = 16 + (i - j) * 32 + 60
        y = 30 + (i + j) * 16
        im.alpha_composite(base, (x, y))
im.save(out / "tile_test.png")
print("done")

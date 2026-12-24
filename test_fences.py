import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image

out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
out.mkdir(parents=True, exist_ok=True)
items, zitems = [], []
for name, fset, mask in g.FENCE_TILE_SPECS:
    img = g.render_terrain_fence(fset, mask)
    img.save(out / f"{name}.png")
    label = name.replace("_", " ").upper()
    items.append((label, img))
    bb = img.getbbox()
    if bb:
        crop = img.crop(bb)
        zitems.append((label, crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST)))
    print(name, img.size, bb)

g.make_contact_sheet(items, cols=8, title="FENCE / WALL / HEDGE AUTO-TILES (16 MASKS EACH)",
                     path=out / "fence_sheet.png", cell_w=82, cell_h=84,
                     margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)
g.make_contact_sheet(zitems[:16], cols=4, title="WOOD FENCE X2", path=out / "fence_wood_zoom.png",
                     cell_w=160, cell_h=140, margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)
g.make_contact_sheet(zitems[16:32], cols=4, title="STONE WALL X2", path=out / "fence_wall_zoom.png",
                     cell_w=160, cell_h=140, margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)
g.make_contact_sheet(zitems[32:], cols=4, title="HEDGE X2", path=out / "hedge_zoom.png",
                     cell_w=160, cell_h=140, margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)

# Demo scenes: place networks of fences per set on grass
def mask_for(i, j, cells):
    m = 0
    if (i, j-1) in cells: m |= g.FENCE_N
    if (i+1, j) in cells: m |= g.FENCE_E
    if (i, j+1) in cells: m |= g.FENCE_S
    if (i-1, j) in cells: m |= g.FENCE_W
    return m

def make_demo(fset, path):
    W, H = 9, 9
    # an L-shape plus cross and T and isolated post
    cells = set()
    for i in range(1, 5): cells.add((i, 2))       # horizontal-ish run (E-W)
    for j in range(2, 7): cells.add((4, j))       # vertical run
    cells.add((7, 2)); cells.add((8, 2))          # small branch
    cells.add((4, 1))
    # cross at (7,5)
    cells |= {(7,5), (6,5), (8,5), (7,4), (7,6)}
    # T at (1,5)
    cells |= {(1,5), (1,4), (2,5)}
    cells.add((1, 7))  # isolated
    origin = (150, 30)
    Wd = origin[0] + (W + H) * 16 + 120
    Hd = origin[1] + (W + H) * 8 + 120
    img = Image.new("RGBA", (Wd, Hd), (70, 96, 120, 255))
    base = g.render_terrain_base("grass_base")
    order = sorted(((i, j) for j in range(H) for i in range(W)), key=lambda ij: (ij[0] + ij[1], ij[1]))
    for i, j in order:
        x = origin[0] + (i - j) * 32 - 32
        y = origin[1] + (i + j) * 16 - 40
        img.alpha_composite(base, (x, y))
        if (i, j) in cells:
            m = mask_for(i, j, cells)
            # connectors to off-grid neighbors
            if i == 0: m &= ~g.FENCE_W
            if j == 0: m &= ~g.FENCE_N
            tile = g.render_terrain_fence(fset, m)
            img.alpha_composite(tile, (x, y))
    img.save(out / path)
    return img

for fset, fn in (("fence_wood", "fence_demo_wood.png"), ("wall_stone", "fence_demo_wall.png"), ("hedge", "fence_demo_hedge.png")):
    im = make_demo(fset, fn)
    print(fn, im.size)

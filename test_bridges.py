import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
out.mkdir(parents=True, exist_ok=True)
items, zitems = [], []
for name, kind, axis, seg in g.BRIDGE_TILE_SPECS:
    img = g.render_terrain_bridge(kind, axis, seg)
    img.save(out / f"{name}.png")
    label = f"{kind} {axis} {seg}".upper()
    items.append((label, img))
    bb = img.getbbox()
    if bb:
        crop = img.crop(bb)
        zitems.append((label, crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST)))
    print(name, img.size, bb)
g.make_contact_sheet(items, cols=3, title="BRIDGES", path=out / "bridge_sheet.png",
                     cell_w=90, cell_h=108, margin_x=14, margin_top=36, margin_bottom=12, label_scale=1)
g.make_contact_sheet(zitems, cols=3, title="BRIDGES X2", path=out / "bridge_zoom.png",
                     cell_w=150, cell_h=140, margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)

def render_scene(w, h, base_fn, overlay_fn, origin=(120, 30)):
    W = origin[0] + (w + h) * 16 + 120
    H = origin[1] + (w + h) * 8 + 120
    img = Image.new("RGBA", (W, H), (58, 78, 96, 255))
    order = sorted(((i, j) for j in range(h) for i in range(w)), key=lambda ij: (ij[0] + ij[1], ij[1]))
    for i, j in order:
        x = origin[0] + (i - j) * 32 - 32
        y = origin[1] + (i + j) * 16 - 40
        b = base_fn(i, j)
        if b is not None:
            img.alpha_composite(b, (x, y))
        o = overlay_fn(i, j)
        if o is not None:
            img.alpha_composite(o, (x, y))
    return img

# Demo 1: wood bridge along y (NE_SW) over river rows j=3..5, column i=5
w, h = 9, 10
water_rows = {3, 4, 5}
def base1(i, j):
    if j in water_rows:
        return g.render_terrain_base("water_shallow_0" if j == 4 else "water_deep_0")
    return g.render_terrain_base("grass_base")
def over1(i, j):
    if i != 5:
        return None
    if j == 5: return g.render_terrain_bridge("wood", "NE_SW", "left_end")
    if j == 4: return g.render_terrain_bridge("wood", "NE_SW", "middle")
    if j == 3: return g.render_terrain_bridge("wood", "NE_SW", "right_end")
    return None
img = render_scene(w, h, base1, over1)
img.save(out / "bridge_demo_wood.png")

# Demo 2: stone bridge along x (NW_SE) over river columns i=4..6, row j=5
w, h = 11, 9
water_cols = {4, 5, 6}
def base2(i, j):
    if i in water_cols:
        return g.render_terrain_base("water_shallow_0" if i == 5 else "water_deep_0")
    return g.render_terrain_base("grass_base")
def over2(i, j):
    if j != 5:
        return None
    if i == 4: return g.render_terrain_bridge("stone", "NW_SE", "left_end")
    if i == 5: return g.render_terrain_bridge("stone", "NW_SE", "middle")
    if i == 6: return g.render_terrain_bridge("stone", "NW_SE", "right_end")
    return None
img2 = render_scene(w, h, base2, over2, origin=(150, 30))
img2.save(out / "bridge_demo_stone.png")
print("demos", img.size, img2.size)

import sys
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
keys = [n for n, k, l in g.CLIFF_TILE_SPECS if l == 1]
zitems = []
for n in keys:
    im = Image.open(out / f"{n}.png")
    bb = im.getbbox()
    crop = im.crop(bb)
    zitems.append((n.replace("cliff_", "").replace("_", " ").upper(),
                   crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST)))
g.make_contact_sheet(zitems, cols=4, title="CLIFF L1 ZOOM X2", path=out / "cliff_l1_zoom.png",
                     cell_w=160, cell_h=180, margin_x=10, margin_top=36, margin_bottom=10, label_scale=1)
# composed demo: plateau with level 1, various edges and outer corners
W, H = 14, 11
elev = [[0]*W for _ in range(H)]
# main plateau
for j in range(2, 6):
    for i in range(2, 7):
        elev[j][i] = 1
# extend right to make outer corners / straights
for j in range(4, 8):
    for i in range(5, 10):
        elev[j][i] = 1
# remove a cell to create inner/pit
elev[5][4] = 0
# second small hill
for j in range(7, 9):
    for i in range(1, 4):
        elev[j][i] = 1

def tile_for(i, j):
    e = elev[j][i]
    if e == 0:
        # grass with some variation
        k = (i*13 + j*7) % 23
        nm = "grass_base"
        if k == 3: nm = "grass_wildflowers"
        elif k == 8: nm = "grass_clover"
        elif k == 11: nm = "grass_pebbles"
        elif k == 15: nm = "grass_tufts"
        elif k == 20: nm = "grass_worn"
        return g.render_terrain_base(nm)
    def high(di, dj):
        ni, nj = i+di, j+dj
        return 0 <= ni < W and 0 <= nj < H and elev[nj][ni] > 0
    # +x = SE, +y = SW, -y = NE, -x = NW
    low_se = not high(1, 0)
    low_sw = not high(0, 1)
    low_ne = not high(0, -1)
    low_nw = not high(-1, 0)
    if low_se and low_sw:
        kind = "outer_S"
    elif low_sw:
        kind = "straight_SW"
    elif low_se:
        kind = "straight_SE"
    elif low_ne and low_nw:
        kind = "outer_N"
    elif low_ne:
        kind = "outer_E"  # SE wall + NE rim? but no SE wall here... placeholder
    elif low_nw:
        kind = "outer_W"
    else:
        kind = "top"
    return g.render_terrain_cliff(kind, 1)

origin = (150, 30)
Wd = origin[0] + (W + H) * 16 + 120
Hd = origin[1] + (W + H) * 8 + 120
img = Image.new("RGBA", (Wd, Hd), (70, 96, 120, 255))
order = sorted(((i, j) for j in range(H) for i in range(W)), key=lambda ij: (ij[0] + ij[1], ij[1]))
for i, j in order:
    tile = tile_for(i, j)
    x = origin[0] + (i - j) * 32 - 32
    y = origin[1] + (i + j) * 16 - 40
    img.alpha_composite(tile, (x, y))
img.save(out / "cliff_demo.png")
img.crop((80, 20, 480, 300)).resize((800, 560), Image.NEAREST).save(out / "cliff_demo_zoom.png")
print("ok", img.size)

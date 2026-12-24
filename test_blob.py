import sys, math
sys.path.insert(0, "/home/mknav/Projects/pixel-traks-source")
import iso_farm_generator as g
from pathlib import Path
from PIL import Image
out = Path("/home/mknav/Projects/iso_farm_work/terrain_dev")
out.mkdir(parents=True, exist_ok=True)

def render_map(w, h, cell_fn, origin=(140, 40), bg=(56, 70, 96, 255)):
    W = origin[0] + (w + h) * 16 + 80
    H = origin[1] + (w + h) * 8 + 110
    img = Image.new("RGBA", (W, H), bg)
    order = sorted(((i, j) for j in range(h) for i in range(w)), key=lambda ij: (ij[0] + ij[1], ij[1]))
    for i, j in order:
        tile = cell_fn(i, j)
        if tile is None: continue
        x = origin[0] + (i - j) * 32 - 32
        y = origin[1] + (i + j) * 16 - 40
        img.alpha_composite(tile, (x, y))
    return img

def blob_demo(setname, w=12, h=9):
    def occ(i, j):
        cx, cy = w/2, h/2
        # pond + path-ish irregular island
        d1 = ((i - 3.2)/3.2)**2 + ((j - 3.0)/2.2)**2
        d2 = ((i - 8.3)/3.0)**2 + ((j - 5.8)/2.4)**2
        # a winding strip
        strip = abs(j - (4.5 + 1.3*math.sin(i*0.8))) < 1.0 and 1 <= i <= w-2
        return d1 < 1.0 or d2 < 1.0 or strip
    def cell(i, j):
        o = occ(i, j)
        if not o:
            # some grass variations
            k = (i*7 + j*13) % 17
            names = ["grass_base"]*11 + ["grass_clover","grass_wildflowers","grass_pebbles","grass_tufts","grass_worn","grass_base"]
            return g.render_terrain_base(names[k])
        nbrs = []
        for dx, dy, bit in ((0,-1,1),(1,-1,2),(1,0,4),(1,1,8),(0,1,16),(-1,1,32),(-1,0,64),(-1,-1,128)):
            ni, nj = i+dx, j+dy
            if 0 <= ni < w and 0 <= nj < h and occ(ni, nj):
                nbrs.append(True)
            else:
                nbrs.append(False)
        mask = g.blob_mask_for_neighbors(nbrs)
        return g.render_terrain_blob(setname, mask)
    return render_map(w, h, cell)

setname = "dirt_path_over_grass"
items = [(str(m), g.render_terrain_blob(setname, m)) for m in g.BLOB47_MASKS]
g.make_contact_sheet(items, cols=8, title=setname.upper().replace("_"," "), path=out/"blob_dirt_47.png", cell_w=72, cell_h=68, margin_x=14, margin_top=36, margin_bottom=14, label_scale=1)
for s in g.BLOB_SETS:
    img = blob_demo(s)
    img.save(out / f"demo_{s}.png")
    print(s, img.size)

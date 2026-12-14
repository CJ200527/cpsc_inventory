"""Build the admin and staff launcher icons from the CPSC seal.

The seal artwork ships on a plain white square. This script keys the white
canvas out (flood fill from the border, so white INSIDE the seal survives),
lifts the seal with a soft drop shadow, and lays it on a rounded tile - navy
blue for the admin launcher, deep green for the staff launcher.

Outputs (run from the project root):
    static/img/cpsc_app.ico          16-256 px, used by the Desktop shortcut
    static/img/cpsc_app_256.png      taskbar icon of the running window
    <staff source>/staff_app.ico     embedded into CPSC Staff Inventory.exe
    <staff source>/staff_app_256.png

Usage: python tools/icons/build_app_icons.py [--staff-dir PATH]
"""

import argparse
import os
from collections import deque

from PIL import Image, ImageChops, ImageDraw, ImageFilter

PROJECT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEAL = os.path.join(PROJECT, "vibe_images",
                    "cpsc_seal_clean_v2_1797010597788_6dba8006.png")
SIZE = 1024
ICON_SIZES = [256, 128, 64, 48, 32, 24, 16]

THEMES = {
    "admin": {"top": (10, 42, 83), "bottom": (13, 71, 161),
              "ring": (83, 197, 241)},
    "staff": {"top": (13, 58, 36), "bottom": (21, 96, 50),
              "ring": (52, 140, 88)},
}


def keyed_seal(path):
    """Return the seal cropped to its artwork with the white canvas removed."""
    img = Image.open(path).convert("RGBA")
    w, h = img.size
    px = img.load()

    # 1. Mask of near-white pixels (the printed canvas, plus white details).
    white = Image.new("L", (w, h), 0)
    wp = white.load()
    for y in range(h):
        for x in range(w):
            r, g, b, _ = px[x, y]
            if r >= 232 and g >= 232 and b >= 232:
                wp[x, y] = 255

    # 2. Flood from the border: only white connected to the canvas edge is
    #    background. White trapped inside the seal (letters, highlights) stays.
    outside = white.copy()
    op = outside.load()
    seen = bytearray(w * h)
    queue = deque()
    for seed in [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)] \
            + [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)]:
        x, y = seed
        if op[x, y] == 255 and not seen[y * w + x]:
            seen[y * w + x] = 1
            queue.append(seed)
    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and op[nx, ny] == 255 \
                    and not seen[ny * w + nx]:
                seen[ny * w + nx] = 1
                queue.append((nx, ny))

    # 3. Alpha = 0 on the outside. The 1-px ring where the artwork's dark frame
    #    meets the white canvas is 200-240 gray; left opaque it reads as a
    #    white halo. Un-composite it from white: alpha = 1 - min(r,g,b)/255
    #    and solve the true color back out of c = a*F + (1-a)*255.
    alpha = Image.new("L", (w, h), 255)
    ap = alpha.load()
    rgb = img.load()
    for y in range(h):
        row = y * w
        for x in range(w):
            if seen[row + x]:
                ap[x, y] = 0

    def near_outside(x, y, reach=3):
        for dy in range(-reach, reach + 1):
            yy = y + dy
            if yy < 0 or yy >= h:
                continue
            for dx in range(-reach, reach + 1):
                xx = x + dx
                if 0 <= xx < w and seen[yy * w + xx]:
                    return True
        return False

    for y in range(h):
        for x in range(w):
            if seen[y * w + x]:
                continue
            r, g, b, _ = rgb[x, y]
            if min(r, g, b) < 190 or not near_outside(x, y):
                continue
            a = 255 - min(r, g, b)
            if a == 0:
                ap[x, y] = 0
                continue
            ap[x, y] = a
            f = []
            for c in (r, g, b):
                v = (c - (255 - a)) * 255 // a
                f.append(max(0, min(255, v)))
            rgb[x, y] = (f[0], f[1], f[2], 255)

    alpha = alpha.filter(ImageFilter.GaussianBlur(1.2))

    seal = img.copy()
    seal.putalpha(alpha)
    return seal.crop(seal.getbbox())


def rounded_mask(size, radius_ratio):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=int(size * radius_ratio), fill=255)
    return mask


def build(theme_name, seal):
    theme = THEMES[theme_name]
    tile = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    grad = Image.new("RGBA", (SIZE, SIZE))
    gp = grad.load()
    top, bottom = theme["top"], theme["bottom"]
    for y in range(SIZE):
        t = y / (SIZE - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(SIZE):
            gp[x, y] = color + (255,)
    tile.paste(grad, (0, 0), rounded_mask(SIZE, 0.22))

    # Thin ring just inside the tile edge.
    ring = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    inset = int(SIZE * 0.035)
    ImageDraw.Draw(ring).rounded_rectangle(
        (inset, inset, SIZE - inset - 1, SIZE - inset - 1),
        radius=int(SIZE * 0.19), outline=theme["ring"] + (210,),
        width=max(2, int(SIZE * 0.006)))
    tile.alpha_composite(ring)

    # Lift the seal: an ambient shadow, a tight contact shadow, and a light
    # rim above it. On a dark tile a shadow alone barely shows; the lit top
    # edge is what makes the badge read as raised rather than pasted on.
    target = int(SIZE * 0.66)
    scale = target / max(seal.size)
    logo = seal.resize(
        (max(1, round(seal.width * scale)), max(1, round(seal.height * scale))),
        Image.LANCZOS)
    pos = ((SIZE - logo.width) // 2,
           (SIZE - logo.height) // 2 + int(SIZE * 0.005))

    ambient = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ambient.paste((0, 0, 0, 100), (pos[0], pos[1] + int(SIZE * 0.034)), logo)
    ambient = ambient.filter(ImageFilter.GaussianBlur(int(SIZE * 0.028)))
    tile.alpha_composite(ambient)

    contact = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    contact.paste((0, 0, 0, 190), (pos[0], pos[1] + int(SIZE * 0.015)), logo)
    contact = contact.filter(ImageFilter.GaussianBlur(int(SIZE * 0.010)))
    tile.alpha_composite(contact)

    # Lit top edge: the silhouette shifted up, minus the seal itself, so the
    # highlight only shows ABOVE the artwork (a full-outline glow would read
    # as another white halo).
    shift = int(SIZE * 0.012)
    raised = Image.new("L", (SIZE, SIZE), 0)
    raised.paste(logo.getchannel("A"), (pos[0], pos[1] - shift))
    rim = ImageChops.subtract(raised, logo.getchannel("A"))
    rim = rim.filter(ImageFilter.GaussianBlur(max(1, int(SIZE * 0.002))))
    highlight = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    highlight.paste((255, 255, 255, 255), (0, 0),
                    rim.point(lambda v: v * 85 // 255))
    tile.alpha_composite(highlight)

    tile.alpha_composite(logo, pos)
    return tile


def save_icon(tile, ico_path, png_path):
    big = tile.resize((256, 256), Image.LANCZOS)
    big.save(png_path, "PNG")
    tile.resize((256, 256), Image.LANCZOS).save(ico_path, "ICO",
                                                sizes=[(s, s) for s in ICON_SIZES])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--staff-dir", default=r"C:\CPSC Production Office "
                        r"Inventory System\3. Staff Application for Another PC "
                        r"(through IP Address)\source")
    args = parser.parse_args()

    seal = keyed_seal(SEAL)
    print("seal artwork size:", seal.size)

    admin = build("admin", seal)
    save_icon(admin, os.path.join(PROJECT, "static", "img", "cpsc_app.ico"),
              os.path.join(PROJECT, "static", "img", "cpsc_app_256.png"))
    print("wrote static/img/cpsc_app.ico and cpsc_app_256.png")

    staff = build("staff", seal)
    if os.path.isdir(args.staff_dir):
        save_icon(staff, os.path.join(args.staff_dir, "staff_app.ico"),
                  os.path.join(args.staff_dir, "staff_app_256.png"))
        print("wrote staff icons to", args.staff_dir)
    else:
        print("staff dir not found, skipped:", args.staff_dir)

    preview = Image.new("RGBA", (560, 280), (238, 243, 248, 255))
    preview.alpha_composite(admin.resize((256, 256), Image.LANCZOS), (16, 12))
    preview.alpha_composite(staff.resize((256, 256), Image.LANCZOS), (288, 12))
    preview.save(os.path.join(PROJECT, "vibe_images", "icons_v4_preview.png"))
    print("wrote vibe_images/icons_v4_preview.png")


if __name__ == "__main__":
    main()

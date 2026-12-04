#!/usr/bin/env python3
"""Build Mini App art for Café Baras from the extracted TTS card sheets.

Café cards are dual-purpose: the top is the café card, the bottom is a
customer. We keep only the café top for café thumbnails (the Mini App draws
the customer desires from cafebaras.py), and use full cards for Special
Guests and Counters. Run with the repo's PIL libs on PYTHONPATH.
"""
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
sys.path.insert(0, BOT)
import cafebaras as C

ASSETS = os.path.join(ROOT, "assets")
OUT = os.path.join(BOT, "assets", "cafebaras", "images")
COVERS = os.path.join(BOT, "assets", "shared", "images", "covers")
CELL_W, CELL_H = 744, 1039
CAFE_H = 820


def sheet(name):
    return Image.open(os.path.join(ASSETS, name + "-face.png")).convert("RGB")


def cell(image, col, row):
    x, y = col * CELL_W, row * CELL_H
    return image.crop((x, y, x + CELL_W, y + CELL_H))


def save(image, path, size=None, quality=84):
    if size:
        image = image.resize(size, Image.LANCZOS)
    image.save(path, "WEBP", quality=quality, method=6)
    print(os.path.relpath(path, BOT), image.size)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(COVERS, exist_ok=True)
    sheets = {"deck8": sheet("deck8"), "deck9": sheet("deck9"),
              "deck7": sheet("deck7"), "deck4": sheet("deck4")}
    for key, ids in C.CAFE_GROUPS:
        sprite = C.sprite_of(ids[0])
        card = cell(sheets[sprite["sheet"]], sprite["col"], sprite["row"])
        save(card.crop((0, 0, CELL_W, CAFE_H)),
             os.path.join(OUT, "cafe_%s.webp" % key), quality=82)
    for gid in C.GUESTS:
        sprite = C.sprite_of(gid)
        card = cell(sheets[sprite["sheet"]], sprite["col"], sprite["row"])
        save(card, os.path.join(OUT, "guest_%d.webp" % gid),
             size=(372, 520), quality=82)
    for cid in C.COUNTERS:
        sprite = C.sprite_of(cid)
        card = cell(sheets[sprite["sheet"]], sprite["col"], sprite["row"])
        save(card, os.path.join(OUT, "counter_%d.webp" % cid),
             size=(372, 520), quality=84)
    cover = cell(sheets["deck8"], 0, 0)
    cover.resize((480, 670), Image.LANCZOS).save(
        os.path.join(COVERS, "cafebaras.jpg"), "JPEG", quality=90)
    print(os.path.relpath(os.path.join(COVERS, "cafebaras.jpg"), BOT),
          (480, 670))
    tile = Image.open(os.path.join(ASSETS, "tile-2.png")).convert("RGBA")
    bg = Image.new("RGBA", tile.size, (15, 23, 42, 255))
    bg.alpha_composite(tile)
    save(bg.convert("RGB"), os.path.join(OUT, "cafebaras-bg.webp"),
         size=(566, 566))


if __name__ == "__main__":
    main()

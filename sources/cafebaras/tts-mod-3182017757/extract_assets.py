"""Download every asset referenced by mod.json (Cafe Baras TTS mod).

Usage: python3 extract_assets.py
Writes files into ./assets/ and a machine-readable ./assets-manifest.json.
"""
import hashlib
import json
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets")
UA = "Mozilla/5.0 (compatible; boardgamebot-cafebaras/1.0)"

# Human descriptions for the sheets we care about (by deck number).
DESCRIPTIONS = {
    "deck8": "Cafe card sheet 1/2 (7x6 grid, cafe card ids 800-841).",
    "deck9": "Cafe card sheet 2/2 (7x6 grid, cafe card ids 900-941).",
    "deck4": "Counter cards (2x2 grid, 4 capybara cafe owners).",
    "deck7": "Special Guest cards (4x3 grid, 12 cards).",
    "deck15": "Equipment micro-expansion cards (4x2 grid, 8 cards).",
    "deck13": "Single reference/promo card (1x1).",
    "deck14": "Single reference/promo card (1x1).",
    "deck16": "Single reference/promo card (1x1).",
}

# Roles that are just decorative table props (all share one or two images).
PROP_ROLES = {"table", "sky"}


def roles_for(obj, deck_key=None):
    name = obj.get("Name", "")
    if deck_key is not None:
        return [f"deck{deck_key}-{kind}" for kind in ("face", "back")]
    if name == "Custom_Tile":
        return ["tile"]
    if name == "Custom_PDF":
        return ["rulebook"]
    return []


def collect(save):
    found = {}  # url -> {"roles": set, "descriptions": set}

    def add(url, role, desc=None):
        if not url:
            return
        entry = found.setdefault(url, {"roles": [], "descriptions": []})
        if role not in entry["roles"]:
            entry["roles"].append(role)
        if desc and desc not in entry["descriptions"]:
            entry["descriptions"].append(desc)

    for idx, obj in enumerate(save.get("ObjectStates", [])):
        name = obj.get("Name")
        decks = obj.get("CustomDeck") or {}
        if decks:
            for key, deck in decks.items():
                stem = DESCRIPTIONS.get(f"deck{key}", f"deck{key}")
                add(deck.get("FaceURL"), f"deck{key}-face", stem)
                add(deck.get("BackURL"), f"deck{key}-back", stem)
        ci = obj.get("CustomImage") or {}
        if name == "Custom_Tile":
            add(ci.get("ImageURL"), "tile", "Table token / decorative tile.")
            add(ci.get("ImageSecondaryURL"), "tile", "Table token / decorative tile.")
        pdf = obj.get("CustomPDF") or {}
        if pdf:
            add(pdf.get("PDFUrl"), "rulebook", "Official Cafe Baras rulebook PDF.")
        if obj.get("TableURL"):
            add(obj["TableURL"], "table", "Custom table texture.")
        if obj.get("SkyURL"):
            add(obj["SkyURL"], "sky", "Custom skybox texture.")
    return found


def main():
    save = json.load(open(os.path.join(HERE, "mod.json"), encoding="utf-8"))
    found = collect(save)
    os.makedirs(OUT, exist_ok=True)

    # Order: sheets first, then rulebook, then props.
    def sort_key(item):
        url, meta = item
        return (0 if any(r.startswith("deck") for r in meta["roles"]) else
                1 if "rulebook" in meta["roles"] else 2, url)

    manifest = []
    used = set()
    for url, meta in sorted(found.items(), key=sort_key):
        role = meta["roles"][0]
        ext = ".pdf" if "rulebook" in meta["roles"] else ".png"
        base = role.replace("-face", "-face").replace("-back", "-back")
        filename = base + ext
        n = 1
        while filename in used:
            n += 1
            filename = f"{base}-{n}{ext}"
        used.add(filename)
        dest = os.path.join(OUT, filename)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        with open(dest, "wb") as f:
            f.write(data)
        manifest.append({
            "file": filename,
            "url": url,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest()[:16],
            "roles": meta["roles"],
            "description": " ".join(meta["descriptions"]),
        })
        print(f"{filename:24} {len(data):>10}  {', '.join(meta['roles'])}")

    with open(os.path.join(HERE, "assets-manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    print(f"\n{len(manifest)} assets -> {OUT}")


if __name__ == "__main__":
    main()

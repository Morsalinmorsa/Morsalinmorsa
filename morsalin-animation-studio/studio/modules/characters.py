"""Module 3 - Character creator.

A character is a small JSON file (species, colours, eye size, height, chubbiness, outline, accessory, voices).
build_recipe() turns it into a rig of separate body-part pivots and toon-shaded parts. Blender then builds
it with a thick ink outline on every part, so the character looks like a 2D cartoon inside the 3D world.
Every part (head, eyes, pupils, brows, mouth, ears, arms, legs, tail) is animated independently.

Species "human" makes a cartoon person: body = shirt colour, belly = skin, accent = hair colour, plus
"pants" colour and a "hair_style" (short, spiky, long, ponytail, bun, curly, bald with side tufts).
"""
SPECIES = ["human", "cat", "bunny", "bear", "pup", "fox"]
HAIR_STYLES = ["short", "spiky", "long", "ponytail", "bun", "curly", "bald"]
ACCESSORIES = ["none", "scarf", "glasses", "hat", "bow"]
UNIT_HEIGHT = 1.30       # height of the recipe at scale 1

DEFAULT = {"name": "New Character", "species": "cat", "body": "#F2994A", "belly": "#FFF1DC", "accent": "#FF7B93",
           "eye_size": 1.0, "height": 1.0, "chubby": 1.0, "outline": 1.0, "accessory": "none", "accessory_color": "#3AA0FF",
           "voices": {"edge_en": "en-US-AnaNeural", "edge_bn": "bn-BD-NabanitaNeural", "kokoro": "af_heart"},
           "pitch": "+0Hz", "rate": "+0%", "pants": "#3B4A6B", "hair_style": "short", "noun": ""}


def normalize(spec):
    c = dict(DEFAULT)
    c.update(spec or {})
    c["voices"] = {**DEFAULT["voices"], **(spec or {}).get("voices", {})}
    if c["species"] not in SPECIES:
        c["species"] = "cat"
    if c["hair_style"] not in HAIR_STYLES:
        c["hair_style"] = "short"
    if c["accessory"] not in ACCESSORIES:
        c["accessory"] = "none"
    for k, lo, hi in (("eye_size", 0.6, 1.6), ("height", 0.5, 2.0), ("chubby", 0.7, 1.5), ("outline", 0.0, 2.5)):
        c[k] = max(lo, min(hi, float(c[k])))
    return c


def hex_to_linear(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in srgb]


def build_recipe(spec):
    """Return pivots (empties to animate) and parts (meshes) for one character."""
    c = normalize(spec)
    w, e, sp = c["chubby"], c["eye_size"], c["species"]
    col = {"body": hex_to_linear(c["body"]), "belly": hex_to_linear(c["belly"]), "accent": hex_to_linear(c["accent"]),
           "acc": hex_to_linear(c["accessory_color"]), "eye": [0.92, 0.92, 0.92], "pupil": [0.012, 0.010, 0.015],
           "mouth": [0.25, 0.02, 0.03], "dark": [0.03, 0.02, 0.02], "cheek": [1.0, 0.35, 0.42], "white": [1, 1, 1],
           "pants": hex_to_linear(c["pants"]), "shoe": [0.06, 0.04, 0.035]}
    if sp == "human":
        if c.get("style") == "blocky":
            return _blocky(c, col)
        return _toon(c, col) if c.get("style") == "toon" else _human(c, col)
    P = []   # pivots: name, parent, loc

    def pv(name, parent, loc):
        P.append({"name": name, "parent": parent, "loc": list(loc)})
    pv("root", None, (0, 0, 0))
    pv("body", "root", (0, 0, 0))
    pv("head", "body", (0, 0, 0.66))
    for s, side in ((-1, "L"), (1, "R")):
        pv(f"hip_{side}", "body", (s * 0.13 * w, 0, 0.26))
        pv(f"shoulder_{side}", "body", (s * 0.255 * w, 0, 0.56))
        pv(f"eye_{side}", "head", (s * 0.145, -0.29, 0.36))
        pv(f"pupil_{side}", f"eye_{side}", (0, -0.035, -0.012))
        pv(f"brow_{side}", "head", (s * 0.15, -0.315, 0.535 + 0.03 * (e - 1)))
        pv(f"ear_{side}", "head", (0, 0, 0))
    pv("mouth", "head", (0, -0.333, 0.135))
    pv("tail", "body", (0, 0.22, 0.32))

    parts = []

    def part(name, parent, shape, loc, scale, color, rot=(0, 0, 0), outline=1.0, emit=False):
        parts.append({"name": name, "parent": parent, "shape": shape, "loc": list(loc), "scale": list(scale),
                      "rot": list(rot), "color": color, "outline": outline, "emit": emit})
    # body
    part("torso", "body", "sphere", (0, 0, 0.42), (0.27 * w, 0.23 * w, 0.27), "body")
    part("belly", "body", "sphere", (0, -0.115 * w, 0.40), (0.185 * w, 0.13, 0.195), "belly", outline=0)
    # head
    hs = 1.06 if sp == "bear" else 1.0
    part("skull", "head", "sphere", (0, 0, 0.30), (0.385 * hs, 0.33 * hs, 0.33), "body")
    part("muzzle", "head", "sphere", (0, -0.265, 0.17), (0.165, 0.09, 0.105), "belly", outline=0.6)
    part("nose", "head", "sphere", (0, -0.352, 0.235), (0.05, 0.034, 0.034), "dark" if sp != "bunny" else "accent", outline=0.5)
    part("cheek_L", "head", "sphere", (-0.225, -0.245, 0.13), (0.06, 0.02, 0.034), "cheek", outline=0)
    part("cheek_R", "head", "sphere", (0.225, -0.245, 0.13), (0.06, 0.02, 0.034), "cheek", outline=0)
    for side in ("L", "R"):
        s = -1 if side == "L" else 1
        part(f"eyewhite_{side}", f"eye_{side}", "sphere", (0, 0, 0), (0.098 * e, 0.05, 0.128 * e), "eye", outline=0.7, emit=True)
        part(f"pupilball_{side}", f"pupil_{side}", "sphere", (0, 0, 0), (0.056 * e, 0.03, 0.076 * e), "pupil", outline=0, emit=True)
        part(f"shine_{side}", f"pupil_{side}", "sphere", (0.022 * e, -0.026, 0.03 * e), (0.02 * e, 0.01, 0.025 * e), "white", outline=0, emit=True)
        part(f"browbar_{side}", f"brow_{side}", "sphere", (0, 0, 0), (0.075, 0.018, 0.02), "dark", outline=0)
        # ears
        if sp in ("cat", "fox"):
            tall = 1.35 if sp == "fox" else 1.0
            part(f"earouter_{side}", f"ear_{side}", "cone", (s * 0.205, 0.0, 0.56), (0.12, 0.075, 0.17 * tall), "body", rot=(0, s * 22, 0))
            part(f"earinner_{side}", f"ear_{side}", "cone", (s * 0.2, -0.045, 0.545), (0.07, 0.03, 0.11 * tall), "accent", rot=(0, s * 22, 0), outline=0)
        elif sp == "bunny":
            part(f"earouter_{side}", f"ear_{side}", "sphere", (s * 0.11, 0.02, 0.78), (0.075, 0.045, 0.27), "body", rot=(0, s * 10, 0))
            part(f"earinner_{side}", f"ear_{side}", "sphere", (s * 0.11, -0.012, 0.77), (0.04, 0.02, 0.2), "accent", rot=(0, s * 10, 0), outline=0)
        elif sp == "bear":
            part(f"earouter_{side}", f"ear_{side}", "sphere", (s * 0.27, 0.02, 0.53), (0.095, 0.05, 0.095), "body")
            part(f"earinner_{side}", f"ear_{side}", "sphere", (s * 0.27, -0.02, 0.53), (0.05, 0.02, 0.05), "accent", outline=0)
        else:  # pup: floppy ears
            part(f"earouter_{side}", f"ear_{side}", "sphere", (s * 0.33, 0.0, 0.40), (0.075, 0.05, 0.17), "accent", rot=(0, s * 28, 0))
        # arms and legs
        part(f"arm_{side}", f"shoulder_{side}", "sphere", (0, 0, -0.13), (0.064 * w, 0.064 * w, 0.15), "body")
        part(f"hand_{side}", f"shoulder_{side}", "sphere", (0, 0, -0.265), (0.072, 0.072, 0.07), "belly" if sp in ("cat", "pup") else "body")
        part(f"leg_{side}", f"hip_{side}", "sphere", (0, 0, -0.08), (0.082 * w, 0.082 * w, 0.11), "body")
        part(f"foot_{side}", f"hip_{side}", "sphere", (0, -0.05, -0.2), (0.09, 0.125, 0.056), "belly" if sp != "bear" else "body")
    # mouth: open cavity + an ink lip line that bends into a smile / frown
    part("mouthopen", "mouth", "sphere", (0, 0.004, -0.02), (0.07, 0.03, 0.055), "mouth", outline=0.5, emit=True)
    part("mouthline", "mouth", "smile", (0, -0.012, 0), (1, 1, 1), "dark", outline=0)
    # tail
    if sp == "cat":
        for i, (y, z, r) in enumerate(((0.06, 0.02, 0.06), (0.15, 0.1, 0.055), (0.2, 0.22, 0.05), (0.2, 0.34, 0.055))):
            part(f"tail{i}", "tail", "sphere", (0, y, z), (r, r, r * 1.3), "body" if i < 3 else "belly")
    elif sp == "fox":
        part("tail0", "tail", "sphere", (0, 0.18, 0.12), (0.12, 0.22, 0.12), "body", rot=(-40, 0, 0))
        part("tail1", "tail", "sphere", (0, 0.33, 0.25), (0.08, 0.08, 0.08), "belly")
    elif sp == "bunny":
        part("tail0", "tail", "sphere", (0, 0.03, 0.0), (0.09, 0.09, 0.09), "belly")
    elif sp == "pup":
        part("tail0", "tail", "sphere", (0, 0.07, 0.1), (0.04, 0.04, 0.14), "body", rot=(-30, 0, 0))
    else:
        part("tail0", "tail", "sphere", (0, 0.02, 0.0), (0.06, 0.06, 0.06), "body")
    # accessory
    a = c["accessory"]
    if a == "scarf":
        part("scarf", "body", "torus", (0, 0, 0.635), (0.23 * w, 0.2 * w, 0.32), "acc")
        part("scarftail", "body", "sphere", (0.09, -0.17 * w, 0.5), (0.05, 0.025, 0.12), "acc", rot=(0, -15, 0))
    elif a == "glasses":
        for s in (-1, 1):
            part(f"lens{s}", "head", "ring", (s * 0.145, -0.345, 0.36), (0.118 * e, 0.118 * e, 0.12), "acc", rot=(90, 0, 0), outline=0)
        part("bridge", "head", "sphere", (0, -0.355, 0.39), (0.035, 0.009, 0.009), "acc", outline=0)
    elif a == "hat":
        part("hatbrim", "head", "cyl", (0, 0, 0.6), (0.3, 0.3, 0.02), "acc")
        part("hattop", "head", "cyl", (0, 0, 0.7), (0.19, 0.19, 0.1), "acc")
    elif a == "bow":
        part("bowL", "head", "sphere", (0.14, -0.05, 0.64), (0.07, 0.035, 0.05), "acc", rot=(0, 30, 0))
        part("bowR", "head", "sphere", (0.28, -0.05, 0.6), (0.07, 0.035, 0.05), "acc", rot=(0, -30, 0))
        part("bowK", "head", "sphere", (0.21, -0.06, 0.62), (0.03, 0.03, 0.03), "acc")
    return {"name": c["name"], "scale": c["height"], "pivots": P, "parts": parts,
            "colors": col, "outline": 0.016 * c["outline"]}


def _human(c, col):
    """Cartoon person: big head, big eyes, hair, shirt, trousers and shoes, same pivots as the animals."""
    w, e, hs = c["chubby"], c["eye_size"], c["hair_style"]
    col = dict(col, skin=col["belly"], hair=col["accent"], shirt=col["body"],
               cheek=[1.0, 0.42, 0.42], mouth=[0.35, 0.03, 0.05])
    P = []

    def pv(name, parent, loc):
        P.append({"name": name, "parent": parent, "loc": list(loc)})
    pv("root", None, (0, 0, 0))
    pv("body", "root", (0, 0, 0))
    pv("head", "body", (0, 0, 0.66))
    for s, side in ((-1, "L"), (1, "R")):
        pv(f"hip_{side}", "body", (s * 0.11 * w, 0, 0.26))
        pv(f"shoulder_{side}", "body", (s * 0.225 * w, 0, 0.56))
        pv(f"eye_{side}", "head", (s * 0.135, -0.285, 0.34))
        pv(f"pupil_{side}", f"eye_{side}", (0, -0.033, -0.012))
        pv(f"brow_{side}", "head", (s * 0.14, -0.31, 0.49 + 0.03 * (e - 1)))
        pv(f"ear_{side}", "head", (s * 0.355, 0.01, 0.3))
    pv("mouth", "head", (0, -0.3, 0.16))
    pv("tail", "body", (0, 0.2, 0.32))
    parts = []

    def part(name, parent, shape, loc, scale, color, rot=(0, 0, 0), outline=1.0, emit=False):
        parts.append({"name": name, "parent": parent, "shape": shape, "loc": list(loc), "scale": list(scale),
                      "rot": list(rot), "color": color, "outline": outline, "emit": emit})
    # shirt body with a skin neck and a collar line
    part("torso", "body", "sphere", (0, 0, 0.42), (0.235 * w, 0.2 * w, 0.27), "shirt")
    part("neck", "body", "cyl", (0, 0, 0.66), (0.07, 0.07, 0.05), "skin", outline=0)
    part("belt", "body", "torus", (0, 0, 0.27), (0.215 * w, 0.185 * w, 0.09), "pants", outline=0.6)
    # head
    part("skull", "head", "sphere", (0, 0, 0.30), (0.36, 0.32, 0.33), "skin")
    part("nose", "head", "sphere", (0, -0.333, 0.235), (0.035, 0.03, 0.04), "skin", outline=0.5)
    part("cheek_L", "head", "sphere", (-0.2, -0.25, 0.17), (0.055, 0.02, 0.03), "cheek", outline=0)
    part("cheek_R", "head", "sphere", (0.2, -0.25, 0.17), (0.055, 0.02, 0.03), "cheek", outline=0)
    for side in ("L", "R"):
        s = -1 if side == "L" else 1
        part(f"eyewhite_{side}", f"eye_{side}", "sphere", (0, 0, 0), (0.088 * e, 0.048, 0.112 * e), "eye", outline=0.7, emit=True)
        part(f"pupilball_{side}", f"pupil_{side}", "sphere", (0, 0, 0), (0.054 * e, 0.03, 0.07 * e), "pupil", outline=0, emit=True)
        part(f"shine_{side}", f"pupil_{side}", "sphere", (0.02 * e, -0.026, 0.028 * e), (0.019 * e, 0.01, 0.023 * e), "white", outline=0, emit=True)
        part(f"browbar_{side}", f"brow_{side}", "sphere", (0, 0, 0), (0.07, 0.018, 0.02), "hair" if hs != "bald" else "dark", outline=0)
        if c.get("lashes", c.get("noun") in ("girl", "grandma", "woman", "mother")):
            part(f"lash_{side}", f"eye_{side}", "sphere", (s * 0.075 * e, -0.02, 0.085 * e), (0.04, 0.012, 0.014), "dark", rot=(0, -s * 35, 0), outline=0)
        part(f"earouter_{side}", f"ear_{side}", "sphere", (0, 0, 0), (0.045, 0.035, 0.07), "skin", outline=0.7)
        # arms: sleeve + skin forearm + hand; legs: trousers + shoes
        part(f"sleeve_{side}", f"shoulder_{side}", "sphere", (0, 0, -0.06), (0.07 * w, 0.07 * w, 0.085), "shirt")
        part(f"arm_{side}", f"shoulder_{side}", "sphere", (0, 0, -0.16), (0.048 * w, 0.048 * w, 0.11), "skin", outline=0.8)
        part(f"hand_{side}", f"shoulder_{side}", "sphere", (0, 0, -0.265), (0.058, 0.058, 0.06), "skin")
        part(f"leg_{side}", f"hip_{side}", "sphere", (0, 0, -0.08), (0.075 * w, 0.075 * w, 0.12), "pants")
        part(f"foot_{side}", f"hip_{side}", "sphere", (0, -0.045, -0.2), (0.08, 0.12, 0.05), "shoe")
    part("mouthopen", "mouth", "sphere", (0, 0.004, -0.02), (0.065, 0.028, 0.05), "mouth", outline=0.5, emit=True)
    part("mouthline", "mouth", "smile", (0, -0.012, 0), (1, 1, 1), "dark", outline=0)
    # hair: a cap that stays behind the eyes, plus a style
    if hs != "bald":
        part("haircap", "head", "sphere", (0, 0.05, 0.43), (0.385, 0.345, 0.255), "hair")
        part("fringe", "head", "sphere", (0.05, -0.19, 0.585), (0.27, 0.13, 0.07), "hair", rot=(0, -8, 0))
    if hs == "spiky":
        for i, (x, z, r) in enumerate(((-0.16, 0.66, -25), (0.0, 0.7, 0), (0.16, 0.66, 25))):
            part(f"spike{i}", "head", "cone", (x, 0.0, z), (0.09, 0.09, 0.12), "hair", rot=(0, r, 0))
    elif hs == "long":
        part("hairback", "head", "sphere", (0, 0.16, 0.2), (0.36, 0.2, 0.34), "hair")
        for s in (-1, 1):
            part(f"hairside{s}", "head", "sphere", (s * 0.32, -0.02, 0.22), (0.08, 0.12, 0.25), "hair")
    elif hs == "ponytail":
        part("tie", "head", "sphere", (0, 0.33, 0.5), (0.05, 0.04, 0.05), "acc", outline=0.6)
        part("pony", "head", "sphere", (0, 0.42, 0.34), (0.09, 0.1, 0.2), "hair", rot=(25, 0, 0))
    elif hs == "bun":
        part("bunball", "head", "sphere", (0, 0.12, 0.68), (0.13, 0.13, 0.11), "hair")
    elif hs == "curly":
        for i in range(9):
            a = i / 9 * 6.283
            import math
            part(f"curl{i}", "head", "sphere", (0.3 * math.cos(a), 0.06 + 0.26 * math.sin(a), 0.58 - 0.04 * math.sin(a)),
                 (0.1, 0.1, 0.09), "hair")
    elif hs == "bald":
        part("scalpshine", "head", "sphere", (0.08, -0.05, 0.6), (0.07, 0.04, 0.03), "white", outline=0)
        for s in (-1, 1):
            part(f"tuft{s}", "head", "sphere", (s * 0.33, 0.06, 0.36), (0.07, 0.15, 0.1), "hair")
        part("moustache", "head", "sphere", (0, -0.325, 0.2), (0.11, 0.035, 0.032), "hair", outline=0.6)
    # accessory
    a = c["accessory"]
    if a == "scarf":
        part("scarf", "body", "torus", (0, 0, 0.635), (0.2 * w, 0.18 * w, 0.32), "acc")
        part("scarftail", "body", "sphere", (0.08, -0.15 * w, 0.5), (0.045, 0.025, 0.12), "acc", rot=(0, -15, 0))
    elif a == "glasses":
        for s in (-1, 1):
            part(f"lens{s}", "head", "ring", (s * 0.135, -0.335, 0.34), (0.105 * e, 0.105 * e, 0.12), "acc", rot=(90, 0, 0), outline=0)
        part("bridge", "head", "sphere", (0, -0.345, 0.37), (0.03, 0.009, 0.009), "acc", outline=0)
    elif a == "hat":
        part("hatbrim", "head", "cyl", (0, 0.02, 0.64), (0.33, 0.33, 0.02), "acc")
        part("hattop", "head", "cyl", (0, 0.02, 0.74), (0.22, 0.22, 0.1), "acc")
    elif a == "bow":
        part("bowL", "head", "sphere", (0.14, 0.02, 0.7), (0.07, 0.035, 0.05), "acc", rot=(0, 30, 0))
        part("bowR", "head", "sphere", (0.28, 0.02, 0.66), (0.07, 0.035, 0.05), "acc", rot=(0, -30, 0))
        part("bowK", "head", "sphere", (0.21, 0.01, 0.68), (0.03, 0.03, 0.03), "acc")
    return {"name": c["name"], "scale": c["height"], "pivots": P, "parts": parts,
            "colors": col, "outline": 0.016 * c["outline"]}


def _toon(c, col):
    """Simple 3D-short person: white egg head on a long coat body, dot eyes, long stick legs and arms, big boots."""
    e, hs = c["eye_size"], c["hair_style"]
    col = dict(col, skin=hex_to_linear(c.get("skin", "#FBFAF7")), hair=col["accent"], shirt=col["body"],
               cheek=[1.0, 0.45, 0.5], mouth=[0.3, 0.03, 0.05], glove=hex_to_linear(c.get("glove", "#7A4A2A")),
               shoe=hex_to_linear(c.get("shoe", "#6B3F22")), lace=[0.9, 0.85, 0.75])
    HZ, HC = 0.74, 0.27                          # head pivot height, skull centre above it
    P = []

    def pv(name, parent, loc):
        P.append({"name": name, "parent": parent, "loc": list(loc)})
    pv("root", None, (0, 0, 0))
    pv("body", "root", (0, 0, 0))
    pv("head", "body", (0, 0, HZ))
    for s, side in ((-1, "L"), (1, "R")):
        pv(f"hip_{side}", "body", (s * 0.06, 0, 0.34))
        pv(f"shoulder_{side}", "body", (s * 0.12, 0, 0.66))
        pv(f"eye_{side}", "head", (s * 0.095, -0.275, HC + 0.03))
        pv(f"pupil_{side}", f"eye_{side}", (0, -0.02, -0.004))
        pv(f"brow_{side}", "head", (s * 0.1, -0.27, HC + 0.14 + 0.02 * (e - 1)))
        pv(f"ear_{side}", "head", (s * 0.3, 0.0, HC))
    pv("mouth", "head", (0, -0.29, HC - 0.11))
    pv("tail", "body", (0, 0.13, 0.4))
    parts = []

    def part(name, parent, shape, loc, scale, color, rot=(0, 0, 0), outline=1.0, emit=False):
        parts.append({"name": name, "parent": parent, "shape": shape, "loc": list(loc), "scale": list(scale),
                      "rot": list(rot), "color": color, "outline": outline, "emit": emit})
    girl = c.get("noun") in ("girl", "woman", "grandma", "mother")
    # long coat (or dress) body down to the knees
    part("torso", "body", "sphere", (0, 0, 0.52), (0.15, 0.12, 0.25), "shirt")
    if girl:
        part("skirt", "body", "cone", (0, 0, 0.42), (0.19, 0.16, 0.2), "shirt")
    else:
        part("coathem", "body", "cyl", (0, 0, 0.33), (0.14, 0.115, 0.05), "shirt")
        for i, z in enumerate((0.62, 0.52, 0.42)):
            part(f"button{i}", "body", "sphere", (0, -0.122, z), (0.014, 0.01, 0.014), "acc", outline=0)
    part("collar", "body", "torus", (0, 0, 0.74), (0.08, 0.07, 0.1), "acc", outline=0.6)
    # white egg head
    part("skull", "head", "sphere", (0, 0, HC), (0.29, 0.28, 0.315), "skin", outline=1.5)
    part("cheek_L", "head", "sphere", (-0.16, -0.24, HC - 0.07), (0.04, 0.015, 0.025), "cheek", outline=0)
    part("cheek_R", "head", "sphere", (0.16, -0.24, HC - 0.07), (0.04, 0.015, 0.025), "cheek", outline=0)
    for side in ("L", "R"):
        part(f"eyewhite_{side}", f"eye_{side}", "sphere", (0, 0, 0), (0.06 * e, 0.03, 0.066 * e), "eye", outline=1.1, emit=True)
        part(f"pupilball_{side}", f"pupil_{side}", "sphere", (0, 0, 0), (0.022 * e, 0.02, 0.026 * e), "pupil", outline=0, emit=True)
        part(f"browbar_{side}", f"brow_{side}", "sphere", (0, 0, 0), (0.05, 0.013, 0.013), "dark", outline=0)
        # thin stick arm + glove, long stick leg + big laced boot
        part(f"arm_{side}", f"shoulder_{side}", "cyl", (0, 0, -0.15), (0.013, 0.013, 0.14), "dark", outline=0)
        part(f"cuff_{side}", f"shoulder_{side}", "cyl", (0, 0, -0.27), (0.03, 0.03, 0.02), "glove", outline=0.6)
        part(f"hand_{side}", f"shoulder_{side}", "sphere", (0, 0, -0.315), (0.04, 0.036, 0.045), "glove")
        part(f"leg_{side}", f"hip_{side}", "cyl", (0, 0, -0.15), (0.014, 0.014, 0.15), "dark", outline=0)
        part(f"boottop_{side}", f"hip_{side}", "cyl", (0, 0, -0.27), (0.035, 0.035, 0.035), "shoe", outline=0.8)
        part(f"foot_{side}", f"hip_{side}", "sphere", (0, -0.035, -0.31), (0.05, 0.08, 0.035), "shoe")
        part(f"lace_{side}", f"hip_{side}", "sphere", (0, -0.036, -0.27), (0.012, 0.03, 0.02), "lace", outline=0)
    part("mouthopen", "mouth", "sphere", (0, 0.004, -0.015), (0.045, 0.02, 0.038), "mouth", outline=0.5, emit=True)
    part("mouthline", "mouth", "smile", (0, -0.01, 0), (0.8, 1, 1), "dark", outline=0)
    T = HC + 0.31                                    # top of the head
    if hs == "ponytail":
        part("haircap", "head", "sphere", (0, 0.06, HC + 0.12), (0.3, 0.29, 0.23), "hair")
        part("fringe", "head", "sphere", (0.03, -0.17, T - 0.06), (0.22, 0.1, 0.06), "hair", rot=(0, -8, 0))
        part("tie", "head", "sphere", (0, 0.29, HC + 0.15), (0.04, 0.035, 0.04), "acc", outline=0.6)
        part("pony", "head", "sphere", (0, 0.37, HC + 0.01), (0.075, 0.085, 0.18), "hair", rot=(25, 0, 0))
    elif hs != "bald" and c["accessory"] != "hat":
        part("haircap", "head", "sphere", (0, 0.05, HC + 0.12), (0.3, 0.29, 0.22), "hair")
    a = c["accessory"]
    if a == "hat":                                                   # sporty cap with the peak to the front
        part("capdome", "head", "sphere", (0, 0.02, HC + 0.13), (0.3, 0.29, 0.21), "acc")
        part("cappeak", "head", "sphere", (0, -0.27, HC + 0.15), (0.18, 0.14, 0.02), "acc", rot=(-8, 0, 0))
        part("capbutton", "head", "sphere", (0, 0.02, T + 0.02), (0.03, 0.03, 0.018), "acc")
    elif a == "bow":
        part("bowL", "head", "sphere", (0.1, 0.02, T - 0.01), (0.06, 0.03, 0.045), "acc", rot=(0, 30, 0))
        part("bowR", "head", "sphere", (0.22, 0.02, T - 0.05), (0.06, 0.03, 0.045), "acc", rot=(0, -30, 0))
        part("bowK", "head", "sphere", (0.16, 0.01, T - 0.03), (0.026, 0.026, 0.026), "acc")
    elif a == "scarf":
        part("scarf", "body", "torus", (0, 0, 0.73), (0.13, 0.11, 0.3), "acc")
        part("scarftail", "body", "sphere", (0.05, -0.12, 0.58), (0.035, 0.02, 0.12), "acc", rot=(0, -15, 0))
    return {"name": c["name"], "scale": c["height"], "pivots": P, "parts": parts,
            "colors": col, "outline": 0.022 * c["outline"]}


def _blocky(c, col):
    """Blocky game-avatar person: rounded box head with a flat drawn face, box torso, block arms and legs."""
    hs = c["hair_style"]
    col = dict(col, skin=hex_to_linear(c.get("skin", "#F2C9A0")), hair=col["accent"], shirt=col["body"],
               cheek=[1.0, 0.45, 0.5], mouth=[0.25, 0.03, 0.04], shoe=hex_to_linear(c.get("shoe", "#2B2B2B")),
               panel=hex_to_linear(c.get("panel", "#FFFFFF")), legs=hex_to_linear(c.get("legs", c["pants"])))
    HZ, HC = 0.84, 0.15
    P = []

    def pv(name, parent, loc):
        P.append({"name": name, "parent": parent, "loc": list(loc)})
    pv("root", None, (0, 0, 0))
    pv("body", "root", (0, 0, 0))
    pv("head", "body", (0, 0, HZ))
    for s, side in ((-1, "L"), (1, "R")):
        pv(f"hip_{side}", "body", (s * 0.075, 0, 0.42))
        pv(f"shoulder_{side}", "body", (s * 0.225, 0, 0.78))
        pv(f"eye_{side}", "head", (s * 0.05, -0.128, HC + 0.03))
        pv(f"pupil_{side}", f"eye_{side}", (0, -0.002, 0))
        pv(f"brow_{side}", "head", (s * 0.055, -0.128, HC + 0.085))
        pv(f"ear_{side}", "head", (s * 0.15, 0.0, HC))
    pv("mouth", "head", (0, -0.13, HC - 0.05))
    pv("tail", "body", (0, 0.1, 0.5))
    parts = []

    def part(name, parent, shape, loc, scale, color, rot=(0, 0, 0), outline=0.0, emit=False):
        parts.append({"name": name, "parent": parent, "shape": shape, "loc": list(loc), "scale": list(scale),
                      "rot": list(rot), "color": color, "outline": outline, "emit": emit})
    girl = c.get("noun") in ("girl", "woman", "grandma", "mother")
    part("torso", "body", "rbox", (0, 0, 0.62), (0.155, 0.085, 0.2), "shirt")
    if c.get("panel"):
        part("panel", "body", "rbox", (0, -0.08, 0.63), (0.055, 0.012, 0.18), "panel")
    if girl:
        part("skirt", "body", "rbox", (0, 0, 0.43), (0.175, 0.1, 0.07), "shirt")
    else:
        part("belt", "body", "rbox", (0, 0, 0.43), (0.157, 0.087, 0.03), "legs")
    part("skull", "head", "rbox", (0, 0, HC), (0.125, 0.12, 0.13), "skin")
    part("cheek_L", "head", "sphere", (-0.075, -0.121, HC - 0.03), (0.022, 0.004, 0.012), "cheek")
    part("cheek_R", "head", "sphere", (0.075, -0.121, HC - 0.03), (0.022, 0.004, 0.012), "cheek")
    for side in ("L", "R"):
        part(f"pupilball_{side}", f"pupil_{side}", "sphere", (0, 0, 0), (0.016, 0.005, 0.026), "pupil", emit=True)
        part(f"shine_{side}", f"pupil_{side}", "sphere", (0.005, -0.004, 0.009), (0.005, 0.002, 0.006), "white", emit=True)
        part(f"browbar_{side}", f"brow_{side}", "rbox", (0, 0, 0), (0.025, 0.004, 0.006), "hair")
        # block arm: sleeve on top, skin below; block leg with a shoe
        part(f"sleeve_{side}", f"shoulder_{side}", "rbox", (0, 0, -0.1), (0.068, 0.078, 0.11), "shirt")
        part(f"arm_{side}", f"shoulder_{side}", "rbox", (0, 0, -0.26), (0.062, 0.072, 0.075), "skin")
        part(f"hand_{side}", f"shoulder_{side}", "rbox", (0, 0, -0.33), (0.058, 0.068, 0.03), "skin")
        part(f"leg_{side}", f"hip_{side}", "rbox", (0, 0, -0.17), (0.072, 0.08, 0.18), "legs")
        part(f"foot_{side}", f"hip_{side}", "rbox", (0, -0.012, -0.38), (0.076, 0.09, 0.04), "shoe")
    part("mouthopen", "mouth", "sphere", (0, 0.002, -0.006), (0.028, 0.006, 0.02), "mouth", emit=True)
    part("mouthline", "mouth", "smile", (0, -0.004, 0), (0.45, 1, 1), "dark")
    T = HC + 0.13
    if hs == "long":
        part("hairtop", "head", "rbox", (0, 0.01, T + 0.01), (0.135, 0.13, 0.035), "hair")
        part("fringe", "head", "rbox", (0.02, -0.115, T - 0.025), (0.12, 0.02, 0.03), "hair", rot=(0, -6, 0))
        part("hairback", "head", "rbox", (0, 0.1, HC - 0.06), (0.135, 0.035, 0.2), "hair")
        for s in (-1, 1):
            part(f"hairside{s}", "head", "rbox", (s * 0.128, 0.03, HC - 0.03), (0.018, 0.1, 0.16), "hair")
    elif hs != "bald":
        part("hairtop", "head", "rbox", (0, 0.015, T + 0.01), (0.132, 0.128, 0.03), "hair")
        part("hairback", "head", "rbox", (0, 0.09, HC + 0.03), (0.132, 0.04, 0.1), "hair")
        part("fringe", "head", "rbox", (-0.03, -0.11, T - 0.02), (0.1, 0.025, 0.028), "hair", rot=(0, 10, 0))
        if hs == "spiky":
            for i, x in enumerate((-0.07, 0.0, 0.07)):
                part(f"spike{i}", "head", "rbox", (x, -0.02, T + 0.055), (0.035, 0.05, 0.035), "hair", rot=(0, (i - 1) * 20, 0))
    a = c["accessory"]
    if a == "hat":
        part("capdome", "head", "rbox", (0, 0.01, T + 0.02), (0.138, 0.133, 0.045), "acc")
        part("cappeak", "head", "rbox", (0, -0.17, T - 0.0), (0.1, 0.06, 0.008), "acc", rot=(-6, 0, 0))
    elif a == "bow":
        part("bowL", "head", "rbox", (0.05, 0.0, T + 0.06), (0.04, 0.018, 0.028), "acc", rot=(0, 25, 0))
        part("bowR", "head", "rbox", (0.13, 0.0, T + 0.03), (0.04, 0.018, 0.028), "acc", rot=(0, -25, 0))
        part("bowK", "head", "rbox", (0.09, -0.005, T + 0.045), (0.016, 0.02, 0.016), "acc")
    return {"name": c["name"], "scale": c["height"], "pivots": P, "parts": parts,
            "colors": col, "outline": 0.0}

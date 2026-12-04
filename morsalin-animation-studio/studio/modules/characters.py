"""Module 3 - Character creator.

A character is a small JSON file (species, colours, eye size, height, chubbiness, outline, accessory, voices).
build_recipe() turns it into a rig of separate body-part pivots and toon-shaded parts. Blender then builds
it with a thick ink outline on every part, so the character looks like a 2D cartoon inside the 3D world.
Every part (head, eyes, pupils, brows, mouth, ears, arms, legs, tail) is animated independently.
"""
SPECIES = ["cat", "bunny", "bear", "pup", "fox"]
ACCESSORIES = ["none", "scarf", "glasses", "hat", "bow"]
UNIT_HEIGHT = 1.30       # height of the recipe at scale 1

DEFAULT = {"name": "New Character", "species": "cat", "body": "#F2994A", "belly": "#FFF1DC", "accent": "#FF7B93",
           "eye_size": 1.0, "height": 1.0, "chubby": 1.0, "outline": 1.0, "accessory": "none", "accessory_color": "#3AA0FF",
           "voices": {"edge_en": "en-US-AnaNeural", "edge_bn": "bn-BD-NabanitaNeural", "kokoro": "af_heart"},
           "pitch": "+0Hz", "rate": "+0%"}


def normalize(spec):
    c = dict(DEFAULT)
    c.update(spec or {})
    c["voices"] = {**DEFAULT["voices"], **(spec or {}).get("voices", {})}
    if c["species"] not in SPECIES:
        c["species"] = "cat"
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
           "mouth": [0.25, 0.02, 0.03], "dark": [0.03, 0.02, 0.02], "cheek": [1.0, 0.35, 0.42], "white": [1, 1, 1]}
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

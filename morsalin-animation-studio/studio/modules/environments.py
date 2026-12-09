"""Module 4 - Environment builder.

Turns an environment JSON (type, time of day, counts, seed) into a full layout: path, houses, trees, fences,
lamps, well, market stall with bunting, flowers, grass tufts, rocks and distant hills, plus the lighting preset.
Blender builds it with PBR-style procedural materials (plaster, tiles, bark, leaves, cobbles) and a real sun.
The path runs along the X axis; characters walk on it near y = 0, the camera stays on the -Y side.
"""
import random
from .characters import hex_to_linear

TYPES = ["village", "forest", "park", "town"]
WEATHER = ["clear", "rain", "snow", "fog"]
TIMES = {
    #           sun elev, sun azimuth, strength, sun colour,  sky top,   horizon,   ambient, toon tint, haze colour, windows glow
    "morning": dict(elev=32, azim=-40, power=4.2, sun="#FFF1D8", top="#4E95E8", hor="#CFE6FA", amb=0.55, tint="#FFF6EA", haze="#DDEBFA", glow=0.0),
    "noon": dict(elev=58, azim=-25, power=4.8, sun="#FFFFFF", top="#3F86E0", hor="#BFDDF8", amb=0.6, tint="#FFFFFF", haze="#D6E6F7", glow=0.0),
    "golden": dict(elev=14, azim=-62, power=4.0, sun="#FFC98A", top="#5C86CF", hor="#FFD9A8", amb=0.5, tint="#FFF0DC", haze="#FFDDB8", glow=0.0),
    "night": dict(elev=38, azim=-30, power=0.9, sun="#9FB8FF", top="#0B1430", hor="#26365E", amb=0.32, tint="#C9D6FF", haze="#1E2B4D", glow=6.0),
    "sunset": dict(elev=9, azim=-70, power=3.6, sun="#FFB46B", top="#5A6FB8", hor="#FFC48A", amb=0.45, tint="#FFE0C2", haze="#FFC9A0", glow=4.0),
}
WALLS = ["#F3E6CF", "#F6EBD9", "#EAD7C0", "#F1E2D6", "#E9E2C9", "#F7EDE2"]
ROOFS = ["#B5523B", "#9E3F2E", "#C26A3D", "#5D6F8A", "#7A4B3A", "#A84A3C"]
FLOWERS = ["#FF5A7A", "#FFD23F", "#FFFFFF", "#B06CFF", "#FF8C42", "#5AB0FF"]


def _mix(a, b, k):
    """Blend two #RRGGBB colours (k = amount of b)."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(round(x + (y - x) * k)):02X}" for x, y in zip(pa, pb))


def normalize(spec):
    e = {"name": "Environment", "type": "village", "time": "morning", "seed": 1, "houses": 8, "trees": 12, "flowers": 50,
         "path": "cobble", "ground": "#5C9A3A", "haze": 0.35, "leaves": 30, "dust": 40, "weather": "clear"}
    e.update(spec or {})
    if e["weather"] not in WEATHER:
        e["weather"] = "clear"
    if e["type"] not in TYPES:
        e["type"] = "village"
    if e["time"] not in TIMES:
        e["time"] = "morning"
    return e


def build_layout(spec):
    e = normalize(spec)
    rng = random.Random(e["seed"])
    light = dict(TIMES[e["time"]])
    haze = float(e["haze"])
    ground = e["ground"]
    path = e["path"]
    if e["type"] == "town" and path == "cobble":
        path = "road"
    if e["type"] == "park" and path == "cobble":
        path = "gravel"
    if e["weather"] == "rain":      # overcast: weaker, cooler sun, grey sky, more haze
        light.update(power=light["power"] * 0.5, top=_mix(light["top"], "#6B7380", 0.6), hor=_mix(light["hor"], "#9AA3AE", 0.6),
                     sun=_mix(light["sun"], "#D7E0EA", 0.5), haze=_mix(light["haze"], "#A7B0BA", 0.5))
        haze = max(haze, 0.55)
    elif e["weather"] == "snow":
        light.update(power=light["power"] * 0.75, hor=_mix(light["hor"], "#E8EEF5", 0.5), haze=_mix(light["haze"], "#E9EEF4", 0.6))
        ground = _mix(ground, "#EEF3F8", 0.75)
        haze = max(haze, 0.5)
    elif e["weather"] == "fog":
        light.update(power=light["power"] * 0.7, haze=_mix(light["haze"], "#D9DEE3", 0.5))
        haze = max(haze, 0.85)
    L = {"type": e["type"], "path": path, "ground": hex_to_linear(ground), "haze": haze, "weather": e["weather"],
         "light": {k: (hex_to_linear(v) if isinstance(v, str) else v) for k, v in light.items()}, "time": e["time"],
         "houses": [], "trees": [], "fences": [], "lamps": [], "flowers": [], "tufts": [], "rocks": [], "hills": [],
         "props": [], "bunting": []}
    taken = []

    def free(x, y, r):
        return all((x - a) ** 2 + (y - b) ** 2 > (r + c) ** 2 for a, b, c in taken)
    # houses behind the path, plus a few far ones in the front corners
    if e["type"] in ("village", "town"):
        town = e["type"] == "town"
        xs = sorted(rng.uniform(-26, 26) for _ in range(int(e["houses"] * (1.8 if town else 1))))
        for i, x in enumerate(xs):
            for _ in range(20):
                y = rng.uniform(3.6, 6.0) if town else rng.uniform(4.2, 8.5)
                w, d, h = rng.uniform(2.6, 4.0), rng.uniform(2.6, 3.4), (rng.uniform(3.4, 6.2) if town else rng.uniform(2.1, 3.0))
                if free(x, y, max(w, d) * 0.62):
                    taken.append((x, y, max(w, d) * 0.62))
                    L["houses"].append({"x": x, "y": y, "w": w, "d": d, "h": h, "rot": rng.uniform(-8, 8),
                                        "wall": hex_to_linear(rng.choice(WALLS)), "roof": hex_to_linear(rng.choice(ROOFS)),
                                        "roof_h": rng.uniform(1.0, 1.6), "chimney": rng.random() < 0.6, "door_x": rng.uniform(-0.25, 0.25)})
                    break
                x += rng.uniform(-1.5, 1.5)
        # well, market stall with bunting (the village fair), barrels, lamps, fences
        L["props"].append({"kind": "well", "x": 5.5, "y": 2.9})
        taken.append((5.5, 2.9, 1.1))
        L["props"].append({"kind": "stall", "x": 13.0, "y": 2.8, "color": hex_to_linear("#E8463C")})
        taken.append((13.0, 2.8, 1.8))
        for x in (-9.0, -2.2, 9.0, 17.0):
            L["props"].append({"kind": "barrel", "x": x + rng.uniform(-0.6, 0.6), "y": rng.uniform(2.2, 2.8)})
        for x in range(-24, 26, 5 if town else 8):
            L["lamps"].append({"x": x + 2.5, "y": 1.75})
        if town:   # shops along the street
            for x in (-15.0, 21.0):
                L["props"].append({"kind": "stall", "x": x, "y": 2.8, "color": hex_to_linear(rng.choice(["#2E7BE8", "#E8A23C", "#3CB371"]))})
        for x in range(-26, 26, 3):
            if rng.random() < 0.55 and free(x + 1.5, 2.0, 0.4):
                L["fences"].append({"x": x + 1.5, "y": 2.05, "len": 3.0})
        L["bunting"] = [{"x0": 10.5, "x1": 15.5, "y": 1.9, "z": 2.6}, {"x0": -4.0, "x1": 3.0, "y": 2.3, "z": 2.9}]
    if e["type"] == "park":   # benches, a pond, lamps along the walkway
        for x in (-8.0, 3.5, 14.0):
            L["props"].append({"kind": "bench", "x": x, "y": 2.1})
            taken.append((x, 2.1, 1.0))
        L["props"].append({"kind": "pond", "x": -16.0, "y": 6.5, "r": 3.2})
        taken.append((-16.0, 6.5, 3.6))
        for x in range(-24, 26, 7):
            L["lamps"].append({"x": x + 1.0, "y": 1.75})
    # trees: near the path, between houses and as a back wall of forest
    n_trees = int(e["trees"])
    for i in range(n_trees * (2 if e["type"] == "forest" else 1)):
        for _ in range(30):
            if e["type"] == "forest":
                x, y = rng.uniform(-28, 28), rng.choice([rng.uniform(2.6, 14), rng.uniform(-9, -3.6)])
            else:
                x, y = rng.uniform(-28, 28), rng.choice([rng.uniform(2.6, 3.8), rng.uniform(9, 15), rng.uniform(9, 15)])
            s = rng.uniform(0.8, 1.35) * (1.25 if y > 8 else 1.0)
            if free(x, y, 1.2 * s):
                taken.append((x, y, 1.2 * s))
                L["trees"].append({"x": x, "y": y, "s": s, "kind": rng.choice(["round", "round", "pine"]) if e["type"] == "forest" else "round",
                                   "hue": rng.uniform(-0.06, 0.06)})
                break
    for i in range(16):  # distant tree line + hills for depth
        L["trees"].append({"x": -40 + i * 5.3 + rng.uniform(-1, 1), "y": rng.uniform(19, 24), "s": rng.uniform(1.6, 2.3), "kind": "round", "hue": rng.uniform(-0.05, 0.05)})
    for i in range(7):
        L["hills"].append({"x": -60 + i * 20 + rng.uniform(-4, 4), "y": rng.uniform(45, 60), "r": rng.uniform(16, 26), "h": rng.uniform(5, 10)})
    # flowers and grass along both sides of the path
    for _ in range(int(e["flowers"] * (2 if e["type"] == "park" else 1))):
        side = rng.choice([-1, 1])
        x, y = rng.uniform(-22, 22), side * rng.uniform(1.4, 3.6)
        if free(x, y, 0.15):
            L["flowers"].append({"x": x, "y": y, "c": hex_to_linear(rng.choice(FLOWERS)), "s": rng.uniform(0.8, 1.3)})
    for _ in range(420):
        side = rng.choice([-1, 1, 1])
        x, y = rng.uniform(-22, 22), side * rng.uniform(1.25, 5.0)
        if free(x, y, 0.1):
            L["tufts"].append({"x": x, "y": y, "s": rng.uniform(0.6, 1.4), "r": rng.uniform(0, 360)})
    for _ in range(14 if e["type"] == "forest" else 6):
        x, y = rng.uniform(-20, 20), rng.choice([-1, 1]) * rng.uniform(1.6, 4.0)
        if free(x, y, 0.4):
            L["rocks"].append({"x": x, "y": y, "s": rng.uniform(0.15, 0.45)})
    if e["type"] == "forest":
        for x in (-6.0, 7.5):
            L["props"].append({"kind": "log", "x": x, "y": 2.6})
        for _ in range(18):
            x, y = rng.uniform(-18, 18), rng.choice([-1, 1]) * rng.uniform(1.6, 4.5)
            L["props"].append({"kind": "mushroom", "x": x, "y": y, "s": rng.uniform(0.15, 0.35)})
    return L

# The Little Fox and the Golden Apple - Blender scene builder (one shot per run)
# blender -b --factory-startup -P fox.py -- SHOT OUTDIR [WIDTH]   env FRAMES=1,40 renders preview stills only
import bpy, math, os, sys, json, random
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SHOT = int(argv[0]); OUTD = argv[1]; W = int(argv[2]) if len(argv) > 2 else 720
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
TL = json.load(open(os.path.join(ROOT, "timeline.json")))
FPS = 24; TAIL = 0.5
SH = [s for s in TL["shots"] if s["shot"] == SHOT][0]
T0 = SH["s"]; DUR = SH["e"] - SH["s"] + TAIL
NF = int(round(DUR * FPS))
LINES = [l for l in TL["lines"] if l["shot"] == SHOT]
def LS(j): return LINES[j]["s"] - T0          # local start second of j-th line in this shot
def LE(j): return LINES[j]["e"] - T0
def fr(t): return int(round(t * FPS)) + 1
rnd = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x = W; sc.render.resolution_y = int(W * 16 / 9); sc.render.fps = FPS
sc.frame_start = 1; sc.frame_end = NF
sc.render.image_settings.file_format = "PNG"
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.view_settings.exposure = -0.35
ee = sc.eevee
for k, v in dict(use_bloom=True, bloom_intensity=0.05, bloom_threshold=1.0, bloom_radius=5.0, use_gtao=True, gtao_distance=0.6,
                 gtao_factor=1.2, use_soft_shadows=True, shadow_cube_size="512", shadow_cascade_size="1024",
                 taa_render_samples=int(os.environ.get("SAMPLES", "6")), use_motion_blur=False, motion_blur_shutter=0.35, use_ssr=False).items():
    try: setattr(ee, k, v)
    except Exception: pass

# ---------------- materials ----------------
MATS = {}
def mat(name, col, rough=0.55, emit=0.0, metal=0.0, sheen=0.0, ecol=None):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    for nm in ("Sheen Weight", "Sheen"):
        if nm in b.inputs: b.inputs[nm].default_value = sheen; break
    if emit:
        for nm in ("Emission Color", "Emission"):
            if nm in b.inputs: b.inputs[nm].default_value = (*(ecol or col), 1); break
        b.inputs["Emission Strength"].default_value = emit
    MATS[name] = m; return m

def smooth(ob):
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons)); return ob

MESH_CACHE = {}
def base_mesh(kind):
    if kind in MESH_CACHE: return MESH_CACHE[kind]
    if kind == "sph": bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1)
    elif kind == "sphlo": bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=1)
    elif kind == "cone": bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1, radius2=0, depth=1)
    elif kind == "cyl": bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=1, depth=1)
    elif kind == "hemi":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1)
        o = bpy.context.object; import bmesh
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.01], context="VERTS"); bm.to_mesh(o.data); bm.free()
    o = bpy.context.object; me = o.data; smooth(o); me.use_fake_user = True; me.materials.append(None)
    bpy.data.objects.remove(o); MESH_CACHE[kind] = me; return me

def prim(kind, name, loc=(0, 0, 0), scale=(1, 1, 1), m=None, parent=None, rot=(0, 0, 0)):
    ob = bpy.data.objects.new(name, base_mesh(kind)); sc.collection.objects.link(ob)
    ob.location = loc; ob.scale = scale; ob.rotation_euler = rot
    if m: ob.material_slots[0].link = "OBJECT"; ob.material_slots[0].material = m
    if parent: ob.parent = parent
    return ob

def empty(name, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    e = bpy.data.objects.new(name, None); sc.collection.objects.link(e); e.location = loc; e.rotation_euler = rot
    if parent: e.parent = parent
    return e

def arc(name, w, h, thick, m, parent, loc, n=12):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = thick; cu.bevel_resolution = 3
    sp = cu.splines.new("POLY"); sp.points.add(n - 1)
    for i in range(n):
        u = -1 + 2 * i / (n - 1); sp.points[i].co = (u * w, 0, -h * (1 - u * u), 1)
    ob = bpy.data.objects.new(name, cu); sc.collection.objects.link(ob); ob.parent = parent; ob.location = loc
    cu.materials.append(m); return ob

def K(ob, f, **kw):
    for k, v in kw.items():
        setattr(ob, k, v); ob.keyframe_insert(k, frame=f)

# ---------------- characters ----------------
BLACK = mat("black", (0.01, 0.01, 0.012), rough=0.12)
SHINE = mat("shine", (1, 1, 1), emit=6)
def eyes(head, z, x, y, size=1.0, brow_m=None, mouth_y=None, mouth_z=None, mouth_w=0.07):
    ch = {}
    for s, side in ((-1, "L"), (1, "R")):
        p = empty("eye" + side, (s * x, y, z), head)
        prim("sph", "eyeball", (0, 0, 0), (0.055 * size, 0.035 * size, 0.075 * size), BLACK, p)
        prim("sphlo", "hl", (0.02 * size, -0.03 * size, 0.032 * size), (0.019 * size,) * 3, SHINE, p)
        prim("sphlo", "hl2", (-0.016 * size, -0.03 * size, -0.03 * size), (0.009 * size,) * 3, SHINE, p)
        ch["eye" + side] = p
        if brow_m:
            b = empty("browp" + side, (s * x, y - 0.01, z + 0.11 * size), head)
            arc("brow" + side, 0.045 * size, -0.012 * size, 0.011 * size, brow_m, b, (0, 0, 0)); ch["brow" + side] = b
    if mouth_y is not None:
        ch["mouth"] = empty("mouthp", (0, mouth_y, mouth_z), head)
        arc("mouth", mouth_w, 0.03, 0.011, BLACK, ch["mouth"], (0, 0, 0.015))
    return ch

def biped(name, fur, belly, dark, kind, scale=1.0):
    root = empty(name); body = empty(name + "_body", (0, 0, 0), root)
    ch = dict(root=root, body=body, kind=kind)
    tor_s = (0.27, 0.24, 0.32) if kind == "fox" else (0.26, 0.24, 0.3)
    prim("sph", "torso", (0, 0, 0.42), tor_s, fur, body)
    prim("sph", "belly", (0, -0.135, 0.40), (0.19, 0.12, 0.24), belly, body)
    for s, side in ((-1, "L"), (1, "R")):
        lp = empty("legp" + side, (s * 0.12, 0, 0.24), body)
        prim("sph", "leg", (0, 0, -0.08), (0.085, 0.09, 0.13), fur, lp)
        prim("sph", "foot", (0, -0.04, -0.2), (0.09, 0.13, 0.06), dark, lp)
        ap = empty("armp" + side, (s * 0.235, 0, 0.58), body, rot=(0, s * -0.25, 0))
        prim("sph", "arm", (0, 0, -0.12), (0.065, 0.065, 0.15), fur, ap)
        prim("sph", "paw", (0, 0, -0.25), (0.07, 0.07, 0.065), dark, ap)
        ch["leg" + side] = lp; ch["arm" + side] = ap
    hp = empty("headp", (0, 0, 0.7), body); ch["head"] = hp
    if kind == "fox":
        prim("sph", "skull", (0, 0, 0.26), (0.33, 0.3, 0.29), fur, hp)
        for s in (-1, 1): prim("sph", "cheek", (s * 0.2, -0.11, 0.15), (0.15, 0.13, 0.11), belly, hp)
        prim("sph", "muzzle", (0, -0.25, 0.16), (0.15, 0.17, 0.1), belly, hp)
        prim("sph", "nose", (0, -0.415, 0.2), (0.045, 0.04, 0.035), BLACK, hp)
        ch.update(eyes(hp, 0.32, 0.12, -0.245, 1.0, mat("brow_fox", (0.35, 0.12, 0.03)), -0.405, 0.115, 0.06))
        for s, side in ((-1, "L"), (1, "R")):
            ep = empty("earp" + side, (s * 0.17, 0.02, 0.47), hp, rot=(0, s * 0.38, 0))
            prim("cone", "ear", (0, 0, 0.13), (0.12, 0.06, 0.28), fur, ep)
            prim("cone", "earin", (0, -0.035, 0.11), (0.075, 0.03, 0.2), mat("earin", (0.35, 0.12, 0.08)), ep)
            prim("cone", "eartip", (0, 0, 0.225), (0.05, 0.026, 0.09), dark, ep)
            ch["ear" + side] = ep
        tp = empty("tailp", (0, 0.2, 0.3), body); ch["tail"] = tp
        for i, (y, z, r) in enumerate(((0.1, 0.03, 0.12), (0.24, 0.13, 0.16), (0.33, 0.29, 0.16), (0.36, 0.45, 0.12))):
            prim("sph", "tail", (0, y, z), (r * 0.9, r, r * 1.1), belly if i == 3 else fur, tp)
    else:   # bunny
        prim("sph", "skull", (0, 0, 0.24), (0.3, 0.28, 0.27), fur, hp)
        for s in (-1, 1): prim("sph", "cheek", (s * 0.11, -0.22, 0.12), (0.1, 0.08, 0.08), belly, hp)
        prim("sph", "nose", (0, -0.29, 0.17), (0.035, 0.025, 0.028), mat("pinknose", (1.0, 0.35, 0.5), rough=0.3), hp)
        for s in (-1, 1): prim("sph", "blush", (s * 0.19, -0.2, 0.15), (0.05, 0.02, 0.03), mat("blush", (1.0, 0.45, 0.55), rough=0.6), hp)
        ch.update(eyes(hp, 0.28, 0.115, -0.225, 0.95, mat("brow_bun", (0.45, 0.42, 0.5)), -0.29, 0.09, 0.045))
        for s, side in ((-1, "L"), (1, "R")):
            ep = empty("earp" + side, (s * 0.1, 0.03, 0.46), hp, rot=(0, s * 0.18, 0))
            prim("sph", "ear", (0, 0, 0.24), (0.075, 0.04, 0.26), fur, ep)
            prim("sph", "earin", (0, -0.022, 0.24), (0.045, 0.025, 0.2), mat("bunearin", (1.0, 0.6, 0.68)), ep)
            ch["ear" + side] = ep
        tp = empty("tailp", (0, 0.24, 0.3), body); ch["tail"] = tp
        prim("sph", "tail", (0, 0, 0), (0.1, 0.1, 0.1), belly, tp)
    root.scale = (scale,) * 3
    return ch

def bird(name, scale=1.0):
    blue = mat("bird_blue", (0.12, 0.42, 1.0), rough=0.45, sheen=0.3); light = mat("bird_belly", (0.85, 0.93, 1.0))
    root = empty(name); body = empty(name + "_body", (0, 0, 0), root); ch = dict(root=root, body=body, kind="bird")
    prim("sph", "body", (0, 0, 0.3), (0.17, 0.18, 0.17), blue, body)
    prim("sph", "belly", (0, -0.09, 0.27), (0.12, 0.1, 0.12), light, body)
    hp = empty("headp", (0, -0.02, 0.42), body); ch["head"] = hp
    prim("sph", "head", (0, 0, 0.1), (0.15, 0.14, 0.14), blue, hp)
    prim("sph", "face", (0, -0.07, 0.07), (0.1, 0.08, 0.08), light, hp)
    prim("cone", "beak", (0, -0.17, 0.08), (0.04, 0.03, 0.09), mat("beak", (1.0, 0.6, 0.1)), hp, rot=(math.radians(90), 0, 0))
    prim("sph", "tuft", (0, 0.02, 0.24), (0.035, 0.06, 0.06), blue, hp, rot=(-0.4, 0, 0))
    ch.update(eyes(hp, 0.13, 0.065, -0.12, 0.62, mat("brow_bird", (0.05, 0.15, 0.45))))
    for s, side in ((-1, "L"), (1, "R")):
        wp = empty("wingp" + side, (s * 0.15, 0.02, 0.38), body)
        prim("sph", "wing", (s * 0.03, 0.03, -0.08), (0.04, 0.11, 0.15), mat("wing", (0.05, 0.28, 0.85), sheen=0.3), wp, rot=(0.3, 0, 0))
        ch["wing" + side] = wp
        lg = prim("cyl", "leg", (s * 0.05, 0, 0.08), (0.012, 0.012, 0.12), mat("beak", (1.0, 0.6, 0.1)), body)
    prim("sph", "tail", (0, 0.2, 0.25), (0.08, 0.14, 0.025), mat("wing", (0.05, 0.28, 0.85)), body, rot=(-0.5, 0, 0))
    root.scale = (scale,) * 3
    return ch

# ---------------- animation helpers ----------------
def place(ch, f, loc=None, yaw=None):
    if loc is not None: K(ch["root"], f, location=loc)
    if yaw is not None: K(ch["root"], f, rotation_euler=(0, 0, math.radians(yaw)))
def head(ch, f, yaw=0, pitch=0, roll=0):
    K(ch["head"], f, rotation_euler=(math.radians(pitch), math.radians(roll), math.radians(yaw)))
def walk(ch, f0, f1, p0, p1, step=10, amp=0.55, bob=0.035):
    K(ch["root"], f0, location=p0); K(ch["root"], f1, location=p1)
    for f in range(f0, f1 + 1, 2):
        ph = 2 * math.pi * (f - f0) / (2 * step); a = amp * math.sin(ph)
        K(ch["legL"], f, rotation_euler=(a, 0, 0)); K(ch["legR"], f, rotation_euler=(-a, 0, 0))
        K(ch["armL"], f, rotation_euler=(-a * 0.8, ch["armL"].rotation_euler[1], 0)); K(ch["armR"], f, rotation_euler=(a * 0.8, ch["armR"].rotation_euler[1], 0))
        K(ch["body"], f, location=(0, 0, bob * abs(math.sin(ph))), rotation_euler=(0, 0.05 * math.sin(ph), 0))
    for p in ("legL", "legR"): K(ch[p], f1 + 4, rotation_euler=(0, 0, 0))
    for p, s in (("armL", -1), ("armR", 1)): K(ch[p], f1 + 4, rotation_euler=(0, s * -0.25, 0))
    K(ch["body"], f1 + 4, location=(0, 0, 0), rotation_euler=(0, 0, 0))
def hop(ch, f0, n, p0, p1, h=0.25, dur=12):
    for i in range(n):
        a = f0 + i * dur; u0 = i / n; u1 = (i + 1) / n
        pa = [p0[k] + (p1[k] - p0[k]) * u0 for k in range(3)]; pb = [p0[k] + (p1[k] - p0[k]) * u1 for k in range(3)]
        K(ch["root"], a, location=pa); K(ch["root"], a + dur, location=pb)
        K(ch["body"], a, location=(0, 0, 0), scale=(1.08, 1.08, 0.9)); K(ch["body"], a + dur // 2, location=(0, 0, h), scale=(0.95, 0.95, 1.08))
        K(ch["body"], a + dur, location=(0, 0, 0), scale=(1.08, 1.08, 0.9))
    K(ch["body"], f0 + n * dur + 4, scale=(1, 1, 1))
def bounce(ch, f0, n, h=0.18, dur=10):
    for i in range(n):
        a = f0 + i * dur
        K(ch["body"], a, location=(0, 0, 0), scale=(1.06, 1.06, 0.92)); K(ch["body"], a + dur // 2, location=(0, 0, h), scale=(0.96, 0.96, 1.06))
    K(ch["body"], f0 + n * dur, location=(0, 0, 0), scale=(1.06, 1.06, 0.92)); K(ch["body"], f0 + n * dur + 4, scale=(1, 1, 1))
def blink(ch, f):
    for s in ("eyeL", "eyeR"):
        if s not in ch: continue
        sc0 = ch[s].scale.copy()
        K(ch[s], f - 1, scale=sc0); K(ch[s], f + 2, scale=(sc0[0], sc0[1], 0.08)); K(ch[s], f + 5, scale=sc0)
def blinks(ch, every=70, off=20):
    for f in range(off, NF - 6, every + rnd.randint(-15, 15)): blink(ch, f)
def wag(ch, f0, f1, amp=0.35, per=14):
    if "tail" not in ch: return
    for f in range(f0, f1 + 1, 3): K(ch["tail"], f, rotation_euler=(0, 0, amp * math.sin(2 * math.pi * (f - f0) / per)))
def flap(ch, f0, f1, per=5, amp=1.0):
    for f in range(f0, f1 + 1, 1):
        a = amp * (0.5 + 0.5 * math.sin(2 * math.pi * (f - f0) / per))
        K(ch["wingL"], f, rotation_euler=(0, -a, 0)); K(ch["wingR"], f, rotation_euler=(0, a, 0))
    K(ch["wingL"], f1 + 3, rotation_euler=(0, 0, 0)); K(ch["wingR"], f1 + 3, rotation_euler=(0, 0, 0))
MOODS = {  # mouth z-scale, brow rot (inner up +), brow z, eye scale, ear droop (x rot)
    "neutral": (0.6, 0.0, 0.0, 1.0, 0.0), "happy": (1.2, -0.1, 0.012, 1.0, 0.0), "joy": (1.6, -0.15, 0.02, 0.62, 0.0),
    "sad": (-0.9, 0.45, 0.0, 1.0, -0.8), "surprised": (0.25, -0.25, 0.035, 1.22, 0.15), "think": (0.3, 0.25, 0.01, 1.0, -0.15),
    "love": (1.3, 0.2, 0.012, 0.55, 0.0)}
def mood(ch, f, m, blend=6):
    mz, br, bz, es, ed = MOODS[m]
    for ff, last in ((f, False), (f + blend, True)):
        if not last: continue
    # set keys at f (hold previous) handled by caller order: key current state at f, new at f+blend
    for k in ("mouth", "browL", "browR", "eyeL", "eyeR", "earL", "earR"):
        if k in ch: ch[k].keyframe_insert("scale" if k.startswith(("mouth", "eye")) else "rotation_euler" if k.startswith("ear") else "location", frame=f)
        if k in ch and k.startswith("brow"): ch[k].keyframe_insert("rotation_euler", frame=f)
    g = f + blend
    if "mouth" in ch: K(ch["mouth"], g, scale=(1, 1, mz))
    for k, s in (("browL", -1), ("browR", 1)):
        if k in ch:
            base = ch[k].location.copy(); ch[k].location = (base[0], base[1], ch["_browz" + k] + bz); ch[k].keyframe_insert("location", frame=g)
            K(ch[k], g, rotation_euler=(0, s * -br, 0))
    for k in ("eyeL", "eyeR"):
        if k in ch: K(ch[k], g, scale=(es if es > 1 else 1, 1, es))
    for k, s in (("earL", -1), ("earR", 1)):
        if k in ch:
            r = ch[k].rotation_euler; base_y = ch["_eary" + k]
            K(ch[k], g, rotation_euler=(ed, base_y + (s * ed * -0.35 if ch["kind"] == "fox" else s * abs(ed) * 0.5), 0))
def init_mood(ch, m="neutral"):
    for k in ("browL", "browR"):
        if k in ch: ch["_browz" + k] = ch[k].location[2]
    for k in ("earL", "earR"):
        if k in ch: ch["_eary" + k] = ch[k].rotation_euler[1]
    mz, br, bz, es, ed = MOODS[m]
    if "mouth" in ch: ch["mouth"].scale = (1, 1, mz)
    for k, s in (("browL", -1), ("browR", 1)):
        if k in ch: ch[k].rotation_euler = (0, s * -br, 0); ch[k].location[2] = ch["_browz" + k] + bz
    for k in ("eyeL", "eyeR"):
        if k in ch: ch[k].scale = (es if es > 1 else 1, 1, es)
    for k, s in (("earL", -1), ("earR", 1)):
        if k in ch: ch[k].rotation_euler = (ed, ch["_eary" + k] + (s * ed * -0.35 if ch["kind"] == "fox" else s * abs(ed) * 0.5), 0)
    mood(ch, 1, m, 0)
def talk(ch, f0, f1):
    if "mouth" not in ch: return
    z = ch["mouth"].scale[2]
    for f in range(f0, f1, 4): K(ch["mouth"], f, scale=(1 + 0.25 * rnd.random(), 1, z * (0.6 + 0.8 * rnd.random())))
    K(ch["mouth"], f1, scale=(1, 1, z))
    for f in range(f0, f1, 9): K(ch["head"], f, rotation_euler=(math.radians(rnd.uniform(-5, 4)), math.radians(rnd.uniform(-3, 3)), ch["head"].rotation_euler[2]))
def arms(ch, f, l=(0, 0, 0), r=(0, 0, 0)):
    K(ch["armL"], f, rotation_euler=tuple(math.radians(a) for a in l)); K(ch["armR"], f, rotation_euler=tuple(math.radians(a) for a in r))
def breathe(ch, f0, f1, per=60):
    for f in range(f0, f1, per // 2):
        k = (f - f0) // (per // 2) % 2; K(ch["body"], f, scale=(1, 1, 1.0 + 0.015 * k))

# ---------------- props ----------------
GOLD = mat("gold", (1.0, 0.62, 0.04), rough=0.25, metal=0.6, emit=0.35, ecol=(1.0, 0.55, 0.05))
def apple(name, r=0.13, glow=True):
    a = empty(name)
    prim("sph", "apple", (0, 0, 0), (r * 1.05, r * 1.05, r * 0.92), GOLD, a)
    prim("cyl", "stem", (0, 0, r * 0.95), (r * 0.08, r * 0.08, r * 0.45), mat("stem", (0.3, 0.16, 0.05)), a, rot=(0.2, 0, 0))
    prim("sph", "leaf", (r * 0.28, 0, r * 1.05), (r * 0.32, r * 0.1, r * 0.13), mat("leafg", (0.2, 0.75, 0.15), rough=0.4), a, rot=(0, -0.5, 0.3))
    if glow:
        ld = bpy.data.lights.new(name + "L", "POINT"); ld.energy = 5; ld.color = (1, 0.7, 0.25); ld.shadow_soft_size = 0.1
        try: ld.use_shadow = False
        except Exception: pass
        lo = bpy.data.objects.new(name + "L", ld); sc.collection.objects.link(lo); lo.parent = a; lo.location = (0, -0.15, 0.05)
    return a
def sparkles(name, n, center, radius, f0, f1, size=0.025, col=(1, 0.85, 0.4), rise=0.6, emit=12):
    m = mat("spark_" + name, col, emit=emit)
    for i in range(n):
        o = prim("sphlo", f"{name}{i}", center, (size,) * 3, m)
        a0 = rnd.uniform(0, 6.28); r = rnd.uniform(0.2, 1) * radius; st = f0 + rnd.randint(0, max(1, (f1 - f0) // 2)); ln = rnd.randint(18, 40)
        p0 = (center[0] + r * math.cos(a0), center[1] + r * math.sin(a0), center[2] + rnd.uniform(-0.2, 0.3))
        K(o, 1, scale=(0, 0, 0)); K(o, st, scale=(0, 0, 0), location=p0)
        K(o, st + ln // 3, scale=(size,) * 3); K(o, st + ln, scale=(0, 0, 0), location=(p0[0], p0[1], p0[2] + rise))

# ---------------- world ----------------
def sky(top, mid, hor, strength=1.0):
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True; nt = w.node_tree; bg = nt.nodes["Background"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ"); cr = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(tc.outputs["Generated"], sp.inputs[0]); nt.links.new(sp.outputs[2], cr.inputs[0]); nt.links.new(cr.outputs[0], bg.inputs[0])
    e = cr.color_ramp.elements; e[0].position = 0.0; e[0].color = (*hor, 1); e[1].position = 0.55; e[1].color = (*top, 1)
    m = e.new(0.16); m.color = (*mid, 1); bg.inputs[1].default_value = strength

def ground(col1, col2, size=80):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=120, y_subdivisions=120, size=size); g = bpy.context.object; g.name = "ground"
    for v in g.data.vertices:
        x, y = v.co.x, v.co.y; d = math.hypot(x, y - 2)
        v.co.z = (0.0 if d < 6 else 0.5 * (1 - math.cos(min(d - 6, 14) / 14 * math.pi)) * 1.4) + 0.06 * math.sin(x * 0.9) * math.cos(y * 0.7)
    smooth(g)
    m = bpy.data.materials.new("grass"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.85
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.5; cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (*col1, 1); cr.color_ramp.elements[1].color = (*col2, 1)
    nt.links.new(nz.outputs[0], cr.inputs[0]); nt.links.new(cr.outputs[0], b.inputs["Base Color"])
    g.data.materials.append(m); return g
def gz(x, y):
    d = math.hypot(x, y - 2); return (0.0 if d < 6 else 0.5 * (1 - math.cos(min(d - 6, 14) / 14 * math.pi)) * 1.4) + 0.06 * math.sin(x * 0.9) * math.cos(y * 0.7)

LEAVES = [(0.18, 0.62, 0.2), (0.3, 0.72, 0.18), (0.12, 0.55, 0.32), (0.45, 0.78, 0.2), (0.95, 0.55, 0.75), (0.25, 0.7, 0.6)]
def tree(x, y, s=1.0, leaf=None, name="tree"):
    z = gz(x, y); t = empty(name, (x, y, z)); t.scale = (s,) * 3
    prim("cone", "trunk", (0, 0, 0.9), (0.22, 0.22, 1.9), mat("bark", (0.36, 0.2, 0.09), rough=0.9), t)
    lm = mat("leaf%d" % (leaf if leaf is not None else 0), LEAVES[leaf or 0], rough=0.7, sheen=0.4)
    for (dx, dy, dz, r) in ((0, 0, 2.3, 0.95), (0.55, 0.1, 1.95, 0.7), (-0.55, -0.1, 2.0, 0.72), (0.1, 0.4, 2.85, 0.65), (-0.15, -0.35, 2.7, 0.55)):
        prim("sph", "leaf", (dx, dy, dz), (r, r, r * 0.9), lm, t)
    return t
def mushroom(x, y, s, col, glow=3.0):
    z = gz(x, y); m = empty("mush", (x, y, z)); m.scale = (s,) * 3; m.rotation_euler = (rnd.uniform(-0.1, 0.1), rnd.uniform(-0.1, 0.1), 0)
    prim("cyl", "stem", (0, 0, 0.12), (0.06, 0.06, 0.24), mat("mstem", (0.95, 0.9, 0.8)), m)
    prim("hemi", "cap", (0, 0, 0.22), (0.17, 0.17, 0.12), mat("cap%.2f" % col[0], col, emit=glow, rough=0.4), m)
    for i in range(4):
        a = i * 1.6 + 0.3; prim("sphlo", "dot", (0.1 * math.cos(a), 0.1 * math.sin(a), 0.3), (0.025, 0.025, 0.012), mat("mdot", (1, 1, 1), emit=1.5), m)
    return m
def flower(x, y, col):
    z = gz(x, y); f = empty("fl", (x, y, z))
    prim("cyl", "st", (0, 0, 0.08), (0.008, 0.008, 0.16), mat("fstem", (0.2, 0.6, 0.15)), f)
    for i in range(5):
        a = i * 1.2566; prim("sphlo", "pet", (0.035 * math.cos(a), 0.035 * math.sin(a), 0.17), (0.03, 0.03, 0.012), mat("pet%.2f%.2f" % col[:2], col, rough=0.5), f)
    prim("sphlo", "c", (0, 0, 0.175), (0.02, 0.02, 0.015), mat("fc", (1.0, 0.85, 0.1)), f)
def bush(x, y, s):
    z = gz(x, y); b = empty("bush", (x, y, z)); b.scale = (s,) * 3
    for (dx, dy, dz, r) in ((0, 0, 0.25, 0.4), (0.35, 0.05, 0.2, 0.3), (-0.3, 0.1, 0.18, 0.3)):
        prim("sph", "b", (dx, dy, dz), (r, r, r * 0.85), mat("bushm", (0.15, 0.5, 0.2), rough=0.7, sheen=0.4), b)
def fireflies(n, area, zr, f0=1, col=(0.9, 1.0, 0.45)):
    m = mat("ffly", col, emit=18)
    for i in range(n):
        o = prim("sphlo", "ff", (rnd.uniform(*area[0]), rnd.uniform(*area[1]), rnd.uniform(*zr)), (0.018,) * 3, m)
        for fc in ("location",):
            o.keyframe_insert("location", frame=1)
            for fcu in o.animation_data.action.fcurves:
                n_ = fcu.modifiers.new("NOISE"); n_.scale = rnd.uniform(30, 60); n_.strength = 0.5; n_.phase = rnd.uniform(0, 100)

def forest(variant="day"):
    ground((0.12, 0.45, 0.08), (0.35, 0.68, 0.12)) if variant != "sunset" else ground((0.3, 0.5, 0.15), (0.55, 0.62, 0.2))
    rr = random.Random(3)
    pts = []
    for i in range(70):
        a = rr.uniform(0, 2 * math.pi); d = rr.uniform(7.5, 26)
        x, y = d * math.cos(a), 2 + d * math.sin(a)
        if y < -3 and abs(x) < 7: continue
        if any(math.hypot(x - px, y - py) < 2.2 for px, py in pts): continue
        pts.append((x, y)); tree(x, y, rr.uniform(0.9, 1.6), leaf=rr.choice([0, 0, 1, 2, 3, 4, 5]))
    for i in range(46):
        a = rr.uniform(0, 2 * math.pi); d = rr.uniform(2.2, 9)
        x, y = d * math.cos(a), 2 + d * math.sin(a)
        if y < -1 and abs(x) < 2.2: continue
        mushroom(x, y, rr.uniform(0.6, 1.5), rr.choice([(1.0, 0.25, 0.3), (0.65, 0.3, 1.0), (0.2, 0.85, 1.0), (1.0, 0.5, 0.15)]), 2.5 if variant == "day" else 5)
    for i in range(170):
        a = rr.uniform(0, 2 * math.pi); d = rr.uniform(1.3, 10)
        x, y = d * math.cos(a), 2 + d * math.sin(a)
        if abs(x) < 0.9 and -4 < y < 1.2: continue
        flower(x, y, rr.choice([(1.0, 0.3, 0.5), (1.0, 0.85, 0.2), (0.7, 0.4, 1.0), (1, 1, 1), (0.3, 0.6, 1.0)]))
    for i in range(14):
        a = rr.uniform(0, 2 * math.pi); d = rr.uniform(5.5, 8)
        bush(d * math.cos(a), 2 + d * math.sin(a), rr.uniform(0.8, 1.5))
    # path of stepping stones
    for i in range(10):
        prim("sph", "stone", (0.25 * math.sin(i * 0.9), -9 + i * 0.95, gz(0, -9 + i)), (0.28, 0.22, 0.05), mat("stone", (0.62, 0.6, 0.58), rough=0.8))

def oak(x=0, y=3.6, s=1.0):
    t = empty("oak", (x, y, 0)); t.scale = (s,) * 3
    bark = mat("oakbark", (0.4, 0.23, 0.1), rough=0.9)
    prim("cone", "trunk", (0, 0, 1.5), (0.55, 0.55, 3.4), bark, t)
    for a in range(5):
        ang = a * 1.25; prim("cone", "root", (0.45 * math.cos(ang), 0.45 * math.sin(ang), 0.12), (0.22, 0.22, 0.5), bark, t, rot=(0.9 * math.sin(ang), -0.9 * math.cos(ang), 0))
    lm = mat("oakleaf", (0.2, 0.62, 0.22), rough=0.7, sheen=0.5)
    for (dx, dy, dz, r) in ((0, 0, 3.6, 1.6), (1.2, 0.2, 3.2, 1.2), (-1.25, -0.1, 3.25, 1.2), (0.2, 0.7, 4.3, 1.1), (-0.3, -0.6, 4.25, 1.0), (0.8, -0.5, 4.0, 0.9)):
        prim("sph", "leaf", (dx, dy, dz), (r, r, r * 0.88), lm, t)
    return t

def sun(energy, col, el, az, angle=8):
    ld = bpy.data.lights.new("sun", "SUN"); ld.energy = energy; ld.color = col; ld.angle = math.radians(angle)
    o = bpy.data.objects.new("sun", ld); sc.collection.objects.link(o); o.rotation_euler = (math.radians(90 - el), 0, math.radians(az)); return o
def area(loc, tgt, energy, col=(1, 1, 1), size=4):
    ld = bpy.data.lights.new("fill", "AREA"); ld.energy = energy; ld.color = col; ld.size = size
    o = bpy.data.objects.new("fill", ld); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o

def camera(keys, lens=30, dof=None, fstop=2.8, shake=0.006):
    cd = bpy.data.cameras.new("C"); cd.lens = lens; cd.sensor_fit = "VERTICAL"; cd.sensor_height = 36
    cam = bpy.data.objects.new("C", cd); sc.collection.objects.link(cam); sc.camera = cam
    tg = empty("camT")
    con = cam.constraints.new("TRACK_TO"); con.target = tg; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    for (t, loc, tgt) in keys:
        f = fr(t) if isinstance(t, float) else t
        K(cam, f, location=loc); K(tg, f, location=tgt)
    for ob in (cam, tg):
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points: kp.interpolation = "BEZIER"; kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
            if ob is cam and shake:
                n = fc.modifiers.new("NOISE"); n.scale = 40 + 10 * fc.array_index; n.strength = shake; n.phase = rnd.uniform(0, 50)
    if dof is not None:
        cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
        cd.dof.focus_object = dof
    return cam

# ======================= characters (same in every shot) =======================
FOX_FUR = mat("fox_fur", (1.0, 0.38, 0.06), rough=0.6, sheen=0.5); FOX_CREAM = mat("fox_cream", (1.0, 0.93, 0.82), rough=0.6, sheen=0.5)
FOX_DARK = mat("fox_dark", (0.18, 0.08, 0.05), rough=0.6)
BUN_FUR = mat("bun_fur", (0.93, 0.9, 0.97), rough=0.6, sheen=0.6); BUN_W = mat("bun_w", (1, 1, 1), rough=0.6, sheen=0.6)
BUN_DARK = mat("bun_dark", (1.0, 0.78, 0.82), rough=0.6)
def make_fox(): c = biped("Finn", FOX_FUR, FOX_CREAM, FOX_DARK, "fox"); init_mood(c, "happy"); return c
def make_pip(): c = biped("Pip", BUN_FUR, BUN_W, BUN_DARK, "bunny", 0.86); init_mood(c, "neutral"); return c
def make_bella(): c = bird("Bella", 1.0); init_mood(c, "neutral"); return c

def day_light():
    sky((0.25, 0.55, 1.0), (0.55, 0.78, 1.0), (1.0, 0.92, 0.75), 1.1)
    sun(4.0, (1.0, 0.93, 0.8), 42, -35, 6); area((0, -6, 5), (0, 0, 0.6), 250, (1.0, 0.95, 0.9), 6)
def magic_light():
    sky((0.18, 0.3, 0.75), (0.65, 0.55, 0.95), (1.0, 0.8, 0.55), 1.0)
    sun(3.2, (1.0, 0.85, 0.65), 30, -40, 8); area((0, -6, 5), (0, 0, 0.6), 220, (1.0, 0.9, 0.95), 6)
def sunset_light():
    sky((0.25, 0.25, 0.6), (0.95, 0.45, 0.45), (1.0, 0.65, 0.3), 1.0)
    sun(3.0, (1.0, 0.6, 0.35), 10, 160, 10); area((0, -6, 4), (0, 0, 0.6), 200, (1.0, 0.75, 0.6), 6)

# ======================= shots =======================
A = fr
if SHOT == 1:   # title: fly down through the canopy into the glowing clearing, Finn trots along the path
    day_light(); forest(); oak()
    fx = make_fox(); blinks(fx)
    walk(fx, 1, NF, (0.0, -6.5, 0.02), (0.0, -1.0, 0.0), step=9, amp=0.6)
    place(fx, 1, yaw=0); wag(fx, 1, NF)
    head(fx, 1, 0, -5); head(fx, A(7.5), -20, 0); head(fx, A(9.5), 15, -5); head(fx, NF, 0, 0)
    sparkles("mag", 40, (0, -2, 1.5), 4, 1, NF, 0.02, (1, 0.95, 0.6), 1.0)
    fireflies(30, ((-5, 5), (-6, 4)), (0.4, 2.5))
    camera([(1, (0, -16, 9.5), (0, -3, 2.0)), (A(4.5), (0.8, -12, 4.0), (0, -4, 1.0)), (A(9.0), (1.4, -8.6, 1.4), (0, -4.0, 0.7)), (NF, (1.6, -4.3, 1.1), (0, -1.6, 0.65))], lens=30)

elif SHOT == 2:   # Finn reaches the old oak, a sparkle at the top
    day_light(); forest(); oak()
    ap = apple("gold_apple"); ap.location = (0.35, 2.25, 2.55)
    for f in range(1, NF, 4): K(ap, f, rotation_euler=(0, 0, 0.15 * math.sin(f / 6)))
    sparkles("tw", 30, (0.35, 2.25, 2.55), 0.5, 1, NF, 0.025, (1, 0.9, 0.4), 0.3, 25)
    fx = make_fox(); blinks(fx, 80, 50)
    walk(fx, 1, A(2.2), (0, -0.6, 0), (0, 1.4, 0), step=9); wag(fx, 1, NF)
    head(fx, 1, 0, 0); head(fx, A(2.4), 0, 0); head(fx, A(3.2), 0, -32); head(fx, NF, 6, -36)
    mood(fx, A(2.6), "surprised", 5); K(fx["body"], A(2.6), location=(0, 0, 0)); K(fx["body"], A(2.9), location=(0, 0, 0.08)); K(fx["body"], A(3.2), location=(0, 0, 0))
    camera([(1, (1.8, -2.6, 0.9), (0, 0.5, 0.8)), (A(3.0), (1.4, -0.7, 0.55), (0.2, 1.8, 1.6)), (NF, (1.15, -0.35, 0.45), (0.35, 2.2, 2.35))], lens=24)

elif SHOT == 3:   # plop! the golden apple lands in his paws
    day_light(); forest(); oak()
    fx = make_fox(); place(fx, 1, (0, 1.4, 0), 0); blinks(fx, 90, 70); wag(fx, 1, NF)
    init_mood(fx, "surprised"); head(fx, 1, 0, -25)
    ap = apple("gold_apple")
    land = A(LS(0) + 0.05)
    K(ap, 1, location=(0.0, 1.05, 2.6)); K(ap, land, location=(0.0, 1.07, 0.66))
    ap.animation_data.action.fcurves[0].keyframe_points  # gravity ease
    for fc in ap.animation_data.action.fcurves:
        fc.keyframe_points[0].interpolation = "QUAD"; fc.keyframe_points[0].easing = "EASE_IN"
    K(ap, land + 4, location=(0.0, 1.07, 0.74)); K(ap, land + 8, location=(0.0, 1.07, 0.66))
    K(ap, land - 1, scale=(1, 1, 1)); K(ap, land + 1, scale=(1.25, 1.25, 0.75)); K(ap, land + 6, scale=(0.95, 0.95, 1.06)); K(ap, land + 10, scale=(1, 1, 1))
    arms(fx, 1, (-60, 0, 10), (-60, 0, -10)); arms(fx, land - 6, (-80, 0, 25), (-80, 0, -25)); arms(fx, land, (-75, 0, 32), (-75, 0, -32))
    K(fx["body"], land, scale=(1, 1, 1)); K(fx["body"], land + 2, scale=(1.08, 1.08, 0.9)); K(fx["body"], land + 7, scale=(1, 1, 1))
    head(fx, land - 4, 0, -25); head(fx, land + 4, 0, 12)
    mood(fx, land + 6, "joy", 5)
    sparkles("burst", 40, (0, 1.07, 0.7), 0.5, land, land + 20, 0.025, (1, 0.9, 0.35), 0.5, 25)
    camera([(1, (0.9, -0.6, 1.2), (0, 1.3, 1.1)), (NF, (0.55, -0.3, 0.9), (0, 1.3, 0.85))], lens=32, dof=fx["head"], fstop=2.0)

elif SHOT == 4:   # "it's all mine!" - hugging the apple, swaying happily
    day_light(); forest(); oak()
    fx = make_fox(); place(fx, 1, (0, 1.4, 0), 0); wag(fx, 1, NF, 0.45, 10)
    init_mood(fx, "joy")
    ap = apple("gold_apple"); ap.parent = fx["body"]; ap.location = (0, -0.3, 0.55)
    arms(fx, 1, (-70, 0, 40), (-70, 0, -40))
    for f in range(1, NF, 12):
        k = (f // 12) % 2; K(fx["body"], f, rotation_euler=(0, 0.12 if k else -0.12, 0))
    head(fx, 1, 0, 8, 6); head(fx, A(LS(0) + 0.6), 0, 6, -10); head(fx, A(LS(0) + 1.4), 0, 8, 10); head(fx, NF, 0, 10, -6)
    talk(fx, A(LS(0)), A(LS(0) + 1.1))
    mood(fx, A(LS(0) + 1.2), "love", 6)
    sparkles("love", 25, (0, 1.1, 0.8), 0.5, 1, NF, 0.02, (1, 0.9, 0.4), 0.6)
    camera([(1, (0.25, -0.35, 1.15), (0, 1.35, 0.95)), (NF, (-0.2, -0.05, 1.05), (0, 1.35, 0.92))], lens=38, dof=fx["head"], fstop=1.8)

elif SHOT == 5:   # Pip the bunny and Bella the bluebird arrive, sad and hungry
    day_light(); forest(); oak()
    fx = make_fox(); place(fx, 1, (0, 1.4, 0), 0); wag(fx, 1, NF, 0.2, 18); blinks(fx, 75, 30)
    ap = apple("gold_apple"); ap.parent = fx["body"]; ap.location = (0, -0.3, 0.55)
    arms(fx, 1, (-70, 0, 40), (-70, 0, -40))
    init_mood(fx, "happy"); head(fx, 1, 0, 5)
    pip = make_pip(); blinks(pip, 65, 40); init_mood(pip, "sad")
    hop(pip, 1, 5, (-3.2, -0.6, 0), (-1.0, 0.4, 0), 0.18, 13); place(pip, 1, yaw=65); place(pip, 66, yaw=65); place(pip, 76, yaw=75)
    br = make_bella(); blinks(br, 60, 30); init_mood(br, "sad")
    K(br["root"], 1, location=(2.8, -0.5, 2.6)); K(br["root"], 70, location=(1.05, 0.5, 0.55)); place(br, 1, yaw=-70); place(br, 70, yaw=-75)
    flap(br, 1, 74, 5); flap(br, A(LS(1) + 1.0), A(LS(1) + 1.6), 6, 0.6)
    head(fx, A(LS(0) + 0.3), 0, 5); head(fx, A(LS(0) + 0.8), -35, 0); head(fx, A(LS(1)), -45, 5); head(fx, NF, -20, 8)
    mood(fx, A(LS(0) + 0.5), "surprised", 5); mood(fx, A(LS(1) + 0.4), "think", 10)
    talk(pip, A(LS(1) + 0.1), A(LE(1) - 0.2)); head(pip, 1, 0, 10)
    for t in (LS(0) + 0.6, LS(1)): K(pip["body"], A(t), rotation_euler=(0, 0, 0)); K(pip["body"], A(t) + 10, rotation_euler=(0.1, 0, 0))
    head(br, 1, 0, 0); head(br, A(LS(1) + 2), 10, 15)
    camera([(1, (0.4, -4.6, 1.3), (0, 0.3, 0.6)), (A(LS(1)), (-0.4, -3.6, 1.1), (-0.1, 0.4, 0.55)), (NF, (1.0, -2.9, 0.95), (-0.35, 0.4, 0.55))], lens=30)

elif SHOT == 6:   # Finn looks at the apple, then at his hungry friends - his heart feels warm
    day_light(); forest(); oak()
    fx = make_fox(); place(fx, 1, (0, 1.4, 0), -25); wag(fx, A(LS(0) + 4.0), NF, 0.3, 14)
    ap = apple("gold_apple"); ap.parent = fx["body"]; ap.location = (0, -0.3, 0.55)
    arms(fx, 1, (-70, 0, 40), (-70, 0, -40)); init_mood(fx, "think")
    pip = make_pip(); place(pip, 1, (-1.0, 0.4, 0), 75); init_mood(pip, "sad"); blinks(pip, 70, 20)
    br = make_bella(); place(br, 1, (1.05, 0.5, 0.55), -75); init_mood(br, "sad"); blinks(br, 60, 35)
    head(fx, 1, 0, 30); head(fx, A(LS(0) + 1.6), 0, 32); head(fx, A(LS(0) + 2.3), -40, 0); head(fx, A(LS(0) + 3.0), -40, 0); head(fx, A(LS(0) + 3.6), 55, 0); head(fx, NF, 10, -5)
    blink(fx, A(LS(0) + 2.2)); blink(fx, A(LS(0) + 4.2))
    mood(fx, A(LS(0) + 4.0), "love", 10)
    heart = empty("heart", (0, 1.1, 0.95))
    hm = mat("heartm", (1.0, 0.3, 0.55), emit=6)
    for s in (-1, 1): prim("sph", "hh", (s * 0.045, 0, 0.03), (0.06, 0.03, 0.06), hm, heart)
    prim("cone", "hb", (0, 0, -0.04), (0.09, 0.035, 0.09), hm, heart, rot=(math.pi, 0, 0))
    K(heart, 1, scale=(0, 0, 0)); K(heart, A(LS(0) + 4.0), scale=(0, 0, 0)); K(heart, A(LS(0) + 4.4), scale=(1.4, 1.4, 1.4), location=(0, 0.9, 1.15)); K(heart, NF, scale=(1.1, 1.1, 1.1), location=(0, 0.9, 1.6))
    camera([(1, (0.5, -1.1, 1.0), (0, 1.2, 0.85)), (NF, (0.25, -0.25, 1.05), (0, 1.3, 1.05))], lens=34, dof=fx["head"], fstop=2.2)

elif SHOT == 7:   # "let's share it!" - three pieces, happy friends
    day_light(); forest(); oak()
    fx = make_fox(); place(fx, 1, (0, 1.4, 0), 0); wag(fx, 1, NF, 0.45, 10); init_mood(fx, "happy"); blinks(fx, 80, 60)
    pip = make_pip(); place(pip, 1, (-1.0, 0.4, 0), 75); init_mood(pip, "sad"); blinks(pip, 70, 20)
    br = make_bella(); place(br, 1, (1.05, 0.5, 0.55), -75); init_mood(br, "sad"); blinks(br, 60, 35)
    talk(fx, A(LS(0)), A(LS(0) + 1.0)); head(fx, 1, 0, 0)
    split = A(LS(0) + 2.2)
    whole = apple("gold_apple", glow=True); whole.parent = fx["body"]; whole.location = (0, -0.32, 0.6)
    K(whole, 1, scale=(1, 1, 1)); K(whole, split - 1, scale=(1, 1, 1)); K(whole, split, scale=(0, 0, 0))
    arms(fx, 1, (-70, 0, 40), (-70, 0, -40)); arms(fx, split - 6, (-80, 0, 30), (-80, 0, -30)); arms(fx, split + 3, (-75, 0, 55), (-75, 0, -55))
    targets = [(-0.75, 0.55, 0.55), (0.82, 0.62, 0.62), (0.0, 1.07, 0.64)]
    for i, tgt in enumerate(targets):
        pc = apple(f"piece{i}", 0.075, glow=(i == 2)); st = (0.0 + (i - 1) * 0.06, 1.07, 0.66)
        K(pc, 1, scale=(0, 0, 0), location=st); K(pc, split - 1, scale=(0, 0, 0)); K(pc, split + 2, scale=(1.2, 1.2, 1.2), location=st)
        give = split + 18 + i * 6
        K(pc, give, location=st, scale=(1, 1, 1)); K(pc, give + 16, location=(tgt[0] * 0.5 + st[0] * 0.5, (tgt[1] + st[1]) / 2, max(tgt[2], st[2]) + 0.35)); K(pc, give + 30, location=tgt)
    sparkles("snap", 50, (0, 1.07, 0.66), 0.45, split - 2, split + 16, 0.025, (1, 0.9, 0.4), 0.4, 30)
    head(fx, split + 16, -40, 5); head(fx, split + 36, 40, 5); head(fx, NF, 0, -5)
    mood(fx, split + 4, "joy", 5)
    happy = A(LS(1)) - 4
    for c in (pip, br):
        mood(c, happy - 14, "surprised", 4); mood(c, happy, "joy", 6)
    arms(pip, happy - 10, (-60, 0, 0), (-60, 0, 0))
    bounce(pip, happy + 2, 4, 0.18, 11); flap(br, happy, NF - 5, 5, 0.9)
    K(br["root"], happy, location=(1.05, 0.5, 0.55)); K(br["root"], happy + 12, location=(1.05, 0.5, 0.9)); K(br["root"], NF, location=(0.95, 0.55, 0.85))
    bounce(fx, happy + 6, 3, 0.1, 12)
    sparkles("joy", 40, (0, 0.6, 0.9), 1.2, happy, NF, 0.02, (1, 0.6, 0.8), 0.8)
    camera([(1, (0.0, -3.6, 1.3), (0, 0.7, 0.7)), (split, (0.2, -2.3, 1.05), (0, 1.0, 0.68)), (NF, (-0.3, -3.5, 1.3), (0, 0.7, 0.7))], lens=27)

elif SHOT == 8:   # magic: golden seeds fall, a tree grows and grows
    magic_light(); forest(); oak()
    fx = make_fox(); place(fx, 1, (-0.7, -0.4, 0), 120); init_mood(fx, "happy"); wag(fx, 1, NF, 0.3, 14); blinks(fx, 70, 30)
    pip = make_pip(); place(pip, 1, (-1.4, -0.1, 0), 115); init_mood(pip, "happy"); blinks(pip, 65, 40)
    br = make_bella(); K(br["root"], 1, location=(0.9, -0.5, 0.95)); place(br, 1, yaw=-150); init_mood(br, "happy"); flap(br, 1, NF, 5, 0.8)
    for f in range(1, NF, 14): K(br["root"], f, location=(0.9, -0.5, 0.95 + 0.08 * ((f // 14) % 2)))
    TX, TY = 0.6, 1.3
    for i in range(3):
        sd = prim("sph", f"seed{i}", (TX - 0.3 + i * 0.25, TY - 0.3, 0.9), (0.03, 0.025, 0.04), GOLD)
        K(sd, 1, location=(TX - 0.3 + i * 0.25, TY - 0.4, 0.9)); K(sd, A(LS(0) + 1.5), location=(TX + (i - 1) * 0.12, TY, 0.02)); K(sd, A(LS(0) + 2.4), scale=(0.03, 0.025, 0.04)); K(sd, A(LS(0) + 2.8), scale=(0, 0, 0))
    g0 = A(LS(0) + 2.5); g1 = A(LE(0) + 1.8)
    gt = empty("gtree", (TX, TY, 0))
    trunk = prim("cone", "gtrunk", (0, 0, 0), (0.18, 0.18, 1.0), mat("gbark", (0.55, 0.32, 0.1), rough=0.6, emit=0.2), gt)
    tr = empty("trunkp", (0, 0, 0), gt); trunk.parent = tr; trunk.location = (0, 0, 0.5)
    K(tr, 1, scale=(0, 0, 0)); K(tr, g0, scale=(0.1, 0.1, 0.05)); K(tr, g0 + (g1 - g0) // 3, scale=(0.5, 0.5, 0.9)); K(tr, g0 + 2 * (g1 - g0) // 3, scale=(0.9, 0.9, 1.8)); K(tr, g1, scale=(1.3, 1.3, 2.6))
    lm = mat("gleaf", (0.35, 0.8, 0.3), rough=0.6, sheen=0.6, emit=0.15)
    blobs = ((0, 0, 2.7, 0.9), (0.6, 0.1, 2.4, 0.6), (-0.6, -0.1, 2.45, 0.62), (0.1, 0.3, 3.25, 0.6), (-0.1, -0.35, 3.1, 0.5))
    for j, (dx, dy, dz, r) in enumerate(blobs):
        lf = prim("sph", "gleaf", (dx, dy, dz), (0, 0, 0), lm, gt); s0 = g0 + int((g1 - g0) * (0.45 + 0.1 * j))
        K(lf, 1, scale=(0, 0, 0)); K(lf, s0, scale=(0, 0, 0), location=(dx * 0.3, dy * 0.3, dz * 0.5)); K(lf, s0 + 10, scale=(r * 1.1,) * 3, location=(dx, dy, dz)); K(lf, s0 + 16, scale=(r, r, r * 0.9))
    sparkles("grow", 120, (TX, TY, 1.2), 1.3, g0, NF, 0.025, (1, 0.85, 0.35), 1.6, 25)
    sparkles("swirl", 60, (TX, TY, 0.3), 0.6, A(LS(0) + 1.0), g1, 0.02, (0.8, 0.7, 1.0), 2.5, 25)
    for c in (fx, pip):
        mood(c, A(LS(0) + 1.2), "surprised", 6)
        head(c, 1, 0, 0); head(c, g0, 0, -5); head(c, g1, 0, -30)
        arms(c, 1, (0, 0, 0), (0, 0, 0)); arms(c, g0 + 20, (-150, 0, 20), (-150, 0, -20))
    mood(fx, g1, "joy", 6); mood(pip, g1 + 4, "joy", 6); mood(br, g1, "joy", 6)
    bounce(fx, g1 + 6, 3, 0.12, 12); bounce(pip, g1 + 2, 4, 0.18, 11)
    camera([(1, (2.2, -2.5, 0.8), (-0.3, 0.4, 0.65)), (g0, (2.3, -3.0, 0.75), (0.2, 0.9, 0.6)), (g1, (2.5, -5.0, 0.95), (0.4, 1.1, 1.9)), (NF, (2.6, -5.5, 1.05), (0.4, 1.1, 2.1))], lens=26)

elif SHOT == 9:   # the golden tree full of apples - enough for everyone
    magic_light(); forest(); oak()
    TX, TY = 0.6, 1.3
    gt = empty("gtree", (TX, TY, 0)); gt.scale = (1.3, 1.3, 1.3)
    prim("cone", "gtrunk", (0, 0, 1.3), (0.18, 0.18, 2.6), mat("gbark", (0.55, 0.32, 0.1), rough=0.6, emit=0.2), gt)
    lm = mat("gleaf", (0.35, 0.8, 0.3), rough=0.6, sheen=0.6, emit=0.15)
    blobs = ((0, 0, 2.7, 0.9), (0.6, 0.1, 2.4, 0.6), (-0.6, -0.1, 2.45, 0.62), (0.1, 0.3, 3.25, 0.6), (-0.1, -0.35, 3.1, 0.5))
    for (dx, dy, dz, r) in blobs: prim("sph", "gleaf", (dx, dy, dz), (r, r, r * 0.9), lm, gt)
    rr = random.Random(11)
    for i in range(22):
        dx, dy, dz, r = rr.choice(blobs); u = Vector((rr.uniform(-1, 1), rr.uniform(-1, -0.2), rr.uniform(-0.8, 0.5))).normalized()
        a = apple(f"ga{i}", 0.09, glow=(i % 6 == 0)); a.parent = gt; a.location = (dx + u.x * r * 0.95, dy + u.y * r * 0.95, dz + u.z * r * 0.85)
        K(a, 1, scale=(0, 0, 0)); K(a, 2 + i * 2, scale=(0, 0, 0)); K(a, 8 + i * 2, scale=(1.3, 1.3, 1.3)); K(a, 12 + i * 2, scale=(1, 1, 1))
    sparkles("tree", 90, (TX, TY, 3.0), 1.8, 1, NF, 0.025, (1, 0.85, 0.35), 1.2, 25)
    fx = make_fox(); pip = make_pip(); br = make_bella()
    for c, ph in ((fx, 0.0), (pip, 2.1), (br, 4.2)):
        init_mood(c, "joy"); blinks(c, 80, 30)
        for f in range(1, NF + 1, 3):
            a = ph - (f - 1) / FPS * 0.55; r = 1.6
            x, y = TX + r * math.cos(a), TY - 0.2 + r * math.sin(a)
            yaw = math.degrees(a) + 180
            K(c["root"], f, location=(x, y, 0.5 + 0.1 * math.sin(f / 5) if c is br else 0), rotation_euler=(0, 0, math.radians(yaw)))
    for f in range(1, NF, 10):
        for c in (fx, pip): K(c["body"], f, location=(0, 0, 0.0 if (f // 10) % 2 else 0.12))
    walk(fx, 1, NF, fx["root"].location.copy(), fx["root"].location.copy(), step=8, amp=0.6, bob=0.0) if False else None
    flap(br, 1, NF, 5, 0.9); wag(fx, 1, NF, 0.45, 10)
    for c in (fx, pip): arms(c, 1, (-150, 0, 25), (-150, 0, -25))
    camera([(1, (2.6, -4.6, 1.0), (TX, TY, 1.6)), (NF, (-1.6, -4.9, 1.6), (TX, TY, 2.3))], lens=24)

elif SHOT == 10:   # sunset: the friends together, fireflies, the moral
    sunset_light(); forest("sunset"); oak()
    TX, TY = 0.6, 1.3
    gt = empty("gtree", (TX, TY, 0)); gt.scale = (1.3, 1.3, 1.3)
    prim("cone", "gtrunk", (0, 0, 1.3), (0.18, 0.18, 2.6), mat("gbark", (0.55, 0.32, 0.1), rough=0.6, emit=0.2), gt)
    lm = mat("gleaf", (0.35, 0.8, 0.3), rough=0.6, sheen=0.6, emit=0.15)
    blobs = ((0, 0, 2.7, 0.9), (0.6, 0.1, 2.4, 0.6), (-0.6, -0.1, 2.45, 0.62), (0.1, 0.3, 3.25, 0.6), (-0.1, -0.35, 3.1, 0.5))
    for (dx, dy, dz, r) in blobs: prim("sph", "gleaf", (dx, dy, dz), (r, r, r * 0.9), lm, gt)
    rr = random.Random(11)
    for i in range(18):
        dx, dy, dz, r = rr.choice(blobs); u = Vector((rr.uniform(-1, 1), rr.uniform(-1, -0.2), rr.uniform(-0.8, 0.5))).normalized()
        a = apple(f"ga{i}", 0.09, glow=(i % 6 == 0)); a.parent = gt; a.location = (dx + u.x * r * 0.95, dy + u.y * r * 0.95, dz + u.z * r * 0.85)
    logm = mat("log", (0.45, 0.26, 0.12), rough=0.85)
    prim("cyl", "log", (0, -0.6, 0.16), (0.17, 0.17, 2.0), logm, None, rot=(0, math.radians(90), 0))
    fx = make_fox(); pip = make_pip(); br = make_bella()
    place(fx, 1, (0, -0.62, 0.22), 0); place(pip, 1, (-0.62, -0.62, 0.22), 10); place(br, 1, (0.6, -0.62, 0.32), -10)
    for c in (fx, pip):
        for s in ("legL", "legR"): c[s].rotation_euler = (math.radians(-80), 0, 0)
    init_mood(fx, "love"); init_mood(pip, "happy"); init_mood(br, "happy")
    for c in (fx, pip, br): blinks(c, 75, rnd.randint(10, 50))
    arms(fx, 1, (-60, 0, 25), (-60, 0, -25)); arms(pip, 1, (-60, 0, 25), (-60, 0, -25))
    for nm, c, dy in (("pa", fx, -0.3), ("pb", pip, -0.28)):
        p = apple(nm, 0.075, glow=False); p.parent = c["body"]; p.location = (0, dy, 0.55)
    wag(fx, 1, NF, 0.3, 16)
    head(fx, 1, 0, 0); head(fx, A(LS(0) + 1.0), -30, 0, -6); head(fx, A(LS(0) + 2.4), 30, 0, 6); head(fx, A(LS(1)), 0, -8)
    head(pip, 1, -15, 0, 8); head(pip, A(LS(0) + 1.2), -15, 0, 10); head(br, 1, 20, 0, -8)
    for k in range(4): bounce(br, A(LS(0) + 0.4 + k * 3.0), 2, 0.06, 8)
    mood(fx, A(LS(1)), "joy", 8); mood(pip, A(LS(1)), "joy", 8); mood(br, A(LS(1)), "joy", 8)
    fireflies(60, ((-4, 4), (-2.5, 4)), (0.3, 2.8))
    sparkles("end", 60, (0, -0.4, 1.2), 2.0, A(LS(1)), NF, 0.02, (1, 0.8, 0.5), 1.0, 20)
    camera([(1, (0.2, -2.6, 0.75), (0, -0.6, 0.62)), (A(LE(1)), (0.0, -5.8, 1.3), (0.2, -0.2, 1.0)), (NF, (0.0, -7.4, 2.1), (0.3, 0.6, 1.5))], lens=28)

# ---------------- render ----------------
os.makedirs(OUTD, exist_ok=True)
FR = os.environ.get("FRAMES")
if FR:
    for f in [int(x) for x in FR.split(",")]:
        sc.frame_set(min(f, NF)); sc.render.filepath = os.path.join(OUTD, f"s{SHOT}_{f:04d}.png"); bpy.ops.render.render(write_still=True)
else:
    sc.render.use_overwrite = not os.environ.get("RESUME"); sc.render.filepath = os.path.join(OUTD, "f_####")
    bpy.ops.render.render(animation=True)
print("SHOT_DONE", SHOT, NF)

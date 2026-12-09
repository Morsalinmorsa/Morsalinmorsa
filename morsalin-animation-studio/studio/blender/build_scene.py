"""Runs INSIDE Blender (part of module 11 + modules 3, 4, 6, 8):
builds one scene from a JSON spec and renders its frames (resumable).

    blender -b --factory-startup -P build_scene.py -- spec.json [--still FRAME OUT.png] [--save-blend OUT.blend]

Look: realistic 3D world (PBR procedural materials, sun + sky, ambient occlusion, mist/aerial haze, bloom,
depth of field, motion blur) with 2D-cartoon characters (flat cel shading + thick ink outlines).
Works with Blender 4.0 - 4.4 (EEVEE / EEVEE Next / Cycles).
"""
import bpy, bmesh, json, math, os, sys, time
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SPEC = json.load(open(argv[0], encoding="utf-8"))
STILL = None
SAVE_BLEND = None
if "--still" in argv:
    i = argv.index("--still")
    STILL = (int(argv[i + 1]), argv[i + 2])
if "--save-blend" in argv:
    SAVE_BLEND = argv[argv.index("--save-blend") + 1]
BV = bpy.app.version
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
CYCLES = SPEC.get("engine", "EEVEE") == "CYCLES"
STYLE2D = SPEC.get("style", "3d") == "2d"   # flat 2D cartoon look: flat colours, thick ink, no shadows, flat (orthographic) camera


def log(*a):
    print("[MAS]", *a, flush=True)


def safe(obj, attr, val):
    if hasattr(obj, attr):
        try:
            setattr(obj, attr, val)
        except Exception:
            pass


# ------------------------------------------------------------------------------------ animation helper
def fcurve(idb, path, index):
    idb.keyframe_insert(data_path=path, index=index, frame=1)
    ad = idb.animation_data
    act = ad.action
    fc = None
    if hasattr(act, "fcurves"):
        try:
            fc = act.fcurves.find(path, index=index)
        except Exception:
            fc = None
    if fc is None:  # Blender 4.4+ slotted actions
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
        fc = cb.fcurves.find(path, index=index)
    return fc


def animate(idb, path, index, values, scale=1.0, add=0.0):
    """Bulk keyframes (one per frame, linear)."""
    if values is None or len(values) == 0:
        return
    fc = fcurve(idb, path, index)
    fc.keyframe_points.clear()
    n = len(values)
    fc.keyframe_points.add(n)
    co = []
    for i, v in enumerate(values):
        co += [i + 1, v * scale + add]
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * n)  # LINEAR
    fc.update()


def animate_scalar(idb, path, values):
    """Bulk keys for a non-array property (lens, focus distance)."""
    idb.keyframe_insert(data_path=path, frame=1)
    ad = idb.animation_data
    try:
        fc = ad.action.fcurves.find(path)
    except Exception:
        from bpy_extras import anim_utils
        fc = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves.find(path)
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(values))
    co = []
    for i, v in enumerate(values):
        co += [i + 1, v]
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * len(values))
    fc.update()


R = math.radians


# ------------------------------------------------------------------------------------ materials
MATS = {}


def node_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def toon(color, name=None, tint=(1, 1, 1)):
    """Cel-shaded cartoon material: light is snapped into 3 flat bands, coloured by the base colour."""
    key = ("toon", tuple(round(c, 3) for c in color))
    if key in MATS:
        return MATS[key]
    m, nt, out = node_mat(name or "toon")
    col = [color[i] * tint[i] for i in range(3)] + [1]
    if CYCLES:  # Shader-to-RGB is EEVEE only: Cycles gets a toon BSDF + flat emission mix
        tb = nt.nodes.new("ShaderNodeBsdfToon")
        tb.inputs["Color"].default_value = col
        tb.inputs["Size"].default_value = 0.9
        tb.inputs["Smooth"].default_value = 0.05
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = col
        em.inputs["Strength"].default_value = 0.35
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(tb.outputs[0], add.inputs[0])
        nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out.inputs["Surface"])
    else:
        dif = nt.nodes.new("ShaderNodeBsdfDiffuse")
        s2r = nt.nodes.new("ShaderNodeShaderToRGB")
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        e = ramp.color_ramp.elements
        if STYLE2D:   # two flat bands only: base colour + one soft shade, like hand-painted cel animation
            e[0].position, e[0].color = 0.0, (0.80, 0.78, 0.86, 1)
            e[1].position, e[1].color = 0.35, (1.0, 1.0, 1.0, 1)
        else:
            e[0].position, e[0].color = 0.0, (0.60, 0.58, 0.68, 1)
            e[1].position, e[1].color = 0.55, (0.86, 0.85, 0.88, 1)
            e3 = e.new(0.95)
            e3.color = (1.04, 1.02, 1.0, 1)
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        mix.inputs[1].default_value = col
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(dif.outputs[0], s2r.inputs[0])
        nt.links.new(s2r.outputs[0], bw.inputs[0])
        nt.links.new(bw.outputs[0], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], em.inputs[0])
        nt.links.new(em.outputs[0], out.inputs["Surface"])
    MATS[key] = m
    return m


def emit(color, strength=1.0):
    key = ("emit", tuple(round(c, 3) for c in color), strength)
    if key in MATS:
        return MATS[key]
    m, nt, out = node_mat("emit")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = list(color[:3]) + [1]
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    MATS[key] = m
    return m


def outline_mat():
    if "outline" in MATS:
        return MATS["outline"]
    m = emit((0.012, 0.008, 0.01))
    m = m.copy()
    m.name = "Outline"
    m.use_backface_culling = True
    safe(m, "shadow_method", "NONE")
    MATS["outline"] = m
    return m


def pbr(name, kind, c1, c2=None, rough=0.8, bump=0.2, scale=5.0, emit_strength=0.0):
    """Procedural realistic materials (a flat toon colour in 2D style)."""
    if STYLE2D and not emit_strength:
        mix = c1 if c2 is None else [(a * 0.6 + b * 0.4) for a, b in zip(c1, c2)]
        return toon(list(mix[:3]))
    key = ("pbr", name, kind, tuple(round(x, 3) for x in c1))
    if key in MATS:
        return MATS[key]
    m, nt, out = node_mat(name)
    N = nt.nodes.new
    bsdf = N("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    tc = N("ShaderNodeTexCoord")
    oi = N("ShaderNodeObjectInfo")
    c2 = c2 or [x * 0.6 for x in c1]
    mix = N("ShaderNodeMixRGB")
    mix.inputs[1].default_value = list(c1) + [1]
    mix.inputs[2].default_value = list(c2) + [1]
    bmp = N("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    if kind == "bricks":   # roof tiles / stone path in rows
        tex = N("ShaderNodeTexBrick")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Mortar Size"].default_value = 0.02
        tex.inputs["Color1"].default_value = list(c1) + [1]
        tex.inputs["Color2"].default_value = list(c2) + [1]
        tex.inputs["Mortar"].default_value = [x * 0.35 for x in c2] + [1]
        nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Fac"], bmp.inputs["Height"])
    elif kind == "cobble":
        tex = N("ShaderNodeTexVoronoi")
        tex.feature = "DISTANCE_TO_EDGE"
        tex.inputs["Scale"].default_value = scale
        nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
        cr = N("ShaderNodeMapRange")
        cr.inputs["From Max"].default_value = 0.08
        nt.links.new(tex.outputs["Distance"], cr.inputs["Value"])
        nz = N("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale * 0.7
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mix2 = N("ShaderNodeMixRGB")
        mix2.inputs[2].default_value = [x * 0.25 for x in c2] + [1]
        nt.links.new(nz.outputs["Fac"], mix.inputs[0])
        nt.links.new(mix.outputs[0], mix2.inputs[1])
        inv = N("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(cr.outputs[0], inv.inputs[1])
        nt.links.new(inv.outputs[0], mix2.inputs[0])
        nt.links.new(mix2.outputs[0], bsdf.inputs["Base Color"])
        nt.links.new(cr.outputs[0], bmp.inputs["Height"])
    elif kind == "wood":
        tex = N("ShaderNodeTexWave")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Distortion"].default_value = 6
        nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Fac"], mix.inputs[0])
        nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Fac"], bmp.inputs["Height"])
    elif kind == "stripes":
        tex = N("ShaderNodeTexWave")
        tex.inputs["Scale"].default_value = scale
        tex.wave_profile = "SIN"
        nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
        cr = N("ShaderNodeValToRGB")
        cr.color_ramp.interpolation = "CONSTANT"
        cr.color_ramp.elements[1].position = 0.5
        nt.links.new(tex.outputs["Fac"], cr.inputs[0])
        nt.links.new(cr.outputs[0], mix.inputs[0])
        nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    else:  # "noise": plaster, grass, bark, leaves, dirt, rock
        nz = N("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 8
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        hue = N("ShaderNodeMath")
        hue.operation = "MULTIPLY_ADD"
        hue.inputs[1].default_value = 0.25
        nt.links.new(oi.outputs["Random"], hue.inputs[0])
        nt.links.new(nz.outputs["Fac"], hue.inputs[2])
        nt.links.new(hue.outputs[0], mix.inputs[0])
        nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
        nt.links.new(nz.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs[0], bsdf.inputs["Normal"])
    for nm in ("Specular IOR Level", "Specular"):
        if nm in bsdf.inputs:
            bsdf.inputs[nm].default_value = 0.25
    if emit_strength > 0:
        for nm in ("Emission Color", "Emission"):
            if nm in bsdf.inputs:
                bsdf.inputs[nm].default_value = list(c1) + [1]
                break
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    MATS[key] = m
    return m


# ------------------------------------------------------------------------------------ meshes
COLL = bpy.context.scene.collection


RBOX = set()          # ids of rounded boxes: keep their flat sides flat


def mesh_obj(name, bm, mats, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), smooth=True):
    me = bpy.data.meshes.new(name)
    if smooth and id(bm) not in RBOX:
        for f in bm.faces:
            f.smooth = True
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    COLL.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = [R(a) for a in rot]
    return ob


def bm_shape(shape, scale=(1, 1, 1), seg=20):
    bm = bmesh.new()
    if shape == "sphere":
        bmesh.ops.create_uvsphere(bm, u_segments=seg + 4, v_segments=seg // 2 + 4, radius=1.0)
    elif shape == "ico":
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    elif shape == "cone":
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=1.0, radius2=0.0, depth=2.0)
    elif shape == "cyl":
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=1.0, radius2=1.0, depth=2.0)
    elif shape == "cube":
        bmesh.ops.create_cube(bm, size=2.0)
    elif shape == "rbox":                     # rounded box (blocky avatars): bevel after scaling, flat faces stay flat
        bmesh.ops.create_cube(bm, size=2.0)
        for v in bm.verts:
            v.co = Vector((v.co.x * scale[0], v.co.y * scale[1], v.co.z * scale[2]))
        n0 = len(bm.faces)
        old = set(bm.faces)
        bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=0.28 * min(scale), segments=4, affect="EDGES",
                        profile=0.5)
        for f in bm.faces:
            f.smooth = f not in old
        bm.normal_update()
        RBOX.add(id(bm))
        return bm
    elif shape in ("torus", "ring"):
        maj, mn, us, vs = 1.0, (0.28 if shape == "torus" else 0.1), 24, 8
        verts = []
        for i in range(us):
            a = 2 * math.pi * i / us
            ring = []
            for j in range(vs):
                b = 2 * math.pi * j / vs
                ring.append(bm.verts.new(((maj + mn * math.cos(b)) * math.cos(a), (maj + mn * math.cos(b)) * math.sin(a), mn * math.sin(b))))
            verts.append(ring)
        for i in range(us):
            for j in range(vs):
                bm.faces.new((verts[i][j], verts[(i + 1) % us][j], verts[(i + 1) % us][(j + 1) % vs], verts[i][(j + 1) % vs]))
    for v in bm.verts:
        v.co = Vector((v.co.x * scale[0], v.co.y * scale[1], v.co.z * scale[2]))
    bm.normal_update()
    return bm


def add_outline(ob, width):
    if width <= 0:
        return
    if STYLE2D:
        width *= 1.7
    ob.data.materials.append(outline_mat())
    md = ob.modifiers.new("Outline", "SOLIDIFY")
    md.thickness = width
    md.offset = 1.0
    md.use_flip_normals = True
    md.use_rim = False
    md.material_offset = len(ob.data.materials) - 1


def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    COLL.objects.link(e)
    e.parent = parent
    e.location = loc
    e.empty_display_size = 0.1
    return e


# ------------------------------------------------------------------------------------ world, light, render
def setup_render():
    W, H = SPEC["res"]
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
    r.fps = SPEC.get("fps", 30)
    sc.frame_start, sc.frame_end = 1, SPEC["frames"]
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.compression = 15
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = SPEC.get("exposure", -0.3)
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    mb = SPEC.get("motion_blur", False)
    if CYCLES:
        r.engine = "CYCLES"
        cy = sc.cycles
        cy.samples = SPEC.get("cycles_samples", 64)
        safe(cy, "use_denoising", True)
        prefs = bpy.context.preferences.addons["cycles"].preferences
        dev_used = "CPU"
        for dev in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                prefs.compute_device_type = dev
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type == dev]
                if gpus:
                    for d in prefs.devices:
                        d.use = d.type == dev
                    cy.device = "GPU"
                    dev_used = dev
                    if dev == "OPTIX":
                        safe(cy, "denoiser", "OPTIX")
                    break
            except Exception:
                continue
        log("Cycles device:", dev_used)
        r.use_motion_blur = mb
    else:
        r.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
        ee = sc.eevee
        safe(ee, "taa_render_samples", SPEC.get("samples", 16))
        safe(ee, "use_gtao", True)
        safe(ee, "gtao_distance", 0.6)
        safe(ee, "use_soft_shadows", True)
        safe(ee, "shadow_cube_size", "512")
        safe(ee, "shadow_cascade_size", "2048")
        safe(ee, "use_ssr", False)
        safe(ee, "use_bloom", True)
        safe(ee, "bloom_intensity", 0.035)
        safe(ee, "bloom_threshold", 1.05)
        safe(ee, "use_motion_blur", mb)
        safe(ee, "motion_blur_shutter", 0.5)
        safe(ee, "motion_blur_steps", 1)
        safe(ee, "use_shadows", not STYLE2D)
        safe(ee, "use_raytracing", False)
        safe(r, "use_motion_blur", mb)
    log("engine", r.engine, "Blender", ".".join(map(str, BV)))


def setup_world(L):
    li = L["light"]
    w = bpy.data.worlds.new("Sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, li["hor"] + [1]
    e[1].position, e[1].color = 0.5, li["top"] + [1]
    e.new(0.08).color = [(a + b) / 2 for a, b in zip(li["hor"], li["top"])] + [1]
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = li["amb"] * 1.4
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    w.mist_settings.start = 9
    w.mist_settings.depth = 70
    w.mist_settings.falloff = "QUADRATIC"
    # sun
    sd = bpy.data.lights.new("Sun", "SUN")
    sd.energy = li["power"]
    if STYLE2D:
        safe(sd, "use_shadow", False)
    sd.color = li["sun"]
    sd.angle = R(2.5)
    safe(sd, "use_contact_shadow", True)
    safe(sd, "shadow_cascade_max_distance", 45)
    safe(sd, "shadow_cascade_count", 4)
    sun = bpy.data.objects.new("Sun", sd)
    COLL.objects.link(sun)
    sun.rotation_euler = (R(90 - li["elev"]), 0, R(li["azim"]))
    # compositor: aerial haze from the mist pass (+ glare where EEVEE bloom does not exist)
    sc.view_layers[0].use_pass_mist = True
    sc.use_nodes = True
    tr = sc.node_tree
    for n in list(tr.nodes):
        tr.nodes.remove(n)
    rl = tr.nodes.new("CompositorNodeRLayers")
    comp = tr.nodes.new("CompositorNodeComposite")
    mx = tr.nodes.new("CompositorNodeMixRGB")
    rgb = tr.nodes.new("CompositorNodeRGB")
    rgb.outputs[0].default_value = li["haze"] + [1]
    mul = tr.nodes.new("CompositorNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = L.get("haze", 0.35)
    tr.links.new(rl.outputs["Mist"], mul.inputs[0])
    tr.links.new(mul.outputs[0], mx.inputs[0])
    tr.links.new(rl.outputs["Image"], mx.inputs[1])
    tr.links.new(rgb.outputs[0], mx.inputs[2])
    last = mx.outputs[0]
    if not hasattr(sc.eevee, "use_bloom") or CYCLES:
        gl = tr.nodes.new("CompositorNodeGlare")
        gl.glare_type = "FOG_GLOW"
        safe(gl, "threshold", 1.0)
        safe(gl, "mix", -0.8)
        tr.links.new(last, gl.inputs[0])
        last = gl.outputs[0]
    tr.links.new(last, comp.inputs[0])
    return li


# ------------------------------------------------------------------------------------ environment
def build_env(L):
    li = L["light"]
    grass = pbr("Grass", "noise", L["ground"], [c * 0.55 for c in L["ground"]], rough=0.95, bump=0.35, scale=2.2)
    bm = bm_shape("cube", (70, 70, 0.05))
    mesh_obj("Ground", bm, [grass], loc=(0, 10, -0.05), smooth=False)
    if L["path"] == "cobble":
        pm = pbr("Cobbles", "cobble", [0.42, 0.38, 0.33], [0.3, 0.27, 0.24], rough=0.85, bump=0.6, scale=2.6)
    elif L["path"] == "road":
        pm = pbr("Asphalt", "noise", [0.11, 0.11, 0.12], [0.06, 0.06, 0.07], rough=0.7, bump=0.25, scale=9.0)
    elif L["path"] == "gravel":
        pm = pbr("Gravel", "noise", [0.62, 0.56, 0.46], [0.45, 0.4, 0.33], rough=1.0, bump=0.7, scale=14.0)
    else:
        pm = pbr("Dirt", "noise", [0.42, 0.3, 0.18], [0.3, 0.2, 0.12], rough=1.0, bump=0.4, scale=3.0)
    if L["path"] == "road":
        mesh_obj("Path", bm_shape("cube", (32, 1.6, 0.02)), [pm], loc=(0, 0.25, 0.0), smooth=False)
        paint = pbr("RoadPaint", "noise", [0.9, 0.85, 0.6], [0.8, 0.75, 0.5], rough=0.6, bump=0.0, scale=4)
        for k in range(-15, 16):    # dashed centre line behind the walking lane
            mesh_obj("Lane", bm_shape("cube", (0.5, 0.05, 0.005)), [paint], loc=(k * 2.0, 0.85, 0.022), smooth=False)
        curb = pbr("Curb", "noise", [0.6, 0.6, 0.58], [0.45, 0.45, 0.44], rough=0.9, bump=0.2, scale=6)
        mesh_obj("Curb", bm_shape("cube", (32, 0.12, 0.06)), [curb], loc=(0, -1.4, 0.05), smooth=False)
    else:
        mesh_obj("Path", bm_shape("cube", (32, 1.15, 0.02)), [pm], loc=(0, 0, 0.0), smooth=False)
    wood = pbr("Wood", "wood", [0.36, 0.22, 0.12], [0.22, 0.13, 0.07], rough=0.8, bump=0.3, scale=3)
    dark_wood = pbr("DarkWood", "wood", [0.2, 0.12, 0.07], [0.12, 0.07, 0.04], rough=0.8, bump=0.3, scale=3)
    bark = pbr("Bark", "noise", [0.25, 0.16, 0.09], [0.12, 0.08, 0.05], rough=0.95, bump=0.9, scale=8)
    stone = pbr("Stone", "cobble", [0.55, 0.53, 0.5], [0.4, 0.39, 0.37], rough=0.9, bump=0.5, scale=4)
    glow = li.get("glow", 0.0)
    glass = pbr("Glass", "noise", [0.95, 0.72, 0.38] if glow else [0.16, 0.22, 0.3], [0.1, 0.12, 0.16], rough=0.15, bump=0.0, scale=3,
                emit_strength=glow)
    for i, h in enumerate(L["houses"]):
        x, y, w_, d_, hh = h["x"], h["y"], h["w"], h["d"], h["h"]
        root = empty(f"House{i}", loc=(x, y, 0))
        root.rotation_euler = (0, 0, R(h["rot"]))
        wall = pbr(f"Plaster{i % 6}", "noise", [c * 0.82 for c in h["wall"]], [c * 0.62 for c in h["wall"]], rough=0.95, bump=0.15, scale=4)
        mesh_obj("Walls", bm_shape("cube", (w_ / 2, d_ / 2, hh / 2)), [wall], parent=root, loc=(0, 0, hh / 2), smooth=False)
        # gable roof
        bm = bmesh.new()
        ov, rh = 0.3, h["roof_h"]
        xs, ys = w_ / 2 + ov, d_ / 2 + ov
        v = [bm.verts.new(p) for p in ((-xs, -ys, hh), (xs, -ys, hh), (xs, ys, hh), (-xs, ys, hh), (-xs, 0, hh + rh), (xs, 0, hh + rh))]
        for f in ((v[0], v[1], v[5], v[4]), (v[2], v[3], v[4], v[5]), (v[0], v[4], v[3]), (v[1], v[2], v[5]), (v[0], v[3], v[2], v[1])):
            bm.faces.new(f)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.12)
        roof = pbr(f"Tiles{i % 6}", "bricks", h["roof"], [c * 0.75 for c in h["roof"]], rough=0.7, bump=0.5, scale=7)
        mesh_obj("Roof", bm, [roof], parent=root, smooth=False)
        # timber beams, door, windows
        for bx in (-w_ / 2 + 0.08, w_ / 2 - 0.08):
            mesh_obj("Beam", bm_shape("cube", (0.07, 0.04, hh / 2)), [dark_wood], parent=root, loc=(bx, -d_ / 2 - 0.02, hh / 2), smooth=False)
        mesh_obj("BeamH", bm_shape("cube", (w_ / 2, 0.04, 0.06)), [dark_wood], parent=root, loc=(0, -d_ / 2 - 0.02, hh * 0.55), smooth=False)
        dx = h["door_x"] * w_
        mesh_obj("Door", bm_shape("cube", (0.36, 0.05, 0.62)), [wood], parent=root, loc=(dx, -d_ / 2 - 0.02, 0.62), smooth=False)
        mesh_obj("Knob", bm_shape("sphere", (0.03, 0.03, 0.03), 8), [emit((0.9, 0.7, 0.2), 0.5)], parent=root, loc=(dx + 0.22, -d_ / 2 - 0.08, 0.6))
        for wx in (-w_ / 3.2, w_ / 3.2):
            if abs(wx - dx) < 0.7:
                continue
            mesh_obj("Win", bm_shape("cube", (0.3, 0.04, 0.32)), [glass], parent=root, loc=(wx, -d_ / 2 - 0.02, hh * 0.62), smooth=False)
            mesh_obj("WinF", bm_shape("cube", (0.36, 0.03, 0.04)), [dark_wood], parent=root, loc=(wx, -d_ / 2 - 0.06, hh * 0.62 - 0.33), smooth=False)
            mesh_obj("WinX", bm_shape("cube", (0.025, 0.03, 0.32)), [dark_wood], parent=root, loc=(wx, -d_ / 2 - 0.06, hh * 0.62), smooth=False)
            box = pbr("FlowerBox", "wood", [0.45, 0.28, 0.15], [0.3, 0.17, 0.08], scale=4)
            mesh_obj("Box", bm_shape("cube", (0.34, 0.1, 0.07)), [box], parent=root, loc=(wx, -d_ / 2 - 0.12, hh * 0.62 - 0.42), smooth=False)
            for k in range(4):
                mesh_obj("Bloom", bm_shape("ico", (0.07, 0.07, 0.07)), [toon([1.0, 0.25 + 0.2 * k, 0.35], tint=li["tint"])], parent=root,
                         loc=(wx - 0.24 + 0.16 * k, -d_ / 2 - 0.13, hh * 0.62 - 0.33))
        if h["chimney"]:
            mesh_obj("Chimney", bm_shape("cube", (0.17, 0.17, 0.45)), [stone], parent=root, loc=(w_ * 0.25, d_ * 0.18, hh + rh * 0.75), smooth=False)
    # trees
    for i, t in enumerate(L["trees"]):
        s = t["s"]
        root = empty(f"Tree{i}", loc=(t["x"], t["y"], 0))
        g = [max(0, min(1, c)) for c in (0.13 + t["hue"], 0.36 + t["hue"] * 0.5, 0.1)]
        leaf = pbr(f"Leaves{i % 5}", "noise", g, [c * 0.5 for c in g], rough=0.75, bump=0.7, scale=9)
        if t["kind"] == "pine":
            mesh_obj("Trunk", bm_shape("cyl", (0.12 * s, 0.12 * s, 0.5 * s), 10), [bark], parent=root, loc=(0, 0, 0.5 * s))
            for k in range(3):
                mesh_obj("Pine", bm_shape("cone", ((1.0 - 0.25 * k) * s, (1.0 - 0.25 * k) * s, 0.8 * s), 14), [leaf], parent=root, loc=(0, 0, (1.4 + 0.75 * k) * s))
        else:
            mesh_obj("Trunk", bm_shape("cone", (0.2 * s, 0.2 * s, 1.1 * s), 10), [bark], parent=root, loc=(0, 0, 1.0 * s))
            import random
            rr = random.Random(i)
            for k in range(5):
                r_ = (0.75 + rr.random() * 0.45) * s
                ob = mesh_obj("Canopy", bm_shape("ico", (r_, r_, r_ * 0.9)), [leaf], parent=root,
                              loc=(rr.uniform(-0.6, 0.6) * s, rr.uniform(-0.5, 0.5) * s, (2.1 + rr.uniform(-0.2, 0.7)) * s))
                md = ob.modifiers.new("Leafy", "DISPLACE")
                tex = bpy.data.textures.get("LeafNoise") or bpy.data.textures.new("LeafNoise", "CLOUDS")
                tex.noise_scale = 0.35
                md.texture = tex
                md.strength = 0.25 * s
                md.texture_coords = "GLOBAL"
                sub = ob.modifiers.new("Sub", "SUBSURF")
                sub.levels = sub.render_levels = 1
                ob.modifiers.move(1, 0)
    # fences, lamps, props
    for f in L["fences"]:
        root = empty("Fence", loc=(f["x"], f["y"], 0))
        for k in (-1, 0, 1):
            mesh_obj("Post", bm_shape("cube", (0.05, 0.05, 0.38)), [wood], parent=root, loc=(k * f["len"] / 2 * 0.95, 0, 0.38), smooth=False)
        for z in (0.32, 0.58):
            mesh_obj("Rail", bm_shape("cube", (f["len"] / 2, 0.03, 0.04)), [wood], parent=root, loc=(0, 0, z), smooth=False)
    lamp_glow = emit((1.0, 0.75, 0.4), 6.0 if glow else 0.6)
    metal = pbr("Metal", "noise", [0.08, 0.08, 0.09], [0.05, 0.05, 0.05], rough=0.4, bump=0.1, scale=10)
    for lp in L["lamps"]:
        mesh_obj("LampPost", bm_shape("cyl", (0.04, 0.04, 1.1), 8), [metal], loc=(lp["x"], lp["y"], 1.1))
        mesh_obj("Lamp", bm_shape("cube", (0.12, 0.12, 0.16)), [lamp_glow], loc=(lp["x"], lp["y"], 2.3), smooth=False)
        mesh_obj("LampCap", bm_shape("cone", (0.18, 0.18, 0.08), 4), [metal], loc=(lp["x"], lp["y"], 2.52), rot=(0, 0, 45), smooth=False)
        if glow:
            ld = bpy.data.lights.new("LampLight", "POINT")
            ld.energy = 60
            ld.color = (1.0, 0.7, 0.4)
            lo = bpy.data.objects.new("LampLight", ld)
            COLL.objects.link(lo)
            lo.location = (lp["x"], lp["y"] - 0.2, 2.2)
    for p in L["props"]:
        x, y = p["x"], p["y"]
        if p["kind"] == "well":
            mesh_obj("Well", bm_shape("cyl", (0.6, 0.6, 0.35), 20), [stone], loc=(x, y, 0.35))
            mesh_obj("Water", bm_shape("cyl", (0.5, 0.5, 0.02), 20), [pbr("Water", "noise", [0.05, 0.12, 0.18], rough=0.05, bump=0.05, scale=6)], loc=(x, y, 0.66))
            for k in (-1, 1):
                mesh_obj("WellPost", bm_shape("cube", (0.05, 0.05, 0.75)), [wood], loc=(x + 0.55 * k, y, 1.05), smooth=False)
            mesh_obj("WellRoof", bm_shape("cone", (0.95, 0.95, 0.35), 4), [pbr("WRoof", "bricks", [0.55, 0.22, 0.15], scale=8)], loc=(x, y, 2.0), rot=(0, 0, 45), smooth=False)
        elif p["kind"] == "stall":
            mesh_obj("Table", bm_shape("cube", (1.2, 0.55, 0.05)), [wood], loc=(x, y, 0.85), smooth=False)
            for kx in (-1.1, 1.1):
                for ky in (-0.5, 0.5):
                    mesh_obj("Leg", bm_shape("cube", (0.05, 0.05, 0.85 + (0.6 if ky > 0 else 0.4))), [wood], loc=(x + kx, y + ky, 0.85 + (0.6 if ky > 0 else 0.4) - 0.0), smooth=False)
            mesh_obj("Awning", bm_shape("cube", (1.35, 0.75, 0.03)), [pbr("Awning", "stripes", p["color"], [0.95, 0.93, 0.88], rough=0.9, bump=0.0, scale=1.2)],
                     loc=(x, y, 2.05), rot=(-14, 0, 0), smooth=False)
            for k in range(9):
                c = [(1.0, 0.1, 0.08), (1.0, 0.55, 0.05), (0.95, 0.85, 0.1)][k % 3]
                mesh_obj("Fruit", bm_shape("sphere", (0.09, 0.09, 0.09), 10), [toon(c, tint=li["tint"])], loc=(x - 0.9 + k * 0.22, y - 0.15 + 0.15 * (k % 2), 0.98))
        elif p["kind"] == "barrel":
            mesh_obj("Barrel", bm_shape("cyl", (0.3, 0.3, 0.4), 16), [wood], loc=(x, y, 0.4))
            for z in (0.15, 0.65):
                mesh_obj("Hoop", bm_shape("torus", (0.31, 0.31, 0.08)), [metal], loc=(x, y, z))
        elif p["kind"] == "bench":
            mesh_obj("Seat", bm_shape("cube", (0.75, 0.22, 0.035)), [wood], loc=(x, y, 0.45), smooth=False)
            mesh_obj("Back", bm_shape("cube", (0.75, 0.03, 0.17)), [wood], loc=(x, y + 0.22, 0.72), rot=(-10, 0, 0), smooth=False)
            for kx in (-0.65, 0.65):
                mesh_obj("BenchLeg", bm_shape("cube", (0.04, 0.2, 0.225)), [metal], loc=(x + kx, y, 0.225), smooth=False)
        elif p["kind"] == "pond":
            r_ = p.get("r", 3.0)
            mesh_obj("PondRim", bm_shape("cyl", (r_ + 0.25, (r_ + 0.25) * 0.7, 0.06), 32), [stone], loc=(x, y, 0.03))
            mesh_obj("Pond", bm_shape("cyl", (r_, r_ * 0.7, 0.02), 32),
                     [pbr("PondWater", "noise", [0.06, 0.2, 0.3], [0.03, 0.12, 0.2], rough=0.05, bump=0.05, scale=5)], loc=(x, y, 0.08))
        elif p["kind"] == "log":
            mesh_obj("Log", bm_shape("cyl", (0.28, 0.28, 1.2), 14), [bark], loc=(x, y, 0.28), rot=(0, 90, 12))
        elif p["kind"] == "mushroom":
            s = p["s"]
            mesh_obj("Stem", bm_shape("cyl", (0.25 * s, 0.25 * s, 0.5 * s), 10), [toon((0.95, 0.9, 0.82), tint=li["tint"])], loc=(x, y, 0.5 * s))
            mesh_obj("Cap", bm_shape("sphere", (0.7 * s, 0.7 * s, 0.4 * s), 14), [toon((0.85, 0.12, 0.1), tint=li["tint"])], loc=(x, y, 1.0 * s))
    # bunting flags over the fair
    for b in L.get("bunting", []):
        n = 12
        cols = [(0.95, 0.2, 0.2), (1.0, 0.8, 0.1), (0.2, 0.55, 1.0), (0.2, 0.8, 0.35), (1.0, 0.45, 0.7)]
        for k in range(n):
            u = (k + 0.5) / n
            x = b["x0"] + (b["x1"] - b["x0"]) * u
            z = b["z"] - 0.45 * 4 * u * (1 - u)
            bm = bmesh.new()
            v = [bm.verts.new(p) for p in ((-0.13, 0, 0), (0.13, 0, 0), (0, 0, -0.3))]
            bm.faces.new(v)
            fl = mesh_obj("Flag", bm, [pbr(f"Flag{k % 5}", "noise", cols[k % 5], cols[k % 5], rough=0.9, bump=0.0, scale=3)], loc=(x, b["y"], z), smooth=False)
            fl.data.materials[0].use_backface_culling = False
        for x in (b["x0"], b["x1"]):
            mesh_obj("Pole", bm_shape("cyl", (0.04, 0.04, b["z"] / 2), 8), [wood], loc=(x, b["y"], b["z"] / 2))
    # flowers, grass tufts, rocks, hills
    stem = toon((0.15, 0.45, 0.12), tint=li["tint"])
    for f in L["flowers"]:
        s = f["s"]
        mesh_obj("Stem", bm_shape("cyl", (0.012, 0.012, 0.11 * s), 6), [stem], loc=(f["x"], f["y"], 0.11 * s))
        mesh_obj("Petals", bm_shape("ico", (0.06 * s, 0.06 * s, 0.035 * s)), [toon(f["c"], tint=li["tint"])], loc=(f["x"], f["y"], 0.23 * s))
    bm = bmesh.new()
    for k in range(6):  # one grass tuft mesh, instanced many times
        a = k / 6 * 2 * math.pi
        geom = bmesh.ops.create_cone(bm, cap_ends=False, segments=3, radius1=0.018, radius2=0.0, depth=0.22)
        for v in geom["verts"]:
            v.co.z += 0.11
            v.co.x += 0.05 * math.cos(a) + v.co.z * 0.25 * math.cos(a)
            v.co.y += 0.05 * math.sin(a) + v.co.z * 0.25 * math.sin(a)
    tuft = mesh_obj("Tuft", bm, [pbr("Blade", "noise", [c * 1.15 for c in L["ground"]], [c * 0.6 for c in L["ground"]], rough=0.8, bump=0.0, scale=5)], smooth=False)
    for t in L["tufts"]:
        o = bpy.data.objects.new("Tuft", tuft.data)
        COLL.objects.link(o)
        o.location = (t["x"], t["y"], 0)
        o.scale = (t["s"],) * 3
        o.rotation_euler = (0, 0, R(t["r"]))
    rock = pbr("Rock", "noise", [0.48, 0.46, 0.43], [0.3, 0.29, 0.27], rough=0.9, bump=0.8, scale=5)
    for r_ in L["rocks"]:
        mesh_obj("Rock", bm_shape("ico", (r_["s"], r_["s"] * 0.85, r_["s"] * 0.6)), [rock], loc=(r_["x"], r_["y"], r_["s"] * 0.2), smooth=False)
    far = pbr("FarGrass", "noise", [c * 0.9 for c in L["ground"]], [c * 0.6 for c in L["ground"]], rough=1.0, bump=0.1, scale=0.2)
    for hl in L["hills"]:
        mesh_obj("Hill", bm_shape("sphere", (hl["r"], hl["r"] * 0.6, hl["h"]), 24), [far], loc=(hl["x"], hl["y"], -1.0))


# ------------------------------------------------------------------------------------ characters
def build_character(tag, rc, tint):
    piv = {}
    for p in rc["pivots"]:
        piv[p["name"]] = empty(f"{tag}_{p['name']}", piv.get(p["parent"]), p["loc"])
    piv["root"].scale = (rc["scale"],) * 3
    parts = {}
    for p in rc["parts"]:
        col = rc["colors"][p["color"]]
        mat = emit(col, 1.0) if p["emit"] else toon(col, tint=tint)
        if p["shape"] == "smile":
            cu = bpy.data.curves.new(f"{tag}_smile", "CURVE")
            cu.dimensions = "3D"
            cu.bevel_depth = 0.0085
            cu.bevel_resolution = 2
            sp = cu.splines.new("POLY")
            sp.points.add(6)
            for i, pt in enumerate(sp.points):
                pt.co = (-0.075 + 0.025 * i, 0, 0, 1)
            cu.materials.append(mat)
            ob = bpy.data.objects.new(f"{tag}_mouthline", cu)
            COLL.objects.link(ob)
            ob.parent = piv[p["parent"]]
            ob.location = p["loc"]
            ob.scale = p["scale"]
            parts[p["name"]] = ob
            continue
        bm = bm_shape(p["shape"], p["scale"], 16)
        ob = mesh_obj(f"{tag}_{p['name']}", bm, [mat], parent=piv[p["parent"]], loc=p["loc"], rot=p["rot"])
        add_outline(ob, rc["outline"] * p["outline"])
        parts[p["name"]] = ob
    return piv, parts


def animate_character(piv, parts, ch, rc):
    base = {p["name"]: p["loc"] for p in rc["pivots"]}
    rt = piv["root"]
    animate(rt, "location", 0, ch["x"])
    animate(rt, "location", 1, ch["y"])
    animate(rt, "location", 2, ch["z"])
    animate(rt, "rotation_euler", 2, ch["yaw"], R(1))
    b = piv["body"]
    animate(b, "location", 2, ch["body_z"], 1 / rc["scale"])
    animate(b, "rotation_euler", 0, ch["body_rx"], R(1))
    animate(b, "rotation_euler", 1, ch["body_ry"], R(1))
    animate(b, "scale", 0, ch["body_sx"])
    animate(b, "scale", 1, ch["body_sx"])
    animate(b, "scale", 2, ch["body_sz"])
    h = piv["head"]
    for i, k in enumerate(("head_rx", "head_ry", "head_rz")):
        animate(h, "rotation_euler", i, ch[k], R(1))
    for side in ("L", "R"):
        animate(piv[f"shoulder_{side}"], "rotation_euler", 0, ch[f"sh_{side}_rx"], R(1))
        animate(piv[f"shoulder_{side}"], "rotation_euler", 1, ch[f"sh_{side}_ry"], R(1))
        animate(piv[f"hip_{side}"], "rotation_euler", 0, ch[f"hip_{side}_rx"], R(1))
        animate(piv[f"eye_{side}"], "scale", 2, ch["eye_sz"])
        animate(piv[f"pupil_{side}"], "location", 0, ch["pupil_x"], 1, base[f"pupil_{side}"][0])
        animate(piv[f"pupil_{side}"], "location", 2, ch["pupil_z"], 1, base[f"pupil_{side}"][2])
        animate(piv[f"brow_{side}"], "location", 2, ch["brow_z"], 1, base[f"brow_{side}"][2])
        animate(piv[f"brow_{side}"], "rotation_euler", 1, ch["brow_rot"], R(-1 if side == "L" else 1))
        animate(piv[f"ear_{side}"], "rotation_euler", 1, ch["ear_rot"], R(1 if side == "L" else -1))
        if f"cheek_{side}" in parts:
            for ax in range(3):
                animate(parts[f"cheek_{side}"], "scale", ax, [max(0.001, v) for v in ch["blush"]])
    animate(piv["tail"], "rotation_euler", 0, ch["tail_rx"], R(1))
    animate(piv["tail"], "rotation_euler", 2, ch["tail_rz"], R(1))
    mo = parts["mouthopen"]
    animate(mo, "scale", 2, [max(0.001, v) for v in ch["mouth_open"]])
    animate(mo, "scale", 0, [0.55 + 0.45 * min(1, o * 2) + 0.35 * w for o, w in zip(ch["mouth_open"], ch["mouth_wide"])])
    # lip line: a parabola that bends up (smile) or down (frown), shrinks when the mouth is round/open
    ml = parts["mouthline"].data
    sp = ml.splines[0]
    for i in range(7):
        xn = (-0.075 + 0.025 * i) / 0.075
        animate(ml, f"splines[0].points[{i}].co", 2, [(-0.03 * s) * (1 - xn * xn) + 0.012 * s * xn * xn for s in ch["smile"]])
        animate(ml, f"splines[0].points[{i}].co", 0, [(-0.075 + 0.025 * i) * (1 - 0.35 * min(1, o * 1.5)) for o in ch["mouth_open"]])


def build_prop(kind, i, tint):
    if kind == "flower":
        root = empty(f"Item{i}")
        b = mesh_obj("FlowerHead", bm_shape("ico", (0.08, 0.08, 0.05)), [toon((1, 0.35, 0.55), tint=tint)], parent=root)
        add_outline(b, 0.01)
        return root
    if kind == "book":
        ob = mesh_obj(f"Item{i}", bm_shape("cube", (0.08, 0.06, 0.025)), [toon([(0.2, 0.4, 0.9), (0.9, 0.3, 0.2), (0.2, 0.7, 0.3)][i % 3], tint=tint)], smooth=False)
        add_outline(ob, 0.01)
        return ob
    if kind == "box":
        ob = mesh_obj(f"Item{i}", bm_shape("cube", (0.07, 0.07, 0.07)), [toon([(0.95, 0.4, 0.5), (0.4, 0.6, 1.0), (1.0, 0.8, 0.2)][i % 3], tint=tint)], smooth=False)
        add_outline(ob, 0.01)
        return ob
    col = {"apple": (0.85, 0.06, 0.05), "orange": (1.0, 0.45, 0.02), "ball": [(0.2, 0.5, 1.0), (1.0, 0.85, 0.1), (1.0, 0.3, 0.4)][i % 3]}.get(kind, (0.85, 0.06, 0.05))
    if kind == "mango":    # yellow-orange, slightly long and leaning, with a green blush
        ob = mesh_obj(f"Item{i}", bm_shape("sphere", (0.07, 0.068, 0.098), 14), [toon((1.0, 0.6, 0.04), tint=tint)], rot=(0, 18, 0))
        add_outline(ob, 0.011)
        mesh_obj("Blush", bm_shape("sphere", (0.05, 0.03, 0.06), 10), [toon((0.45, 0.7, 0.1), tint=tint)], parent=ob, loc=(-0.03, -0.045, 0.02))
    else:
        ob = mesh_obj(f"Item{i}", bm_shape("sphere", (0.085, 0.085, 0.08), 14), [toon(col, tint=tint)])
        add_outline(ob, 0.011)
    if kind in ("apple", "orange", "mango"):
        mesh_obj("Stalk", bm_shape("cyl", (0.008, 0.008, 0.025), 6), [toon((0.25, 0.15, 0.05))], parent=ob, loc=(0, 0, 0.09))
        lf = mesh_obj("Leaf", bm_shape("sphere", (0.035, 0.012, 0.018), 8), [toon((0.2, 0.6, 0.15))], parent=ob, loc=(0.03, 0, 0.1), rot=(0, -30, 0))
        add_outline(lf, 0.006)
    return ob


def build_basket(tint):
    bm = bm_shape("cyl", (0.2, 0.2, 0.1), 20)
    top = [f for f in bm.faces if f.normal.z > 0.9]
    bmesh.ops.delete(bm, geom=top, context="FACES")
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.015)
    wicker = toon((0.72, 0.48, 0.22), tint=tint)
    ob = mesh_obj("Basket", bm, [wicker], smooth=True)
    add_outline(ob, 0.012)
    hd = mesh_obj("Handle", bm_shape("torus", (0.18, 0.18, 0.06)), [wicker], parent=ob, loc=(0, 0, 0.1), rot=(90, 0, 0))
    add_outline(hd, 0.008)
    return ob


# ------------------------------------------------------------------------------------ particles
def build_particles(P, li):
    leaf_cols = [(0.85, 0.45, 0.08), (0.95, 0.7, 0.12), (0.45, 0.62, 0.12), (0.75, 0.25, 0.06)]
    bm = bmesh.new()
    pts = [(0, -0.06), (0.03, -0.02), (0.035, 0.02), (0, 0.06), (-0.035, 0.02), (-0.03, -0.02)]
    vs = [bm.verts.new((x, y, 0)) for x, y in pts]
    bm.faces.new(vs)
    leaf_me = bpy.data.meshes.new("LeafP")
    bm.to_mesh(leaf_me)
    bm.free()
    leaf_mats = []
    for c in leaf_cols:
        m = pbr(f"FallLeaf{c}", "noise", c, [x * 0.7 for x in c], rough=0.7, bump=0.0, scale=20)
        m.use_backface_culling = False
        leaf_mats.append(m)
    for i, p in enumerate(P.get("leaves", [])):
        me = leaf_me.copy()
        me.materials.append(leaf_mats[p["c"] % 4])
        o = bpy.data.objects.new(f"Leaf{i}", me)
        COLL.objects.link(o)
        o.scale = (1.4,) * 3
        animate(o, "location", 0, p["x"])
        animate(o, "location", 1, p["y"])
        animate(o, "location", 2, p["z"])
        animate(o, "rotation_euler", 0, p["rx"], R(1))
        animate(o, "rotation_euler", 1, p["ry"], R(1))
        animate(o, "rotation_euler", 2, p["rz"], R(1))
    mote = emit((1.0, 0.92, 0.7), 3.0)
    for i, p in enumerate(P.get("motes", [])):
        o = mesh_obj(f"Mote{i}", bm_shape("ico", (0.012, 0.012, 0.012)), [mote])
        animate(o, "location", 0, p["x"])
        animate(o, "location", 1, p["y"])
        animate(o, "location", 2, p["z"])
        for ax in range(3):
            animate(o, "scale", ax, p["s"])
    dust = pbr("Dust", "noise", [0.78, 0.68, 0.52], [0.6, 0.5, 0.38], rough=1.0, bump=0.0, scale=4)
    n = SPEC["frames"]
    for i, p in enumerate(P.get("puffs", [])):
        o = mesh_obj(f"Puff{i}", bm_shape("ico", (1, 1, 1)), [dust])
        xs, ys, zs, ss_ = [], [], [], []
        for f in range(n):
            u = (f - p["i0"]) / max(1, p["life"])
            if 0 <= u <= 1:
                e = 1 - (1 - u) ** 2
                xs.append(p["x"] + p["dx"] * 0.35 * e)
                ys.append(p["y"] + p["dy"] * 0.35 * e)
                zs.append(p["s"] * 0.6 + 0.18 * e)
                ss_.append(p["s"] * (0.4 + 1.2 * e) * (1 - u ** 2))
            else:
                xs.append(p["x"])
                ys.append(p["y"])
                zs.append(-1)
                ss_.append(0.0001)
        animate(o, "location", 0, xs)
        animate(o, "location", 1, ys)
        animate(o, "location", 2, zs)
        for ax in range(3):
            animate(o, "scale", ax, ss_)
    rain = emit((0.75, 0.82, 0.95), 0.6)
    for i, p in enumerate(P.get("rain", [])):
        o = mesh_obj(f"Rain{i}", bm_shape("cube", (0.004, 0.004, 0.09)), [rain], smooth=False)
        o.rotation_euler = (0, R(-8), 0)
        animate(o, "location", 0, p["x"])
        animate(o, "location", 1, p["y"])
        animate(o, "location", 2, p["z"])
    snow = emit((0.97, 0.98, 1.0), 1.2)
    for i, p in enumerate(P.get("snow", [])):
        o = mesh_obj(f"Snow{i}", bm_shape("ico", (0.026, 0.026, 0.026)), [snow])
        animate(o, "location", 0, p["x"])
        animate(o, "location", 1, p["y"])
        animate(o, "location", 2, p["z"])
    spark = emit((1.0, 0.9, 0.45), 5.0)
    for i, p in enumerate(P.get("sparkles", [])):
        o = mesh_obj(f"Spark{i}", bm_shape("ico", (0.03, 0.03, 0.03)), [spark])
        animate(o, "location", 0, p["x"])
        animate(o, "location", 1, p["y"])
        animate(o, "location", 2, p["z"])
        for ax in range(3):
            animate(o, "scale", ax, [max(0.001, v) for v in p["s"]])


# ------------------------------------------------------------------------------------ character lighting
def build_character_lights(LG, A):
    """Three-point lighting that follows the subject: a soft key, a fill from the camera side, a rim from behind.
    Outdoors the sun is the main key, so the area key is weak in daylight and strong at night."""
    track = A[LG.get("subject", "hero")]
    xs = track["x"]
    ys = track["y"]
    h = LG.get("height", 1.0)
    for name, (dx, dy, dz, energy, size, col) in {
            "Key": (-1.2, -1.6, 1.9 * h, LG["key"], 1.2, LG.get("key_color", (1.0, 0.95, 0.88))),
            "Fill": (1.4, -1.9, 1.1 * h, LG["fill"], 2.0, LG.get("fill_color", (0.85, 0.9, 1.0))),
            "Rim": (0.6, 1.5, 1.7 * h, LG["rim"], 0.8, LG.get("rim_color", (1.0, 0.92, 0.8)))}.items():
        if energy <= 0:
            continue
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = col
        safe(ld, "use_contact_shadow", True)
        ob = bpy.data.objects.new(name, ld)
        COLL.objects.link(ob)
        animate(ob, "location", 0, xs, add=dx)
        animate(ob, "location", 1, ys, add=dy)
        ob.location.z = dz
        tr = ob.constraints.new("TRACK_TO")
        aim = bpy.data.objects.new(name + "Aim", None)
        COLL.objects.link(aim)
        animate(aim, "location", 0, xs)
        animate(aim, "location", 1, ys)
        aim.location.z = 0.8 * h
        tr.target = aim
        tr.track_axis = "TRACK_NEGATIVE_Z"
        tr.up_axis = "UP_Y"


# ------------------------------------------------------------------------------------ camera
def build_camera(C):
    cd = bpy.data.cameras.new("Cam")
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36
    cd.clip_start = 0.05
    cd.clip_end = 300
    cam = bpy.data.objects.new("Cam", cd)
    COLL.objects.link(cam)
    sc.camera = cam
    loc = C["loc"]
    for ax in range(3):
        animate(cam, "location", ax, [l[ax] for l in loc])
        animate(cam, "rotation_euler", ax, [r[ax] for r in C["rot"]], R(1))
    animate_scalar(cd, "lens", C["lens"])
    if STYLE2D:   # flat camera: orthographic, framing the same height as the perspective shot at the focus distance
        cd.type = "ORTHO"
        animate_scalar(cd, "ortho_scale", [max(0.5, f * 36.0 / max(1.0, l)) for f, l in zip(C["focus"], C["lens"])])
        return cam
    if SPEC.get("dof", True):
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = C.get("fstop", 2.8)
        animate_scalar(cd, "dof.focus_distance", C["focus"])
    return cam


# ------------------------------------------------------------------------------------ main
t0 = time.time()
setup_render()
L = SPEC["env"]
li = setup_world(L)
tint = li["tint"]
if SPEC.get("mode") == "character":   # character creator preview: one character on a simple stage
    ground = pbr("Grass", "noise", L["ground"], [c * 0.55 for c in L["ground"]], rough=0.95, bump=0.35, scale=2.2)
    mesh_obj("Ground", bm_shape("cube", (20, 20, 0.05)), [ground], loc=(0, 0, -0.05), smooth=False)
    piv, parts = build_character("C", SPEC["characters"]["hero"], tint)
    piv["root"].rotation_euler = (0, 0, R(-20))
    cd = bpy.data.cameras.new("Cam")
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36
    cd.lens = 50
    cam = bpy.data.objects.new("Cam", cd)
    COLL.objects.link(cam)
    sc.camera = cam
    hgt = SPEC["characters"]["hero"]["scale"]
    cam.location = (0, -4.2 * hgt, 0.85 * hgt)
    cam.rotation_euler = (R(88), 0, 0)
    sc.frame_end = 1
elif SPEC.get("mode") == "group":     # channel art: posed characters, optional village, transparent background
    if SPEC.get("village", True):
        build_env(L)
    if SPEC.get("transparent"):
        sc.render.film_transparent = True
        sc.render.image_settings.color_mode = "RGBA"
        sc.render.use_compositing = False
    for i, cs in enumerate(SPEC["cast"]):
        piv, parts = build_character(f"G{i}", cs["rc"], tint)
        piv["root"].location = (cs.get("x", 0), cs.get("y", 0), cs.get("z", 0))
        piv["root"].rotation_euler = (0, 0, R(cs.get("yaw", 0)))
        piv["head"].rotation_euler = (R(cs.get("head_rx", 0)), R(cs.get("head_ry", 0)), R(cs.get("head_rz", 0)))
        for side, sgn in (("L", 1), ("R", -1)):
            pose = cs.get("arm_" + side)
            if pose == "wave":
                piv[f"shoulder_{side}"].rotation_euler = (R(-10), R(sgn * 145), 0)
            elif pose == "up":
                piv[f"shoulder_{side}"].rotation_euler = (R(-20), R(sgn * 165), 0)
            elif pose == "front":
                piv[f"shoulder_{side}"].rotation_euler = (R(-75), R(sgn * 15), 0)
        smile = cs.get("smile", 1.0)
        ml = parts["mouthline"].data
        for k, pt in enumerate(ml.splines[0].points):
            xn = (-0.075 + 0.025 * k) / 0.075
            pt.co = ((-0.075 + 0.025 * k) * (1 - 0.35 * min(1, cs.get("open", 0.5) * 1.5)), 0, (-0.03 * smile) * (1 - xn * xn) + 0.012 * smile * xn * xn, 1)
        parts["mouthopen"].scale = (0.55 + 0.45 * min(1, cs.get("open", 0.5) * 2), 1, max(0.001, cs.get("open", 0.5)))
        for side in ("L", "R"):
            piv[f"pupil_{side}"].location.x += cs.get("look_x", 0)
        if cs.get("hold"):
            ob = build_prop(cs["hold"], i, tint)
            ob.location = (cs.get("x", 0) + cs.get("hold_dx", 0.0), cs.get("y", 0) - 0.42 * cs["rc"]["scale"], cs.get("hold_z", 0.5))
    cd = bpy.data.cameras.new("Cam")
    cd.sensor_fit = "AUTO"
    cd.lens = SPEC["cam"].get("lens", 50)
    cam = bpy.data.objects.new("Cam", cd)
    COLL.objects.link(cam)
    sc.camera = cam
    cam.location = SPEC["cam"]["loc"]
    d = Vector(SPEC["cam"]["target"]) - Vector(SPEC["cam"]["loc"])
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if SPEC["cam"].get("dof"):
        cd.dof.use_dof = True
        cd.dof.focus_distance = d.length
        cd.dof.aperture_fstop = SPEC["cam"]["dof"]
    sc.frame_end = 1
else:
    build_env(L)
    A = SPEC["anim"]
    chars = {}
    for tag in ("hero", "friend"):
        rc = SPEC["characters"][tag]
        piv, parts = build_character(tag, rc, tint)
        animate_character(piv, parts, A[tag], rc)
        chars[tag] = (piv, parts)
    for i, trk in enumerate(A["items"]):
        ob = build_prop(SPEC.get("prop", "apple"), i, tint)
        animate(ob, "location", 0, trk["x"])
        animate(ob, "location", 1, trk["y"])
        animate(ob, "location", 2, trk["z"])
        animate(ob, "rotation_euler", 1, trk["roll"], R(1))
    bk = build_basket(tint)
    for ax, k in enumerate(("x", "y", "z")):
        animate(bk, "location", ax, A["basket"][k])
    animate(bk, "rotation_euler", 0, A["basket"]["rx"], R(1))
    animate(bk, "rotation_euler", 2, A["basket"]["rz"], R(1))
    build_particles(SPEC.get("particles", {}), li)
    if SPEC.get("lighting") and not STYLE2D:
        build_character_lights(SPEC["lighting"], A)
    build_camera(SPEC["camera"])
log(f"built in {time.time() - t0:.1f}s, objects: {len(bpy.data.objects)}")
if SAVE_BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(SAVE_BLEND))
    log("saved", SAVE_BLEND)
if STILL:
    sc.frame_set(STILL[0])
    sc.render.filepath = os.path.abspath(STILL[1])
    bpy.ops.render.render(write_still=True)
    log("STILL", STILL[1])
elif SPEC.get("out_dir") and not SAVE_BLEND:
    out = SPEC["out_dir"]
    os.makedirs(out, exist_ok=True)
    n = SPEC["frames"]
    todo = [f for f in range(1, n + 1) if not os.path.exists(os.path.join(out, f"f_{f:04d}.png"))]
    log(f"PROGRESS {n - len(todo)}/{n}")
    for f in todo:
        ts = time.time()
        sc.frame_set(f)
        tmp = os.path.join(out, f"tmp_{f:04d}.png")
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        os.replace(tmp, os.path.join(out, f"f_{f:04d}.png"))
        log(f"PROGRESS {f}/{n} {time.time() - ts:.2f}s")
    log("DONE")

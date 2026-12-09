"""YouTube channel art made from the studio's own characters and village (rendered in Blender).

    python -m studio.branding                     # default channel: Golpo Gram
    python -m studio.branding --name "My Channel" --bn "আমার চ্যানেল" --tagline "Little stories. Big hearts."

Writes to channel/: logo.png (800x800, profile picture), banner.png (2560x1440, safe area respected),
watermark.png (150x150), thumbnail_episode1.png (1280x720). The logo is also copied to assets/branding/logo.png,
where the video end card picks it up.
"""
import argparse, json, shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from . import ASSETS, ROOT
from .assets import get_asset
from .modules import characters, environments
from .modules.render import RenderManager
from .tools import find_blender

FONTS = ASSETS / "fonts"


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def rc(cid):
    return characters.build_recipe(get_asset("character", cid))


def render_group(name, res, cast, cam, work, village=True, transparent=False, samples=24, env="sunny_village"):
    spec = {"mode": "group", "frames": 1, "fps": 30, "res": list(res), "engine": "EEVEE", "samples": samples, "dof": False,
            "env": environments.build_layout(get_asset("environment", env)), "village": village, "transparent": transparent,
            "cast": cast, "cam": cam}
    sp = work / f"{name}.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = work / f"{name}.png"
    RenderManager(find_blender()).still(sp, 1, out)
    return Image.open(out).convert("RGBA")


def outlined(d, xy, text, fnt, fill, stroke, sw, anchor="mm"):
    d.text(xy, text, font=fnt, fill=fill, stroke_width=sw, stroke_fill=stroke, anchor=anchor)


def shadow(layer, radius, offset, alpha=140):
    a = layer.getchannel("A").filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * alpha / 255))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(a)
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(sh, offset)
    return out


def make_logo(heads, name, bn):
    S = 800
    yy, xx = np.mgrid[0:S, 0:S] / S
    r = np.sqrt((xx - 0.5) ** 2 + (yy - 0.38) ** 2)
    top, bot = np.array([255, 224, 102]), np.array([255, 140, 60])
    bg = top * (1 - np.clip(r * 1.6, 0, 1))[..., None] + bot * np.clip(r * 1.6, 0, 1)[..., None]
    img = Image.fromarray(bg.astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(img)
    for k in range(16):                                   # soft sun rays
        a0 = k * 22.5
        d.pieslice((-300, -380, S + 300, S + 220), a0, a0 + 9, fill=(255, 245, 190, 70))
    # little village skyline behind the kids
    d.rectangle((0, 560, S, S), fill=(120, 190, 90, 255))
    for x, w, h, roof in ((40, 150, 110, (70, 95, 160)), (600, 170, 130, (190, 70, 60)), (250, 120, 70, (70, 95, 160))):
        d.rectangle((x, 560 - h, x + w, 560), fill=(250, 244, 230, 255), outline=(40, 30, 30), width=6)
        d.polygon([(x - 20, 560 - h), (x + w / 2, 560 - h - 70), (x + w + 20, 560 - h)], fill=roof, outline=(40, 30, 30), width=6)
    k = heads.copy()
    k.thumbnail((760, 760), Image.LANCZOS)
    img.alpha_composite(shadow(k, 10, (0, 10)), (int(S / 2 - k.width / 2), S - k.height - 120))
    img.alpha_composite(k, (int(S / 2 - k.width / 2), S - k.height - 120))
    # name plate
    plate = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    pd = ImageDraw.Draw(plate)
    pd.rounded_rectangle((95, 585, 705, 735), 60, fill=(28, 52, 120, 255), outline=(255, 255, 255, 255), width=8)
    outlined(pd, (S / 2, 640), name, font("Outfit-Bold.ttf", 92), (255, 214, 0), (0, 0, 0), 6)
    outlined(pd, (S / 2, 706), bn, font("HindSiliguri-Bold.ttf", 46), (255, 255, 255), (0, 0, 0), 3)
    img.alpha_composite(shadow(plate, 8, (0, 8)))
    img.alpha_composite(plate)
    # circular badge with ring
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, S - 1, S - 1), fill=255)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    ImageDraw.Draw(out).ellipse((6, 6, S - 7, S - 7), outline=(255, 255, 255, 255), width=18)
    ImageDraw.Draw(out).ellipse((0, 0, S - 1, S - 1), outline=(30, 30, 40, 255), width=8)
    return out


def make_banner(scene, name, bn, tagline, line2):
    W, H = 2560, 1440
    img = scene.resize((W, H), Image.LANCZOS)
    # soft dark band behind the text, inside the safe area (1546x423 centred)
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    bd.rounded_rectangle((1400, 545, 2060, 895), 50, fill=(15, 25, 60, 150))
    img.alpha_composite(band.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    outlined(d, (1730, 625), name, font("Outfit-Bold.ttf", 108), (255, 214, 0), (0, 0, 0), 9)
    outlined(d, (1730, 722), bn, font("HindSiliguri-Bold.ttf", 66), (255, 255, 255), (0, 0, 0), 5)
    outlined(d, (1730, 800), tagline, font("Outfit-Bold.ttf", 46), (255, 255, 255), (0, 0, 0), 4)
    outlined(d, (1730, 862), line2, font("Outfit-Bold.ttf", 26), (255, 230, 150), (0, 0, 0), 3)
    return img.convert("RGB")


def make_thumbnail(scene, title_top, title_bottom, name):
    img = scene.resize((1280, 720), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    outlined(d, (1010, 140), title_top, font("Outfit-Bold.ttf", 66), (255, 255, 255), (0, 0, 0), 7)
    for i, word in enumerate(title_bottom.split()):
        outlined(d, (1010, 250 + i * 115), word, font("Outfit-Bold.ttf", 108), (255, 214, 0), (0, 0, 0), 9)
    d.rounded_rectangle((760, 610, 1240, 690), 30, fill=(230, 30, 40))
    outlined(d, (1000, 650), name, font("Outfit-Bold.ttf", 46), (255, 255, 255), (0, 0, 0), 2)
    return img.convert("RGB")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make YouTube channel art from the studio characters")
    ap.add_argument("--name", default="Golpo Gram")
    ap.add_argument("--bn", default="গল্প গ্রাম")
    ap.add_argument("--tagline", default="Little stories. Big hearts.")
    ap.add_argument("--line2", default="New kids' moral story every week  •  English & Bangla")
    ap.add_argument("--out", default=str(ROOT.parent / "golpo-gram-channel"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    tara, arif, dadu, nanu = rc("tara"), rc("arif"), rc("dadu"), rc("nanu")
    jobs = {
        "heads": dict(res=(900, 900), transparent=True, village=False, samples=32,
                      cast=[dict(rc=tara, x=-0.36, yaw=12, arm_L="wave", smile=1.0, open=0.7, head_ry=-6),
                            dict(rc=arif, x=0.36, yaw=-12, arm_R="wave", smile=1.0, open=0.6, head_ry=6)],
                      cam=dict(loc=(0, -2.9, 0.95), target=(0, 0, 0.8), lens=50)),
        "banner": dict(res=(1920, 1080), samples=24,
                       cast=[dict(rc=dadu, x=-2.05, y=0.35, yaw=18, smile=0.9, open=0.4, arm_L="wave"),
                             dict(rc=tara, x=-1.35, yaw=8, smile=1.0, open=0.7, arm_L="up", arm_R="wave"),
                             dict(rc=arif, x=-0.7, yaw=-6, smile=1.0, open=0.6, arm_R="wave", hold=None),
                             dict(rc=nanu, x=-0.02, y=0.35, yaw=-18, smile=0.9, open=0.3, arm_R="wave")],
                       cam=dict(loc=(0.0, -8.0, 1.0), target=(0.0, 0, 0.72), lens=35)),
        "thumb": dict(res=(1280, 720), samples=24,
                      cast=[dict(rc=tara, x=-0.55, yaw=8, smile=1.0, open=0.8, arm_L="wave", arm_R="front", hold="mango", hold_dx=0.17, hold_z=0.42),
                            dict(rc=dadu, x=0.25, y=0.55, yaw=-20, smile=1.0, open=0.6, arm_R="wave")],
                      cam=dict(loc=(0.55, -3.3, 0.95), target=(0.55, 0, 0.8), lens=38, dof=2.8)),
    }
    with ThreadPoolExecutor(3) as ex:
        res = dict(zip(jobs, ex.map(lambda kv: render_group(kv[0], work=work, **kv[1]), jobs.items())))
    logo = make_logo(res["heads"], a.name, a.bn)
    logo.save(out / "logo.png")
    logo.resize((150, 150), Image.LANCZOS).save(out / "watermark.png")
    make_banner(res["banner"], a.name, a.bn, a.tagline, a.line2).save(out / "banner.png")
    make_thumbnail(res["thumb"], "Tara and the", "Rolling Mangoes", a.name).save(out / "thumbnail_episode1.png")
    (ASSETS / "branding").mkdir(exist_ok=True)
    shutil.copy(out / "logo.png", ASSETS / "branding" / "logo.png")
    print("Channel art written to", out)


if __name__ == "__main__":
    main()

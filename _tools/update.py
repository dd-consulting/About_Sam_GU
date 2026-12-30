#!/usr/bin/env python3
"""Run after changing _data/bio.yml or adding photos:  python3 _tools/update.py

1. Checks the data file (required fields, folders, photos).
2. Makes small copies of new or changed photos in assets/img/ and lists them in _data/photos.yml.
3. Makes the portrait sizes and the preview image for LinkedIn and WhatsApp.

A photo that must not appear on the pages goes in "Photos on hold.txt", next to the
repository folder (not inside it): one path per line, such as Talks/<folder>/sn001.jpg.
"""
import datetime, pathlib, subprocess, sys
import yaml
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOLD = ROOT.parent / "Photos on hold.txt"
WIDTH = 1000
bio = yaml.safe_load((ROOT / "_data/bio.yml").read_text())
errors = []


def need(kind, item, fields):
    for f in fields:
        if not item.get(f):
            errors.append(f"{kind} '{item.get('title') or item.get('name')}': '{f}' is missing")


def fresh(out, src):
    return out.exists() and out.stat().st_mtime >= src.stat().st_mtime


def save(im, out, width):
    im = ImageOps.exif_transpose(im).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "WEBP", quality=74, method=6)  # new file, so location data is not copied


held = {l.strip() for l in HOLD.read_text().splitlines() if l.strip() and not l.startswith("#")} if HOLD.exists() else set()
for h in held:
    if not (ROOT / h).exists():
        errors.append(f"On hold but not found: {h}")

photos = {}
for kind, items in (("Talks", bio["talks"]), ("Courses", bio["courses"])):
    for it in items:
        need(kind, it, ["title", "summary", "topics"] + (["date", "host", "format"] if kind == "Talks" else ["group", "hours"]))
        if kind == "Talks" and not isinstance(it.get("date"), datetime.date):
            errors.append(f"Talk '{it.get('title')}': write the date as YYYY-MM-DD")
        if not it.get("folder"):
            if it.get("feature"):
                errors.append(f"'{it['title']}': a feature photo needs a folder")
            continue
        key = f"{kind}/{it['folder']}"
        d = ROOT / key
        if not (d / "README.md").exists():
            errors.append(f"No README.md in {key}")
            continue
        pics = []
        for src in sorted(d.iterdir()):
            if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp") or f"{key}/{src.name}" in held:
                continue
            out = ROOT / "assets/img" / key / (src.stem + ".webp")
            if not fresh(out, src):
                save(Image.open(src), out, WIDTH)
            w, h = Image.open(out).size
            pics.append({"file": src.name, "small": "/" + str(out.relative_to(ROOT)), "w": w, "h": h})
        for v in it.get("videos", []):
            out = ROOT / "assets/img" / key / f"{v}.webp"
            if not fresh(out, d / v):
                png = subprocess.run(["ffmpeg", "-v", "error", "-ss", "3", "-i", str(d / v), "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, check=True).stdout
                import io
                save(Image.open(io.BytesIO(png)), out, 480)
        if it.get("feature") and it["feature"] not in [p["file"] for p in pics]:
            errors.append(f"Feature photo '{it['feature']}' is missing or on hold in {key}")
        if it.get("feature") and not it.get("alt"):
            errors.append(f"'{it['title']}': describe the feature photo in 'alt'")
        if pics:
            photos[key] = pics

for kind in ("Talks", "Courses"):
    known = {i.get("folder") for i in bio[kind.lower()]}
    for d in (ROOT / kind).iterdir():
        if d.is_dir() and d.name not in known:
            errors.append(f"{kind}/{d.name} has no entry in _data/bio.yml")

if errors:
    sys.exit("Please fix:\n- " + "\n- ".join(errors))

(ROOT / "_data/photos.yml").write_text("# Written by _tools/update.py. Do not edit.\n" + yaml.safe_dump(photos, allow_unicode=True, width=1000))
wanted = {ROOT / p["small"][1:] for ps in photos.values() for p in ps}
wanted |= {ROOT / "assets/img/Courses" / c["folder"] / f"{v}.webp" for c in bio["courses"] for v in c.get("videos", [])}
for old in (ROOT / "assets/img").rglob("*.webp"):
    if old not in wanted:
        old.unlink()  # small copy of a photo that was removed or put on hold

p = bio["profile"]
src = ROOT / p["photo"]
portrait = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
portrait = ImageOps.fit(portrait, (1200, 1500), Image.LANCZOS, centering=(0.5, 0.35))
for w in (400, 800, 1200):
    save(portrait, ROOT / f"assets/portrait-{w}.webp", w)


def font(size, bold=False):
    for path, index in (("/System/Library/Fonts/Avenir Next.ttc", 2 if bold else 7), ("/System/Library/Fonts/Helvetica.ttc", 1 if bold else 0)):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            pass
    return ImageFont.load_default(size)


card = Image.new("RGB", (1200, 630), "#0f3d4c")
card.paste(ImageOps.fit(portrait, (460, 630), Image.LANCZOS, centering=(0.5, 0.2)), (740, 0))
d = ImageDraw.Draw(card)
d.text((64, 150), p["name"], font=font(72, True), fill="#ffffff")
y = 262
for line in ("Senior Lecturer in Applied", "Artificial Intelligence"):
    d.text((64, y), line, font=font(40), fill="#f2b33d")
    y += 54
d.text((64, y + 24), "Nanyang Business School, NTU Singapore", font=font(29), fill="#ffffff")
d.text((64, y + 72), "Talks  ·  Teaching  ·  Research", font=font(29), fill="#ffffff")
assert " ".join(("Senior Lecturer in Applied", "Artificial Intelligence")) == p["role"], "Role changed: update the preview image text"
card.save(ROOT / "assets/share.jpg", quality=86)
print(f"OK: {len(bio['talks'])} talks, {len(bio['courses'])} courses, {len(wanted)} small pictures, {len(held)} photos on hold")

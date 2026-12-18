#!/usr/bin/env python3
"""Google Play feature graphic (1024x500): a desk photo whose laptop and phone screens are chroma-key green
(background.png, generated with ChatGPT for 6.0, no text or logos in it), with the real 6.0 screenshots keyed into
the screens and the AndBible logo, name and a short line on the empty left side.

Inputs are committed files: background.png, the framed English phone shot (its raw screen is cut back out with the
framing geometry of storeshots/frame.py), the raw Windows shot, the website logo and the store caption font.
Output: fastlane/metadata/android/<locale>/images/featureGraphic.png. --all writes one per Play listing folder, with
that locale's text (texts.yaml, its script's font from storeshots/frame.py) and its own phone and tablet shots where
store-screenshots/android/<locale> has them; the laptop keeps the English Windows shot.
Run: python3 store-screenshots/feature-graphic/make_feature_graphic.py [--locale L | --all] [--out PATH] [--size WxH]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageMath, ImageOps

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "scripts/store-shots"))
from storeshots.frame import load_font  # noqa: E402  (script font, direction and language per locale)
from storeshots.locales import ANDROID_LOCALES  # noqa: E402

SHOTS = REPO / "store-screenshots/android"
SHOT_MANIFEST = REPO / "store-screenshots/shots.yaml"
# (folder, Play target, shot id): the file is NN.jpg, NN = the shot's position among that target's shots for the
# language (shots.yaml order, skip_langs honoured)
PHONE_SHOT = ("phone", "play-phone", "bookmarks-labels")
TABLET_SHOT = ("ten-inch", "play-ten", "studypad")   # StudyPad beside Matthew 13
SHOT_FALLBACK = {"zh-HK": "zh-TW"}   # Play folders without shots of their own; others fall back to en-US
APP_CODE = {l.play: l.app for l in ANDROID_LOCALES if l.play}
TEXTS = HERE / "texts.yaml"
METADATA = REPO / "fastlane/metadata/android"
TEXT_WIDTH = 390   # 1024-wide units from the text's left edge to just short of the laptop
TABLET_SCREEN_IN_SHOT = (405, 333, 2153, 1426)   # frame.py's screen in a 2560x1440 ten-inch shot (band 281, scale 1.0926)
PHONE_SCREEN_IN_SHOT = (157, 241, 923, 1901)   # where storeshots/frame.py put the screen in a 1080x1920 phone shot
DESKTOP_SHOT = REPO / "store-screenshots/windows/en/01-strongs-parallel.png"
LOGO = REPO / "website/assets/img/logo-512.png"
FONT = REPO / "store-screenshots/style/fonts/NotoSerif-SemiBold.ttf"   # the title, in every locale
INK = (42, 38, 32)   # style.yaml caption_ink
SIZE = (1024, 500)
# Backgrounds (ChatGPT, 6.0) and the screenshot for each green screen, left to right.
# Each: background, screen roles left to right, text lines, title size (1024-wide units).
VARIANTS = {
    "two": (HERE / "background.png", ("desktop", "phone"), ["Bible study on your", "phone and computer"], 60),
    "three": (HERE / "background-3.png", ("desktop", "tablet", "phone"), ["Bible study on", "all your devices"], 52),
}
TITLE = "AndBible 6.0"


def green_alpha(photo: Image.Image) -> Image.Image:
    """Soft key: 255 where the photo is chroma green, 0 elsewhere, antialiased edges."""
    r, g, b = photo.split()
    key = ImageMath.lambda_eval(lambda a: a["convert"](a["min"](a["max"]((a["g"] - a["max"](a["r"], a["b"]) - 40) * 3, 0), 255), "L"),
                                r=r, g=g, b=b)
    return key.filter(ImageFilter.MaxFilter(3))   # one pixel more, so no green fringe stays


def components(mask: Image.Image) -> list[tuple[Image.Image, tuple[int, int, int, int]]]:
    """Each green screen as (its own mask, bounding box), left to right. Flood fill, so a screen partly covered by
    another device (the phone over the tablet) stays one region and the other device keeps its pixels."""
    binary = mask.point(lambda v: 255 if v > 128 else 0)
    work = binary.copy()
    px = work.load()
    w, h = work.size
    found = []
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            if px[x, y] == 255:
                ImageDraw.floodfill(work, (x, y), 100)
                region = work.point(lambda v: 255 if v == 100 else 0)
                ImageDraw.floodfill(work, (x, y), 0)
                box = region.getbbox()
                if (box[2] - box[0]) * (box[3] - box[1]) > 5000:
                    # the soft key, limited to this region grown by the key's own one-pixel margin
                    found.append((ImageChops.darker(mask, region.filter(ImageFilter.MaxFilter(5))), box))
    return sorted(found, key=lambda c: c[1][0])


def cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), size, Image.LANCZOS, centering=(0.0, 0.0))


def shot(locale: str, spec: tuple[str, str, str]) -> Path:
    """The locale's capture of the shot, or en-US's when the locale lacks it or its numbering cannot be trusted
    (fewer files than the manifest expects: some captures of that locale were dropped and the rest renumbered)."""
    folder, target, shot_id = spec
    manifest = yaml.safe_load(SHOT_MANIFEST.read_text())["shots"]
    for loc in (locale, SHOT_FALLBACK.get(locale), "en-US"):
        if not loc or not (SHOTS / loc / folder).is_dir():
            continue
        lang = APP_CODE.get(loc, loc)
        ids = [s["id"] for s in manifest if target in s["targets"] and lang not in s.get("skip_langs", [])]
        if shot_id in ids and len(list((SHOTS / loc / folder).glob("*.jpg"))) == len(ids):
            return SHOTS / loc / folder / f"{ids.index(shot_id) + 1:02d}.jpg"
    raise SystemExit(f"no {shot_id} shot for {locale}")


def fit_lines(lines: list[str], locale: str, s: float):
    """The largest text font (31 down to 22, 1024-wide units) at which every line fits TEXT_WIDTH."""
    for size in range(31, 21, -1):
        font = load_font(locale, round(size * s))
        if all(font.getlength(line) <= TEXT_WIDTH * s for line in lines):
            return font
    raise SystemExit(f"{locale}: text does not fit {TEXT_WIDTH} units at size 22: {lines}")


def render(locale: str, variant: str, size: tuple[int, int], out: Path) -> None:
    background, roles, lines, title_size = VARIANTS[variant]
    if variant == "three":
        lines = yaml.safe_load(TEXTS.read_text()).get(locale, lines)
    shots = {"desktop": lambda: Image.open(DESKTOP_SHOT),
             "phone": lambda: Image.open(shot(locale, PHONE_SHOT)).crop(PHONE_SCREEN_IN_SHOT),
             "tablet": lambda: Image.open(shot(locale, TABLET_SHOT)).crop(TABLET_SCREEN_IN_SHOT)}
    photo = Image.open(background).convert("RGB")
    alpha = green_alpha(photo)
    found = components(alpha)
    if len(found) != len(roles):
        raise SystemExit(f"{background.name}: expected {len(roles)} green screens, found {len(found)}")
    for (region, box), role in zip(found, roles):
        screen = Image.new("RGB", photo.size)
        screen.paste(cover(shots[role](), (box[2] - box[0], box[3] - box[1])), box[:2])
        photo.paste(screen, (0, 0), region)
    # despill: what is left of green around the screens takes the grey of its red/blue
    r, g, b = photo.split()
    edge = ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(5)), alpha)
    photo.paste(Image.merge("RGB", (r, ImageChops.darker(g, ImageChops.lighter(r, b)), b)), (0, 0), edge)

    s = photo.width / SIZE[0]   # layout below in 1024-wide units
    logo = Image.open(LOGO).convert("RGBA").resize((round(118 * s),) * 2, Image.LANCZOS)
    x0 = round(56 * s)
    photo.paste(logo, (x0, round(78 * s)), logo)
    draw = ImageDraw.Draw(photo)
    draw.text((x0, round(214 * s)), TITLE, font=ImageFont.truetype(str(FONT), round(title_size * s)), fill=INK)
    line_font = fit_lines(lines, locale, s)
    block = max(line_font.getlength(line) for line in lines)
    for i, line in enumerate(lines):
        # right-to-left lines share their right edge, the block's left edge stays at x0
        x = x0 + (block - line_font.getlength(line) if line_font.direction == "rtl" else 0)
        draw.text((x, round(312 * s + i * 44 * s)), line, font=line_font.font, fill=INK,
                  direction=line_font.direction, language=line_font.language)

    # a narrower ratio than the photo's crops both sides equally: the phone at the right edge stays whole
    result = ImageOps.fit(photo, size, Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.save(out, quality=88, method=6) if out.suffix == ".webp" else result.save(out, optimize=True)
    print(f"{out} {result.size}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--locale", default="en-US", help="Play listing folder")
    ap.add_argument("--all", action="store_true", help="every folder in fastlane/metadata/android")
    ap.add_argument("--out", type=Path, help="default: <folder>/images/featureGraphic.png; not with --all")
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="three")
    ap.add_argument("--size", default="1024x500",
                    help="output WxH; 1200x630 is the andbible.org blog feature image (saved as WebP by extension)")
    args = ap.parse_args()
    size = tuple(int(v) for v in args.size.split("x"))
    if args.all and args.out:
        raise SystemExit("--out names one file: not with --all")
    locales = sorted(p.name for p in METADATA.iterdir() if p.is_dir()) if args.all else [args.locale]
    for locale in locales:
        render(locale, args.variant, size, args.out or METADATA / locale / "images/featureGraphic.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

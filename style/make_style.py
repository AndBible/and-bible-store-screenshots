#!/usr/bin/env python3
"""Regenerates the store screenshot style assets deterministically:

  background-portrait.png, background-landscape.png
                        the tutorial videos' ground (website/video/lib/base.css: warm paper
                        #f7f1e3 with a soft amber glow at 70%/40% and a faint orange one at
                        15%/90%), one per orientation so the glow sits where the videos put it
  style.yaml            caption ink, shadow and contact sheet colours taken from the same tokens,
                        read by scripts/store-shots/storeshots/frame.py and contact.py
  frames/*.png          device frames with a transparent screen area
  frames.yaml           frame size, screen rectangle and layout hints per frame

Run: uv run --no-project --with pillow --with pyyaml python make_style.py
The output is committed; rerun only when the style changes.
"""
import math
import random
from pathlib import Path

import yaml
from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).parent
SS = 2  # supersampling factor for smooth rounded corners


# Tokens of website/video/lib/base.css (light palette, the website's own).
GROUND = (247, 241, 227)        # --ground #f7f1e3
GLOW_A = (254, 186, 42, 0.30)   # --glow-a, radial at 70% 40%, transparent at 60%
GLOW_B = (217, 126, 53, 0.10)   # --glow-b, radial at 15% 90%, transparent at 55%
TEXT = (42, 38, 32)             # --text #2a2620: caption ink (14:1 on the ground)
SHADOW_INK = (107, 79, 26)      # --shadow-ink: warm brown drop shadow
MUTED = (93, 85, 70)            # --muted #5d5546: contact sheet labels
BEZEL, BEZEL_EDGE = (22, 23, 26, 255), (58, 59, 64, 255)  # --bezel #16171a, .device border #3a3b40
WINDOW, WINDOW_EDGE = (253, 251, 246, 255), (214, 203, 178, 255)  # .window #fdfbf6 / #d6cbb2


def _radial(size, centre, reach, colour):
    """CSS `radial-gradient(ellipse at cx cy, colour, transparent reach)` as an RGBA layer.

    An ellipse gradient sized `farthest-corner`: its radii are the distances to the farthest
    corner scaled by sqrt(2) per axis, as browsers do; `reach` is the stop where it is transparent."""
    w, h = size
    cx, cy = centre[0] * w, centre[1] * h
    rx = max(cx, w - cx) * math.sqrt(2)
    ry = max(cy, h - cy) * math.sqrt(2)
    small = (max(1, w // 8), max(1, h // 8))  # the gradient is smooth: compute small, upscale
    grid = Image.new("L", small)
    px = grid.load()
    for y in range(small[1]):
        dy = ((y + 0.5) * h / small[1] - cy) / ry
        for x in range(small[0]):
            dx = ((x + 0.5) * w / small[0] - cx) / rx
            t = min(1.0, math.hypot(dx, dy) / reach)
            px[x, y] = round(255 * colour[3] * (1 - t))
    alpha = grid.resize(size, Image.BICUBIC)
    layer = Image.new("RGBA", size, colour[:3] + (0,))
    layer.putalpha(alpha)
    return layer


def background(size):
    """The videos' ground with both glows; a faint fixed-seed grain keeps JPEG from banding."""
    base = Image.new("RGBA", size, GROUND + (255,))
    base = Image.alpha_composite(base, _radial(size, (0.70, 0.40), 0.60, GLOW_A))
    base = Image.alpha_composite(base, _radial(size, (0.15, 0.90), 0.55, GLOW_B))
    rgb = base.convert("RGB")
    rng = random.Random(4021)
    noise = Image.frombytes("L", size, bytes(rng.randint(126, 130) for _ in range(size[0] * size[1])))
    grain = Image.merge("RGB", (noise, noise, noise))
    return ImageChops.add(rgb, grain, scale=1, offset=-128)


def rrect(draw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def device(name, screen, bezel, outer_r, screen_r, body, edge, extra=None):
    """Frame image: rounded body, outline, transparent rounded screen hole."""
    sw, sh = screen
    w, h = sw + 2 * bezel, sh + 2 * bezel
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rrect(d, (0, 0, w * SS - 1, h * SS - 1), outer_r * SS, edge)
    e = 3 * SS
    rrect(d, (e, e, w * SS - 1 - e, h * SS - 1 - e), (outer_r - 3) * SS, body)
    rrect(d, (bezel * SS, bezel * SS, (bezel + sw) * SS - 1, (bezel + sh) * SS - 1), screen_r * SS, (0, 0, 0, 0))
    img = img.resize((w, h), Image.LANCZOS)
    return img, {"size": [w, h], "screen": [bezel, bezel, sw, sh], "radius": screen_r}


def desktop(screen=(1600, 1000), bar=56, border=8):
    """A neutral app window in the videos' `.window` colours: no OS branding."""
    sw, sh = screen
    w, h = sw + 2 * border, sh + bar + border
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rrect(d, (0, 0, w * SS - 1, h * SS - 1), 16 * SS, WINDOW_EDGE)
    rrect(d, (2 * SS, 2 * SS, w * SS - 3 * SS, h * SS - 3 * SS), 14 * SS, WINDOW)
    for i in range(3):  # neutral window dots
        cx, cy = (border + 26 + i * 34) * SS, (bar // 2 + 4) * SS
        d.ellipse((cx - 8 * SS, cy - 8 * SS, cx + 8 * SS, cy + 8 * SS), fill=WINDOW_EDGE)
    d.rectangle((border * SS, bar * SS, (border + sw) * SS - 1, (bar + sh) * SS - 1), fill=(0, 0, 0, 0))
    img = img.resize((w, h), Image.LANCZOS)
    return img, {"size": [w, h], "screen": [border, bar, sw, sh], "radius": 0}


def style_tokens():
    hexa = lambda c: "#%02x%02x%02x" % c[:3]
    return {
        "source": "website/video/lib/base.css (light palette)",
        "background": {"portrait": "background-portrait.png", "landscape": "background-landscape.png"},
        "caption_ink": hexa(TEXT),
        "shadow": {"ink": hexa(SHADOW_INK), "opacity": 0.30},
        "contact": {"ground": hexa(GROUND), "label": hexa(MUTED)},
    }


def main():
    background((1440, 3120)).save(HERE / "background-portrait.png", optimize=True)
    background((2752, 1720)).save(HERE / "background-landscape.png", optimize=True)
    (HERE / "style.yaml").write_text("# Generated by make_style.py: do not edit by hand.\n"
                                     + yaml.safe_dump(style_tokens(), sort_keys=True))
    black, black_edge = BEZEL, BEZEL_EDGE
    titan, titan_edge = (52, 53, 57, 255), (122, 123, 128, 255)
    frames = {}
    specs = {
        # name: (image, hints). max_width: frame width as fraction of the image width;
        # max_overflow: how much of the frame height may run off the bottom edge.
        "phone": (device("phone", (900, 1950), 34, 120, 88, black, black_edge), 0.86, 0.08),
        "tablet": (device("tablet", (1600, 1000), 48, 64, 24, black, black_edge), 0.94, 0.16),
        "iphone": (device("iphone", (880, 1912), 20, 120, 100, titan, titan_edge), 0.86, 0.08),
        "ipad": (device("ipad", (1032, 1376), 26, 62, 40, titan, titan_edge), 0.86, 0.06),
        "ipad_land": (device("ipad_land", (1376, 1032), 26, 62, 40, titan, titan_edge), 0.94, 0.16),
        "desktop": (desktop(), 0.92, 0.0),
    }
    for name, ((img, meta), max_width, overflow) in specs.items():
        img.save(HERE / "frames" / f"{name}.png", optimize=True)
        meta.update(max_width=max_width, max_overflow=overflow)
        frames[name] = meta
    (HERE / "frames.yaml").write_text(yaml.safe_dump(frames, sort_keys=True))


if __name__ == "__main__":
    main()

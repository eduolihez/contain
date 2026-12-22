"""Generate the banner images used in Discord embeds.

Run: uv run --with pillow python scripts/make_banners.py [server|dm]
Writes PNGs to brand/server/ (posts in the support server) and brand/dm/ (what the bot sends).
Needs the Segoe UI fonts (Windows).
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BRAND = Path(__file__).resolve().parent.parent / "brand"
FONTS = Path("C:/Windows/Fonts")
W, H = 1200, 400

TEAL = (45, 212, 191)
AMBER = (251, 191, 36)
RED = (248, 113, 113)
BG_TOP = (11, 18, 32)

Banner = tuple[str, str, str, tuple[int, int, int]]  # eyebrow, title, subtitle, accent

SERVER: dict[str, Banner] = {
    "welcome": ("CONTAIN | SUPPORT", "Welcome", "Compromised accounts, contained.", TEAL),
    "rules": ("COMMUNITY", "Server rules", "Short list. Easy to follow.", TEAL),
    "status": ("LIVE", "Status", "What is running, and what is not.", TEAL),
    "faq": ("SUPPORT", "FAQ", "Quick answers before you open a ticket.", AMBER),
    "announcements": ("NEWS", "Announcements", "What is new with Contain.", TEAL),
    "tickets": ("SUPPORT", "Open a ticket", "Pick a category and the staff will reply.", AMBER),
}

# contain/messages.py links to these by name, on the main branch.
DM: dict[str, Banner] = {
    "timeout": ("ACCOUNT SECURITY", "Account timed out", "Someone else may be using it.", AMBER),
    "kick": ("HONEYPOT", "Kicked, not banned", "You can come back to the server.", AMBER),
    "ban": ("REPEATED KICKS", "Account banned", "It was kicked too many times.", RED),
    "moderator": ("ACCOUNT SECURITY", "Is this you?", "Someone else may be using your account.",
                  RED),
    "honeypot": ("HONEYPOT", "Do not write here", "Anyone who does is kicked automatically.",
                 RED),
}
SETS = {"server": SERVER, "dm": DM}


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def gradient(accent: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_TOP)
    px = img.load()
    for y in range(H):
        for x in range(W):
            # soft glow in the bottom-right corner, tinted with the accent
            d = ((x - W) ** 2 + (y - H) ** 2) ** 0.5 / 900
            k = max(0.0, 1 - d) ** 2 * 0.22
            px[x, y] = tuple(int(BG_TOP[i] + (accent[i] - BG_TOP[i]) * k) for i in range(3))
    return img


def make(
    path: Path, eyebrow: str, title: str, sub: str, accent: tuple[int, int, int],
) -> None:
    img = gradient(accent)
    d = ImageDraw.Draw(img)

    for gx in range(640, W, 28):  # dot grid, right side
        for gy in range(24, H - 40, 28):
            d.ellipse((gx, gy, gx + 2, gy + 2), fill=(30, 44, 62))

    x = 80
    d.rectangle((x, 92, x + 44, 95), fill=accent)
    tracking = font("segoeui.ttf", 22)
    cx = x + 62
    for ch in eyebrow:
        d.text((cx, 80), ch, font=tracking, fill=accent)
        cx += d.textlength(ch, font=tracking) + 5
    d.text((x - 3, 120), title, font=font("seguisb.ttf", 92), fill=(245, 247, 250))
    d.text((x, 245), sub, font=font("segoeui.ttf", 34), fill=accent)

    for i in range(W):  # accent line along the bottom edge, fading out to the right
        a = max(0.0, 1 - i / W)
        d.line((i, H - 4, i, H), fill=tuple(int(BG_TOP[c] + (accent[c] - BG_TOP[c]) * a) for c in range(3)))

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


if __name__ == "__main__":
    for folder in sys.argv[1:] or SETS:
        for key, banner in SETS[folder].items():
            target = BRAND / folder / f"{key}.png"
            make(target, *banner)
            print("wrote", target)

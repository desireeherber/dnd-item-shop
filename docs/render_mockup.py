"""Renders docs/ui-mockup as PNG (docs/ui-screenshot.png) using Pillow."""
import os
from PIL import Image, ImageDraw, ImageFont

W, H = 1650, 840
BG = "#f2ede3"
PANEL = "#fbfaf7"
PANEL2 = "#eae7df"
BORDER = "#d8d2c4"
TEXT = "#2e2a24"
MUTED = "#7d7466"
BRONZE = "#8c6a3f"
OCRE = "#c8862a"
RED = "#a83232"
GREEN = "#4a7c59"
RARITY_BG = "#f3e3c2"
RARITY_FG = "#8a5a13"
MISS_BG = "#f5dede"
ATTUNE_BG = "#ead9c4"
IMG_BG = "#e8dcc8"

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)


def font(size, bold=False):
    return ImageFont.load_default(size=size)


def text(x, y, s, size=14, fill=TEXT, bold=False):
    d.text((x, y), s, font=font(size), fill=fill)


def rect(x, y, w, h, fill, outline=None, radius=8, dash=None, width=1):
    x, y, w, h = int(x), int(y), int(w), int(h)
    if dash:
        step = 6
        for i in range(x, x + w, step * 2):
            d.line([(i, y), (min(i + step, x + w), y)], fill=outline, width=width)
            d.line([(i, y + h), (min(i + step, x + w), y + h)], fill=outline, width=width)
        for j in range(y, y + h, step * 2):
            d.line([(x, j), (x, min(j + step, y + h))], fill=outline, width=width)
            d.line([(x + w, j), (x + w, min(j + step, y + h))], fill=outline, width=width)
    else:
        d.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill, outline=outline, width=width)


def tag(x, y, label, bg, fg, w=None, dashed=False):
    f = font(11)
    tw = d.textlength(label, font=f)
    w = w or tw + 20
    rect(x, y, w, 22, bg, radius=11, dash=dashed, outline=RED if dashed else None)
    d.text((x + 10, y + 4), label, font=f, fill=fg)
    return x + w + 8


# Topbar
rect(0, 0, W, 66, PANEL, radius=0)
d.rectangle([0, 64, W, 67], fill=BRONZE)
text(30, 20, "Mithralschmiede Katalog", 22, OCRE, True)
text(960, 24, "Shop", 15, TEXT)
text(1020, 24, "Meine Seite", 15, TEXT)
text(1130, 24, "Admin: Items", 15, TEXT)
text(1260, 24, "aragorn", 15, MUTED)
text(1350, 24, "Logout", 15, TEXT)

text(45, 100, "Magische Items", 28, OCRE, True)

# Filter bar
rect(45, 140, 1560, 70, PANEL, outline=BORDER)
rect(65, 155, 390, 40, "#ffffff", outline=BORDER, radius=6)
text(80, 165, "Name, Beschreibung, Material ...", 14, MUTED)
rect(480, 155, 170, 40, "#ffffff", outline=BORDER, radius=6)
text(495, 165, "Sortieren: Name", 14, TEXT)
rect(860, 155, 210, 40, "#ffffff", outline=BORDER, radius=6)
text(875, 165, "Erweiterte Filter", 14, OCRE)
rect(1425, 155, 155, 40, BRONZE, radius=6)
text(1445, 165, "Anwenden", 14, "#ffffff", True)

text(45, 235, "4 Item(s) gefunden.", 13, MUTED)

# List
LX, LY, LW = 45, 260, 1560
rect(LX, LY, LW, 500, PANEL, outline=BORDER, radius=10)
text(LX + 20, LY + 14, "NAME", 12, MUTED)
text(LX + 760, LY + 14, "KOSTEN", 12, MUTED)
text(LX + 900, LY + 14, "DAUER", 12, MUTED)
text(LX + 1020, LY + 14, "MATERIALIEN", 12, MUTED)
d.line([(LX, LY + 36), (LX + LW, LY + 36)], fill=PANEL2, width=1)

# Row 1: +1 Waffe
ry = LY + 48
text(LX + 20, ry, "+1 Waffe", 17, TEXT, True)
x = LX + 140
x = tag(x, ry - 2, "Ungewoehnlich", RARITY_BG, RARITY_FG)
x = tag(x, ry - 2, "Waffe", PANEL2, TEXT)
tag(x, ry - 2, "unvollstaendig", MISS_BG, RED, dashed=True)
text(LX + 760, ry, "300 GP", 14, MUTED)
text(LX + 900, ry, "6 h", 14, MUTED)
text(LX + 1020, ry, "-", 14, RED)
rect(LX + LW - 190, ry - 4, 34, 30, BRONZE, radius=6)
text(LX + LW - 180, ry, "☆", 15, "#ffffff")
# Streifen 1 (eingeklappt, gehoert zu Zeile 1)
rect(LX, ry + 40, LW, 22, PANEL2)
text(LX + 20, ry + 44, "▾", 13, OCRE)
d.line([(LX, ry + 62), (LX + LW, ry + 62)], fill=PANEL2, width=1)

# Row 2: Flammenschwert (expanded)
ry = LY + 128
text(LX + 20, ry, "Flammenschwert", 17, TEXT, True)
x = LX + 215
x = tag(x, ry - 2, "Legendär", RARITY_BG, RARITY_FG)
x = tag(x, ry - 2, "Waffe", PANEL2, TEXT)
tag(x, ry - 2, "Einstimmung", ATTUNE_BG, BRONZE)
text(LX + 760, ry, "550 GP", 14, MUTED)
text(LX + 900, ry, "1 T 4 h", 14, MUTED)
text(LX + 1020, ry, "Mithril", 14, MUTED)
rect(LX + LW - 190, ry - 4, 34, 30, OCRE, radius=6)
text(LX + LW - 180, ry, "★", 15, "#ffffff")
# Streifen 2 (ausgeklappt, Pfeil nach oben, gehoert zu Zeile 2)
rect(LX, ry + 40, LW, 22, "#efe9dc")
text(LX + 20, ry + 44, "▴", 13, OCRE)
# Panel 2 (ausgeklappt): schiebt alles Folgende nach unten
rect(LX, ry + 62, LW, 130, "#faf7f0")
rect(LX + 20, ry + 74, 220, 106, IMG_BG, radius=6)
text(LX + 90, ry + 118, "[Bild]", 22, MUTED)
text(LX + 260, ry + 84, "Eine Klinge aus lebendigem Feuer. +1 auf Angriff und", 13, TEXT)
text(LX + 260, ry + 104, "Schaden. Wird nur in der aufgeklappten Ansicht gezeigt.", 13, TEXT)
d.line([(LX, ry + 192), (LX + LW, ry + 192)], fill=PANEL2, width=1)

# Row 3 beginnt ERST unterhalb des Panels (kein Ueberlappen)
ry = LY + 340
d.line([(LX, ry - 20), (LX + 3, ry + 20)], fill=RED, width=4)
text(LX + 20, ry, "? Unbekanntes Item", 17, TEXT, True)
text(LX + 760, ry, "9999 GP", 14, MUTED)
text(LX + 900, ry, "3 T", 14, MUTED)
text(LX + 1020, ry, "Obsidian, Traene einer Goettin, ...", 14, MUTED)
rect(LX + LW - 190, ry - 4, 34, 30, BRONZE, radius=6)
text(LX + LW - 180, ry, "☆", 15, "#ffffff")

out = os.path.join(os.path.dirname(__file__), "ui-screenshot.png")
img.save(out)
print("saved", out)

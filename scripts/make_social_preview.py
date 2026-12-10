# -*- coding: utf-8 -*-
"""Generate the GitHub social preview image (1280x640), Claude-inspired warm palette."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(r"C:\Windows\Fonts")
def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)

BG = "#F7F4ED"
INK = "#191919"
INK_SOFT = "#5C5648"
INK_MUTED = "#8A8272"
ORANGE = "#D97757"
ORANGE_DARK = "#C15F3C"
CARD = "#2B2A26"
CARD_HEADER = "#34322C"
CARD_BORDER = "#3D3A33"
CREAM = "#EDE8DC"
GRID = "#EFEADF"

W, H = 1280, 640
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

for x in range(0, W, 40):
    d.line([(x, 0), (x, H)], fill=GRID, width=1)
for y in range(0, H, 40):
    d.line([(0, y), (W, y)], fill=GRID, width=1)

d.rounded_rectangle([56, 52, 1224, 588], radius=24, fill=BG, outline=ORANGE, width=3)

d.text((100, 78), "boarddiff", font=font("msyhbd.ttc", 88), fill=INK)

sub = font("msyh.ttc", 28)
d.text((102, 208), "Semantic diff & review", font=sub, fill=INK_SOFT)
d.text((102, 246), "for JLCEDA .eprj3", font=sub, fill=INK_SOFT)

tag = font("msyh.ttc", 22)
d.text((102, 308), "把 code review 带入硬件设计", font=tag, fill=INK_MUTED)
d.text((102, 342), "改板看得见、审得了、可门禁", font=tag, fill=INK_MUTED)

badge = font("msyhbd.ttc", 19)
d.rounded_rectangle([100, 408, 324, 452], radius=10, fill=ORANGE_DARK)
d.text((122, 418), "Open Source · MIT", font=badge, fill="#FFFFFF")
d.rounded_rectangle([344, 408, 640, 452], radius=10, fill=INK)
badge2 = font("msyhbd.ttc", 17)
tw = d.textlength("#嘉立创EDA AI生态热身赛", font=badge2)
d.text((344 + (296 - tw) / 2, 419), "#嘉立创EDA AI生态热身赛", font=badge2, fill=CREAM)

d.text((100, 506), "github.com/klein4861/boarddiff", font=font("msyh.ttc", 22), fill=INK_SOFT)

bx, by, brx, bry = 660, 86, 1188, 556
d.rounded_rectangle([bx, by, brx, bry], radius=14, fill=CARD, outline=CARD_BORDER, width=2)
d.rounded_rectangle([bx, by, brx, by + 44], radius=14, fill=CARD_HEADER)
d.rectangle([bx, by + 30, brx, by + 44], fill=CARD_HEADER)
d.ellipse([bx+18, by+16, bx+30, by+28], fill="#FF5F56")
d.ellipse([bx+36, by+16, bx+48, by+28], fill="#FFBD2E")
d.ellipse([bx+54, by+16, bx+66, by+28], fill="#27C93F")
d.text((bx + 300, by + 14), "boarddiff — terminal", font=font("msyh.ttc", 14), fill="#B1BAC4")

mono = font("msyh.ttc", 21)
lines = [
    ("$ boarddiff diff v1.0 v1.1", "#E8A87C"),
    ("~ R1   R0805 → R0603", "#D9A23F"),
    ("- C1   10uF", "#E06C6C"),
    ("- VCC", "#E06C6C"),
    ("[R3] high 网络断开（VCC）", "#E88A6A"),
    ("[R1] high 去耦器件受影响", "#E88A6A"),
    ("PCB 走线 +2/-1  过孔 +1/-1", "#A8A296"),
]
y = by + 78
for text, color in lines:
    d.text((bx + 26, y), text, font=mono, fill=color)
    y += 54

img.save(Path(r"D:\嘉立创EDA工具生态赛\docs\assets\social-preview.png"))
print("social preview regenerated (Claude warm theme)")
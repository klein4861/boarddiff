# -*- coding: utf-8 -*-
"""Generate the GitHub social preview image (1280x640)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(r"C:\Windows\Fonts")
def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)

W, H = 1280, 640
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)

for x in range(0, W, 40):
    d.line([(x, 0), (x, H)], fill="#11161D", width=1)
for y in range(0, H, 40):
    d.line([(0, y), (W, y)], fill="#11161D", width=1)

d.rounded_rectangle([56, 52, 1224, 588], radius=24, fill="#0D1117", outline="#30363D", width=2)

d.text((100, 78), "boarddiff", font=font("msyhbd.ttc", 88), fill="#FFFFFF")

sub = font("msyh.ttc", 28)
d.text((102, 208), "Semantic diff & review", font=sub, fill="#C9D1D9")
d.text((102, 246), "for JLCEDA .eprj3", font=sub, fill="#C9D1D9")

tag = font("msyh.ttc", 22)
d.text((102, 308), "把 code review 带入硬件设计", font=tag, fill="#8B949E")
d.text((102, 342), "改板看得见、审得了、可门禁", font=tag, fill="#8B949E")

badge = font("msyhbd.ttc", 19)
d.rounded_rectangle([100, 408, 296, 452], radius=10, fill="#1F6FEB")
d.text((118, 418), "Open Source · MIT", font=badge, fill="#FFFFFF")
d.rounded_rectangle([316, 408, 624, 452], radius=10, fill="#1A7F37")
d.text((334, 418), "#嘉立创EDA AI生态热身赛", font=badge, fill="#FFFFFF")

d.text((100, 506), "github.com/klein4861/boarddiff", font=font("msyh.ttc", 22), fill="#C9D1D9")

bx, by, brx, bry = 660, 86, 1188, 556
d.rounded_rectangle([bx, by, brx, bry], radius=14, fill="#161B22", outline="#30363D", width=2)
d.ellipse([bx+18, by+16, bx+30, by+28], fill="#FF5F56")
d.ellipse([bx+36, by+16, bx+48, by+28], fill="#FFBD2E")
d.ellipse([bx+54, by+16, bx+66, by+28], fill="#27C93F")
d.text((bx + 300, by + 14), "boarddiff — terminal", font=font("msyh.ttc", 14), fill="#B1BAC4")

mono = font("msyh.ttc", 21)
lines = [
    ("$ boarddiff diff v1.0 v1.1", "#79C0FF"),
    ("~ R1   R0805 → R0603", "#D29922"),
    ("- C1   10uF", "#F85149"),
    ("- VCC", "#F85149"),
    ("[R3] high 网络断开（VCC）", "#F85149"),
    ("[R1] high 去耦器件受影响", "#F85149"),
    ("PCB 走线 +2/-1  过孔 +1/-1", "#8B949E"),
]
y = by + 78
for text, color in lines:
    d.text((bx + 26, y), text, font=mono, fill=color)
    y += 54

img.save(Path(r"D:\嘉立创EDA工具生态赛\docs\assets\social-preview.png"))
print("social preview regenerated")
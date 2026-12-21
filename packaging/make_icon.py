"""Draws the app icon (a green tile with a white sprig) into packaging/focusplanner.ico. Needs Pillow."""
import os
from PIL import Image, ImageDraw

S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=110, fill=(88, 118, 83, 255))
w = 26
d.line((256, 420, 256, 190), fill="white", width=w)
d.ellipse((256 - 6, 190 - 6, 256 + 6, 190 + 6), fill="white")
d.polygon([(256, 330), (150, 300), (120, 210), (220, 235)], fill="white")
d.polygon([(256, 270), (300, 170), (400, 130), (385, 235), (320, 275)], fill="white")
d.polygon([(256, 390), (340, 365), (390, 300), (300, 305)], fill="white")
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "focusplanner.ico")
img.save(out, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("wrote", out)

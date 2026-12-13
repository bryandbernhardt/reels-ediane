"""Previa: uma tela por cena, lado a lado. Uso: python3 stills.py roteiro.json sheet.png"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_reel as R
from PIL import Image

s = json.load(open(sys.argv[1], encoding="utf-8"))
bg = R.background().convert("RGBA")
bg.alpha_composite(R.chrome(s.get("handle", R.HANDLE)))
ctx = {"cache": {}}
ims = []
for sc in s["scenes"]:
    ctx["base"] = bg.copy()
    ims.append(R.SCENES[sc["type"]](sc, sc["dur"] + 5, ctx).convert("RGB").resize((360, 640)))
sheet = Image.new("RGB", (360 * len(ims), 640))
for i, im in enumerate(ims):
    sheet.paste(im, (i * 360, 0))
sheet.save(sys.argv[2])
print(sys.argv[2])

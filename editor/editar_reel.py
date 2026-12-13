#!/usr/bin/env python3
"""Edita um Reel a partir dos videos da Ediane: corta, junta, enquadra em 9:16
e escreve frases de efeito no estilo "texto amarelo com contorno".

Uso: python3 editar_reel.py edicao.json saida.mp4 [--previa previa.jpg] [--max-mb 6.8]

edicao.json:
{
  "clips": [
    {"arquivo": "brutos/IMG_0001.mp4", "inicio": 0.0, "fim": 4.5},
    {"arquivo": "brutos/IMG_0002.mp4", "inicio": 1.2, "fim": 6.0, "foco_y": 0.4}
  ],
  "textos": [
    {"texto": "“Tá se arrumando demais\\nquer impressionar quem?”", "de": 0.0, "ate": 7.9},
    {"texto": "Você não entenderia..", "de": 7.9, "ate": 15.9}
  ],
  "posicao_texto": 0.62,      # altura do centro do texto (0 = topo, 1 = base)
  "som_original": 1.0,        # volume do som dos clips (0 = mudo)
  "legenda": "...", "audios_sugeridos": ["Artista - Musica", "..."]
}
- "fim" ausente = ate o fim do clip. "ate" ausente = ate o fim do Reel.
- "\\n" no texto forca quebra de linha; sem ele, a quebra e automatica.
- "foco_y" (0 a 1) escolhe que parte vertical fica quando o video e mais alto que 9:16.
"""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "fonts", "InstrumentSerif-Regular.ttf")
AMARELO, CONTORNO = (250, 230, 40, 255), (38, 26, 8, 255)
TAM, CONDENSA, ENTRELINHA = 112, 0.86, 0.96
LARG_MAX = 900        # a coluna de icones do Instagram fica a direita


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    st = j["streams"][0]
    w, h = st["width"], st["height"]
    rot = 0
    for sd in st.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip() != ""
    return w, h, float(j["format"]["duration"]), has_audio


def quebrar(texto, fnt):
    linhas = []
    for par in texto.split("\n"):
        cur = ""
        for p in par.split(" "):
            t = (cur + " " + p).strip()
            if fnt.getlength(t) * CONDENSA <= LARG_MAX:
                cur = t
            else:
                if cur:
                    linhas.append(cur)
                cur = p
        linhas.append(cur)
    return linhas


def render_texto(texto, tam=TAM):
    """PNG transparente 1080 de largura com o texto centralizado."""
    fnt = ImageFont.truetype(FONT, tam)
    linhas = quebrar(texto, fnt)
    while tam > 70 and len(linhas) > 3:
        tam -= 8
        fnt = ImageFont.truetype(FONT, tam)
        linhas = quebrar(texto, fnt)
    lh = int(tam * ENTRELINHA)
    pad = 40
    wide = int(max(fnt.getlength(l) for l in linhas)) + 2 * pad
    hgt = lh * len(linhas) + int(tam * 0.35) + 2 * pad
    base = Image.new("RGBA", (wide, hgt), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    for i, l in enumerate(linhas):
        x = (wide - fnt.getlength(l)) / 2
        d.text((x, pad + i * lh), l, font=fnt, fill=CONTORNO, stroke_width=max(7, tam // 11), stroke_fill=CONTORNO)
    sombra = base.filter(ImageFilter.GaussianBlur(7))
    d = ImageDraw.Draw(base)
    for i, l in enumerate(linhas):
        x = (wide - fnt.getlength(l)) / 2
        d.text((x, pad + i * lh), l, font=fnt, fill=AMARELO, stroke_width=max(3, tam // 28), stroke_fill=AMARELO)
    img = Image.alpha_composite(sombra, base)
    img = img.resize((int(wide * CONDENSA), hgt), Image.LANCZOS)
    out = Image.new("RGBA", (W, hgt), (0, 0, 0, 0))
    out.alpha_composite(img, ((W - img.width) // 2, 0))
    return out


def main(cfg_path, out_path, previa=None, max_mb=None):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    raiz = os.path.dirname(os.path.abspath(cfg_path))
    tmp = tempfile.mkdtemp(prefix="edit_")
    vol = float(cfg.get("som_original", 1.0))
    partes, total = [], 0.0
    for i, c in enumerate(cfg["clips"]):
        src = c["arquivo"] if os.path.isabs(c["arquivo"]) else os.path.join(raiz, c["arquivo"])
        w, h, dur, has_audio = probe(src)
        ini = float(c.get("inicio", 0))
        fim = float(c.get("fim", dur))
        fim = min(fim, dur)
        d = fim - ini
        # preenche 1080x1920 sem barras; foco_y escolhe o recorte vertical
        esc = max(W / w, H / h)
        sw, sh = int(round(w * esc / 2) * 2), int(round(h * esc / 2) * 2)
        fy = float(c.get("foco_y", 0.5))
        cx, cy = (sw - W) // 2, int((sh - H) * fy)
        vf = f"scale={sw}:{sh}:flags=lanczos,crop={W}:{H}:{cx}:{cy},fps={FPS},setsar=1,format=yuv420p"
        part = os.path.join(tmp, f"p{i:02d}.mp4")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ini:.3f}", "-t", f"{d:.3f}", "-i", src]
        if not has_audio:
            cmd += ["-f", "lavfi", "-t", f"{d:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
        cmd += ["-vf", vf, "-af" if has_audio else "-filter:a", f"aresample=44100,volume={vol}",
                "-map", "0:v", "-map", "0:a" if has_audio else "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "160k", "-ac", "2",
                "-t", f"{d:.3f}", part]
        subprocess.run(cmd, check=True)
        partes.append(part)
        total += d
    lst = os.path.join(tmp, "lista.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in partes))
    junto = os.path.join(tmp, "junto.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", junto], check=True)

    pos = float(cfg.get("posicao_texto", 0.62))
    inputs, filt, last = ["-i", junto], [], "0:v"
    for j, t in enumerate(cfg.get("textos", [])):
        png = os.path.join(tmp, f"t{j:02d}.png")
        img = render_texto(t["texto"])
        img.save(png)
        y = int(H * pos - img.height / 2)
        de, ate = float(t.get("de", 0)), float(t.get("ate", total))
        inputs += ["-loop", "1", "-i", png]
        k = j + 1
        filt.append(f"[{k}:v]format=rgba,fade=t=in:st={de:.2f}:d=0.12:alpha=1[t{j}]")
        filt.append(f"[{last}][t{j}]overlay=0:{y}:enable='between(t,{de:.3f},{ate:.3f})':shortest=1[v{j}]")
        last = f"v{j}"
    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs
    if filt:
        cmd += ["-filter_complex", ";".join(filt), "-map", f"[{last}]"]
    else:
        cmd += ["-map", "0:v"]
    if max_mb:   # cabe no limite de upload (ex.: 6.8 MB para o conector do Drive)
        kbps = int(max_mb * 8192 * 0.94 / total) - 160
        vcod = ["-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k"]
    else:
        vcod = ["-crf", "19"]
    cmd += ["-map", "0:a", "-c:v", "libx264", "-preset", "veryfast"] + vcod + ["-pix_fmt", "yuv420p",
            "-c:a", "copy", "-t", f"{total:.3f}", "-movflags", "+faststart", out_path]
    subprocess.run(cmd, check=True)
    if previa:   # uma tela por frase, para conferir
        frames = []
        for j, t in enumerate(cfg.get("textos", []) or [{"de": 0}]):
            ts = min(total - 0.1, float(t.get("de", 0)) + 0.8)
            fp = os.path.join(tmp, f"f{j}.jpg")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ts:.2f}", "-i", out_path,
                            "-frames:v", "1", "-vf", "scale=360:640", fp], check=True)
            frames.append(Image.open(fp))
        sheet = Image.new("RGB", (360 * len(frames), 640))
        for j, f in enumerate(frames):
            sheet.paste(f, (360 * j, 0))
        sheet.save(previa)
    print(out_path, f"{total:.1f}s")


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in ("--previa", "--max-mb"))]
    mb = opt("--max-mb")
    main(pos[0], pos[1], opt("--previa"), float(mb) if mb else None)

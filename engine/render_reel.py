#!/usr/bin/env python3
"""Gera um Reel vertical (1080x1920, 30 fps) a partir de um roteiro JSON.

Uso: python3 render_reel.py roteiro.json saida.mp4 [--exigir-voz]

Perfil: @edianebernhardt_ugc (moda, gastronomia e maternidade).

Narracao
- Cada cena pode ter "voz": texto falado em pt-BR (escrito para o ouvido).
- Voz padrao: Kokoro, voz feminina pt-BR "pf_dora" (engine/setup_voz.sh instala).
- Voz gravada pela Ediane: ponha "narracao_arquivo": "caminho/arquivo.m4a" no
  roteiro. Ela substitui a voz sintetica e o video estica ate caber o audio.
- --exigir-voz faz o render falhar se nao houver voz disponivel.

Cenas
  {"type": "hook",    "kicker": "MAE REAL", "text": "Gancho curto", "dur": 3}
  {"type": "point",   "n": 1, "title": "Titulo", "body": "Explicacao", "dur": 4}
  {"type": "lista",   "title": "3 looks que...", "items": ["...", "..."],
                      "estilo": "check" | "num" | "ponto", "dur": 6}
  {"type": "receita", "title": "Papinha de abobora", "meta": ["20 min", "a partir de 6 meses"],
                      "ingredientes": ["1 xicara de abobora", "..."], "dur": 6}
  {"type": "cta",     "text": "Salva pra depois", "sub": "Siga @edianebernhardt_ugc", "dur": 3}
"code" ainda e aceito e vira "lista" (compatibilidade com o engine antigo).
"""
import json, math, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
FONTS = os.path.join(ASSETS, "fonts")
HANDLE = "@edianebernhardt_ugc"

# Paleta tirada da foto de perfil (luz de fim de tarde)
AMBAR = (243, 134, 74)      # #F3864A destaques
TERRA = (210, 106, 55)      # #D26A37 cor principal
CAST = (120, 64, 44)        # #78402C titulos sobre claro
NUDE = (202, 141, 116)      # #CA8D74 apoio
CAFE = (42, 18, 12)         # #2A120C texto / fundo escuro
CREME = (255, 244, 234)     # #FFF4EA fundo claro
BG0, BG1 = (74, 36, 22), (24, 10, 6)
WHITE, SOFT = CREME, (232, 196, 176)

# Area segura: a interface do Instagram cobre o rodape (~380 px) e a coluna da direita
X0, MAXW = 90, W - 210


def font(name, size, variation=None):
    f = ImageFont.truetype(os.path.join(FONTS, name), size)
    if variation:
        f.set_variation_by_name(variation)
    return f


EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def clean(text):
    """Inter nao tem emoji: tira da tela (a legenda continua com emoji)."""
    return re.sub(r"\s{2,}", " ", EMOJI.sub("", text or "")).strip()


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def grad_h(w, h, a=AMBAR, b=TERRA):
    g = Image.new("RGB", (w, 1))
    for x in range(w):
        k = x / max(1, w - 1)
        g.putpixel((x, 0), tuple(int(a[i] * (1 - k) + b[i] * k) for i in range(3)))
    return g.resize((w, h))


def background():
    """Gradiente radial quente, como luz de janela no fim da tarde."""
    small = Image.new("RGB", (W // 8, H // 8))
    cx, cy, r = small.width * 0.75, small.height * 0.18, small.height * 0.95
    px = small.load()
    for y in range(small.height):
        for x in range(small.width):
            k = min(1.0, math.hypot(x - cx, y - cy) / r) ** 0.9
            px[x, y] = tuple(int(BG0[i] * (1 - k) + BG1[i] * k) for i in range(3))
    return small.resize((W, H), Image.BICUBIC)


def wrap(text, fnt, maxw):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            test = (cur + " " + word).strip()
            if fnt.getlength(test) <= maxw:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def text_block(text, fnt, maxw, color, spacing=1.18, align="left"):
    lines = wrap(clean(text), fnt, maxw)
    asc, desc = fnt.getmetrics()
    lh = int((asc + desc) * spacing)
    img = Image.new("RGBA", (maxw, lh * len(lines) + desc), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        x = 0 if align == "left" else (maxw - fnt.getlength(ln)) / 2
        d.text((x, i * lh), ln, font=fnt, fill=color)
    return img


def fade(el, a):
    if a >= 1:
        return el
    el = el.copy()
    el.putalpha(el.getchannel("A").point(lambda v: int(v * a)))
    return el


def place(frame, el, x, y, t, delay=0.0, dur=0.45, dy=40):
    k = ease((t - delay) / dur)
    if k <= 0:
        return
    frame.alpha_composite(fade(el, k), (int(x), int(y + (1 - k) * dy)))


def pill(text, fnt, fg, h=76, a=AMBAR, b=TERRA):
    tw = int(fnt.getlength(text)) + 56
    out = Image.new("RGBA", (tw, h), (0, 0, 0, 0))
    m = Image.new("L", (tw, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, tw - 1, h - 1], h // 2, fill=255)
    out.paste(grad_h(tw, h, a, b).convert("RGBA"), (0, 0), m)
    asc, desc = fnt.getmetrics()
    ImageDraw.Draw(out).text((28, (h - asc - desc) / 2 + 2), text, font=fnt, fill=fg)
    return out


def card(w, h, color=CREME, r=44):
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(out).rounded_rectangle([0, 0, w - 1, h - 1], r, fill=color + (255,))
    return out


# ---------- moldura fixa ----------
def avatar(size, ring=4):
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse([0, 0, size - 1, size - 1], fill=255)
    out.paste(grad_h(size, size).convert("RGBA"), (0, 0), m)
    inner = size - 2 * ring
    ph = Image.open(os.path.join(ASSETS, "avatar.jpg")).convert("RGBA").resize((inner, inner), Image.LANCZOS)
    mi = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(mi).ellipse([0, 0, inner - 1, inner - 1], fill=255)
    out.paste(ph, (ring, ring), mi)
    return out


def chrome(handle):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    layer.alpha_composite(avatar(76), (X0, 124))
    d.text((X0 + 94, 141), handle, font=font("Inter-SemiBold.otf", 38), fill=SOFT)
    return layer


# ---------- cenas ----------
def scene_hook(s, t, ctx):
    fr = ctx["base"].copy()
    y = 560
    if s.get("kicker"):
        p = ctx["cache"].setdefault(("kick", s["kicker"]), pill(clean(s["kicker"]).upper(), font("Inter-Bold.otf", 40), CAFE))
        place(fr, p, X0, y, t, 0.0, 0.35, 20)
        y += 130
    el = ctx["cache"].setdefault(("hook", s["text"]), text_block(s["text"], font("InterDisplay-Black.otf", 104), MAXW, WHITE, 1.08))
    place(fr, el, X0, y, t, 0.15, 0.5, 60)
    k = ease((t - 0.6) / 0.6)
    if k > 0:
        fr.alpha_composite(grad_h(max(1, int(360 * k)), 14).convert("RGBA"), (X0, y + el.height + 30))
    return fr


def scene_point(s, t, ctx):
    fr = ctx["base"].copy()
    n = str(s.get("n", ""))
    y = 500
    if n:
        fn = font("InterDisplay-Black.otf", 220)
        num = Image.new("RGBA", (300, 260), (0, 0, 0, 0))
        mask = Image.new("L", (300, 260), 0)
        ImageDraw.Draw(mask).text((0, -20), n, font=fn, fill=255)
        num.paste(grad_h(300, 260).convert("RGBA"), (0, 0), mask)
        place(fr, num, X0 - 10, y, t, 0.0, 0.4, 30)
        y += 270
    ti = ctx["cache"].setdefault(("pt", s["title"]), text_block(s["title"], font("InterDisplay-Bold.otf", 84), MAXW, WHITE, 1.1))
    place(fr, ti, X0, y, t, 0.15, 0.45)
    y += ti.height + 40
    if s.get("body"):
        bo = ctx["cache"].setdefault(("pb", s["body"]), text_block(s["body"], font("Inter-Regular.otf", 52), MAXW, SOFT, 1.3))
        place(fr, bo, X0, y, t, 0.45, 0.45)
    return fr


def marker(estilo, i, size):
    m = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    m.paste(grad_h(size, size).convert("RGBA"), (0, 0), mask)
    d = ImageDraw.Draw(m)
    if estilo == "num":
        f = font("Inter-Bold.otf", int(size * 0.55))
        s = str(i + 1)
        asc, desc = f.getmetrics()
        d.text(((size - f.getlength(s)) / 2, (size - asc - desc) / 2 + 2), s, font=f, fill=CREME)
    elif estilo == "check":
        w = max(4, size // 9)
        d.line([(size * .27, size * .52), (size * .44, size * .69), (size * .74, size * .34)], fill=CREME, width=w, joint="curve")
    else:
        r = size * 0.2
        d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], fill=CREME)
    return m


def _items_layout(items, fsize, textw):
    f = font("Inter-SemiBold.otf", fsize)
    return f, [text_block(it, f, textw, CAFE, 1.22) for it in items]


def build_list_card(s, ctx, header_extra=None):
    """Cartao creme com titulo, meta (opcional) e itens que aparecem um a um."""
    key = ("lista", json.dumps(s, sort_keys=True, ensure_ascii=False))
    if key in ctx["cache"]:
        return ctx["cache"][key]
    cw = W - 2 * X0 + 40           # largura do cartao
    pad = 56
    textw = cw - 2 * pad - 90
    items = s.get("items") or s.get("ingredientes") or []
    if not items and s.get("code"):
        items = [l for l in s["code"].split("\n") if l.strip()]
    ti = text_block(s.get("title", ""), font("InterDisplay-Bold.otf", 72), cw - 2 * pad, CAST, 1.08)
    metas = [pill(clean(m), font("Inter-Bold.otf", 34), CREME, 62) for m in (s.get("meta") or [])]
    # encolhe a fonte ate caber na area segura
    for fsize in (52, 48, 44, 40, 36):
        f, blocks = _items_layout(items, fsize, textw)
        gap = int(fsize * 0.62)
        h = pad + ti.height + 30 + (82 if metas else 0) + sum(b.height for b in blocks) + gap * max(0, len(blocks) - 1) + pad
        if h <= 1240:
            break
    base = card(cw, h)
    y = pad
    base.alpha_composite(ti, (pad, y))
    y += ti.height + 30
    if metas:
        x = pad
        for m in metas:
            base.alpha_composite(m, (x, y))
            x += m.width + 16
        y += 82
    rows = []
    msize = int(fsize * 1.25)
    for i, b in enumerate(blocks):
        rows.append((marker(s.get("estilo", "num" if s["type"] != "receita" else "ponto"), i, msize), b, pad, y))
        y += b.height + gap
    ctx["cache"][key] = (base, rows, cw, h, msize)
    return ctx["cache"][key]


def scene_lista(s, t, ctx):
    fr = ctx["base"].copy()
    base, rows, cw, h, msize = build_list_card(s, ctx)
    y0 = max(300, int((H - 380 - h) / 2) + 60)
    k = ease(t / 0.45)
    if k <= 0:
        return fr
    c = base.copy()
    n = max(1, len(rows))
    span = max(0.6, s["dur"] * 0.6)
    for i, (mk, blk, x, y) in enumerate(rows):
        a = ease((t - 0.4 - i * span / n) / 0.35)
        if a <= 0:
            continue
        c.alpha_composite(fade(mk, a), (x, y + 2))
        c.alpha_composite(fade(blk, a), (x + msize + 30, y + int((1 - a) * 16)))
    fr.alpha_composite(fade(c, k), (X0 - 20, int(y0 + (1 - k) * 50)))
    return fr


def scene_cta(s, t, ctx):
    fr = ctx["base"].copy()
    av = ctx["cache"].setdefault("av_big", avatar(260, 8))
    place(fr, av, (W - 260) / 2, 470, t, 0.0, 0.4, 30)
    el = ctx["cache"].setdefault(("cta", s["text"]), text_block(s["text"], font("InterDisplay-Black.otf", 96), W - 180, WHITE, 1.1, "center"))
    y = 800
    place(fr, el, 90, y, t, 0.0, 0.45, 50)
    y += el.height + 70
    if s.get("sub"):
        btn0 = ctx["cache"].setdefault(("btn", s["sub"]), pill(clean(s["sub"]), font("Inter-Bold.otf", 48), CAFE, 110))
        pulse = 1 + 0.03 * math.sin((t - 0.8) * 6) if t > 0.8 else 1
        btn = btn0 if pulse == 1 else btn0.resize((int(btn0.width * pulse), int(110 * pulse)), Image.BICUBIC)
        place(fr, btn, (W - btn.width) / 2, y - (btn.height - 110) / 2, t, 0.4, 0.4, 30)
    if s.get("assinatura"):
        sig = ctx["cache"].setdefault(("sig", s["assinatura"]), text_block(s["assinatura"], font("Lora-Italic-Variable.ttf", 54, b"Medium Italic"), W - 180, NUDE, 1.1, "center"))
        place(fr, sig, 90, y + 160, t, 0.8, 0.5, 20)
    return fr


SCENES = {"hook": scene_hook, "point": scene_point, "lista": scene_lista, "receita": scene_lista,
          "code": scene_lista, "cta": scene_cta}


# ---------- voz ----------
VOZ_DIR = os.path.join(ASSETS, "voz")
KOKORO_MODEL = os.path.join(VOZ_DIR, "kokoro-q.onnx")
KOKORO_VOICES = os.path.join(VOZ_DIR, "voices.bin")
VOZ, VELOCIDADE = "pf_dora", 1.05


def tts_available():
    try:
        import kokoro_onnx, soundfile  # noqa: F401
    except ImportError:
        return False
    return os.path.exists(KOKORO_MODEL) and os.path.exists(KOKORO_VOICES)


def synth(texts, tmp):
    """Um wav por cena. Retorna [(caminho|None, duracao)]."""
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(KOKORO_MODEL, KOKORO_VOICES)
    out = []
    for i, txt in enumerate(texts):
        if not txt:
            out.append((None, 0.0))
            continue
        samples, sr = k.create(txt, voice=VOZ, speed=VELOCIDADE, lang="pt-br")
        path = os.path.join(tmp, f"v{i:02d}.wav")
        sf.write(path, samples, sr)
        out.append((path, len(samples) / sr))
    return out


def audio_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def build_voice_track(voices, durs, tmp):
    """Junta as falas, cada uma 0.25 s apos o inicio da sua cena."""
    inputs, filt, labels = [], [], []
    for i, ((path, _), d) in enumerate(zip(voices, durs)):
        if path:
            inputs += ["-i", path]
        else:
            inputs += ["-f", "lavfi", "-t", str(d), "-i", "anullsrc=r=24000:cl=mono"]
        filt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=mono,adelay=250,apad,atrim=0:{d:.3f}[a{i}]")
        labels.append(f"[a{i}]")
    filt.append("".join(labels) + f"concat=n={len(durs)}:v=0:a=1,loudnorm=I=-16:TP=-1.5[out]")
    path = os.path.join(tmp, "voz.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + inputs +
                   ["-filter_complex", ";".join(filt), "-map", "[out]", "-ac", "2", path], check=True)
    return path


def main(script_path, out_path, require_voice=False):
    script = json.load(open(script_path, encoding="utf-8"))
    scenes = script["scenes"]
    tmp = tempfile.mkdtemp(prefix="reel_")
    voice_track = None
    gravada = script.get("narracao_arquivo")
    if gravada:
        gravada = gravada if os.path.isabs(gravada) else os.path.join(os.path.dirname(os.path.abspath(script_path)), gravada)
        voice_track = os.path.join(tmp, "voz.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", gravada, "-af", "loudnorm=I=-16:TP=-1.5",
                        "-ar", "44100", "-ac", "2", voice_track], check=True)
        falta = audio_dur(voice_track) + 0.5 - sum(s["dur"] for s in scenes)
        if falta > 0:   # distribui o tempo que falta entre as cenas
            tot = sum(s["dur"] for s in scenes)
            for s in scenes:
                s["dur"] = round(s["dur"] + falta * s["dur"] / tot, 2)
    else:
        texts = [s.get("voz", "") for s in scenes]
        if any(texts):
            if tts_available():
                voices = synth(texts, tmp)
                for s, (_, vd) in zip(scenes, voices):
                    if vd:
                        s["dur"] = max(s["dur"], round(vd + 0.6, 2))
                voice_track = build_voice_track(voices, [s["dur"] for s in scenes], tmp)
            elif require_voice:
                sys.exit("VOZ_INDISPONIVEL: rode engine/setup_voz.sh (precisa de pypi.org e huggingface.co liberados)")
            else:
                print("aviso: voz indisponivel, video sai sem narracao", file=sys.stderr)
    total = sum(s["dur"] for s in scenes)
    bg = background().convert("RGBA")
    bg.alpha_composite(chrome(script.get("handle", HANDLE)))
    ctx = {"cache": {}}
    parts, elapsed = [], 0.0
    bar_bg = Image.new("RGBA", (W - 180, 8), (255, 255, 255, 40))
    for idx, s in enumerate(scenes):
        nfr = int(round(s["dur"] * FPS))
        part = os.path.join(tmp, f"s{idx:02d}.mp4")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), part]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(nfr):
            t = i / FPS
            base = bg.copy()
            base.alpha_composite(bar_bg, (90, 90))
            pw = max(1, int((W - 180) * (elapsed + t) / total))
            base.alpha_composite(grad_h(pw, 8).convert("RGBA"), (90, 90))
            ctx["base"] = base
            p.stdin.write(SCENES[s["type"]](s, t, ctx).convert("RGB").tobytes())
        p.stdin.close()
        if p.wait() != 0:
            sys.exit("ffmpeg falhou na cena %d" % idx)
        parts.append(part)
        elapsed += s["dur"]
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{x}'\n" for x in parts))
    joined = os.path.join(tmp, "joined.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined], check=True)
    music = script.get("audio")
    music = music if music and os.path.exists(music) else None
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", joined]
    if voice_track and music:
        cmd += ["-i", voice_track, "-stream_loop", "-1", "-i", music, "-filter_complex",
                "[2:a]volume=0.12[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]"]
    elif voice_track or music:
        cmd += ["-i", voice_track or music, "-map", "0:v", "-map", "1:a"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", "-movflags", "+faststart", out_path]
    subprocess.run(cmd, check=True)
    print(out_path, f"{total:.1f}s", "com voz" if voice_track else "sem voz")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0], args[1], require_voice="--exigir-voz" in sys.argv)

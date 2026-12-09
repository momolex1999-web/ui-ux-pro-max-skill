#!/usr/bin/env python3
"""طقّة لايت: يحوّل ملف مشاهد JSON إلى فيديو 9:16 بموشن مسطّح (أشكال، عدّادات، قوائم، انتقالات).
الاستخدام:  python3 make_video.py scenes.json out.mp4 [--audio voice.mp3]
المتطلبات:  pip install pillow arabic-reshaper python-bidi   +   ffmpeg
أنواع المشاهد: text · bigword · steps · checks · ladder · count · compare · bars · icon · quote   (شوف SKILL.md)
الصوت: مؤثرات تلقائية (numpy) + صوتك اختيارياً (--audio) + موسيقى اختيارية (--music)
"""
import json, sys, os, subprocess, argparse, math, unicodedata
from PIL import Image, ImageDraw, ImageFont, features as _pf
try:
    import numpy  # noqa: F401  (للمؤثرات الصوتية)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sfx
except Exception:
    sfx = None
import arabic_reshaper
from bidi.algorithm import get_display

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "fonts", "Cairo-700.ttf")

STYLES = {
    "cream":  {"bg": "#F2EDE4", "text": "#151515", "accent": "#E0262C", "chip_text": "#F2EDE4"},
    "dark":   {"bg": "#151515", "text": "#F2EDE4", "accent": "#E0262C", "chip_text": "#F2EDE4"},
    "maroon": {"bg": "#7E1416", "text": "#F2EDE4", "accent": "#F2EDE4", "chip_text": "#151515"},
    "navy":   {"bg": "#0F1E3C", "text": "#F4F1EA", "accent": "#FFB703", "chip_text": "#0F1E3C"},
    "sage":   {"bg": "#E7EDE3", "text": "#1C2B22", "accent": "#2F7D5B", "chip_text": "#E7EDE3"},
    "pop":    {"bg": "#FFD43B", "text": "#151515", "accent": "#E0262C", "chip_text": "#FFFFFF"},
    "mono":   {"bg": "#F4F4F4", "text": "#111111", "accent": "#111111", "chip_text": "#F4F4F4"},
}

# ---------- العربي: raqm إن توفر، وإلا تشكيل يدوي ----------
USE_RAQM = _pf.check("raqm") and _pf.check("fribidi") and not os.environ.get("TAQQA_BASIC")
_MISSING = set([65136, 65137, 65138, 65140, 65142, 65143, 65144, 65145, 65146, 65147, 65148, 65149, 65150, 65151, 65152, 65153, 65155, 65157, 65159, 65161, 65165, 65167, 65171, 65173, 65177, 65181, 65185, 65189, 65193, 65195, 65197, 65199, 65201, 65205, 65209, 65213, 65217, 65221, 65225, 65229, 65233, 65237, 65241, 65245, 65249, 65253, 65257, 65261, 65263, 65265])

def _clean(w):
    return w.strip("؟،,.:;!?«»\"'()-")

def shape(word):
    if USE_RAQM:
        return word
    s = get_display(arabic_reshaper.reshape(word))
    return "".join(unicodedata.normalize("NFKC", ch)[0] if ord(ch) in _MISSING else ch for ch in s)

def load_font(size):
    if USE_RAQM:
        return ImageFont.truetype(FONT, size)
    return ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.BASIC)

def tlen(font, s):
    return font.getlength(s, direction="rtl", language="ar") if USE_RAQM else font.getlength(s)

def tdraw(d, xy, s, font, fill):
    if USE_RAQM:
        d.text(xy, s, font=font, fill=fill, direction="rtl", language="ar")
    else:
        d.text(xy, s, font=font, fill=fill)

# ---------- أدوات عامة ----------
def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def mix(a, b, t):
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))

def clamp(t):
    return max(0.0, min(1.0, t))

def ease_out(t):
    return 1 - (1 - clamp(t)) ** 3

def ease_io(t):
    t = clamp(t)
    return 3 * t * t - 2 * t ** 3

def back_out(t):
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2

def paste_a(img, sp, xy, a=1.0):
    if a <= 0:
        return
    if a >= 1:
        img.paste(sp, xy, sp)
        return
    s2 = sp.copy()
    s2.putalpha(s2.getchannel("A").point(lambda v: int(v * a)))
    img.paste(s2, xy, s2)

def aa_shape(img, bbox, fn, ss=3, alpha=1.0):
    """يرسم شكل بحواف ناعمة: نرسمه مكبّر ثم نصغّره."""
    x0, y0, x1, y1 = [int(v) for v in bbox]
    w, h = x1 - x0, y1 - y0
    if w <= 1 or h <= 1:
        return
    layer = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    fn(ImageDraw.Draw(layer), ss)
    layer = layer.resize((w, h), Image.LANCZOS)
    paste_a(img, layer, (x0, y0), alpha)

_SP = {}
def fit_sprite(s, size, color, maxw, minsize=36):
    """سطر نص عربي واحد جاهز، يصغّر الخط إذا زاد عن العرض."""
    key = (s, size, color, maxw)
    if key in _SP:
        return _SP[key]
    sh = shape(s)
    while True:
        font = load_font(size)
        tw = int(tlen(font, sh))
        if tw <= maxw or size <= minsize:
            break
        size -= 4
    asc, desc = font.getmetrics()
    sp = Image.new("RGBA", (tw + 8, asc + desc + 6), (0, 0, 0, 0))
    tdraw(ImageDraw.Draw(sp), (4, 0), sh, font, color + (255,))
    _SP[key] = sp
    return sp

def latin_sprite(s, size, color):
    key = ("L", s, size, color)
    if key in _SP:
        return _SP[key]
    font = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.BASIC)
    tw = int(font.getlength(s))
    asc, desc = font.getmetrics()
    sp = Image.new("RGBA", (tw + 8, asc + desc + 6), (0, 0, 0, 0))
    ImageDraw.Draw(sp).text((4, 0), s, font=font, fill=color + (255,))
    _SP[key] = sp
    return sp

def ink_center_y(sp):
    """منتصف الحبر الفعلي للنص داخل الصورة (عشان التوسيط يطلع صح)."""
    bb = sp.getchannel("A").getbbox()
    return (bb[1] + bb[3]) / 2 if bb else sp.height / 2

# ---------- أشكال وأيقونات ----------
def draw_icon(img, kind, cx, cy, s, st, p=1.0, alpha=1.0):
    """أيقونة مسطّحة داخل قرص ملوّن. p = تقدّم الرسم من ٠ إلى ١."""
    acc, ink = hexrgb(st["accent"]), hexrgb(st["chip_text"])
    r = int(s / 2)
    box = (cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8)
    def fn(d, ss):
        c = (r + 8) * ss
        u = s * ss
        d.ellipse((c - r * ss, c - r * ss, c + r * ss, c + r * ss), fill=acc + (255,))
        lw = int(u * 0.095)
        def line(pts, prog=1.0):
            segs = list(zip(pts[:-1], pts[1:]))
            tot = sum(math.dist(a, b) for a, b in segs)
            run = tot * prog
            for a, b in segs:
                L = math.dist(a, b)
                if run <= 0:
                    break
                k = min(1.0, run / L) if L else 1
                e = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
                d.line([(c + a[0] * u, c + a[1] * u), (c + e[0] * u, c + e[1] * u)], fill=ink + (255,), width=lw)
                for q in (a, e):
                    d.ellipse((c + q[0] * u - lw / 2, c + q[1] * u - lw / 2, c + q[0] * u + lw / 2, c + q[1] * u + lw / 2), fill=ink + (255,))
                run -= L
        def poly(pts):
            d.polygon([(c + x * u, c + y * u) for x, y in pts], fill=ink + (255,))
        if kind == "check":
            line([(-0.21, 0.02), (-0.06, 0.17), (0.22, -0.15)], p)
        elif kind == "cross":
            line([(-0.17, -0.17), (0.17, 0.17)], clamp(p * 2))
            line([(0.17, -0.17), (-0.17, 0.17)], clamp(p * 2 - 1))
        elif kind == "arrow":
            line([(0.2, 0), (-0.2, 0)], clamp(p * 1.5))
            if p > 0.6:
                poly([(-0.27, 0), (-0.07, -0.17), (-0.07, 0.17)])
        elif kind == "down":
            line([(0, -0.2), (0, 0.2)], clamp(p * 1.5))
            if p > 0.6:
                poly([(0, 0.27), (-0.17, 0.07), (0.17, 0.07)])
        elif kind == "play":
            poly([(-0.09, -0.2), (-0.09, 0.2), (0.22, 0)])
        elif kind == "bolt":
            poly([(-0.02, -0.28), (0.14, -0.28), (0.04, -0.04), (0.18, -0.04), (-0.1, 0.3), (-0.02, 0.04), (-0.17, 0.04)])
        elif kind == "star":
            pts = []
            for i in range(10):
                a = -math.pi / 2 + i * math.pi / 5
                rr = 0.27 if i % 2 == 0 else 0.12
                pts.append((rr * math.cos(a), rr * math.sin(a) + 0.015))
            poly(pts)
        elif kind == "heart":
            for sx in (-0.11, 0.11):
                d.ellipse((c + (sx - 0.14) * u, c + (-0.2) * u, c + (sx + 0.14) * u, c + 0.08 * u), fill=ink + (255,))
            poly([(-0.25, -0.03), (0.25, -0.03), (0, 0.27)])
        elif kind == "clock":
            d.ellipse((c - 0.27 * u, c - 0.27 * u, c + 0.27 * u, c + 0.27 * u), outline=ink + (255,), width=lw)
            a = p * math.pi * 2 - math.pi / 2
            line([(0, 0), (0.17 * math.cos(a), 0.17 * math.sin(a))])
            line([(0, 0), (0.12, 0.0)])
        else:
            line([(-0.21, 0.02), (-0.06, 0.17), (0.22, -0.15)], p)
    aa_shape(img, box, fn, ss=3, alpha=alpha)

def deco(img, st, t, phase=0.0):
    """أشكال خلفية هادئة تتحرك ببطء: حلقتان ودائرة."""
    bg, acc = hexrgb(st["bg"]), hexrgb(st["accent"])
    col = mix(bg, acc, 0.13)
    def ring(cx, cy, r, wdt):
        def fn(d, ss):
            d.ellipse((0, 0, 2 * r * ss, 2 * r * ss), outline=col + (255,), width=wdt * ss)
        aa_shape(img, (cx - r, cy - r, cx + r, cy + r), fn, ss=2)
    ring(int(W * 0.88 + 50 * math.sin(t * 0.7 + phase)), int(H * 0.16 + 40 * math.cos(t * 0.5 + phase)), 260, 14)
    ring(int(W * 0.1 + 40 * math.cos(t * 0.6 + phase)), int(H * 0.86 + 50 * math.sin(t * 0.55 + phase)), 200, 12)
    def dot(d, ss):
        d.ellipse((0, 0, 120 * ss, 120 * ss), fill=col + (255,))
    cx = int(W * 0.14 + 30 * math.sin(t + phase)); cy = int(H * 0.2 + 30 * math.cos(t * 0.8 + phase))
    aa_shape(img, (cx - 60, cy - 60, cx + 60, cy + 60), dot, ss=2)

# ---------- بناء مشهد النص (كلمات + مستطيل مميّز) ----------
def layout_words(text, hl_words, st, maxsize=160):
    words = text.split()
    hl = [_clean(w) for w in hl_words.split() if _clean(w)]
    pad, maxw, maxh = 26, 900, 1000
    for size in range(maxsize, 54, -6):
        font = load_font(size)
        gap = int(size * 0.28)
        items = []
        for w in words:
            s = shape(w)
            tw = int(tlen(font, s))
            ishl = any(h in _clean(w) for h in hl)
            items.append({"s": s, "tw": tw, "hl": ishl, "w_box": tw + (pad * 2 if ishl else 0)})
        def wrap(limit):
            ls, cu, cw = [], [], 0
            for it in items:
                add = it["w_box"] + (gap if cu else 0)
                if cu and cw + add > limit:
                    ls.append(cu); cu, cw = [it], it["w_box"]
                else:
                    cu.append(it); cw += add
            if cu:
                ls.append(cu)
            return ls
        lines = wrap(maxw)
        for lim in range(max(i["w_box"] for i in items), maxw, 20):
            cand = wrap(lim)
            if len(cand) == len(lines):
                lines = cand
                break
        lh = int(size * 1.42)
        if len(lines) * lh <= maxh and all(i["w_box"] <= maxw for i in items):
            break
    asc, desc = font.getmetrics()
    top = int(H * 0.47 - len(lines) * lh / 2 - size * 0.35)
    for li, line in enumerate(lines):
        total = sum(i["w_box"] for i in line) + gap * (len(line) - 1)
        x = W / 2 + total / 2
        for it in line:
            x -= it["w_box"]
            it["x"], it["y"] = int(x), top + li * lh
            x -= gap
            bh = asc + desc + 6
            sp = Image.new("RGBA", (it["w_box"], bh), (0, 0, 0, 0))
            col = hexrgb(st["chip_text"]) if it["hl"] else hexrgb(st["text"])
            tdraw(ImageDraw.Draw(sp), (pad if it["hl"] else 0, 0), it["s"], font, col + (255,))
            it["sprite"], it["asc"], it["bh"] = sp, asc, bh
    return [it for line in lines for it in line]

# ---------- تجهيز المشاهد + أحداث الصوت ----------
KINDS = ("text", "bigword", "steps", "checks", "ladder", "count", "compare", "bars", "icon", "quote")

def prepare(sc, st):
    kind = sc.get("kind", "text")
    if kind not in KINDS:
        print("تنبيه: نوع مشهد غير معروف، سيُعامل كنص:", kind)
        kind = "text"
    sec = float(sc.get("sec", 3))
    P = {"kind": kind, "sec": sec, "st": st, "sc": sc, "phase": (sum(map(ord, json.dumps(sc, ensure_ascii=False))) % 628) / 100}
    ev = []
    if kind in ("text", "quote"):
        hlw = sc.get("highlight", "")
        its = layout_words(sc["text"], hlw, st, maxsize=112 if kind == "quote" else 160)
        if hlw and not any(i["hl"] for i in its):
            print("تنبيه: الكلمة المميّزة غير موجودة في المشهد:", hlw)
        reveal = min(sec * 0.7, 0.32 * len(its))
        for k, it in enumerate(its):
            it["t"] = 0.1 + k * reveal / max(len(its), 1)
            if len(its) >= 4 and not it["hl"]:
                ev.append((it["t"], "tick", 0.16, 1.0 + 0.02 * (k % 5)))
            if it["hl"]:
                ev.append((it["t"] + 0.05, "pop", 0.55, 1.15))
        P["items"] = its
        if kind == "quote":
            ev.append((0.05, "swipe", 0.4, 0.9))
    elif kind == "bigword":
        ev += [(0.12, "thud", 0.85, 1.0), (0.55, "swipe", 0.35, 1.2)]
    elif kind in ("steps", "checks"):
        n = len(sc["items"][:5]); step = (sec - 0.9) / max(n, 1)
        for i in range(n):
            ev.append((0.35 + i * step, "pop", 0.6, 0.95 + 0.07 * i))
        if kind == "checks":
            ev.append((0.35 + n * step, "chime", 0.35, 1.0))
    elif kind == "ladder":
        n = len(sc["items"][:5]); step = (sec - 1.0) / max(n, 1)
        for i in range(n):
            ev.append((0.3 + i * step, "thud", 0.5 + 0.08 * i, 1.0 + 0.1 * i))
        ev.append((0.3 + (n - 1) * step + 0.35, "chime", 0.45, 1.0))
    elif kind == "count":
        dur = min(2.0, sec * 0.6)
        for j in range(14):
            ev.append((dur * (j / 14) ** 0.8 * 0.97, "tick", 0.3, 1.0 + 0.05 * j))
        ev.append((dur, "ding", 0.55, 1.0))
    elif kind == "compare":
        ev += [(0.2, "swipe", 0.5, 1.0), (0.9, "whoosh", 0.5, 1.0), (1.35, "thud", 0.6, 1.0), (1.5, "pop", 0.5, 1.0)]
    elif kind == "bars":
        items = sc["items"][:4]; mx = max(float(v) for _, v in items)
        for i, (_, v) in enumerate(items):
            ev.append((0.3 + i * 0.45, "swipe", 0.4, 0.9 + 0.1 * i))
            if float(v) == mx:
                ev.append((0.3 + i * 0.45 + 0.8, "ding", 0.45, 1.0))
    elif kind == "icon":
        ev += [(0.05, "pop", 0.7, 1.0), (0.55, "chime", 0.5, 1.0)]
    P["items"] = P.get("items", [])
    P["ev"] = ev
    return P

def label_of(sc):
    k = sc.get("kind", "text")
    if k in ("text", "quote", "bigword"): return sc.get("text", "")
    if k in ("steps", "checks", "ladder"): return sc.get("title", "") + ("\n" if sc.get("title") else "") + "\n".join(sc["items"])
    if k == "count": return f'{sc.get("value")}{sc.get("suffix", "")} {sc.get("label", "")}'
    if k == "compare": return f'{sc.get("before_label", "قبل")}: {sc["before"]}\n{sc.get("after_label", "بعد")}: {sc["after"]}'
    if k == "bars": return "\n".join(f"{a} {b}" for a, b in sc["items"])
    if k == "icon": return sc.get("text", "")
    return ""

# ---------- رسم المشاهد ----------
def draw_text_scene(img, P, lt):
    st = P["st"]
    anim = P["sc"].get("anim", "pop")
    for it in P["items"]:
        a = ease_out((lt - it["t"]) / 0.3)
        if a <= 0:
            continue
        x, y = it["x"], it["y"]
        if it["hl"]:
            ca = ease_out((lt - it["t"]) / 0.38)
            cw = int(it["w_box"] * ca)
            top = y + int(it["asc"] * 0.40)
            if cw > 4:
                img_d = ImageDraw.Draw(img)
                img_d.rounded_rectangle((x + it["w_box"] - cw, top, x + it["w_box"], y + it["bh"] - 4), radius=22, fill=hexrgb(st["accent"]))
            a = ease_out((lt - it["t"] - 0.12) / 0.26)
            if a <= 0:
                continue
        sp = it["sprite"]
        if anim == "zoom":
            sc_ = 0.55 + 0.45 * back_out(a)
            sp2 = sp.resize((max(2, int(sp.width * sc_)), max(2, int(sp.height * sc_))), Image.BILINEAR)
            paste_a(img, sp2, (x + (sp.width - sp2.width) // 2, y + (sp.height - sp2.height) // 2), a)
        elif anim == "slide":
            paste_a(img, sp, (x + int((1 - a) * 160), y), a)
        else:
            paste_a(img, sp, (x, y + int((1 - a) * 46)), a)

def draw_steps(img, P, lt):
    st, sc = P["st"], P["sc"]
    items = sc["items"][:5]
    n = len(items)
    acc, txt, bg = hexrgb(st["accent"]), hexrgb(st["text"]), hexrgb(st["bg"])
    title = sc.get("title", "")
    rowh = 210 if n <= 4 else 185
    y0 = int(H * 0.5 - n * rowh / 2 + (60 if title else 0))
    if title:
        sp = fit_sprite(title, 74, txt, 900)
        a = ease_out(lt / 0.35)
        paste_a(img, sp, ((W - sp.width) // 2, y0 - 190 + int((1 - a) * 40)), a)
    step = (P["sec"] - 0.9) / max(n, 1)
    bx = W - 150
    for i, s in enumerate(items):
        t0 = 0.35 + i * step
        a = ease_out((lt - t0) / 0.4)
        cy = y0 + i * rowh + rowh // 2
        if i > 0 and a > 0:
            seg = ease_out((lt - t0) / 0.3)
            d = ImageDraw.Draw(img)
            ytop = cy - rowh + 60
            d.rectangle((bx - 4, ytop, bx + 4, ytop + int((rowh - 120) * seg)), fill=mix(bg, acc, 0.5))
        if a <= 0:
            continue
        pop = back_out((lt - t0) / 0.45)
        r = int(58 * pop)
        def badge(d, ss, r=r):
            d.ellipse((0, 0, 2 * r * ss, 2 * r * ss), fill=acc + (255,))
        if r > 2:
            aa_shape(img, (bx - r, cy - r, bx + r, cy + r), badge, ss=3)
            nsp = latin_sprite(str(i + 1), 66, hexrgb(st["chip_text"]))
            paste_a(img, nsp, (bx - nsp.width // 2, cy - int(ink_center_y(nsp))), clamp(pop))
        sp = fit_sprite(s, 70, txt, 700)
        px = bx - 90 - sp.width
        paste_a(img, sp, (px + int((1 - a) * 140), cy - int(ink_center_y(sp))), a)

def draw_count(img, P, lt):
    st, sc = P["st"], P["sc"]
    acc, txt, bg = hexrgb(st["accent"]), hexrgb(st["text"]), hexrgb(st["bg"])
    val = float(sc["value"])
    k = ease_out(lt / min(2.0, P["sec"] * 0.6))
    cur = val * k
    s = (f"{cur:.0f}" if val == int(val) else f"{cur:.1f}") + sc.get("suffix", "")
    cy, R = 760, 330
    prog = k * (min(val, 100) / 100.0 if sc.get("suffix") == "%" else 1.0)
    def ring(d, ss):
        c = (R + 30) * ss
        d.ellipse((c - R * ss, c - R * ss, c + R * ss, c + R * ss), outline=mix(bg, txt, 0.12) + (255,), width=34 * ss)
        if prog > 0.003:
            d.arc((c - R * ss, c - R * ss, c + R * ss, c + R * ss), -90, -90 + 360 * prog, fill=acc + (255,), width=34 * ss)
    aa_shape(img, (W // 2 - R - 30, cy - R - 30, W // 2 + R + 30, cy + R + 30), ring, ss=2)
    size = 250 if len(s) <= 3 else 190
    sp = latin_sprite(s, size, txt)
    img.paste(sp, (W // 2 - sp.width // 2, cy - int(ink_center_y(sp))), sp)
    lab = sc.get("label", "")
    if lab:
        a = ease_out((lt - 0.5) / 0.4)
        sp = fit_sprite(lab, 84, txt, 900)
        paste_a(img, sp, ((W - sp.width) // 2, 1210 + int((1 - a) * 50)), a)

def draw_compare(img, P, lt):
    st, sc = P["st"], P["sc"]
    acc, txt, bg = hexrgb(st["accent"]), hexrgb(st["text"]), hexrgb(st["bg"])
    cw, ch, x = 900, 380, 90
    cards = [(sc["before"], sc.get("before_label", "قبل"), 470, 0.2, mix(bg, txt, 0.1), txt, -1),
             (sc["after"], sc.get("after_label", "بعد"), 1040, 0.9, acc, hexrgb(st["chip_text"]), 1)]
    for text, lab, y, t0, fill, ink, side in cards:
        a = ease_out((lt - t0) / 0.5)
        if a <= 0:
            continue
        ox = int((1 - a) * 1100 * side * -1)
        ImageDraw.Draw(img).rounded_rectangle((x + ox, y, x + cw + ox, y + ch), radius=44, fill=fill)
        sp = fit_sprite(text, 82, ink, 780)
        paste_a(img, sp, (x + ox + (cw - sp.width) // 2, y + ch // 2 - int(ink_center_y(sp)) + 28), 1.0)
        lsp = fit_sprite(lab, 44, ink, 300)
        paste_a(img, lsp, (x + ox + cw - lsp.width - 40, y + 26), 0.75)
    a = ease_out((lt - 1.5) / 0.4)
    if a > 0:
        pulse = 1 + 0.08 * math.sin(lt * 8)
        draw_icon(img, "down", W // 2, 925, int(150 * back_out((lt - 1.5) / 0.5) * pulse), st, 1.0)

def draw_bars(img, P, lt):
    st, sc = P["st"], P["sc"]
    acc, txt, bg = hexrgb(st["accent"]), hexrgb(st["text"]), hexrgb(st["bg"])
    items = sc["items"][:4]
    mx = max(float(v) for _, v in items) or 1
    n = len(items)
    rowh = 270
    y0 = int(H * 0.5 - n * rowh / 2)
    maxlen = 640
    for i, (lab, v) in enumerate(items):
        v = float(v)
        t0 = 0.3 + i * 0.45
        k = ease_out((lt - t0) / 0.9)
        y = y0 + i * rowh
        a = ease_out((lt - t0) / 0.3)
        sp = fit_sprite(lab, 64, txt, 880)
        paste_a(img, sp, (W - 100 - sp.width, y), a)
        L = int(maxlen * v / mx * k)
        top = y + 100
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((W - 100 - maxlen - 150, top, W - 100, top + 84), radius=42, fill=mix(bg, txt, 0.08))
        if L > 6:
            col = acc if v == mx else mix(bg, txt, 0.35)
            d.rounded_rectangle((W - 100 - L, top, W - 100, top + 84), radius=42, fill=col)
        vs = (f"{v * k:.0f}" if v == int(v) else f"{v * k:.1f}") + sc.get("suffix", "")
        vsp = latin_sprite(vs, 70, txt)
        paste_a(img, vsp, (W - 100 - maxlen - 150 - vsp.width - 20 + 150 * 0, top + 42 - int(ink_center_y(vsp))), a)

def draw_icon_scene(img, P, lt):
    st, sc = P["st"], P["sc"]
    txt = hexrgb(st["text"])
    k = back_out(lt / 0.6)
    s = int(430 * k)
    if s > 10:
        draw_icon(img, sc.get("icon", "check"), W // 2, 740, s, st, p=clamp((lt - 0.2) / 0.8))
    t = sc.get("text", "")
    if t:
        a = ease_out((lt - 0.5) / 0.4)
        words = t.split()
        sp = fit_sprite(t, 96, txt, 900)
        paste_a(img, sp, ((W - sp.width) // 2, 1110 + int((1 - a) * 50)), a)

def draw_bigword(img, P, lt):
    st, sc = P["st"], P["sc"]
    txt, acc = hexrgb(st["text"]), hexrgb(st["accent"])
    sp = fit_sprite(sc["text"], 330, txt, 920, minsize=120)
    k = ease_out(lt / 0.32)
    z = 2.3 - 1.3 * k
    shake = int(22 * max(0, 1 - lt / 0.35) * math.sin(lt * 90))
    sp2 = sp.resize((max(2, int(sp.width * z)), max(2, int(sp.height * z))), Image.BILINEAR)
    cx, cy = W // 2 + shake, 800
    paste_a(img, sp2, (cx - sp2.width // 2, cy - int(ink_center_y(sp) * z)), clamp(k * 1.4))
    u = ease_out((lt - 0.5) / 0.4)
    if u > 0:
        wlen = int(sp.width * 0.9 * u)
        ImageDraw.Draw(img).rounded_rectangle((W // 2 + sp.width * 0.45 - wlen, cy + 190, W // 2 + sp.width * 0.45, cy + 214), radius=12, fill=acc)
    if sc.get("sub"):
        a = ease_out((lt - 0.8) / 0.4)
        s2 = fit_sprite(sc["sub"], 78, txt, 900)
        paste_a(img, s2, ((W - s2.width) // 2, 1130 + int((1 - a) * 40)), a)

def draw_checks(img, P, lt):
    st, sc = P["st"], P["sc"]
    items = sc["items"][:5]; n = len(items)
    txt = hexrgb(st["text"])
    rowh = 200 if n <= 4 else 175
    title = sc.get("title", "")
    y0 = int(H * 0.5 - n * rowh / 2 + (60 if title else 0))
    if title:
        sp = fit_sprite(title, 74, txt, 900)
        a = ease_out(lt / 0.35)
        paste_a(img, sp, ((W - sp.width) // 2, y0 - 190 + int((1 - a) * 40)), a)
    step = (P["sec"] - 0.9) / max(n, 1)
    bx = W - 150
    for i, s in enumerate(items):
        t0 = 0.35 + i * step
        a = ease_out((lt - t0) / 0.4)
        if a <= 0:
            continue
        cy = y0 + i * rowh + rowh // 2
        pop = back_out((lt - t0) / 0.4)
        draw_icon(img, "check", bx, cy, int(112 * pop), st, p=clamp((lt - t0 - 0.1) / 0.45))
        sp = fit_sprite(s, 70, txt, 700)
        paste_a(img, sp, (bx - 90 - sp.width + int((1 - a) * 140), cy - int(ink_center_y(sp))), a)

def draw_ladder(img, P, lt):
    st, sc = P["st"], P["sc"]
    items = sc["items"][:5]; n = len(items)
    acc, txt, bg = hexrgb(st["accent"]), hexrgb(st["text"]), hexrgb(st["bg"])
    step = (P["sec"] - 1.0) / max(n, 1)
    bw, gap = 160, 18
    total = n * bw + (n - 1) * gap
    base = 1520
    active = -1
    for i in range(n):
        t0 = 0.3 + i * step
        k = back_out((lt - t0) / 0.5)
        if lt >= t0:
            active = i
        h = int((170 + i * 150) * max(0.0, min(1.15, k)))
        x1 = W // 2 + total // 2 - i * (bw + gap)
        last = i == n - 1
        hot = hexrgb("#E0262C")
        lumd = lambda c: abs(sum(c[j] * w for j, w in enumerate((0.299, 0.587, 0.114))) - sum(bg[j] * w for j, w in enumerate((0.299, 0.587, 0.114)))) / 255
        top = hot if lumd(hot) > 0.18 else txt
        col = top if last else (acc if i == active and lumd(acc) > 0.18 else (txt if i == active else mix(bg, txt, 0.22)))
        if h > 4:
            ImageDraw.Draw(img).rounded_rectangle((x1 - bw, base - h, x1, base), radius=26, fill=col)
            nsp = latin_sprite(str(i + 1), 76, bg if col in (acc, txt, top) else txt)
            paste_a(img, nsp, (x1 - bw // 2 - nsp.width // 2, base - h + 30), clamp(k))
    if active >= 0:
        t0 = 0.3 + active * step
        a = ease_out((lt - t0) / 0.35)
        sp = fit_sprite(items[active], 92, txt, 900)
        paste_a(img, sp, ((W - sp.width) // 2, 420 + int((1 - a) * 50)), a)

def draw_quote(img, P, lt):
    st, sc = P["st"], P["sc"]
    txt, bg, acc = hexrgb(st["text"]), hexrgb(st["bg"]), hexrgb(st["accent"])
    a = ease_out(lt / 0.45)
    oy = int((1 - a) * 160)
    ImageDraw.Draw(img).rounded_rectangle((60, 330 + oy, W - 60, 1330 + oy), radius=52, fill=mix(bg, txt, 0.08))
    q = latin_sprite("\u201d", 300, acc)
    paste_a(img, q, (W - 60 - 80 - q.width, 330 + oy + 10), a)
    draw_text_scene(img, P, lt)
    if sc.get("source"):
        b = ease_out((lt - 0.7) / 0.4)
        s2 = fit_sprite(sc["source"], 54, mix(bg, txt, 0.65), 800)
        paste_a(img, s2, ((W - s2.width) // 2, 1230), b)

def render_content(P, lt):
    st = P["st"]
    img = Image.new("RGB", (W, H), hexrgb(st["bg"]))
    deco(img, st, lt + P["phase"], P["phase"])
    k = P["kind"]
    {"text": draw_text_scene, "steps": draw_steps, "count": draw_count, "compare": draw_compare,
     "bars": draw_bars, "icon": draw_icon_scene, "bigword": draw_bigword, "checks": draw_checks,
     "ladder": draw_ladder, "quote": draw_quote}.get(k, draw_text_scene)(img, P, lt)
    s = 1 + 0.045 * clamp(lt / P["sec"])
    if s > 1.002:
        w2, h2 = int(W * s), int(H * s)
        img = img.resize((w2, h2), Image.BILINEAR).crop(((w2 - W) // 2, (h2 - H) // 2, (w2 - W) // 2 + W, (h2 - H) // 2 + H))
    return img

# ---------- الانتقالات ----------
def transition(prev, cur, kind, e):
    if kind == "cut" or e >= 1:
        return cur
    if kind == "slide":
        out = prev.copy()
        out.paste(cur, (-int(W * (1 - ease_io(e))), 0))
        return out
    if kind == "wipe":
        out = prev.copy()
        x = int(W * ease_io(e))
        out.paste(cur.crop((W - x, 0, W, H)), (W - x, 0))
        return out
    if kind == "zoom":
        f = 1.2 - 0.2 * ease_out(e)
        w2, h2 = int(W * f), int(H * f)
        z = cur.resize((w2, h2), Image.BILINEAR).crop(((w2 - W) // 2, (h2 - H) // 2, (w2 - W) // 2 + W, (h2 - H) // 2 + H))
        return Image.blend(prev, z, ease_out(e))
    # circle
    m = Image.new("L", (W, H), 0)
    r = int(1250 * ease_io(e))
    ImageDraw.Draw(m).ellipse((W // 2 - r, H // 2 - r, W // 2 + r, H // 2 + r), fill=255)
    return Image.composite(cur, prev, m)

AUTO_T = ["circle", "slide", "wipe", "zoom"]

TRANS_SFX = {"circle": ("pop", 0.5, 0.8), "slide": ("whoosh", 0.55, 1.0), "wipe": ("swipe", 0.55, 1.0), "zoom": ("riser", 0.4, 1.1)}

def collect_events(built):
    """يجمع أحداث الصوت من كل المشاهد بزمن مطلق، ويمنع التكرار المزعج."""
    ev = []
    for i, b in enumerate(built):
        if i > 0 and b["trans"] in TRANS_SFX:
            nm, v, pt = TRANS_SFX[b["trans"]]
            ev.append((b["start"] + 0.02, nm, v, pt))
        for t, nm, v, pt in b["ev"]:
            ev.append((b["start"] + t, nm, v, pt))
    if built:
        last = built[-1]
        ev.append((last["start"] + min(0.9, last["sec"] * 0.35), "chime", 0.5, 1.0))
    ev.sort(key=lambda e: e[0])
    out, seen = [], {}
    for t, nm, v, pt in ev:
        if nm in seen and t - seen[nm] < 0.06:
            continue
        seen[nm] = t
        out.append((t, nm, v, pt))
    return out

def mux_audio(silent, out, sfx_wav, voice=None, music=None, total=None):
    """يركّب الصوت: المؤثرات + صوتك (اختياري، المؤثرات تنخفض تحته) + موسيقى (اختياري)، ثم ضبط العلو."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", silent]
    idx = 1
    fl = []
    labels = []
    if sfx_wav:
        cmd += ["-i", sfx_wav]; sidx = idx; idx += 1
    if voice:
        cmd += ["-i", voice]; vidx = idx; idx += 1
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]; midx = idx; idx += 1
    if voice:
        fl.append(f"[{vidx}:a]aresample=44100,loudnorm=I=-16:TP=-2:LRA=9,asplit=2[vo][vsc]")
        labels.append("[vo]")
        if sfx_wav:
            fl.append(f"[{sidx}:a]volume=0.5[s0];[s0][vsc]sidechaincompress=threshold=0.04:ratio=8:attack=5:release=250[sd]")
            labels.append("[sd]")
        if music:
            fl.append(f"[{midx}:a]aresample=44100,volume=0.10[m0]")
            fl.append(f"[m0][vsc]sidechaincompress=threshold=0.03:ratio=10:attack=5:release=400[md]")
            labels.append("[md]")
    else:
        if sfx_wav:
            fl.append(f"[{sidx}:a]aresample=44100[sd]"); labels.append("[sd]")
        if music:
            fl.append(f"[{midx}:a]aresample=44100,volume=0.18[md]"); labels.append("[md]")
    if not labels:
        return False
    if len(labels) > 1:
        fl.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0,volume={len(labels)}[mx]")
    else:
        fl.append(labels[0] + "anull[mx]")
    fl.append("[mx]loudnorm=I=-14:TP=-2.5:LRA=11,apad,alimiter=limit=0.78:level=disabled[aout]")
    cmd += ["-filter_complex", ";".join(fl), "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", f"{total:.3f}", out] if total else ["-shortest", out]
    r = subprocess.run(cmd)
    return r.returncode == 0

def render(cfg, out, audio=None, music=None, mute=False):
    base = STYLES.get(cfg.get("style", "cream"), STYLES["cream"]).copy()
    for k in ("bg", "text", "accent", "chip_text"):
        if cfg.get(k):
            base[k] = cfg[k]
    def lum(h):
        r, g, b = hexrgb(h)
        return (0.299 * r + 0.587 * g + 0.114 * b) / 255
    alt_acc = base["accent"] if base["accent"].lower() != base["text"].lower() else base["bg"]
    alt = {"bg": base["text"], "text": base["bg"], "accent": alt_acc,
           "chip_text": "#F2EDE4" if lum(alt_acc) < 0.55 else "#151515"}
    scenes = cfg["scenes"]
    n = len(scenes)
    built, t0, srt = [], 0.0, []
    for i, sc in enumerate(scenes):
        st = alt if (cfg.get("alternate") and i % 2 == 1) else base
        P = prepare(sc, st)
        P["start"] = t0
        P["trans"] = sc.get("transition", "cut" if i == 0 else AUTO_T[(i - 1) % len(AUTO_T)])
        built.append(P)
        srt.append((t0, t0 + P["sec"], label_of(sc)))
        t0 += P["sec"]
    total_frames = int(round(t0 * FPS))
    silent = os.path.splitext(out)[0] + ".silent.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast", "-movflags", "+faststart", silent]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    handle = cfg.get("handle", "")
    TD = 0.45
    for f in range(total_frames):
        t = f / FPS
        si = max(i for i, b in enumerate(built) if b["start"] <= t + 1e-9)
        b = built[si]
        lt = t - b["start"]
        img = render_content(b, lt)
        if si > 0 and lt < TD and b["trans"] != "cut":
            pb = built[si - 1]
            prev = render_content(pb, pb["sec"] - 1 / FPS + lt)
            img = transition(prev, img, b["trans"], lt / TD)
        st = b["st"]
        d = ImageDraw.Draw(img)
        dw, dg = 70, 16
        tot = n * dw + (n - 1) * dg
        x = W / 2 + tot / 2
        for i in range(n):
            x -= dw
            col = hexrgb(st["accent"]) if i <= si else mix(hexrgb(st["bg"]), hexrgb(st["text"]), 0.25)
            d.rounded_rectangle((x, 150, x + dw, 160), radius=5, fill=col)
            x -= dg
        if handle and si == n - 1:
            font = load_font(58)
            tw = int(font.getlength(handle))
            d.text(((W - tw) / 2, H - 360), handle, font=font, fill=hexrgb(st["text"]))
        p.stdin.write(img.tobytes())
    p.stdin.close()
    p.wait()
    if p.returncode != 0:
        sys.exit("فشل ffmpeg")
    # غلاف 1080x1920 من أول مشهد
    cov = render_content(built[0], built[0]["sec"] * 0.92)
    cov.save(os.path.splitext(out)[0] + "-cover.png")
    # الصوت
    sfx_wav = None
    has_audio = False
    if not mute and (sfx is not None or audio or music):
        if sfx is not None:
            sfx_wav = os.path.splitext(out)[0] + ".sfx.wav"
            sfx.render_track(collect_events(built), t0, sfx_wav)
        else:
            print("تنبيه: numpy غير مثبّت، يطلع الفيديو بدون مؤثرات. ثبّت: pip install numpy")
        has_audio = mux_audio(silent, out, sfx_wav, audio, music, t0)
        if not has_audio:
            print("تنبيه: فشل تركيب الصوت، سيُحفظ الفيديو بدون صوت")
    if not has_audio:
        os.replace(silent, out)
    else:
        os.remove(silent)
    if sfx_wav and os.path.exists(sfx_wav):
        os.remove(sfx_wav)
    def ts(x):
        h, m, s = int(x // 3600), int(x % 3600 // 60), x % 60
        return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
    with open(os.path.splitext(out)[0] + ".srt", "w", encoding="utf-8") as fh:
        for i, (a, b2, tx) in enumerate(srt, 1):
            fh.write(f"{i}\n{ts(a)} --> {ts(b2)}\n{tx}\n\n")
    print(f"تم: {out}  ({t0:.1f} ثانية، {n} مشاهد، {'مع صوت' if has_audio else 'بدون صوت'})")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scenes")
    ap.add_argument("out")
    ap.add_argument("--audio", help="تسجيل صوتك (اختياري)")
    ap.add_argument("--music", help="موسيقى خلفية عندك حقوقها (اختياري)")
    ap.add_argument("--mute", action="store_true", help="بدون أي صوت")
    a = ap.parse_args()
    with open(a.scenes, encoding="utf-8") as fh:
        render(json.load(fh), a.out, a.audio, a.music, a.mute)

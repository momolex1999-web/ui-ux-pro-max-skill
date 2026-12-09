"""طقّة لايت: مؤثرات صوتية: طبقة مولَّدة بالكود + طبقة تسجيلات حقيقية (CC0) من مجلد sounds.
تحتاج numpy و ffmpeg. إذا غاب المجلد أو ffmpeg يشتغل بالمولَّد فقط. للتعطيل: TAQQA_SYNTH=1.
تُستعمل من make_video.py تلقائياً."""
import os, subprocess, wave
import numpy as np

SR = 44100
_RNG = np.random.default_rng(7)

def _t(d):
    return np.arange(int(SR * d)) / SR

def _env(n, a=0.004, r=0.3, curve=3.0):
    """غلاف صوت: هجوم سريع ثم تلاشي أسّي."""
    t = np.arange(n) / SR
    e = np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-curve * t / max(r, 1e-3))
    return e

def _lowpass_sweep(x, f0, f1):
    """مرشّح منخفض يتحرك قطعه من f0 إلى f1 (يعطي صوت الهواء المتحرك)."""
    n = len(x)
    fc = np.geomspace(f0, f1, n)
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    y = np.empty(n)
    acc = 0.0
    for i in range(n):
        acc += a[i] * (x[i] - acc)
        y[i] = acc
    return y

def _norm(x, peak=0.9):
    m = np.max(np.abs(x)) or 1.0
    return x / m * peak

def pop(f=1.0):
    d = 0.16; t = _t(d)
    freq = (900 * f) * np.exp(-t * 18) + 220 * f
    ph = 2 * np.pi * np.cumsum(freq) / SR
    x = np.sin(ph) * _env(len(t), 0.002, 0.07, 4)
    click = _RNG.standard_normal(len(t)) * np.exp(-t * 400) * 0.25
    return _norm(x + click)

def tick(f=1.0):
    d = 0.05; t = _t(d)
    x = np.sin(2 * np.pi * 2400 * f * t) * np.exp(-t * 140) * 0.6
    x += _RNG.standard_normal(len(t)) * np.exp(-t * 300) * 0.35
    return _norm(x, 0.8)

def whoosh(f=1.0, d=0.55):
    t = _t(d); n = len(t)
    noise = _RNG.standard_normal(n)
    y = _lowpass_sweep(_lowpass_sweep(noise, 300 * f, 4200 * f), 300 * f, 4200 * f)
    y = y - _lowpass_sweep(noise, 120, 700 * f)
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.6
    return _norm(y * env)

def swipe(f=1.0):
    return whoosh(f * 1.5, 0.28)

def riser(f=1.0, d=0.6):
    t = _t(d); n = len(t)
    noise = _RNG.standard_normal(n)
    y = _lowpass_sweep(_lowpass_sweep(noise, 300 * f, 6000 * f), 300 * f, 6000 * f) * 1.4
    freq = np.geomspace(180 * f, 1100 * f, n)
    y += np.sin(2 * np.pi * np.cumsum(freq) / SR) * 0.35
    env = (t / d) ** 1.7 * np.minimum(1, (d - t) / 0.03 + 0.0)
    return _norm(y * env)

def thud(f=1.0):
    d = 0.35; t = _t(d)
    freq = 150 * f * np.exp(-t * 11) + 42 * f
    x = np.sin(2 * np.pi * np.cumsum(freq) / SR) * _env(len(t), 0.002, 0.22, 5)
    x += _lowpass_sweep(_RNG.standard_normal(len(t)), 600, 200) * np.exp(-t * 60) * 0.5
    return _norm(x)

def ding(f=1.0):
    d = 1.0; t = _t(d)
    x = sum(a * np.sin(2 * np.pi * 880 * f * m * t) * np.exp(-t * k)
            for m, a, k in ((1, 1.0, 5), (2.0, 0.45, 7), (3.01, 0.25, 9), (4.2, 0.12, 12)))
    x *= np.minimum(1, t / 0.003)
    return _norm(x, 0.85)

def chime(f=1.0):
    """نغمة نجاح: نغمتان صاعدتان."""
    a = ding(f * 0.84)
    b = ding(f * 1.26)
    out = np.zeros(int(SR * 1.25))
    out[:len(a)] += a * 0.8
    off = int(SR * 0.11)
    out[off:off + len(b)] += b
    return _norm(out, 0.85)

BANK = {"pop": pop, "tick": tick, "whoosh": whoosh, "swipe": swipe, "riser": riser,
        "thud": thud, "ding": ding, "chime": chime}
_CACHE = {}

def get(name, pitch=1.0):
    key = (name, round(pitch, 3))
    if key not in _CACHE:
        _CACHE[key] = BANK[name](pitch)
    return _CACHE[key]

# تسجيلات حقيقية تُطبَّق فوق الصوت المولَّد (الاسم -> ملفات تتناوب كي لا يصير طنين)
REAL = {"pop": ["button-click", "card-deal"], "tick": ["cardboard-tap-1", "cardboard-tap-2"],
        "whoosh": ["page-flip"], "swipe": ["card-flip", "page-flip"], "thud": ["book-close"],
        "riser": ["cord-pull"]}
REAL_GAIN = {"pop": 0.7, "tick": 0.5, "whoosh": 0.55, "swipe": 0.6, "thud": 0.8, "riser": 0.4}
_HERE = os.path.dirname(os.path.abspath(__file__))
_REAL, _COUNT = {}, {}

def _load_real(name):
    if name in _REAL:
        return _REAL[name]
    arr = None
    f = os.path.join(_HERE, "sounds", name + ".flac")
    if os.path.exists(f) and not os.environ.get("TAQQA_SYNTH"):
        try:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                                 capture_output=True, check=True).stdout
            arr = np.frombuffer(raw, dtype="<f4").astype("float64")
            arr = arr / (np.max(np.abs(arr)) or 1.0) * 0.8
        except Exception:
            arr = None
    _REAL[name] = arr
    return arr

def _pitch(x, p):
    if abs(p - 1.0) < 0.01:
        return x
    idx = np.arange(0, len(x) - 1, p)
    return np.interp(idx, np.arange(len(x)), x)

def real_layer(name, pitch):
    files = REAL.get(name)
    if not files:
        return None
    k = _COUNT.get(name, 0); _COUNT[name] = k + 1
    x = _load_real(files[k % len(files)])
    if x is None:
        return None
    return _pitch(x, pitch * (0.97 + 0.06 * ((k * 7) % 5) / 4)) * REAL_GAIN.get(name, 0.5)

def render_track(events, duration, path):
    """events: [(زمن بالثواني، اسم الصوت، علو 0..1، درجة)] -> ملف WAV ستيريو."""
    n = int(SR * (duration + 1.2))
    mix = np.zeros(n)
    for t, name, vol, pitch in events:
        if name not in BANK:
            continue
        s = get(name, pitch)
        r = real_layer(name, pitch)
        if r is not None:
            s = s.copy(); m = min(len(s), len(r)) ; s[:m] += r[:m]
            if len(r) > len(s):
                s = np.concatenate([s, r[len(s):]])
        s = s * vol
        i = int(max(0, t) * SR)
        j = min(n, i + len(s))
        if i < n:
            mix[i:j] += s[:j - i]
    mix = np.tanh(mix * 0.9) / np.tanh(0.9)          # حدّ ناعم يمنع التقطيع
    mix = np.clip(mix, -0.98, 0.98)
    st = np.stack([mix, mix], axis=1)
    pcm = (st * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path

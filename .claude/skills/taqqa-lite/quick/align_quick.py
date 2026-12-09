#!/usr/bin/env python3
"""يزامن مشاهد scenes.json مع تسجيل صوتك: يطلّع أزمنة الكلمات من التسجيل ويضبط `sec` لكل مشهد.
الاستخدام:  python3 align_quick.py voice.mp3 scenes.json [--model base]
التثبيت (مرة وحدة، بعد إذن المستخدم):  pip install faster-whisper numpy
أول تشغيل ينزّل نموذج الكلام (base حوالي ١٤٠ ميقا، small حوالي ٤٦٠ ميقا).
التسجيل يُعالَج على جهازك ولا يُرفع لأي مكان."""
import json, sys, os, subprocess, tempfile, wave, argparse

def words_of(sc):
    k = sc.get("kind", "text")
    if k in ("text", "quote", "bigword"):
        return len(sc.get("text", "").split()) + len(sc.get("sub", "").split())
    if k in ("steps", "checks", "ladder"):
        return len(sc.get("title", "").split()) + sum(len(x.split()) for x in sc["items"])
    if k == "count":
        return 1 + len(sc.get("label", "").split())
    if k == "compare":
        return len(sc["before"].split()) + len(sc["after"].split())
    if k == "bars":
        return sum(len(a.split()) for a, _ in sc["items"])
    if k == "icon":
        return max(1, len(sc.get("text", "").split()))
    return 1

def norm(w):
    import re
    w = re.sub(r"[\u064B-\u0652\u0640]", "", w.strip())
    w = w.strip("؟،,.:;!?«»\"'()-").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return w

def script_words(sc):
    k = sc.get("kind", "text")
    parts = []
    if k in ("text", "quote", "bigword"):
        parts = [sc.get("text", ""), sc.get("sub", "")]
    elif k in ("steps", "checks", "ladder"):
        parts = [sc.get("title", "")] + list(sc["items"])
    elif k == "count":
        parts = [sc.get("label", "")]
    elif k == "compare":
        parts = [sc["before"], sc["after"]]
    elif k == "icon":
        parts = [sc.get("text", "")]
    return [norm(w) for p in parts for w in p.split()]

def match_ratio(script, heard):
    import difflib
    if not script or not heard:
        return 0.0
    return difflib.SequenceMatcher(None, script, heard, autojunk=False).ratio()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("voice"); ap.add_argument("scenes")
    ap.add_argument("--model", default="base")
    ap.add_argument("--tail", type=float, default=0.8, help="ثواني تُضاف بعد آخر كلمة")
    a = ap.parse_args()
    import numpy as np
    from faster_whisper import WhisperModel
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a.voice, "-ar", "16000", "-ac", "1", tmp], check=True)
    w = wave.open(tmp)
    audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype("float32") / 32768
    dur = len(audio) / 16000
    os.remove(tmp)
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(audio, language="ar", word_timestamps=True, vad_filter=True)
    allw = [wd for s in segs for wd in (s.words or [])]
    rec = [(wd.start, wd.end) for wd in allw]
    heard = [norm(wd.word) for wd in allw]
    if len(rec) < 3:
        sys.exit("ما قدرت أسمع كلمات واضحة بالتسجيل. جرّب تسجيل أوضح أو نموذج أكبر: --model small")
    cfg = json.load(open(a.scenes, encoding="utf-8"))
    scs = cfg["scenes"]
    counts = [words_of(s) for s in scs]
    total = sum(counts)
    starts, cum = [], 0
    for c in counts:
        idx = min(len(rec) - 1, int(round(cum * len(rec) / total)))
        starts.append(rec[idx][0] if cum else 0.0)
        cum += c
    ends = starts[1:] + [rec[-1][1] + a.tail]
    for s, st, en in zip(scs, starts, ends):
        s["sec"] = round(max(1.6, en - st), 1)
    # لا مشهد أطول من ٦٫٥ ولا أقصر من ٢ ثانية: نوزّع الفرق على الجيران
    for _ in range(3):
        for i, s in enumerate(scs):
            if s["sec"] > 6.5 and i + 1 < len(scs):
                ex = s["sec"] - 6.5; s["sec"] = 6.5; scs[i + 1]["sec"] = round(scs[i + 1]["sec"] + ex, 1)
        for i, s in enumerate(scs):
            if s["sec"] < 2.0:
                j = max(range(len(scs)), key=lambda q: scs[q]["sec"])
                need = round(2.0 - s["sec"], 1)
                if scs[j]["sec"] - need >= 2.0:
                    scs[j]["sec"] = round(scs[j]["sec"] - need, 1); s["sec"] = 2.0
    ratio = match_ratio([w for sc in scs for w in script_words(sc)], heard)
    json.dump(cfg, open(a.scenes, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"تم ضبط {len(scs)} مشاهد على تسجيل مدته {dur:.1f} ثانية (مجموع المشاهد {sum(s['sec'] for s in scs):.1f}).")
    if ratio < 0.4:
        print(f"⚠ تحذير: كلام التسجيل ما يشبه السكربت (تطابق {ratio:.0%}). على الأغلب سجّلت كلام غير المكتوب، فالأزمنة تقريبية جداً. اقرأ السكربت كما هو وأعد التسجيل، أو عدّل السكربت على كلامك.")
    else:
        print(f"تطابق الكلام مع السكربت: {ratio:.0%}")
    print("ملاحظة: المزامنة تقريبية. إذا قرأت السكربت كما هو تطلع قريبة جداً.")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""فحص سريع للفيديو الناتج: المقاس والمدة والصوت والعلو، وتنبيهات.
الاستخدام:  python3 check_video.py video.mp4 [scenes.json]"""
import json, subprocess, sys, re

def run(c):
    return subprocess.run(c, capture_output=True, text=True)

def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    v = sys.argv[1]
    warn = []
    pr = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", v])
    info = json.loads(pr.stdout)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"]
    au = [s for s in info["streams"] if s["codec_type"] == "audio"]
    dur = float(info["format"]["duration"])
    print(f"المقاس: {vs[0]['width']}x{vs[0]['height']}   المدة: {dur:.1f} ثانية")
    if (vs[0]["width"], vs[0]["height"]) != (1080, 1920):
        warn.append("المقاس مو ١٠٨٠×١٩٢٠")
    if dur > 60:
        warn.append("المدة أكثر من ٦٠ ثانية: الريلز الأقصر غالباً أحسن")
    if not au:
        warn.append("الفيديو بدون صوت")
    else:
        r = run(["ffmpeg", "-nostats", "-i", v, "-af", "ebur128=peak=true", "-f", "null", "-"])
        txt = r.stderr
        i = re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)
        p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", txt)
        if i:
            li = float(i[-1]); print(f"العلو: {li:.1f} LUFS (المطلوب قرب -14)")
            if not -17 <= li <= -12:
                warn.append("علو الصوت بعيد عن -14")
        if p:
            pk = float(p[-1]); print(f"الذروة: {pk:.1f} dBFS")
            if pk > -0.9:
                warn.append("الذروة عالية، ممكن يتقطّع الصوت")
    if len(sys.argv) > 2:
        sc = json.load(open(sys.argv[2], encoding="utf-8"))["scenes"]
        kinds = [s.get("kind", "text") for s in sc]
        print(f"المشاهد: {len(sc)}   الأنواع: {', '.join(sorted(set(kinds)))}")
        if len(set(kinds)) < 3:
            warn.append("أنواع المشاهد أقل من ٣: نوّع أكثر")
        if kinds.count("text") > len(kinds) * 0.5:
            warn.append("أكثر من نصف المشاهد نص: بدّل بعضها بخطوات أو عدّاد أو قبل/بعد")
        long = [i + 1 for i, s in enumerate(sc) if float(s.get("sec", 3)) > 6.5]
        if long:
            warn.append(f"مشاهد طويلة (أكثر من ٦٫٥ ثانية): {long}")
        avg = sum(float(s.get("sec", 3)) for s in sc) / len(sc)
        print(f"متوسط طول المشهد: {avg:.1f} ثانية")
        if sc[0].get("kind", "text") not in ("text", "bigword") or float(sc[0].get("sec", 3)) > 4.2:
            warn.append("الهوك لازم يكون أول مشهد، قصير (٤ ثواني أو أقل)")
        if kinds[-1] not in ("text", "bigword"):
            warn.append("آخر مشهد لازم يكون نص الدعوة")
    print("\n" + ("✔ ما فيه تنبيهات" if not warn else "تنبيهات:\n- " + "\n- ".join(warn)))

if __name__ == "__main__":
    main()

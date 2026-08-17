#!/usr/bin/env python3
"""Render faceless vocab videos from a day page's vocab table + existing MP3s.

Zero-marginal-cost pipeline: Pillow draws brand slides, ffmpeg stitches them
with the course's existing Google-TTS clips (same filename slug as the page JS).

Usage (from repo root):
  python3 tools/make_video.py day02.html --profile short --limit 10 \
      --title "10 Bulgarian Greetings" --out videos/greetings-short.mp4
  python3 tools/make_video.py day02.html --profile wide \
      --title "Day 2: Greetings & Politeness" --out videos/day02-wide.mp4

Options:
  --profile short|wide   9:16 1080x1920 (Shorts) or 16:9 1280x720
  --limit N              use at most N vocab items (Shorts: 8-12 keeps it <60s)
  --select REGEX         only rows whose English or Bulgarian matches
  --skip REGEX           drop rows whose English or Bulgarian matches
  --kicker TEXT          small label above the title (default: BG60DAY)
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAVY = (26, 31, 78)
NAVY2 = (30, 40, 96)
GOLD = (240, 193, 75)
WHITE = (255, 255, 255)
MUTED = (201, 205, 237)
FLAG = [(255, 255, 255), (0, 150, 110), (214, 38, 18)]

SERIF_B = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def slug(text):
    # Mirror of the page JS makeFilename() (day01.html): strip non-letter/number/_/space,
    # spaces -> _, lowercase, 30 chars.
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat.startswith("L") or cat.startswith("N") or ch in ("_", " ") or cat == "Zs":
            out.append(ch)
    s = re.sub(r"\s+", "_", "".join(out)).lower()[:30]
    return s + ".mp3"


def extract_rows(day_file):
    src = open(os.path.join(ROOT, day_file), encoding="utf-8", newline="").read()
    rows = re.findall(r'<tr><td lang="bg">([^<]+)</td><td>([^<]*)</td><td>([^<]*)</td>', src)
    day = os.path.basename(day_file).split(".")[0]
    out = []
    for bg, rom, en in rows:
        bg, rom, en = bg.strip(), rom.strip(), re.sub(r"&[a-z]+;", " ", en).strip()
        mp3 = os.path.join(ROOT, "audio", day, slug(bg))
        if os.path.exists(mp3):
            out.append({"bg": bg, "rom": rom, "en": en, "mp3": mp3})
    return out


def fit_font(draw, text, path, max_size, max_width):
    size = max_size
    while size > 24:
        font = ImageFont.truetype(path, size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 4
    return ImageFont.truetype(path, size)


def gradient(w, h):
    img = Image.new("RGB", (w, h))
    for y in range(h):
        t = y / h
        img.paste(tuple(int(a + (b - a) * t) for a, b in zip(NAVY, NAVY2)), (0, y, w, y + 1))
    return img


def base_slide(w, h, kicker):
    img = gradient(w, h)
    d = ImageDraw.Draw(img)
    stripe = max(8, h // 120)
    for i, c in enumerate(FLAG):
        d.rectangle([0, h - stripe * (3 - i), w, h - stripe * (2 - i)], fill=c)
    kf = ImageFont.truetype(SANS_B, max(24, h // 45))
    d.text((w / 2, h * 0.06), kicker, font=kf, fill=GOLD, anchor="mm")
    bf = ImageFont.truetype(SANS_B, max(22, h // 55))
    d.text((w / 2, h - stripe * 3 - h // 30), "bg60day.com", font=bf, fill=GOLD, anchor="mm")
    return img, d


def word_slide(w, h, kicker, item, idx, total, out_path):
    img, d = base_slide(w, h, kicker)
    cy = h * (0.42 if h > w else 0.45)
    f_bg = fit_font(d, item["bg"], SERIF_B, int(h * 0.11), w * 0.88)
    d.text((w / 2, cy), item["bg"], font=f_bg, fill=WHITE, anchor="mm")
    f_rom = fit_font(d, item["rom"], SANS, int(h * 0.045), w * 0.85)
    d.text((w / 2, cy + h * 0.10), item["rom"], font=f_rom, fill=GOLD, anchor="mm")
    f_en = fit_font(d, item["en"], SANS_B, int(h * 0.04), w * 0.85)
    d.text((w / 2, cy + h * 0.17), item["en"], font=f_en, fill=MUTED, anchor="mm")
    f_n = ImageFont.truetype(SANS, max(20, h // 60))
    d.text((w / 2, h * 0.13), f"{idx} / {total}", font=f_n, fill=MUTED, anchor="mm")
    img.save(out_path)


def text_slide(w, h, kicker, lines, out_path):
    img, d = base_slide(w, h, kicker)
    cy = h * 0.42
    for i, (text, style) in enumerate(lines):
        if style == "big":
            f = fit_font(d, text, SERIF_B, int(h * 0.075), w * 0.88)
            fill = WHITE
        else:
            f = fit_font(d, text, SANS, int(h * 0.038), w * 0.85)
            fill = MUTED
        d.text((w / 2, cy + i * h * 0.09), text, font=f, fill=fill, anchor="mm")
    img.save(out_path)


def dur(mp3):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", mp3]).strip())


def seg(img, mp3, seconds, out_mp4):
    # mp4 intermediates: this static ffmpeg build segfaults demuxing its own mpegts
    cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", img]
    if mp3:
        cmd += ["-i", mp3]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += ["-t", f"{seconds:.2f}", "-r", "30",
            "-af", "apad", "-ar", "44100", "-ac", "2",
            "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k",
            "-video_track_timescale", "15360",
            out_mp4]
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day_file")
    ap.add_argument("--profile", choices=["short", "wide"], default="short")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--select", default="")
    ap.add_argument("--skip", default="")
    ap.add_argument("--title", required=True)
    ap.add_argument("--kicker", default="BG60DAY")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    w, h = (1080, 1920) if a.profile == "short" else (1280, 720)
    rows = extract_rows(a.day_file)
    if a.select:
        rx = re.compile(a.select, re.I)
        rows = [r for r in rows if rx.search(r["en"]) or rx.search(r["bg"])]
    if a.skip:
        rx = re.compile(a.skip, re.I)
        rows = [r for r in rows if not (rx.search(r["en"]) or rx.search(r["bg"]))]
    if a.limit:
        rows = rows[:a.limit]
    if not rows:
        sys.exit("no vocab rows with audio matched")
    print(f"{len(rows)} items, profile {a.profile} ({w}x{h})")

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        # intro
        intro = os.path.join(tmp, "intro.png")
        text_slide(w, h, a.kicker, [(a.title, "big"), ("Listen and repeat", "sub")], intro)
        ts = os.path.join(tmp, "seg000.mp4")
        seg(intro, None, 2.2, ts)
        parts.append(ts)
        for i, item in enumerate(rows, 1):
            png = os.path.join(tmp, f"w{i:03d}.png")
            word_slide(w, h, a.kicker, item, i, len(rows), png)
            ts = os.path.join(tmp, f"seg{i:03d}.mp4")
            seg(png, item["mp3"], dur(item["mp3"]) + 0.7, ts)
            parts.append(ts)
            print(" ", item["bg"], "-", item["en"])
        outro = os.path.join(tmp, "outro.png")
        text_slide(w, h, a.kicker, [("Learn Bulgarian free", "big"),
                                    ("60 daily lessons - audio - quizzes", "sub"),
                                    ("bg60day.com", "sub")], outro)
        ts = os.path.join(tmp, "seg999.mp4")
        seg(outro, None, 3.0, ts)
        parts.append(ts)

        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w") as f:
            for p in parts:
                f.write(f"file '{p}'\n")
        # Render on the native filesystem first: mp4 faststart rewriting can
        # crash the static ffmpeg build on the Windows (drvfs) mount.
        tmp_out = os.path.join(tmp, "out.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", tmp_out], check=True)
        import shutil
        shutil.copyfile(tmp_out, a.out)
    total = dur(a.out)
    print(f"WROTE {a.out} ({total:.1f}s)")


if __name__ == "__main__":
    main()

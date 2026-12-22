"""Render the ArchGuard AI demo video (Tur 7): English synthetic voice, English and Turkish captions.

    python tools/demo_video/render.py --voice-dir VOICE --screenshots SHOTS --out OUT

Everything on screen comes from a real run: the storefront demo (tools/storefront_demo.py) is built and checked, its
diff, console output, report, dashboard and impact map are filmed as they are; the phone screens are the Android
viewer's Robolectric screenshots (CI artifact android-screenshots). narration.json holds what the voice says and the
two caption languages.

Needs: Python packages kokoro-onnx and soundfile (voice), playwright with Chromium (frames), ffmpeg. The voice model
(kokoro-v1.0.int8.onnx, voices-v1.0.bin, Apache-2.0) is downloaded by hand into --voice-dir; the script does not
download anything. Outputs in OUT: archguard-demo.mp4 (H.264, AAC, two caption tracks), captions .vtt/.srt in English
and Turkish, and the timeline used.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
FPS = 30
LEAD, GAP, TAIL = 0.8, 0.55, 1.1
SIZE = (1920, 1080)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True)


def voice(narration, folder, model_dir):
    """One WAV per line (cached by text); returns {name: seconds}."""
    import soundfile
    folder.mkdir(parents=True, exist_ok=True)
    engine = None
    lengths = {}
    for scene in narration["scenes"]:
        for i, line in enumerate(scene["lines"]):
            name = f"{scene['id']}-{i}"
            wav, said = folder / f"{name}.wav", folder / f"{name}.txt"
            if not (wav.is_file() and said.is_file() and said.read_text(encoding="utf-8") == line["say"]):
                if engine is None:
                    from kokoro_onnx import Kokoro
                    engine = Kokoro(str(model_dir / "kokoro-v1.0.int8.onnx"), str(model_dir / "voices-v1.0.bin"))
                audio, rate = engine.create(line["say"], voice=narration["voice"], speed=0.95, lang="en-us")
                soundfile.write(wav, audio, rate)
                said.write_text(line["say"], encoding="utf-8")
            info = soundfile.info(wav)
            lengths[name] = info.frames / info.samplerate
    return lengths


def timeline(narration, lengths):
    scenes, clock = [], 0.0
    for scene in narration["scenes"]:
        cues, t = [], LEAD
        for i, line in enumerate(scene["lines"]):
            length = lengths[f"{scene['id']}-{i}"]
            cues.append({"start": t, "end": t + length, "en": line["en"], "tr": line["tr"], "wav": f"{scene['id']}-{i}"})
            t += length + GAP
        duration = t - GAP + TAIL + (1.6 if scene["id"] == "end" else 0)
        duration = round(duration * FPS) / FPS
        scenes.append({"id": scene["id"], "start": clock, "duration": duration, "cues": cues})
        clock += duration
    return scenes


def storefront():
    """Build and check the storefront demo; returns (diff lines, console lines, report, report folder)."""
    import storefront_demo
    work = Path(tempfile.mkdtemp(prefix="archguard-video-"))
    repo = storefront_demo.prepare(work / "storefront")
    env = dict(os.environ, ARCHGUARD_LANG="en", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    console = subprocess.run([sys.executable, str(ROOT / "archguard_cli.py"), "scan", ".", "--base", "main"], cwd=repo,
                             env=env, capture_output=True, text=True, encoding="utf-8").stdout
    diff = subprocess.run(["git", "diff", "main", "-U1", "--", "contracts/asyncapi.yaml"], cwd=repo, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout
    report = json.loads((repo / "archguard-report" / "report.json").read_text(encoding="utf-8"))
    return diff, console, report, repo / "archguard-report"


def diff_lines(diff):
    hunks = []
    for raw in diff.splitlines():
        if raw.startswith(("diff ", "index ", "--- ", "+++ ")):
            continue
        if raw.startswith("@@"):
            hunks.append([])
            continue
        kind = "add" if raw.startswith("+") else "del" if raw.startswith("-") else ""
        hunks[-1].append({"k": kind, "t": raw})
    # The version bump says nothing about compatibility: leave a hunk out when it is all that changed there.
    lines = []
    for hunk in hunks:
        if all("version:" in l["t"] for l in hunk if l["k"]):
            continue
        lines += [{"k": "hunk", "t": "⋯"}] + hunk
    marks = []
    for words in (("totalAmount", "type: number", "type: string", "pattern", "minimum", "Decimal amount"),
                  ("enum:",), ("required: [country",)):
        group = [i for i, l in enumerate(lines) if l["k"] in ("add", "del") and any(w in l["t"] for w in words)]
        marks.append(group)
    return lines, marks


def console_lines(text):
    keep, started = [], False
    for line in text.splitlines():
        if line.startswith("Running:"):
            started = True
        if not started or line.startswith(("New ", "Dependencies ", "Shared ")):
            continue
        if line.startswith("Reports:"):
            line = "Reports: archguard-report (report.json, report.sarif, impact-map.html, dashboard.html)"
        e = html.escape(line)
        if " | " in line and not line.startswith(" "):
            parts = e.split(" | ")
            if len(parts) == 3:
                e = f'<span class="k">{parts[0]}</span> | <span class="m">{parts[1]}</span> | <span class="f">{parts[2]}</span>'
        elif line.startswith("  ") and " | " in line:
            s, place, what = e.strip().split(" | ", 2)
            e = f'  <span class="c">{s}</span> | <span class="e">{place}</span> | {what}'
        elif line.startswith(("Running", "Reports")):
            e = f'<span class="m">{e}</span>'
        keep.append({"h": e})
    return keep


def findings(report):
    order = {"totalAmount": 0, "currency": 1, "shippingAddress.postalCode": 2}
    labels = {"type-changed": "Type changed", "enum-narrowed": "Allowed values narrowed",
              "optional": "Required field became optional"}
    out = []
    for f in sorted(report["findings"], key=lambda f: order.get(f["field"], 9)):
        out.append({"cue": order.get(f["field"], 0), "field": f["field"], "label": labels.get(f["change"], f["change"]),
                    "rule": f["rule"], "detail": f.get("detail", ""), "breaks": f.get("breaks", []),
                    "fix": f.get("repair", {}).get("manual", ""),
                    "consumers": [{"service": c["service"], "place": f"{c['file']}:{c['line']}"} for c in f["consumers"]]})
    return out


def shoot_reports(folder, target):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=2, locale="en-GB")
        page.goto((folder / "dashboard.html").as_uri())
        page.wait_for_timeout(1200)
        page.screenshot(path=target / "dash.png", full_page=True)
        page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=2, locale="en-GB")
        page.goto((folder / "impact-map.html").as_uri())
        page.wait_for_timeout(1200)
        for select in page.query_selector_all("select"):
            for i, option in enumerate(select.query_selector_all("option")):
                if "totalAmount" in option.inner_text():
                    select.select_option(index=i)
        page.wait_for_timeout(800)
        page.screenshot(path=target / "impact.png", full_page=True)
        browser.close()


PHONES = [("en-light-2-report", "English · light", 0), ("en-dark-3-findings", "English · dark", 0),
          ("tr-light-4-teams", "Türkçe · açık", 1), ("en-large-text-3-findings", "1.5× text", 1)]


def stamp(seconds):
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def chunks(text, limit=80):
    """Split a sentence into caption-sized parts (two lines of about 40 characters), at clause ends if possible."""
    parts, rest = [], text
    while len(rest) > limit:
        count = -(-len(rest) // limit)
        target = len(rest) / count
        marks = [i + 1 for i in range(len(rest)) if rest[i:i + 2] in (". ", ", ", ": ", "; ")
                 and target * 0.55 <= i + 1 <= limit]
        spaces = [i for i, ch in enumerate(rest[:limit + 1]) if ch == " "]
        cut = min(marks or spaces, key=lambda i: abs(i - target))
        parts.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    return parts + [rest]


def wrap(text, width=42):
    """Two balanced lines when the text does not fit on one."""
    if len(text) <= width:
        return text
    mid = len(text) // 2
    cut = min((i for i, ch in enumerate(text) if ch == " "), key=lambda i: abs(i - mid))
    return text[:cut] + "\n" + text[cut + 1:]


def captions(scenes, lang, out):
    cues = []
    for s in scenes:
        for c in s["cues"]:
            a, b = s["start"] + c["start"], s["start"] + c["end"] + 0.25
            parts = chunks(c[lang])
            total = sum(len(p) for p in parts)
            for p in parts:
                end = a + (b - a) * len(p) / total
                cues.append((a, end, wrap(p)))
                a = end
    vtt, srt = ["WEBVTT", ""], []
    for n, (a, b, text) in enumerate(cues, 1):
        vtt += [f"{stamp(a)} --> {stamp(b)}", text, ""]
        srt += [str(n), f"{stamp(a).replace('.', ',')} --> {stamp(b).replace('.', ',')}", text, ""]
    (out / f"archguard-demo.{lang}.vtt").write_text("\n".join(vtt), encoding="utf-8")
    (out / f"archguard-demo.{lang}.srt").write_text("\n".join(srt), encoding="utf-8")


def soundtrack(scenes, voice_dir, total, target):
    import numpy as np
    import soundfile
    rate = soundfile.info(voice_dir / f"{scenes[0]['cues'][0]['wav']}.wav").samplerate
    track = np.zeros(int((total + 1) * rate), dtype=np.float32)
    for s in scenes:
        for c in s["cues"]:
            audio, _ = soundfile.read(voice_dir / f"{c['wav']}.wav", dtype="float32")
            at = int((s["start"] + c["start"]) * rate)
            track[at:at + len(audio)] += audio
    peak = float(np.abs(track).max()) or 1.0
    track *= 0.89 / peak  # about -1 dBFS peak
    soundfile.write(target, track[: int(total * rate)], rate)


def render(scenes, stage, target, only=None):
    from playwright.sync_api import sync_playwright
    files = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
        page.goto(stage.as_uri())
        page.evaluate("window.ready")
        page.wait_for_timeout(500)
        for s in scenes:
            part = target / f"scene-{s['id']}.mp4"
            files.append(part)
            if only and s["id"] not in only and part.is_file():
                continue
            temporary = target / f"scene-{s['id']}.partial.mp4"
            encoder = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe",
                                        "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264",
                                        "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
                                        str(temporary)], stdin=subprocess.PIPE)
            cues = [c["start"] for c in s["cues"]]
            for frame in range(round(s["duration"] * FPS)):
                page.evaluate("([id,t,c,d]) => show(id,t,c,d)", [s["id"], frame / FPS, cues, s["duration"]])
                encoder.stdin.write(page.screenshot(type="jpeg", quality=92))
            encoder.stdin.close()
            if encoder.wait() != 0:
                raise SystemExit(f"ffmpeg failed on scene {s['id']}")
            temporary.replace(part)
            print(f"scene {s['id']}: {s['duration']:.2f} s", flush=True)
        browser.close()
    return files


def preview(scenes, stage, target):
    """Stills at the busiest moments of each scene, to look at before a full render."""
    from playwright.sync_api import sync_playwright
    target.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
        page.goto(stage.as_uri())
        page.evaluate("window.ready")
        for s in scenes:
            cues = [c["start"] for c in s["cues"]]
            for k, t in enumerate(sorted({min(s["duration"] - 0.5, c["end"]) for c in s["cues"]})):
                page.evaluate("([id,t,c,d]) => show(id,t,c,d)", [s["id"], t, cues, s["duration"]])
                page.screenshot(path=target / f"{s['id']}-{k}.png")
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--voice-dir", type=Path, required=True, help="kokoro model files")
    parser.add_argument("--screenshots", type=Path, required=True, help="Android screenshots (android-screenshots)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, help="folder with jetbrains-mono-latin-{400,700}-normal.woff2 (optional)")
    parser.add_argument("--only", nargs="*", help="re-render only these scenes")
    parser.add_argument("--preview", action="store_true", help="save stills of every scene instead of the video")
    args = parser.parse_args()
    out = args.out.resolve()
    work = out / "work"
    (work / "shots").mkdir(parents=True, exist_ok=True)
    narration = json.loads((HERE / "narration.json").read_text(encoding="utf-8"))
    lengths = voice(narration, work / "voice", args.voice_dir)
    scenes = timeline(narration, lengths)
    total = sum(s["duration"] for s in scenes)

    diff, console, report, reports = storefront()
    lines, marks = diff_lines(diff)
    shoot_reports(reports, work / "shots")
    phones = []
    for i, (name, caption, cue) in enumerate(PHONES):
        shutil.copy(args.screenshots / f"{name}.png", work / "shots" / f"{name}.png")
        phones.append({"src": f"shots/{name}.png", "cap": caption, "cue": cue, "x": 240 + i * 380, "y": 300})
    data = {"diff": lines, "diffMarks": marks, "scan": console_lines(console), "findings": findings(report),
            "phones": phones}
    fonts = work / "fonts"
    fonts.mkdir(exist_ok=True)
    for font in (args.fonts.glob("*.woff2") if args.fonts else []):
        shutil.copy(font, fonts / font.name)
    stage = work / "stage.html"
    stage.write_text((HERE / "stage.html").read_text(encoding="utf-8")
                     .replace("/*DATA*/{}", json.dumps(data, ensure_ascii=False)), encoding="utf-8")

    if args.preview:
        return preview(scenes, stage, out / "preview")
    parts = render(scenes, stage, work, set(args.only or []))
    listing = work / "scenes.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", work / "video.mp4")
    soundtrack(scenes, work / "voice", total, work / "voice.wav")
    for lang in ("en", "tr"):
        captions(scenes, lang, out)
    final = out / "archguard-demo.partial.mp4"
    ffmpeg("-i", work / "video.mp4", "-i", work / "voice.wav", "-i", out / "archguard-demo.en.srt",
           "-i", out / "archguard-demo.tr.srt", "-map", "0:v", "-map", "1:a", "-map", "2:s", "-map", "3:s",
           "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "160k",
           "-c:s", "mov_text",
           "-metadata:s:a:0", "language=eng", "-metadata:s:s:0", "language=eng", "-metadata:s:s:0", "title=English",
           "-metadata:s:s:1", "language=tur", "-metadata:s:s:1", "title=Türkçe",
           "-metadata", "title=ArchGuard AI · demo", "-metadata", "comment=Synthetic English voice (Kokoro TTS)",
           "-movflags", "+faststart", "-shortest", final)
    final.replace(out / "archguard-demo.mp4")
    (out / "timeline.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{out / 'archguard-demo.mp4'} · {total:.1f} s")


if __name__ == "__main__":
    main()

r"""Film the Andaaz Se demo video end to end.

Drives the real app (server must be running on :8000) in headless Chromium,
films it, then cuts the take into shots, speeds up the agent wait, adds the
code shot, captions and end card, and mixes in the voiceover from make_voices.py.

Run:  .\.venv\Scripts\python voiceover\make_video.py
Out:  voiceover\andaaz-se-demo.mp4
Needs: pip install playwright; python -m playwright install chromium; ffmpeg on PATH;
       the WAVs from make_voices.py.
"""
import html
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
VO = ROOT / "voiceover"
BUILD = VO / "build"
OUT = VO / "andaaz-se-demo.mp4"
URL = "http://localhost:8000/"
W, H = 1280, 720
GAP = 0.45  # silence between voice pieces

# Each shot: the audio pieces in order (file stem or seconds of silence).
SHOTS = {
    "s1": [0.6, "narrator_shot1a", GAP, "dadi_intro", GAP, "narrator_shot1b", 0.3],
    "s2": [0.2, "narrator_shot2", 0.3],
    "s3": [0.2, "narrator_shot3", GAP, "dadi_shot3_mic", 0.4],
    "s4": [0.2, "narrator_shot4", 0.3],
    "s5": [0.2, "narrator_shot5", 0.2],
    "s6": [0.2, "narrator_shot6", 0.3],
    "s7": [0.2, "narrator_shot7", 0.4],
    "s8": [0.3, "narrator_shot8", 0.4],
    "s9": [0.2, "narrator_shot9", 1.0],
    "end": [4.0],
}
DADI_MIC_TEXT = "कढ़ाई में थोड़ा सा घी डालना, और गाजर को भूनते रहना, जब तक चमकदार ना दिखने लगे।"

CURSOR_JS = r"""
window.addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M4 2 L4 19 L8.5 14.8 L11.6 21.5 L14.3 20.3 L11.3 13.7 L17.5 13.7 Z" fill="#1d1a16" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  Object.assign(c.style, {position:'fixed', left:'0', top:'0', zIndex:'2147483647',
    pointerEvents:'none', transform:'translate(-60px,-60px)', transition:'scale .12s'});
  document.body.appendChild(c);
  addEventListener('mousemove', e => { c.style.transform = `translate(${e.clientX-4}px,${e.clientY-2}px)`; }, true);
  addEventListener('mousedown', () => { c.style.scale = '0.8'; }, true);
  addEventListener('mouseup', () => { c.style.scale = '1'; }, true);
});
"""


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


# ---------- 1. Audio per shot ----------

def build_audio():
    info = {}
    for shot, pieces in SHOTS.items():
        args, labels, t, offsets = ["ffmpeg", "-y", "-loglevel", "error"], [], 0.0, {}
        for i, p in enumerate(pieces):
            if isinstance(p, (int, float)):
                args += ["-f", "lavfi", "-t", str(p), "-i", "anullsrc=r=48000:cl=stereo"]
                t += p
            else:
                f = VO / f"{p}.wav"
                args += ["-i", str(f)]
                d = duration(f)
                offsets[p] = (t, t + d)
                t += d
            labels.append(f"[{i}:a]")
        out = BUILD / f"{shot}.wav"
        args += ["-filter_complex", "".join(labels) + f"concat=n={len(pieces)}:v=0:a=1[a]",
                 "-map", "[a]", "-ar", "48000", "-ac", "2", str(out)]
        run(args)
        info[shot] = {"dur": duration(out), "pieces": offsets}
    return info


# ---------- 2. Film the app ----------

class Take:
    def __init__(self, page):
        self.page, self.t0, self.marks = page, time.monotonic(), {}

    def now(self):
        return time.monotonic() - self.t0

    def start(self, shot):
        self.marks[shot] = [self.now(), None]
        self._s = time.monotonic()

    def at(self, sec):
        """Wait until `sec` seconds into the current shot."""
        left = self._s + sec - time.monotonic()
        if left > 0:
            time.sleep(left)

    def end(self, shot):
        self.marks[shot][1] = self.now()

    def glide(self, selector, dx=0.5, dy=0.5, scroll=True):
        loc = self.page.locator(selector).first
        if scroll:
            loc.evaluate("e => e.scrollIntoView({behavior:'smooth', block:'center'})")
            time.sleep(1.0)
        b = loc.bounding_box()
        self.page.mouse.move(b["x"] + b["width"] * dx, b["y"] + b["height"] * dy, steps=40)

    def scroll_to(self, y):
        self.page.evaluate(f"window.scrollTo({{top:{y}, behavior:'smooth'}})")


def film_app(info):
    d = {k: v["dur"] for k, v in info.items()}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H},
                                  record_video_dir=str(BUILD / "raw"),
                                  record_video_size={"width": W, "height": H})
        ctx.add_init_script(CURSOR_JS)
        page = ctx.new_page()
        take = Take(page)
        page.goto(URL)
        page.wait_for_function("document.getElementById('status').textContent.startsWith('Ready')",
                               timeout=180_000)
        page.mouse.move(W * 0.62, H * 0.32)
        time.sleep(1.5)

        # Shot 1: the page, the title.
        take.start("s1")
        page.mouse.move(W * 0.45, 95, steps=60)
        take.at(d["s1"] * 0.45)
        take.scroll_to(60)
        take.at(d["s1"] * 0.8)
        take.scroll_to(0)
        take.at(d["s1"])
        take.end("s1")

        # Shot 2: hover the mic.
        take.start("s2")
        take.at(1.0)
        take.glide("#mic", scroll=False)
        take.at(d["s2"])
        take.end("s2")

        # Shot 3: her words arrive in the box while she speaks.
        take.start("s3")
        mic_start, mic_end = info["s3"]["pieces"]["dadi_shot3_mic"]
        take.at(2.0)
        take.glide("#transcript", 0.3, 0.3)
        page.locator("#transcript").click()
        take.at(mic_start + 0.5)
        page.keyboard.type(DADI_MIC_TEXT, delay=int((mic_end - mic_start - 1.2) * 1000 / len(DADI_MIC_TEXT)))
        take.at(d["s3"])
        take.end("s3")

        # Shot 4: load the full sample.
        take.start("s4")
        take.glide("#sample")
        take.at(1.6)
        page.locator("#sample").click()
        take.at(3.5)
        page.evaluate("""() => { const t = document.getElementById('transcript');
            t.scrollTo({top: t.scrollHeight, behavior: 'smooth'}); }""")
        take.at(d["s4"] - 1.5)
        page.evaluate("() => document.getElementById('transcript').scrollTo({top: 0, behavior: 'smooth'})")
        take.at(d["s4"])
        take.end("s4")

        # Shot 5: start the agent.
        take.start("s5")
        take.glide("#go")
        take.at(1.4)
        page.locator("#go").click()
        take.at(2.5)
        page.locator("#work-panel").evaluate("e => e.scrollIntoView({behavior:'smooth', block:'start'})")
        page.mouse.move(W - 60, H - 60, steps=30)
        take.at(d["s5"])
        take.end("s5")

        # Shot 6: the agent works (sped up later). Keep the newest trace line in view.
        take.start("s6")
        follow = """() => { const l = document.querySelector('#live-trace li:last-child');
            if (l && l.getBoundingClientRect().bottom > innerHeight - 40)
              l.scrollIntoView({behavior:'smooth', block:'end'}); }"""
        deadline = time.monotonic() + 900
        while page.locator("#card-panel").is_hidden():
            if time.monotonic() > deadline:
                sys.exit("The agent took over 15 minutes; is the CPU busy?")
            if "done" not in take.marks and page.locator("#live-trace li.pending").count() == 0:
                take.marks["done"] = [take.now(), take.now()]  # the agent's calls are all on screen
            page.evaluate(follow)
            time.sleep(0.25)
        take.end("s6")
        time.sleep(1.6)  # card scrolls into place

        # Shot 7: the card.
        take.start("s7")
        take.glide(".ings li:has-text('ghee') .amt", scroll=False)
        take.at(9.0)
        take.glide(".ings li:has-text('khoya') .amt")
        take.at(15.0)
        cue = ".steps .cue:has-text('loss')" if page.locator(".steps .cue:has-text('loss')").count() else ".steps .cue"
        take.glide(cue, 0.3, 0.5)
        take.at(d["s7"])
        take.end("s7")

        # Shot 9: how it worked, then the cookbook.
        take.start("s9")
        take.glide("details.how summary", 0.2)
        page.locator("details.how summary").click()
        time.sleep(0.5)
        page.locator("details.how .trace").evaluate("e => e.scrollIntoView({behavior:'smooth', block:'center'})")
        take.at(d["s9"] * 0.5)
        take.glide("#saved li", 0.3)
        take.at(d["s9"])
        take.end("s9")

        time.sleep(0.5)
        video = page.video
        ctx.close()
        browser.close()
        return Path(video.path()), take.marks


# ---------- 3. Code shot and end card ----------

def snippet(path, start, end):
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()[start - 1:end]
    out = []
    for no, line in enumerate(lines, start):
        h = html.escape(line)
        h = re.sub(r"(?<![&\w])(#.*)$", r'<i class="c">\1</i>', h)
        h = re.sub(r"(&quot;.*?&quot;|&#x27;.*?&#x27;)", r'<i class="s">\1</i>', h)
        h = re.sub(r"^(\s*)(@tool)", r'\1<i class="d">\2</i>', h)
        h = re.sub(r"\b(def|return|if|for|in|import|from)\b", r'<i class="k">\1</i>', h)
        out.append(f'<span class="n">{no}</span>{h}')
    return "\n".join(out)


def code_html():
    agent = snippet("app/agent.py", 163, 195)
    qty = snippet("app/quantities.py", 102, 111)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#1f1c18;color:#e9e2d4;font:17px/1.5 Consolas,monospace}}
.file{{padding:14px 28px 6px;color:#e0a526;font:600 15px Segoe UI,sans-serif;letter-spacing:.02em}}
pre{{margin:0 0 18px;padding:4px 28px 18px;white-space:pre}}
.n{{display:inline-block;width:3.2em;color:#6d655a}}
i{{font-style:normal}} .c{{color:#8a8172}} .s{{color:#b7d08a}} .d{{color:#e0a526}} .k{{color:#e48b6a}}
</style></head><body>
<div class="file">app/agent.py · Strands tools (flat arguments: strings and lists of strings)</div><pre>{agent}</pre>
<div class="file">app/quantities.py · the kitchen table behind every guess</div><pre>{qty}</pre>
</body></html>"""


END_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{margin:0;height:100vh;display:grid;place-content:center;text-align:center;
background:#f6efe2;color:#2a241d;font-family:Georgia,serif}
h1{font-size:64px;margin:0}
h1 span{color:#c98a12;font-family:'Nirmala UI',sans-serif;font-weight:600}
p{font:22px 'Segoe UI',sans-serif;margin:18px 0 0;color:#5a5045}
b{color:#2a241d}
</style></head><body>
<h1>Andaaz Se · <span>अंदाज़ से</span></h1>
<p>Strands Agents + Ollama · runs 100% locally · free</p>
<p><b>github.com/Saiesh0007/andaaz-se</b></p>
<p style="font-size:16px;margin-top:34px">Voices in this video are text-to-speech.</p>
</body></html>"""


def film_extras(info):
    d8, dend = info["s8"]["dur"], info["end"]["dur"]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H},
                                  record_video_dir=str(BUILD / "raw"),
                                  record_video_size={"width": W, "height": H})
        page = ctx.new_page()
        take = Take(page)
        page.set_content(code_html())
        time.sleep(1.0)
        take.start("s8")
        take.at(2.0)
        maxy = page.evaluate("document.documentElement.scrollHeight - innerHeight")
        # Glide down through the tools, then land on the kitchen table.
        steps = 60
        for i in range(steps + 1):
            page.evaluate(f"window.scrollTo(0, {maxy * i / steps})")
            take.at(2.0 + (d8 * 0.62) * i / steps)
        take.at(d8)
        take.end("s8")
        page.set_content(END_HTML)
        take.start("end")
        take.at(dend)
        take.end("end")
        time.sleep(0.3)
        video = page.video
        ctx.close()
        browser.close()
        return Path(video.path()), take.marks


# ---------- 4. Cut, caption, mix ----------

FONT = "C\\:/Windows/Fonts/arial.ttf"


def caption(name, text, a, b, pos="bottom", size=28):
    f = BUILD / f"cap_{name}.txt"
    f.write_text(text, encoding="utf-8")
    y = "h-text_h-46" if pos == "bottom" else "28"
    x = "(w-text_w)/2" if pos != "topright" else "w-text_w-30"
    return (f"drawtext=fontfile='{FONT}':textfile='{f.as_posix().replace(':', chr(92) + ':')}':"
            f"fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=14:"
            f"line_spacing=8:x={x}:y={y}:enable='between(t,{a:.2f},{b:.2f})'")


def cut(shot, video, start, length, dur, filters=(), speed=1.0):
    out = BUILD / f"{shot}.mp4"
    vf = [f"setpts=(PTS-STARTPTS)/{speed:.4f}", "fps=30", f"scale={W}:{H}",
          f"tpad=stop_mode=clone:stop_duration={dur + 1:.2f}", *filters]
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{length:.3f}",
         "-i", str(video), "-i", str(BUILD / f"{shot}.wav"),
         "-vf", ",".join(vf), "-map", "0:v", "-map", "1:a", "-t", f"{dur:.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)])
    return out


def cut_wait(info, video, marks):
    """Shot 6: the wait sped up, then the finished trace at normal speed."""
    dur = info["s6"]["dur"]
    a, _ = marks["s6"]
    done = marks.get("done", marks["s6"])[0] if "done" in marks else marks["s6"][1]
    real_tail = 5.0                      # seconds of finished trace at 1x (held if the card comes sooner)
    speed = (done - a) / (dur - real_tail)
    run_secs = done - marks["s5"][0]
    cap = caption("s6", f"Sped up ×{speed:.0f}  ·  real run: {run_secs:.0f} s on a laptop CPU",
                  0, dur - real_tail, "topright", 22)
    out = BUILD / "s6.mp4"
    fc = (f"[0:v]trim=start={a:.3f}:end={done:.3f},setpts=(PTS-STARTPTS)/{speed:.4f}[x];"
          f"[0:v]trim=start={done:.3f}:end={done + 2.2:.3f},setpts=PTS-STARTPTS,"
          f"tpad=stop_mode=clone:stop_duration={real_tail:.2f}[y];"
          f"[x][y]concat=n=2:v=1:a=0,fps=30,scale={W}:{H},{cap}[v]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(BUILD / "s6.wav"),
         "-filter_complex", fc, "-map", "[v]", "-map", "1:a", "-t", f"{dur:.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)])
    return out


def compose(info, app_video, app_marks, ex_video, ex_marks):
    clips = []
    for shot in ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "end"]:
        dur = info[shot]["dur"]
        video, marks = (ex_video, ex_marks) if shot in ("s8", "end") else (app_video, app_marks)
        a, b = marks[shot]
        filters, speed, length = [], 1.0, dur + 0.5
        if shot == "s1":
            s, e = info["s1"]["pieces"]["dadi_intro"]
            filters.append(caption("s1sub", "“Thoda sa ghee daalna… aur cheeni? Andaaz se.”\n"
                                   "(A little ghee… and sugar? By feel.)", s, e + 0.3))
            filters.append(caption("s1tts", "Voices: text-to-speech", 0, dur, "topright", 18))
        if shot == "s3":
            s, e = info["s3"]["pieces"]["dadi_shot3_mic"]
            filters.append(caption("s3mic", "Mic input recreated for this recording.\n"
                                   "In Chrome, her words appear live as she speaks.", s, dur, size=22))
        if shot == "s6":
            clips.append(cut_wait(info, video, marks))
            continue
        clips.append(cut(shot, video, a, length, dur, filters, speed))
    lst = BUILD / "clips.txt"
    lst.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", "-movflags", "+faststart", str(OUT)])


def main():
    BUILD.mkdir(exist_ok=True)
    info = build_audio()
    print("audio:", {k: round(v["dur"], 1) for k, v in info.items()},
          "total", round(sum(v["dur"] for v in info.values()), 1), "s")
    app_video, app_marks = film_app(info)
    print("filmed app:", json.dumps({k: [round(x, 1) for x in v] for k, v in app_marks.items()}))
    ex_video, ex_marks = film_extras(info)
    print("filmed code + end card")
    (BUILD / "marks.json").write_text(json.dumps(
        {"app_video": str(app_video), "app": app_marks, "ex_video": str(ex_video), "ex": ex_marks,
         "info": info}, indent=1), encoding="utf-8")
    compose(info, app_video, app_marks, ex_video, ex_marks)
    print("done:", OUT, round(duration(OUT), 1), "s")


if __name__ == "__main__":
    if sys.argv[1:] == ["--compose"]:  # re-cut from the last take without filming again
        m = json.loads((BUILD / "marks.json").read_text(encoding="utf-8"))
        compose(m["info"], Path(m["app_video"]), m["app"], Path(m["ex_video"]), m["ex"])
        print("done:", OUT, round(duration(OUT), 1), "s")
    else:
        main()

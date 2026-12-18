#!/usr/bin/env python3
"""video-link: print a YouTube/Bilibili video's metadata + transcript (subtitles, else local ASR) for the model to read.

usage: fetch.py URL [--no-asr] [--force-asr] [--refresh] [--max-chars N] [--lang zh,en]
Cache: ~/.cache/video-link/<extractor>-<id>/ (meta.json, transcript.txt, audio). Env: VIDEO_LINK_CACHE,
VIDEO_LINK_COOKIES=<browser> (passed to yt-dlp --cookies-from-browser, for Bilibili/age-gated), QWEN3_ASR_DIR.
Exit: 0 ok, 2 no transcript obtainable, 3 yt-dlp could not read the link.
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

CACHE = Path(os.environ.get("VIDEO_LINK_CACHE", Path.home() / ".cache" / "video-link"))
BLOCK_SEC = 20          # merge caption events into blocks of >= this many seconds

def log(*a): print(*a, file=sys.stderr, flush=True)
def mmss(t):
    t = int(t); h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

def ytdlp(args, **kw):
    cmd = ["yt-dlp", "--no-warnings", "--no-playlist"] + args
    if os.environ.get("VIDEO_LINK_COOKIES"): cmd[1:1] = ["--cookies-from-browser", os.environ["VIDEO_LINK_COOKIES"]]
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

def get_info(url):
    r = ytdlp(["-J", "--skip-download", url])
    if r.returncode != 0:
        log("yt-dlp could not read the link:", (r.stderr.strip().splitlines() or ["?"])[-1][:300]); sys.exit(3)
    return json.loads(r.stdout)

# ---------- subtitle selection / parsing ----------
def pick_sub(info, prefs):
    """-> (kind, lang) or None. Manual subs first, then auto captions; original-language auto track preferred."""
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "danmaku" and k != "live_chat"}
    auto = {k: v for k, v in (info.get("automatic_captions") or {}).items() if k != "live_chat"}
    lang = (info.get("language") or "").split("-")[0]
    order = ([lang] if lang else []) + prefs
    def match(avail, p):
        for k in avail:
            if k == p or k.startswith(p + "-") or k == f"ai-{p}": return k
    for p in order:
        k = match(manual, p)
        if k: return "manual", k
    for p in order:
        k = f"{p}-orig" if f"{p}-orig" in auto else (p if p in auto else None)
        if k: return "auto", k
    for k in manual: return "manual", k
    return None

def parse_json3(text):
    out = []
    for ev in json.loads(text).get("events", []):
        segs = ev.get("segs")
        if not segs: continue
        t = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if t: out.append((ev.get("tStartMs", 0) / 1000, t))
    return out

TIME = re.compile(r"(\d+):(\d\d):(\d\d)[.,](\d+)|(\d\d):(\d\d)[.,](\d+)")
def parse_srt_vtt(text):
    out, last = [], None
    for blk in re.split(r"\n\s*\n", text.replace("\r", "")):
        lines = [l for l in blk.split("\n") if l.strip()]
        ti = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if ti is None: continue
        m = TIME.search(lines[ti]); g = m.groups()
        t = int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) if g[0] is not None else int(g[4]) * 60 + int(g[5])
        body = re.sub(r"<[^>]+>", "", " ".join(lines[ti + 1:])).strip()
        if body and body != last: out.append((float(t), body)); last = body
    return out

def parse_bcc(text):   # Bilibili json subtitles
    d = json.loads(text); return [(float(x["from"]), x["content"].strip()) for x in d.get("body", []) if x.get("content", "").strip()]

def fetch_subs(url, sub, work):
    kind, lang = sub
    for f in work.glob("subs.*"): f.unlink()
    r = ytdlp(["--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", lang, "--sub-format", "json3/srt/vtt/best",
               "-o", str(work / "subs.%(ext)s"), url])
    files = sorted(work.glob("subs.*"))
    for f in files:
        txt = f.read_text(errors="replace")
        try:
            ev = parse_json3(txt) if f.suffix == ".json3" else (parse_bcc(txt) if txt.lstrip().startswith("{") and '"body"' in txt[:2000]
                                                                else parse_srt_vtt(txt))
        except Exception as e: log("subtitle parse failed", f.name, e); continue
        if ev: return ev
    log("no usable subtitle file for", lang, (r.stderr.strip().splitlines() or [""])[-1][:200]); return None

CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
def blocks(events):
    """Merge (t, text) events into '[mm:ss] text' blocks of >= BLOCK_SEC."""
    lines, cur, t0 = [], [], None
    def flush():
        if cur:
            joined = "".join(cur) if CJK.search("".join(cur)) else " ".join(cur)
            lines.append(f"[{mmss(t0)}] {joined}")
    for t, s in events:
        if t0 is None: t0 = t
        if t - t0 >= BLOCK_SEC: flush(); cur, t0 = [], t
        cur.append(s)
    flush(); return lines

# ---------- ASR fallback ----------
def asr(url, info, work):
    import asr as A
    work.mkdir(parents=True, exist_ok=True)
    audio = next(iter(sorted(work.glob("audio.*"))), None)
    audio = audio if audio and audio.suffix != ".wav" else None
    if audio is None:
        log("downloading audio...")
        r = ytdlp(["-f", "ba[ext=m4a]/ba/b", "-o", str(work / "audio.%(ext)s"), url])
        audio = next((f for f in sorted(work.glob("audio.*")) if f.suffix != ".wav"), None)
        if audio is None: log("audio download failed:", r.stderr.strip()[-300:]); return None
    lang = (info.get("language") or "").lower()
    hint = (info.get("title") or "") + (info.get("description") or "")[:300]
    locale = "zh_CN" if lang.startswith("zh") or (not lang and CJK.search(hint)) else "en_US"
    try:
        lines, label = A.transcribe(audio, locale, work, CACHE / "bin")
    except Exception as e:
        log("ASR failed:", e); return None
    return lines, label

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("url")
    ap.add_argument("--no-asr", action="store_true"); ap.add_argument("--force-asr", action="store_true")
    ap.add_argument("--refresh", action="store_true"); ap.add_argument("--max-chars", type=int, default=80000)
    ap.add_argument("--lang", default="zh-Hans,zh-CN,zh,zh-Hant,zh-TW,en")
    a = ap.parse_args()
    info = get_info(a.url)
    work = CACHE / f"{info.get('extractor_key', 'x').lower()}-{info['id']}"; work.mkdir(parents=True, exist_ok=True)
    tf = work / "transcript.txt"; source = None
    if tf.exists() and not a.refresh and not a.force_asr:
        raw = tf.read_text().split("\n", 1); source = raw[0].removeprefix("# source: "); lines = raw[1].splitlines(); log("(cached transcript)")
    else:
        lines = None
        if not a.force_asr:
            sub = pick_sub(info, a.lang.split(","))
            if sub:
                ev = fetch_subs(a.url, sub, work)
                if ev: lines, source = blocks(ev), f"{'uploader subtitles' if sub[0] == 'manual' else 'auto-generated captions'} ({sub[1]})"
        if lines is None and not a.no_asr:
            got = asr(a.url, info, work)
            if got: lines, source = got
        if lines:
            tf.write_text(f"# source: {source}\n" + "\n".join(lines) + "\n")
            import shutil                                   # keep cache small: drop audio + working pieces once transcribed
            for f in work.glob("audio.*"): f.unlink()
            shutil.rmtree(work / "pieces", ignore_errors=True)
    meta = {k: info.get(k) for k in ("id", "title", "uploader", "channel", "upload_date", "duration", "view_count", "like_count", "webpage_url", "tags", "chapters")}
    (work / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))

    d = info.get("upload_date") or ""
    print("# VIDEO")
    print(f"title: {info.get('title')}")
    print(f"channel: {info.get('channel') or info.get('uploader')}  ({info.get('channel_url') or info.get('uploader_url') or ''})")
    print(f"published: {d[:4]}-{d[4:6]}-{d[6:]}   duration: {mmss(info.get('duration') or 0)}   views: {info.get('view_count')}   likes: {info.get('like_count')}")
    print(f"url: {info.get('webpage_url')}")
    if info.get("chapters"): print("chapters: " + "; ".join(f"{mmss(c['start_time'])} {c['title']}" for c in info["chapters"]))
    if info.get("tags"): print("tags: " + ", ".join(info["tags"][:15]))
    desc = (info.get("description") or "").strip()
    if desc: print("description: " + desc[:1500] + ("…" if len(desc) > 1500 else ""))
    if not lines:
        print("transcript: NONE (no subtitles" + ("" if a.no_asr else " and local ASR failed") + ")"); sys.exit(2)
    body = "\n".join(lines)
    print(f"transcript: {source}; {len(body)} chars; file: {tf}")
    print("\n# TRANSCRIPT")
    print(body[:a.max_chars] + (f"\n[truncated at {a.max_chars} chars; rest in {tf}]" if len(body) > a.max_chars else ""))

main()

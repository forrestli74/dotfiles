#!/usr/bin/env python3
"""Local transcription fallback for video-link (used only when a video has no subtitles).

Pipeline (all local, nothing uploaded):
  1. Apple SpeechTranscriber -> phrase times (fast, free; also predicts Qwen's output length).
  2. Qwen3-ASR 1.7B via llama.cpp, ctx fixed at 4096 (~1 GB RAM). Audio is cut at pauses so each piece's
     PREDICTED token need stays <= 90% of the context; a failed piece is split at a pause and retried.
  3. Sentence times = Apple phrase times matched onto Qwen's text (fallback: proportional estimate).
If Qwen3-ASR is unavailable, falls back to Apple's text alone (weaker punctuation / names).
Measured on a 37 min zh/en video (M3, 16 GB): ~6.6x real time, 1.0 GB peak, 0 failed runs of 12.
"""
import difflib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_DIR = Path(os.environ.get("QWEN3_ASR_DIR", Path.home() / "asr-models" / "qwen3-asr-1.7b"))
MODEL, MMPROJ = MODEL_DIR / "Qwen3-ASR-1.7B-Q8_0.gguf", MODEL_DIR / "mmproj-Qwen3-ASR-1.7B-Q8_0.gguf"
CTX, FRAC = 4096, 0.90
AUD_TOK_S, OUT_PER_APPLE_CHAR, OVERHEAD, MINLEN = 13.1, 0.75, 60, 45.0   # conservative; see module docstring

def log(*a): print(*a, file=sys.stderr, flush=True)
def qwen_available(): return MODEL.exists() and MMPROJ.exists() and shutil.which("llama-mtmd-cli") is not None
def duration(p): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))

def to_wav(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(dst)], check=True)

def apple_phrases(audio, locale, tsv, cache_bin):
    exe = Path(cache_bin) / "stt_ts"
    if not exe.exists():
        exe.parent.mkdir(parents=True, exist_ok=True)
        log("compiling Apple STT helper (once)...")
        subprocess.run(["swiftc", "-parse-as-library", "-O", str(HERE / "stt_ts.swift"), "-o", str(exe)], check=True)
    r = subprocess.run([str(exe), str(audio), str(tsv), locale], capture_output=True, text=True)
    if r.returncode != 0 or not Path(tsv).exists(): raise RuntimeError(f"Apple STT failed: {r.stdout.strip()} {r.stderr.strip()[:200]}")
    return [(float(a), float(b), t.strip()) for a, b, t in (l.rstrip("\n").split("\t", 2) for l in open(tsv) if l.strip())]

def mmss(t):
    t = int(t); h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

# ---------- Qwen3-ASR with adaptive pieces ----------
def qwen_pieces(wav, apple, work):
    dur = duration(wav); work = Path(work); (work / "pieces").mkdir(parents=True, exist_ok=True)
    def achars(t0, t1):
        n = 0.0
        for s, e, t in apple:
            ov = max(0.0, min(e, t1) - max(s, t0))
            if e > s: n += len(re.sub(r"\s", "", t)) * ov / (e - s)
        return n
    def need(t0, t1): return AUD_TOK_S * (t1 - t0) + OUT_PER_APPLE_CHAR * achars(t0, t1) + OVERHEAD
    budget = CTX * FRAC
    sl = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.35", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", sl)]; en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", sl)]
    cands = [((a + b) / 2, b - a + 1.0) for a, b in zip(st, en)]                 # real silences outrank Apple gaps
    cands += [((apple[i][1] + apple[i + 1][0]) / 2, max(0.0, apple[i + 1][0] - apple[i][1])) for i in range(len(apple) - 1)]
    cands.sort()
    cuts, c = [0.0], 0.0
    while dur - c > 1 and need(c, dur) > budget:
        feas = [(x, s) for x, s in cands if x - c >= MINLEN and need(c, x) <= budget]
        if feas:
            xmax = max(x for x, _ in feas)
            x = max([(x, s) for x, s in feas if x >= xmax - 50], key=lambda p: p[1])[0]     # long piece, best pause in last 50 s
        else:                                                                            # no pause fits: hard cut at budget
            lo, hi = c + 1, dur
            for _ in range(30):
                mid = (lo + hi) / 2; lo, hi = (mid, hi) if need(c, mid) <= budget else (lo, mid)
            x = lo; log("warn: hard cut at", round(x))
        cuts.append(x); c = x
    cuts.append(dur)
    log(f"qwen plan: {len(cuts) - 1} pieces")

    def run(t0, t1, tag):
        w = work / "pieces" / f"{tag}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(wav), "-ac", "1", "-ar", "16000", str(w)], check=True)
        r = subprocess.run(["llama-mtmd-cli", "-m", str(MODEL), "--mmproj", str(MMPROJ), "--audio", str(w), "-p", "Transcribe the audio.",
                            "--temp", "0", "-n", "4096", "-c", str(CTX)], capture_output=True, text=True)
        bad = r.returncode != 0 or re.search(r"failed to (decode|find a memory)", r.stderr) or "<asr_text>" not in r.stdout
        log(f"  piece {tag} {mmss(t0)}-{mmss(t1)} predicted_tokens={need(t0, t1):.0f} {'FAILED' if bad else 'ok'}")
        return None if bad else re.sub(r"^.*?<asr_text>", "", r.stdout, count=1, flags=re.S).strip()
    def go(t0, t1, tag):
        txt = run(t0, t1, tag)
        if txt is not None: return [(t0, t1, txt)]
        mid = (t0 + t1) / 2
        cc = [(x, s) for x, s in cands if t0 + 20 < x < t1 - 20]
        x = max(cc, key=lambda p: p[1] - abs(p[0] - mid) / 60)[0] if cc else mid
        if t1 - t0 < 25: log("  giving up on piece", tag); return [(t0, t1, "")]
        return go(t0, x, tag + "a") + go(x, t1, tag + "b")
    res = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])): res += go(a, b, f"p{i:02d}")
    return res

def norm(s):
    d = dict(zip("零一二三四五六七八九", "0123456789"))
    s = re.sub(r"[零一二三四五六七八九]{2,}", lambda m: "".join(d[c] for c in m.group()), s)
    return re.sub(r"[^0-9A-Za-z一-鿿]", "", s).lower()

def align(pieces, apple):
    """pieces: [(t0,t1,text)] -> ['[mm:ss] sentence'] using Apple char times (fallback: proportional)."""
    ac, at = [], []
    for s, e, t in apple:
        n = norm(t)
        for i, ch in enumerate(n): ac.append(ch); at.append(s + (e - s) * (i + 0.5) / max(len(n), 1))
    astream = "".join(ac); lines = []
    for t0, t1, text in pieces:
        sents = [p.strip() for chunk in re.findall(r"[^。！？!?\n]+[。！？!?]*", text)        # CJK enders
                 for p in re.split(r"(?<=[.!?])\s+", chunk) if norm(p)]                      # ASCII enders: "Hi. There"
        if not sents: continue
        lo = next((k for k, x in enumerate(at) if x >= t0 - 20), 0)
        hi = next((k for k, x in enumerate(at) if x > t1 + 20), len(at))
        q = "".join(norm(s) for s in sents); qmap = {}
        for a, b, n in difflib.SequenceMatcher(None, q, astream[lo:hi], autojunk=False).get_matching_blocks():
            if n >= 3:
                for k in range(n): qmap[a + k] = at[lo:hi][b + k]
        pos, last = 0, t0
        for s in sents:
            n = len(norm(s)); hit = next((qmap[p] for p in range(pos, pos + n) if p in qmap), None)
            t = hit if hit is not None else t0 + (t1 - t0) * pos / max(len(q), 1)
            t = min(max(t, last), t1); last = t; pos += n
            lines.append(f"[{mmss(t)}] {s}")
    return lines

def transcribe(audio, locale, work, cache_bin):
    """Returns (lines, source_label)."""
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    wav = work / "audio.wav"
    if not wav.exists(): to_wav(audio, wav)
    apple = apple_phrases(wav, locale, work / "apple.tsv", cache_bin)
    if qwen_available():
        pieces = qwen_pieces(wav, apple, work)
        return align(pieces, apple), "local Qwen3-ASR 1.7B (llama.cpp) + Apple STT times"
    log("Qwen3-ASR model/llama.cpp not found -> using Apple STT text only")
    return [f"[{mmss(s)}] {t}" for s, e, t in apple], "Apple SpeechTranscriber (local; weaker punctuation and names)"

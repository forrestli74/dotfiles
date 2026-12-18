---
name: video-link
description: Use whenever the user pastes a YouTube or Bilibili link (youtube.com/watch, youtu.be, youtube.com/shorts, bilibili.com/video, b23.tv), with or without a question. Fetches title, channel, date, duration, chapters, description and the transcript (uploader subtitles, else auto captions, else local speech-to-text), puts them in context, then answers the user's question about the video, or summarizes it if there is no question.
---

# video-link

Pasted YouTube/Bilibili link -> get metadata + transcript -> answer.

## Steps

1. Run once (Bash tool; use a long timeout, up to 10 min, because local transcription can take a while):

   ```
   ~/.claude/skills/video-link/scripts/fetch.py "<url>"
   ```

   Prints a `# VIDEO` header (title, channel, published, duration, views, chapters, tags, description)
   and a `# TRANSCRIPT` of `[mm:ss] text` blocks. Cached under `~/.cache/video-link/`, so asking again is instant.
2. Answer using only what is in that output.
   - **Question in the message** (e.g. "what does he say about X", "at what time ...", "is it worth watching") -> answer it. Cite `[mm:ss]` times when useful.
   - **Link only / no question** -> summarize:
     - Give title and channel in one line first.
     - If the title asks a question -> start with a quick direct answer.
     - Then a quick summary of the key interesting facts: 2-4 short paragraphs (what it is, main points in order, conclusion), prose not a table.
   - Write the summary as if the original post is speaking (first person, the creator's voice), not as a third-person observer.
   - **Skip ads completely**: ignore sponsor reads, promo codes, and ad links. Never mention or summarize them.
   - Do not add a transcript-quality disclaimer (no `source:`, auto-generated captions, or names-may-be-misspelled note).
   - Reply language follows the **video's** language, not the user's message: Chinese video -> answer in Chinese; English or any other language video -> answer in English (translate the content to English).
3. Never invent content that is not in the transcript or metadata. Facts from the video vs your own opinion must stay distinct.

## Options (add to the command)

- `--no-asr` — subtitles only; skip local transcription.
- `--force-asr` — ignore subtitles, transcribe the audio (use when captions look wrong).
- `--refresh` — ignore cached transcript.
- `--max-chars N` — print cap (default 80000; the full text is always in the file named in the `transcript:` line, Read it with offset for the rest).
- Env `VIDEO_LINK_COOKIES=chrome` — pass browser cookies to yt-dlp (Bilibili login-only, age-gated, members).

## When there are no subtitles

The script falls back to local transcription (nothing is uploaded): Apple SpeechTranscriber for timing, plus
Qwen3-ASR 1.7B via llama.cpp if installed at `~/asr-models/qwen3-asr-1.7b/` (about 6x real time, ~1 GB RAM).
A 40-minute video takes about 7 minutes. If Qwen is not installed it uses Apple's text only (fast, weaker).
Tell the user it is transcribing when it will be long (> 10 min of video); no need to ask first.

## Failures

- Exit 3: yt-dlp can't read the link (private, geo-blocked, region/login for Bilibili) -> report the one-line error; suggest `VIDEO_LINK_COOKIES`.
- Exit 2: no transcript at all -> answer from metadata only and say so.
- Multiple links: run the script once per link.
- Requires `yt-dlp` and `ffmpeg` on PATH (`brew install yt-dlp ffmpeg`); the fallback also needs macOS 26+ and `swiftc`.

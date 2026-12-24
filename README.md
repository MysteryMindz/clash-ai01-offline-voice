# Offline Voice to Local Draft

**A bounded offline Windows assistant that finds a lab report by its contents, extracts its final table, requests approval and writes a verified local message draft.**

[Supported goal](#supported-goal) · [Run](#run) · [Verification](#verification)

> **Project status:** Local draft-only workflow; not arbitrary desktop automation. Speech requires a pre-downloaded optional Vosk model; no message is sent.

![Illustrative Offline Voice to Local Draft workflow: Request: Typed / local speech → Find: Match report contents → Approve: Review extracted table → Draft: Verify saved text](docs/portfolio-flow.svg)

<sub>Animated workflow illustration; not a recording or performance result.</sub>

A bounded Windows desktop prototype. One goal locates a dated plain-text lab report by its **contents**, extracts its final Markdown table, asks for approval, selects the source in File Explorer, creates a local draft in Notepad, and verifies the saved text. It never sends the draft.

## Supported goal

`Find yesterday's physics lab report, copy its final table, and prepare a message draft for Arjun.`

Subject and recipient can vary. The report must be UTF-8 `.txt` and contain `Subject: ...`, `Report-Date: YYYY-MM-DD`, and exactly one `Final Table:` with a Markdown header, separator, and data row. The parser accepts punctuation-free speech transcripts such as `find yesterdays physics lab report copy its final table and prepare a message draft for arjun`. It does not execute arbitrary instructions.

## Setup

Use Python 3.14 on Windows. The typed path requires no third-party packages. For local speech input, install the pinned packages **before** disconnecting:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-speech.txt
```

Download the [Vosk small US English model 0.15](https://alphacephei.com/vosk/models) before disconnecting and extract it **outside this repository**. Pass the extracted `vosk-model-small-en-us-0.15` directory with `--model`. The model archive is roughly 40 MB; the official model listing gives it an Apache 2.0 license. Do not commit the archive or weights.

## Run

```powershell
.\.venv\Scripts\python.exe -m offline_voice check
.\.venv\Scripts\python.exe -m offline_voice demo --root C:\path\to\demo-run
.\.venv\Scripts\python.exe -m offline_voice run --reports C:\path\to\reports --drafts C:\path\to\drafts --text "Find yesterday's physics lab report, copy its final table, and prepare a message draft for Arjun."
.\.venv\Scripts\python.exe -m offline_voice run --reports C:\path\to\reports --drafts C:\path\to\drafts --mic --model C:\path\to\vosk-model-small-en-us-0.15
.\.venv\Scripts\python.exe -m offline_voice run --reports C:\path\to\reports --drafts C:\path\to\drafts --wav C:\path\to\speech-16k-mono.wav --model C:\path\to\vosk-model-small-en-us-0.15
```

The WAV path requires uncompressed, 16-bit, mono PCM; 16 kHz is recommended. Microphone capture is eight seconds and requires an accessible 16 kHz input device. The terminal shows the extracted table and recipient; type `YES` to create the local draft. Any other answer denies it. An existing draft is never overwritten. Optional `--trace-json C:\path\to\trace.json` saves a local trace.

## Safety and limits

- No runtime downloader, network API, remote transcription, telemetry, or send action. Assets must already be local. A test replaces `socket.socket` and exercises the core workflow without a connection attempt; that is not a full system-level network-disabled demonstration.
- The selected file is observed in File Explorer through Windows UI Automation. Notepad's edit control and saved file are checked. The report text is read from the local filesystem; this is **not** general screen understanding or arbitrary app control.
- Missing or duplicate matching reports, malformed tables, no speech, denied approval, unavailable desktop controls, and failed save stop with a visible status. A failed Notepad operation may leave an empty partial draft; inspect the trace before retrying.
- This is a draft-only workflow. It does not implement email or messaging account integration. Spoken recognition accuracy and live hands-free completion are not yet measured.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m compileall -q offline_voice
```

The synthetic `demo` creates a fictional Physics report. Use a fresh demo root for each approved run, since overwriting an existing draft is deliberately blocked.

## Attribution

- [Vosk API](https://github.com/alphacep/vosk-api) and [Vosk model listing](https://alphacephei.com/vosk/models): optional offline speech recognition; model `vosk-model-small-en-us-0.15` is Apache 2.0 according to the official listing.
- [python-sounddevice](https://python-sounddevice.readthedocs.io/en/latest/): optional raw microphone capture.
- Windows File Explorer, Notepad, Windows UI Automation, and Win32 APIs are used only on the local device.

The workflow, parser, safety gate, verification, and desktop adapter in this repository are original prototype code. Model weights and third-party packages are not included.

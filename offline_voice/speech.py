"""Optional fully local Vosk input adapters; assets must already be installed."""

from __future__ import annotations

import json
import wave
from pathlib import Path


class SpeechUnavailable(RuntimeError):
    pass


def _recognizer(model_path: Path, sample_rate: int):
    if not Path(model_path).is_dir():
        raise SpeechUnavailable(f"Local Vosk model missing: {model_path}")
    try:
        from vosk import KaldiRecognizer, Model
    except ImportError as exc:
        raise SpeechUnavailable("Vosk is not installed; install optional speech dependencies before going offline.") from exc
    return KaldiRecognizer(Model(str(model_path)), sample_rate)


def transcribe_wav(wav_path: Path, model_path: Path) -> str:
    """Transcribe a 16-bit mono PCM WAV file without network access."""
    if not Path(model_path).is_dir():
        raise SpeechUnavailable(f"Local Vosk model missing: {model_path}")
    try:
        with wave.open(str(wav_path), "rb") as audio:
            if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or audio.getcomptype() != "NONE":
                raise SpeechUnavailable("WAV must be mono, 16-bit, uncompressed PCM.")
            recognizer = _recognizer(model_path, audio.getframerate())
            while chunk := audio.readframes(4000):
                recognizer.AcceptWaveform(chunk)
            text = json.loads(recognizer.FinalResult()).get("text", "").strip()
    except (FileNotFoundError, wave.Error) as exc:
        raise SpeechUnavailable(f"Cannot read WAV: {exc}") from exc
    if not text:
        raise SpeechUnavailable("No speech recognized.")
    return text


def transcribe_microphone(model_path: Path, seconds: int = 8) -> str:
    """Record one local microphone utterance and transcribe it in memory."""
    if not 1 <= seconds <= 30:
        raise SpeechUnavailable("Microphone duration must be 1-30 seconds.")
    recognizer = _recognizer(model_path, 16000)
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise SpeechUnavailable("sounddevice is not installed; install optional speech dependencies before going offline.") from exc
    try:
        with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16") as stream:
            for _ in range(seconds * 4):
                samples, overflowed = stream.read(4000)
                if overflowed:
                    raise SpeechUnavailable("Microphone input overflowed; retry the command.")
                recognizer.AcceptWaveform(bytes(samples))
    except SpeechUnavailable:
        raise
    except Exception as exc:
        raise SpeechUnavailable(f"Microphone capture failed: {exc}") from exc
    text = json.loads(recognizer.FinalResult()).get("text", "").strip()
    if not text:
        raise SpeechUnavailable("No speech recognized.")
    return text

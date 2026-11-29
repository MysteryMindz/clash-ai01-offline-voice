import unittest
import sys
import types
from pathlib import Path
from test_core import workdir
from unittest.mock import patch

from offline_voice.speech import SpeechUnavailable, transcribe_microphone, transcribe_wav


class SpeechTests(unittest.TestCase):
    def test_missing_local_model_rejected_without_fetch(self):
        with workdir() as tmp:
            with self.assertRaises(SpeechUnavailable):
                transcribe_wav(Path(tmp) / "audio.wav", Path(tmp) / "missing-model")

    def test_microphone_uses_raw_samples_without_numpy(self):
        class Stream:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.frames = 0

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def read(self, frames):
                self.frames += frames
                return b"\0" * frames * 2, False

        class Recognizer:
            def AcceptWaveform(self, data):
                self.last_chunk = data

            def FinalResult(self):
                return '{"text": "find yesterdays physics lab report"}'

        stream = Stream()
        sounddevice = types.SimpleNamespace(RawInputStream=lambda **kwargs: stream)
        with patch.dict(sys.modules, {"sounddevice": sounddevice}), patch("offline_voice.speech._recognizer", return_value=Recognizer()):
            text = transcribe_microphone(Path("model"), seconds=1)
        self.assertEqual(text, "find yesterdays physics lab report")
        self.assertEqual(stream.frames, 16000)


if __name__ == "__main__":
    unittest.main()

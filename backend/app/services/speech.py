"""Offline-only optional STT; no downloads or external audio requests."""

import os, pathlib, tempfile


class LocalWhisper:
    def __init__(self):
        self.model = None

    def transcribe(self, data, language):
        path = pathlib.Path(os.getenv("WHISPER_MODEL_PATH", "models/whisper")).resolve()
        if not path.is_dir() or not all(
            (path / f).is_file()
            for f in [
                "model.bin",
                "config.json",
                "tokenizer.json",
                "preprocessor_config.json",
            ]
        ):
            raise ValueError(
                "Local Whisper model is not installed. Configure WHISPER_MODEL_PATH or use browser/manual transcription."
            )
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise ValueError(
                "Optional faster-whisper dependency is not installed. Use browser recognition or text input."
            ) from None
        if self.model is None:
            self.model = WhisperModel(
                str(path), device="cpu", compute_type="int8", local_files_only=True
            )
        filename = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
                f.write(data)
                filename = f.name
            segments, info = self.model.transcribe(
                filename,
                language=language.split("-")[0],
                word_timestamps=True,
                vad_filter=True,
            )
            output = [
                {
                    "start": x.start,
                    "end": x.end,
                    "text": x.text,
                    "words": [
                        {"start": w.start, "end": w.end, "word": w.word}
                        for w in (x.words or [])
                    ],
                }
                for x in segments
            ]
            return {
                "text": " ".join(x["text"].strip() for x in output),
                "segments": output,
                "language": info.language,
                "provider": "local-whisper",
                "audio_retained": False,
            }
        finally:
            if filename:
                pathlib.Path(filename).unlink(missing_ok=True)


WHISPER = LocalWhisper()

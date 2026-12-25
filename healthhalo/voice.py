"""Local speech in and out with sherpa-onnx. Nothing is sent to an outside service.

Models are optional files in data/models. Without them, the browser's own voice is used for
playback and typed text for input. Licences: docs/ai-models.md
"""

from __future__ import annotations

import io
import threading
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

from healthhalo.manifest import ROOT, sha256
from healthhalo.messages import for_speech

MODELS = ROOT / "data" / "models"
MAX_SECONDS = 30
MAX_TEXT = 600
HF = "https://huggingface.co"
_MMS = f"{HF}/willwade/mms-tts-multilingual-models-onnx/resolve/4f49fc254f11ddb0e35fbf25b6e48b04463a6779"
_WHISPER = (
    f"{HF}/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c"
)
_INDIC = "https://github.com/saeedtechshop/transly-speech-packs/releases/download/indic-v1"
FILES = {  # path: (source, sha-256 recorded on 2026-12-25)
    "tts-ta/model.onnx": (f"{_MMS}/tam/model.onnx", "c44055b2e7c5719ca26708f6eb03680b0f1bbf6fdcb0df6480478f872f1f6e34"),
    "tts-ta/tokens.txt": (f"{_MMS}/tam/tokens.txt", "0b3f692319bb5fae8658e2f84bf252bca92450d0207bbba7273caa1a182d81b8"),
    "tts-en/model.onnx": (f"{_MMS}/eng/model.onnx", "409bafdb550948dc5c0b216e21b341732ef3cefead8008b512b034f1bdb27132"),
    "tts-en/tokens.txt": (f"{_MMS}/eng/tokens.txt", "dff08580748be688d9112d62d6352422c56d372dfe34b24ea3f66fa1b75cfaa9"),
    "asr-ta/model.onnx": (f"{_INDIC}/indicconformer-ta-int8-matmul.onnx", "4cc19473ccb7a23b53f65ba3dad9f3c4e53194551f695d080d10c9e39f13ef94"),
    "asr-ta/tokens.txt": (f"{_INDIC}/indicconformer-ta-tokens.txt", "f5a7955261f7eb7156521eecaf17a89521a507d2b740a3a60a2e6f6fb9b3ad36"),
    "asr-en/tiny-encoder.int8.onnx": (f"{_WHISPER}/tiny-encoder.int8.onnx", "d24fb083ae3b1041fc24e97971d60e280c9342201fbb67b0ab428a8b4a51a434"),
    "asr-en/tiny-decoder.int8.onnx": (f"{_WHISPER}/tiny-decoder.int8.onnx", "d2fece8dd42771f1df975c6c0445770d0c292bf7547c2cae04a6c0cc57540925"),
    "asr-en/tiny-tokens.txt": (f"{_WHISPER}/tiny-tokens.txt", "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126"),
}  # fmt: skip


class VoiceUnavailable(RuntimeError):
    pass


class BadAudio(ValueError):
    pass


def download(target: Path = MODELS) -> None:
    """About 500 MB. Each file must match its recorded checksum."""
    import urllib.request

    for name, (url, digest) in FILES.items():
        path = target / name
        if path.exists() and sha256(path) == digest:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
            while block := r.read(1 << 20):
                f.write(block)
        if sha256(part) != digest:
            part.unlink()
            raise RuntimeError(f"{name} does not match its recorded checksum")
        part.replace(path)
        print(name)


def read_wav(data: bytes) -> tuple[int, np.ndarray]:
    """16-bit mono PCM only, which is what the recorder in the dashboard makes."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            rate, frames = w.getframerate(), w.getnframes()
            if (w.getsampwidth(), w.getnchannels()) != (2, 1) or not 8000 <= rate <= 48000:
                raise BadAudio("Use 16-bit mono WAV audio.")
            if frames > MAX_SECONDS * rate:
                raise BadAudio(f"Voice notes can be at most {MAX_SECONDS} seconds long.")
            samples = np.frombuffer(w.readframes(frames), "<i2").astype(np.float32) / 32768
    except (wave.Error, EOFError):
        raise BadAudio("The file is not a readable WAV recording.") from None
    if len(samples) < rate // 4:
        raise BadAudio("The recording is too short.")
    return rate, samples


def write_wav(rate: int, samples: np.ndarray) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


class Voice:
    def __init__(self, models: Path = MODELS):
        self.models = models
        self._lock = threading.Lock()  # one job at a time keeps memory and CPU use bounded
        self._loaded: dict[str, object] = {}
        self.speak = lru_cache(maxsize=64)(self._speak)

    def available(self) -> dict[str, bool]:
        try:
            import sherpa_onnx  # noqa: F401
        except ImportError:
            return dict.fromkeys(("tts-ta", "tts-en", "asr-ta", "asr-en"), False)
        return {k: all((self.models / f).exists() for f in FILES if f.startswith(k))
                for k in ("tts-ta", "tts-en", "asr-ta", "asr-en")}  # fmt: skip

    def _model(self, name: str):
        if name not in self._loaded:
            if not self.available()[name]:
                raise VoiceUnavailable(f"The local voice model {name} is not installed.")
            import sherpa_onnx as so

            d = self.models / name
            if name.startswith("tts"):
                vits = so.OfflineTtsVitsModelConfig(
                    model=str(d / "model.onnx"), tokens=str(d / "tokens.txt")
                )
                model = so.OfflineTts(so.OfflineTtsConfig(
                    model=so.OfflineTtsModelConfig(vits=vits, num_threads=4)))  # fmt: skip
            elif name == "asr-ta":
                model = so.OfflineRecognizer.from_nemo_ctc(
                    model=str(d / "model.onnx"), tokens=str(d / "tokens.txt"), num_threads=4
                )
            else:
                model = so.OfflineRecognizer.from_whisper(
                    encoder=str(d / "tiny-encoder.int8.onnx"),
                    decoder=str(d / "tiny-decoder.int8.onnx"),
                    tokens=str(d / "tiny-tokens.txt"), language="en", num_threads=4,
                )  # fmt: skip
            self._loaded[name] = model
        return self._loaded[name]

    def _speak(self, text: str, language: str) -> bytes:
        spoken = for_speech(text[:MAX_TEXT], language)
        if language != "ta":
            spoken = spoken.lower()
        with self._lock:
            model = self._model("tts-ta" if language == "ta" else "tts-en")
            parts, rate = [], 16000
            for sentence in filter(str.strip, spoken.replace("?", ".").split(".")):
                audio = model.generate(sentence.strip(), sid=0, speed=1.0)
                rate = audio.sample_rate
                parts += [np.array(audio.samples, np.float32), np.zeros(rate // 3, np.float32)]
        if not parts:
            raise BadAudio("There is nothing to say.")
        return write_wav(rate, np.concatenate(parts))

    def listen(self, data: bytes, language: str) -> str:
        rate, samples = read_wav(data)
        if float(np.sqrt(np.mean(samples**2))) < 0.001:
            raise BadAudio("The recording is silent. Check the microphone.")
        with self._lock:
            model = self._model("asr-ta" if language == "ta" else "asr-en")
            stream = model.create_stream()
            stream.accept_waveform(rate, samples)
            model.decode_stream(stream)
            return stream.result.text.strip()

"""Generate both built-in MiMo WAV files offline with the pinned Kokoro v1.0 ONNX export.

Supply a directory containing model_quantized.onnx, tokenizer.json, and the four voice
vectors. Only the resulting PCM recordings are bundled in the Android application.
"""
import argparse
import hashlib
import json
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort
from scipy.signal import resample_poly

# SHA-256 for the exact conversion and synthetic style vectors used for the shipped samples.
INPUTS = {
    "model_quantized.onnx": "fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478",
    "tokenizer.json": "77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34",
    "am_echo.bin": "3968b92c3c4cd1c4416dbded36c13eaa388a90d5788d02a13e4d781f5f8cf3c3",
    "am_michael.bin": "1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1",
    "af_bella.bin": "f69d836209b78eb8c66e75e3cda491e26ea838a3674257e9d4e5703cbaf55c8b",
    "af_heart.bin": "d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b",
}

# Original text and hand-transcribed American English pronunciations (Kokoro/Misaki notation).
PRESETS = (
    # "The morning light moves slowly across the water. A quiet breeze follows."
    ("am_echo", "am_michael",
     "ðə mˈɔɹnɪŋ lˈIt mˈuvz slˈOli əkɹˈɔs ðə wˈɔɾɚ. ə kwˈIət bɹˈiz fˈɑlOz."),
    # "Open the window and listen for a moment. The garden is full of birds."
    ("af_bella", "af_heart",
     "ˈOpən ðə wˈɪndO ænd lˈɪsən fɚ ə mˈOmənt. ðə ɡˈɑɹdən ɪz fˈʊl əv bˈɜɹdz."),
)


def match_level(audio):
    """Match peak and average volume between presets with a smooth peak limiter."""
    peak = 10.0 ** (-1.7 / 20.0)
    target_rms = 10.0 ** (-15.5 / 20.0)
    lo, hi = 0.05, 8.0
    for _ in range(28):
        gain = (lo + hi) / 2
        shaped = np.tanh(audio * gain)
        shaped *= peak / np.max(np.abs(shaped))
        if np.sqrt(np.mean(shaped * shaped)) < target_rms:
            lo = gain
        else:
            hi = gain
    return np.rint(shaped * 32767).astype("<i2")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for name, expected in INPUTS.items():
        with (args.models / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(f"Unexpected contents of {name}")
    vocab = json.loads((args.models / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    synthesis = ort.InferenceSession(str(args.models / "model_quantized.onnx"), options, providers=["CPUExecutionProvider"])
    args.output.mkdir(parents=True, exist_ok=True)
    for number, (left, right, phonemes) in enumerate(PRESETS, 1):
        tokens = [vocab[c] for c in phonemes]
        styles = [np.fromfile(args.models / (voice + ".bin"), dtype="<f4").reshape(-1, 256) for voice in (left, right)]
        style = (styles[0][len(tokens)] * 0.55 + styles[1][len(tokens)] * 0.45)[None, :]
        audio = synthesis.run(None, {
            "input_ids": np.array([[0, *tokens, 0]], dtype=np.int64),
            "style": style,
            "speed": np.array([1.0], dtype=np.float32),
        })[0].ravel()
        # Preserve brief natural rests at the edges and suppress idle model padding.
        active = np.flatnonzero(np.abs(audio) > 0.006)
        if not active.size:
            raise ValueError("Silent reference")
        audio = audio[max(0, active[0] - 1200):active[-1] + 2401]
        audio = resample_poly(audio.astype(np.float64), 147, 160)
        pcm = match_level(audio)
        target = args.output / f"mimo_voice_reference_{number}.wav"
        with wave.open(str(target), "wb") as wav:
            wav.setparams((1, 2, 22_050, 0, "NONE", "not compressed"))
            wav.writeframes(pcm.tobytes())
        print(target.name, len(pcm) / 22_050, flush=True)


if __name__ == "__main__":
    main()

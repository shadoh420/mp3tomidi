# mp3tomidi

Zero-dependency, offline [Cosmopolitan APE](https://justine.lol/ape.html) CLI that transcribes `.mp3` and `.wav` audio files into multi-track Standard MIDI Files (`.mid`) using pure C11 digital signal processing — **zero neural weights, zero Python/PyTorch runtime, and zero external dependencies**.

The same compiled binary runs natively on Linux, macOS, Windows, FreeBSD, OpenBSD, and NetBSD with **byte-identical** MIDI output across platforms.

---

## Build

Requires GNU `make`, `sh`, `curl` (or `wget`), `unzip`, and `sha256sum`. Running `make` automatically downloads and SHA-256 verifies `cosmocc 4.0.2` into `.cosmocc/4.0.2/` using `build/download-cosmocc.sh` and compiles `o/mp3tomidi`.

```bash
make
```

To use an existing `cosmocc` installation instead of downloading:

```bash
make COSMOCC=/path/to/cosmocc
```

Always compile at `-O2` (never `-O3`) so floating-point math remains deterministic across platforms.

Install to `/usr/local/bin` (or override `PREFIX`):

```bash
sudo make install
```

---

## Usage

```bash
./o/mp3tomidi input.mp3 -o output.mid
./o/mp3tomidi input.wav -o output.mid
```

On Windows PowerShell/CMD, copy or rename `o/mp3tomidi` to `mp3tomidi.exe` to run it directly. Native WAV decoding supports 8/16/24/32-bit PCM and 32/64-bit IEEE float (including `WAVE_FORMAT_EXTENSIBLE`). MP3 decoding is built in via `vendor/dr_mp3.h`.

The CLI writes a Type-1 Standard MIDI File to `output.mid` and prints a single JSON summary line to stdout containing detected BPM, tuning offset, note/drum counts, track list, GM program assignments, and wall-clock time.

### Flags & Utilities

| Command / Flag | Description |
|---|---|
| `INPUT.{mp3\|wav} -o OUTPUT.mid` | Transcribe MP3 or WAV to multi-track MIDI (`--mode independent` is default). |
| `--no-cc74` | Disable `CC74` (Brightness) controller automation. |
| `--enhance-midi INPUT.{mp3\|wav} BASE.mid -o OUT.mid` | Apply audio-driven dynamics/CC calibration and cleanup to an existing MIDI. |
| `--hybrid-midi INPUT.{mp3\|wav} BASE.mid -o OUT.mid` | Fuse an existing MIDI with pure-DSP HPSS verification and bass/mid rescue. |
| `--tempo-test INPUT.{mp3\|wav}` | Estimate BPM, initial BPM, row-0 phase, clarity, and grid steadiness (JSON). |
| `--retune-test INPUT.{mp3\|wav}` | Estimate A440 tuning deviation in cents and resample ratio (JSON). |
| `--inspect INPUT.{mp3\|wav}` | Report source sample rate, channels, decoded frame count, and mono RMS (JSON). |
| `--help` | Show CLI usage help. |

Environment variable: `MP3TOMIDI_THREADS=<N>` overrides automatic CPU thread-pool sizing.

---

## Pipeline Overview

1. **Decode & tune:** Reads MP3 (`vendor/dr_mp3.h`) or native RIFF/WAVE (`main.c`, 8/16/24/32-bit PCM & 32/64-bit IEEE float) into memory, mixes to mono, measures A440 tuning offset (`retune.c`), and resamples (`resample.c`) onto exact semitone centers.
2. **Two-pass drum detection:** Splits full-rate audio into low and mid/high bands (`independent.c`) to detect kicks (including downward-sweeping and sub-masked kicks), snares, hats, and crashes while staying silent on drumless ambient/harmonic cues; learns zero-mean kick and snare fingerprints on drum tracks to rescue quiet ghost notes and busy breakbeat hits without presets.
3. **Adaptive drum template subtraction:** Learns average kick and snare resonance templates from detected hits and subtracts repeating drum body energy from low/mid spectrograms without erasing sustained bass or chords.
4. **Tri-resolution HPSS & multi-pitch extraction:** Computes long (`8192`), medium (`2048`), and short (`1024`) STFTs with 2D harmonic/percussive separation, peeling up to 8 simultaneous voices per frame with bounded overtone cancellation and narrowband sharpness gating.
5. **Viterbi note tracking & re-articulation:** Tracks sustained holds, trims `8192`-pt attack smear using local onset peaks, splits repeated attacks via un-HPSS transients, and prunes adjacent-semitone sub-bass artifacts.
6. **Role clustering, tempo & expression:** Clusters notes into Bass, Mid/Chords (up to 5 voices), and High/Lead tracks with GM program matching, estimates tempo via duple-subdivision comb + phase-fold refinement (`tempo.c`), and emits velocity, `CC7`, `CC11`, and `CC74` curves (`enhance.c`, `midi.c`).

---

## Source Layout

| File | Role |
|---|---|
| `main.c` | CLI entry point, MP3 (`vendor/dr_mp3.h`) & native RIFF/WAVE decoding, JSON reporting |
| `independent.c`, `.h` | Pure-DSP drum transcriber, template subtraction, tri-res HPSS, multi-pitch HMM & role assignment |
| `tempo.c`, `.h` | 4-band log-flux onset envelope, autocorrelation tempogram, 16th-note phase-fold refinement |
| `retune.c`, `.h` | Chroma-based A440 tuning deviation estimator |
| `resample.c`, `.h` | Kaiser-windowed sinc resampler |
| `enhance.c`, `.h` | Audio-driven `CC7`/`CC11`/`CC74` and velocity calibration |
| `midi.c`, `.h` | Standard Type-1 MIDI reader & writer |
| `nn.c`, `.h` | Cross-platform pthread worker pool (`nn_parallel_for`) and SIMD math helpers |
| `features.h` | Shared pitched/drum feature structures |
| `vendor/dr_mp3.h` | Single-header MP3 decoder (David Reid / `mackron`, Public Domain / MIT-0) |
| `build/download-cosmocc.sh` | SHA-256 verified `cosmocc` toolchain downloader (from `mozilla-ai/llamafile`) |

---

## License

ISC License — Copyright 2026 `shadoh420` (see [`LICENSE`](LICENSE)). Third-party `vendor/dr_mp3.h` is Public Domain / MIT-0.

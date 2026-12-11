"""Exercise the normal player command with a PCM sink in place of the speaker."""
import array
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave


def chunk(tag, data):
    return tag + struct.pack(">I", len(data)) + data


def midi(*tracks):
    return chunk(b"MThd", struct.pack(">HHH", len(tracks) > 1, len(tracks), 96)) + b"".join(
        chunk(b"MTrk", bytes.fromhex(t)) for t in tracks
    )


player = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    song = Path(tmp, "music-without-extension")
    wav = Path(tmp, "end.wav")
    with wave.open(str(wav), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        w.writeframes(struct.pack("<h", 8192) * 240)

    # Tempo changes at tick 96 (500 ms). The new beat lasts 250 ms.
    # Running status turns A4 off using velocity zero at tick 192.
    song.write_bytes(midi("60 ff 51 03 03 d0 90 00 ff 2f 00",
                          "00 c0 50 60 90 45 60 60 45 00 00 ff 2f 00"))
    for rate, channels in [(24000, 1), (44100, 2)]:
        result = subprocess.check_output([str(player), "-s", str(rate), "-c", str(channels),
                                          str(song), str(wav)])
        samples = array.array("f")
        samples.frombytes(result)
        frames = samples[::channels]
        assert abs(len(frames) - 1.01 * rate) < 12, len(frames)
        assert max(map(abs, frames[:int(.49 * rate)])) < .001
        assert max(map(abs, frames[int(.52 * rate):int(.74 * rate)])) > .01
        tone = frames[int(.54 * rate):int(.72 * rate)]
        def energy(hz):
            step = 2 * math.pi * hz / rate
            return abs(sum(v * complex(math.cos(i * step), math.sin(i * step))
                           for i, v in enumerate(tone)))
        assert energy(440) > 5 * max(energy(220), energy(880))
        assert abs(frames[-10] - .25) < .005

    song.write_bytes(midi("00 99 24 64 60 89 24 00 00 ff 2f 00"))
    drums = array.array("f")
    drums.frombytes(subprocess.check_output([str(player), str(song)]))
    assert max(map(abs, drums)) > .01
    # Hold a square lead after key-up, then mute the sustained voice via CC7.
    song.write_bytes(midi("00 c0 50 00 b0 40 7f 00 90 45 60 18 80 45 00 "
                          "60 b0 07 00 60 40 00 00 ff 2f 00"))
    held = array.array("f")
    held.frombytes(subprocess.check_output([str(player), "-s", "24000", "-c", "1", str(song)]))
    def rms(audio):
        return math.sqrt(sum(v * v for v in audio) / len(audio))
    assert rms(held[12000:14400]) > 8 * rms(held[21600:24000])
    song.write_bytes(song.read_bytes()[:-1])
    bad = subprocess.run([str(player), str(song)], capture_output=True)
    assert bad.returncode and b"MIDI" in bad.stderr and not bad.stdout
print("MIDI timing, A4 tuning, running status, percussion, channel/rate conversion, mixed playlist and invalid input passed")

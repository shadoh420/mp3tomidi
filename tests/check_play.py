"""Exercise the normal player command with a PCM sink in place of the speaker."""
import array
import cmath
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
        # The MIDI part plays its last note's release out (~0.9 s after 0.75 s) and ends
        # silent; the 10 ms WAV follows it.
        midi_len = len(frames) - round(.01 * rate)
        assert 1.3 * rate < midi_len < 2.0 * rate, len(frames)
        assert max(map(abs, frames[midi_len - int(.01 * rate):midi_len])) < 1e-3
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
    # CC74 Brightness modulates filter cutoff (dark vs bright sawtooth lead).
    def hf_energy(cc74):
        song.write_bytes(midi(f"00 c0 51 00 b0 4a {cc74:02x} 00 90 39 64 60 80 39 00 00 ff 2f 00"))
        buf = array.array("f")
        buf.frombytes(subprocess.check_output([str(player), "-s", "24000", "-c", "1", str(song)]))
        seg = buf[2400:9600]
        return sum((seg[i] - seg[i - 1]) ** 2 for i in range(1, len(seg)))
    assert hf_energy(120) > 3 * hf_energy(10)

    def render(hexdata, rate=24000, channels=1):
        song.write_bytes(midi(hexdata))
        buf = array.array("f")
        buf.frombytes(subprocess.check_output([str(player), "-s", str(rate), "-c", str(channels),
                                               str(song)]))
        return buf

    # Headroom: four full-velocity centred voices at CC7=127 peak at the soft-clip knee (0.75),
    # velocity follows the squared (DLS) curve, and pan 64 is exactly centred.
    def flute(vel, channels=1):
        return render(f"00 c0 49 00 b0 07 7f 00 90 48 {vel:02x} 60 80 48 00 00 ff 2f 00",
                      channels=channels)
    loud = max(map(abs, flute(127)))
    assert 4 * loud < .8, loud
    assert max(map(abs, flute(64))) < .35 * loud
    stereo = flute(127, channels=2)
    assert max(abs(l - r) for l, r in zip(stereo[0::2], stereo[1::2])) < 1e-3 * loud

    # General MIDI controllers.
    def peak(audio):
        return max(map(abs, audio))
    def tone_energy(audio, hz, rate=24000):
        w, z, acc = cmath.exp(-2j * math.pi * hz / rate), 1, 0
        for v in audio:
            acc += v * z
            z *= w
        return abs(acc)
    # RPN 0 sets a 12-semitone bend range, so a full bend up plays A4 an octave up.
    bent = render("00 c0 49 00 b0 65 00 00 b0 64 00 00 b0 06 0c 00 e0 7f 7f "
                  "00 90 45 60 60 80 45 00 00 ff 2f 00")[2400:12000]
    assert tone_energy(bent, 880) > 5 * tone_energy(bent, 440 * 2 ** (2 / 12))
    # Channel volume starts at the GM default of 100.
    plain = peak(render("00 c0 49 00 90 48 7f 60 80 48 00 00 ff 2f 00"))
    at100 = peak(render("00 c0 49 00 b0 07 64 00 90 48 7f 60 80 48 00 00 ff 2f 00"))
    assert abs(plain / at100 - 1) < .01, plain / at100
    # CC121 leaves sound controllers (CC74) alone.
    def roughness(hexdata):
        seg = render(hexdata)[2400:9600]
        return sum((seg[i] - seg[i - 1]) ** 2 for i in range(1, len(seg)))
    dark = roughness("00 c0 51 00 b0 4a 0a 00 90 39 64 60 80 39 00 00 ff 2f 00")
    reset = roughness("00 c0 51 00 b0 4a 0a 00 b0 79 00 00 90 39 64 60 80 39 00 00 ff 2f 00")
    assert reset < 1.3 * dark, reset / dark
    # Mono On (CC126) implies All Notes Off ...
    mono = render("00 c0 50 00 90 45 60 30 b0 7e 00 81 40 ff 2f 00")
    assert rms(mono[2400:4800]) > 50 * rms(mono[24000:30000])
    # ... while All Notes Off leaves notes the sustain pedal holds sounding.
    pedal = render("00 c0 50 00 b0 40 7f 00 90 45 60 30 b0 7b 00 81 40 ff 2f 00")
    assert rms(pedal[24000:30000]) > .5 * rms(pedal[2400:4800])
    # With all 64 voices busy, a new note takes the quietest voice, not the oldest.
    # The oldest note is alone on the left; the other 63 are on the right, one barely audible.
    busy = ("00 b0 0a 00 00 b1 0a 7f 00 c0 10 00 c1 10 00 90 30 7f "
            + "".join(f"00 91 {n:02x} 7f " for n in range(50, 112))
            + "00 91 70 01 60 91 71 7f 60 ff 2f 00")
    left = render(busy, channels=2)[0::2]
    assert rms(left[13000:18000]) > .7 * rms(left[6000:11000])
    # A chord struck while all 64 voices are busy keeps every note: a voice still in
    # its attack counts at its peak, so the chord's notes don't steal one another.
    chord = ("00 b0 0a 00 00 b1 0a 7f 00 c0 10 00 c1 10 "
             + "".join(f"00 91 {n:02x} 7f " for n in range(48, 112))
             + "60 90 3c 7f 00 90 40 7f 00 90 43 7f 60 ff 2f 00")
    left = render(chord, channels=2)[0::2][14400:21600]
    energies = [tone_energy(left, hz) for hz in (261.63, 329.63, 392.0)]
    assert min(energies) > .3 * max(energies), energies

    # MIDI outside 8-384 kHz is refused (an unstable filter below, envelopes that
    # never end far above), with one message.
    for bad_rate in ("4000", "400000"):
        low = subprocess.run([str(player), "-s", bad_rate, str(song)], capture_output=True)
        assert low.returncode and b"8000 to 384000" in low.stderr and not low.stdout
        assert low.stderr.count(b"\n") == 1, low.stderr

    # CC121 releases a note the pedal was holding after its key-up.
    held = render("00 c0 50 00 b0 40 7f 00 90 45 60 18 80 45 00 18 b0 79 00 81 40 ff 2f 00")
    assert rms(held[2400:4800]) > 50 * rms(held[24000:30000])

    # Retriggering a sounding note and All Sound Off (CC120) leave no step.
    def max_step(audio, a, b):
        return max(abs(audio[i] - audio[i - 1]) for i in range(a, b))
    # E4 is mid-cycle at 0.5 s, so a hard cut there would jump by most of a full swing.
    for cut in ("00 90 40 60 60 80 40 00 00 90 40 60",  # same note again at 0.5 s
                "00 90 40 60 60 b0 78 00"):              # CC120 at 0.5 s
        flute = render("00 c0 49 " + cut + " 60 ff 2f 00")
        assert max_step(flute, 11950, 12300) < 1.5 * max_step(flute, 6000, 11800), cut

    # Drum noise keeps the same density per Hz at any rate (shaker = filtered noise).
    def band_density(rate):
        hit = render("00 99 46 64 60 89 46 00 00 ff 2f 00", rate)[:int(.05 * rate)]
        total = 0.0
        for hz in range(4000, 10000, 50):  # 120 bins keep the noise estimate within ~10%
            w, z, acc = cmath.exp(-2j * math.pi * hz / rate), 1, 0
            for v in hit:
                acc += v * z
                z *= w
            total += abs(acc) ** 2
        return total / rate ** 2
    ratio = band_density(96000) / band_density(48000)
    assert .8 < ratio < 1.5, ratio
    # Damage found in real files still plays: running status kept across a meta event,
    # a track without end-of-track, a file cut mid-event, fewer tracks than declared.
    def plays(data):
        song.write_bytes(data)
        out = array.array("f")
        out.frombytes(subprocess.check_output([str(player), "-s", "24000", "-c", "1", str(song)]))
        return rms(out[2400:4800]) > .01
    note = "00 c0 50 00 90 45 60 "
    whole = midi(note + "30 80 45 00 00 ff 2f 00")
    assert plays(midi(note + "00 ff 01 01 41 30 45 00 00 ff 2f 00"))
    assert plays(midi(note + "30 80 45 00"))
    assert plays(whole[:-1])  # cut inside the end-of-track event
    assert plays(whole[:8] + struct.pack(">HH", 1, 3) + whole[12:])

    # Bytes no file may hold, format 2, and files over 16 MiB are refused.
    for bad_data in (midi("00 45 60 00 ff 2f 00"),
                     chunk(b"MThd", struct.pack(">HHH", 2, 1, 96)) + whole[14:],
                     whole + bytes(16 << 20)):
        song.write_bytes(bad_data)
        bad = subprocess.run([str(player), str(song)], capture_output=True)
        assert bad.returncode and b"MIDI" in bad.stderr and not bad.stdout
print("MIDI timing, A4 tuning, running status, percussion, channel/rate conversion, CC121 pedal release, "
      "retrigger/CC120 declick, drum rate independence, mixed playlist and invalid input passed")

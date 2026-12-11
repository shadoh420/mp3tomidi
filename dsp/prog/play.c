/*-*- mode:c;indent-tabs-mode:nil;c-basic-offset:2;tab-width:8;coding:utf-8 -*-│
│ vi: set et ft=c ts=2 sts=2 sw=2 fenc=utf-8                               :vi │
╞══════════════════════════════════════════════════════════════════════════════╡
│ Copyright 2025 Justine Alexandra Roberts Tunney                              │
│                                                                              │
│ Permission to use, copy, modify, and/or distribute this software for         │
│ any purpose with or without fee is hereby granted, provided that the         │
│ above copyright notice and this permission notice appear in all copies.      │
│                                                                              │
│ THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL                │
│ WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED                │
│ WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE             │
│ AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL         │
│ DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR        │
│ PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER               │
│ TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR             │
│ PERFORMANCE OF THIS SOFTWARE.                                                │
╚─────────────────────────────────────────────────────────────────────────────*/
#include <cosmoaudio.h>
#include <getopt.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../midi.h"
#include "third_party/miniaudio/miniaudio.h"
#define OPL_IMPLEMENTATION
#include "../../vendor/opl.h"

/**
 * @fileoverview audio file player
 *
 * This program provides a command line interface for playing .wav,
 * .mp3, .flac, .ogg, and Standard MIDI Files on the system speaker.
 */

static volatile sig_atomic_t gotsig;

void onsig(int sig) {
  gotsig = sig;
}

void usage(FILE *f) {
  fprintf(f, "usage: play [-hrv] [-s 44100] [-c 2] FILE...\n"
             "formats: WAV, MP3, FLAC, Ogg Vorbis, MIDI (.mid/.midi)\n");
}

static int write_frames(struct CosmoAudio *ca, const float *pcm, int n, int channels) {
  while (n && !gotsig) {
    int available = 1;
    if (cosmoaudio_poll(ca, NULL, &available) < 0) return 0;
    int wrote = cosmoaudio_write(ca, pcm, n < available ? n : available);
    if (wrote <= 0) return 0;
    pcm += wrote * channels;
    n -= wrote;
  }
  return 1;
}

static int is_midi(const char *path) {
  unsigned char tag[4];
  FILE *file = fopen(path, "rb");
  if (!file) return 0;
  int midi = fread(tag, 1, 4, file) == 4 && !memcmp(tag, "MThd", 4);
  fclose(file);
  return midi;
}

enum { OPL_RATE = 49716 }; /* YMF262 clock / 288 */

static int render_until(struct CosmoAudio *ca, ma_data_converter *converter,
                        opl_t *opl, uint64_t frames, int channels) {
  short input[256 * 2];
  float output[512];
  while (frames && !gotsig) {
    int n = frames > 256 ? 256 : (int)frames;
    opl_render(opl, input, n, 1.0f);
    for (int pos = 0; pos < n && !gotsig;) {
      ma_uint64 in = n - pos, out = 512 / channels;
      if (ma_data_converter_process_pcm_frames(converter, input + 2 * pos, &in,
                                               output, &out) != MA_SUCCESS ||
          (!in && !out) || !write_frames(ca, output, out, channels)) return 0;
      pos += (int)in;
    }
    frames -= n;
  }
  return 1;
}

static int play_midi(struct CosmoAudio *ca, const char *path, int rate, int channels) {
  size_t count;
  struct midi_message *events;
  if (!midi_read_messages(path, &events, &count)) {
    fprintf(stderr, "%s: invalid or unsupported Standard MIDI File\n", path);
    return 0;
  }
  ma_data_converter_config config = ma_data_converter_config_init(
      ma_format_s16, ma_format_f32, 2, channels, OPL_RATE, rate);
  ma_data_converter converter;
  opl_t *opl = opl_create();
  int ok = 0;
  if (opl && ma_data_converter_init(&config, NULL, &converter) == MA_SUCCESS) {
    uint64_t frame = 0;
    unsigned volume[16], expression[16];
    unsigned char pedal[16] = {0}, held[16][128] = {{0}};
    for (int ch = 0; ch < 16; ++ch) {
      opl_midi_changeprog(opl, ch, 0);
      volume[ch] = expression[ch] = 127;
    }
    ok = 1;
    for (size_t i = 0; i < count && ok && !gotsig; ++i) {
      double target = events[i].seconds * OPL_RATE;
      if (target >= 0x1p64) { ok = 0; break; }
      uint64_t next = (uint64_t)(target + 0.5);
      ok = render_until(ca, &converter, opl, next - frame, channels);
      frame = next;
      int ch = events[i].status & 15;
      int a = events[i].value & 127, b = (events[i].value >> 8) & 127;
      switch (events[i].status & 0xf0) {
        case 0x80:
        case 0x90:
          if ((events[i].status & 0xf0) == 0x90 && b) {
            held[ch][a] = 0;
            opl_midi_noteon(opl, ch, a, b);
          } else if (pedal[ch]) {
            held[ch][a] = 1;
          } else {
            opl_midi_noteoff(opl, ch, a);
          }
          break;
        case 0xc0: opl_midi_changeprog(opl, ch, a); break;
        case 0xe0: opl_midi_pitchwheel(opl, ch, b * 2 + a / 64 - 128); break;
        case 0xb0:
          if (a == 7 || a == 11) {
            if (a == 7) volume[ch] = b;
            else expression[ch] = b;
            opl_midi_controller(opl, ch, 11, volume[ch] * expression[ch] / 127);
          } else if (a == 64) {
            pedal[ch] = b >= 64;
            if (!pedal[ch]) {
              for (int note = 0; note < 128; ++note) {
                if (held[ch][note]) opl_midi_noteoff(opl, ch, note);
              }
              memset(held[ch], 0, sizeof(held[ch]));
            }
          } else {
            opl_midi_controller(opl, ch, a, b);
          }
          break;
      }
    }
    if (ok && !gotsig) {
      for (int ch = 0; ch < 16; ++ch) opl_midi_controller(opl, ch, 123, 0);
      ok = render_until(ca, &converter, opl, OPL_RATE / 4, channels);
    }
    ma_data_converter_uninit(&converter, NULL);
  }
  if (opl) opl_destroy(opl);
  free(events);
  if (!ok) fprintf(stderr, "%s: MIDI playback failed\n", path);
  return ok;
}

int main(int argc, char *argv[]) {

  // parse flags
  int opt;
  int flag_repeat = 0;
  int flag_verbose = 0;
  int flag_channels = 2;
  int flag_samprate = 44100;
  while ((opt = getopt(argc, argv, "hrvc:s:")) != -1) {
    switch (opt) {
      case 'c':
        flag_channels = atoi(optarg);
        if (flag_channels < 1 || flag_channels > MA_MAX_CHANNELS) {
          fprintf(stderr, "error: invalid channel count\n");
          exit(1);
        }
        break;
      case 's':
        flag_samprate = atoi(optarg);
        if (flag_samprate < 1) {
          fprintf(stderr, "error: invalid sampling rate\n");
          exit(1);
        }
        break;
      case 'v':
        ++flag_verbose;
        break;
      case 'r':
        ++flag_repeat;
        break;
      case 'h':
        usage(stdout);
        exit(0);
      default:
        usage(stderr);
        exit(1);
    }
  }

  // open speaker
  if (optind == argc) { usage(stderr); return 1; }
  int status;
  struct CosmoAudio *ca;
  struct CosmoAudioOpenOptions cao = {0};
  cao.sizeofThis = sizeof(struct CosmoAudioOpenOptions);
  cao.deviceType = kCosmoAudioDeviceTypePlayback;
  cao.sampleRate = flag_samprate;
  cao.debugLog = flag_verbose > 1;
  cao.channels = flag_channels;
  status = cosmoaudio_open(&ca, &cao);
  if (status != COSMOAUDIO_SUCCESS) {
    fprintf(stderr, "failed to open speaker: %d\n", status);
    exit(1);
  }

  // intercept ctrl-c
  signal(SIGINT, onsig);

  // play files
  int exit_code = 0;
  do {
    for (int arg = optind; arg < argc; ++arg) {
      const char *fname = argv[arg];

      if (flag_verbose)
        fprintf(stderr, "playing %s\n", fname);

      if (gotsig) goto exit;
      if (is_midi(fname)) {
        if (!play_midi(ca, fname, flag_samprate, flag_channels)) {
          exit_code = 1;
          goto exit;
        }
        continue;
      }

      // create decoder
      ma_decoder_config decoderConfig =
          ma_decoder_config_init(ma_format_f32, flag_channels, flag_samprate);
      decoderConfig.resampling.algorithm = ma_resample_algorithm_linear;
      decoderConfig.resampling.linear.lpfOrder = 8;

      // open input file
      ma_decoder decoder;
      ma_result rc = ma_decoder_init_file(fname, &decoderConfig, &decoder);
      if (rc != MA_SUCCESS) {
        fprintf(stderr,
                "%s: failed to open audio file: %s (we support "
                ".wav, .mp3, .flac, .ogg, and MIDI)\n",
                fname, ma_result_description(rc));
        exit_code = 1;
        goto exit;
      }

      // decode audio and transfer to speaker
      while (!gotsig) {
        float buf[512];
        ma_uint64 got = 0;
        ma_uint64 max = sizeof(buf) / sizeof(*buf) / flag_channels;
        ma_decoder_read_pcm_frames(&decoder, buf, max, &got);
        if (!got)
          break;
        if (!write_frames(ca, buf, got, flag_channels)) {
          fprintf(stderr, "%s: audio output failed\n", fname);
          exit_code = 1;
          break;
        }
      }

      // cleanup
      ma_decoder_uninit(&decoder);
      if (exit_code) goto exit;
    }
  } while (!gotsig && flag_repeat);

  // we're done
exit:
  cosmoaudio_flush(ca);
  cosmoaudio_close(ca);
  exit(exit_code);
}

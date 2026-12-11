/* Headless CosmoAudio sink for the player's command-line regression test. */
#include <cosmoaudio.h>
#include <stdio.h>

static int channels;

COSMOAUDIO_ABI int cosmoaudio_open(struct CosmoAudio **ca,
                                  const struct CosmoAudioOpenOptions *options) {
  (void)ca;
  channels = options->channels;
  return 0;
}

COSMOAUDIO_ABI int cosmoaudio_write(struct CosmoAudio *ca, const float *p, int n) {
  (void)ca;
  return fwrite(p, channels * sizeof(float), n, stdout);
}

COSMOAUDIO_ABI int cosmoaudio_poll(struct CosmoAudio *ca, int *r, int *w) {
  (void)ca;
  (void)r;
  *w = 93; /* Exercise partial writes. */
  return 0;
}

COSMOAUDIO_ABI int cosmoaudio_flush(struct CosmoAudio *ca) {
  (void)ca;
  return fflush(stdout);
}

COSMOAUDIO_ABI int cosmoaudio_close(struct CosmoAudio *ca) {
  (void)ca;
  return 0;
}

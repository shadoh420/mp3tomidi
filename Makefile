#-*-mode:makefile-gmake;indent-tabs-mode:t;tab-width:8;coding:utf-8-*-┐
#── vi: set noet ft=make ts=8 sw=8 fenc=utf-8 :vi ────────────────────┘

COSMOCC_VERSION ?= 4.0.2
COSMOCC_SHA256SUM ?= 85b8c37a406d862e656ad4ec14be9f6ce474c1b436b9615e91a55208aced3f44
COSMOCC_DIR = .cosmocc/$(COSMOCC_VERSION)
COSMOCC ?= $(COSMOCC_DIR)/bin/cosmocc
COSMOCC_DEP := $(if $(findstring $(COSMOCC_DIR),$(COSMOCC)),$(COSMOCC_DIR),)

PREFIX ?= /usr/local
# Always build at -O2 (not -O3) and without FP contraction (no compiler-made fused
# multiply-adds) to preserve bit-exact floating-point output across platforms.
CFLAGS ?= -O2 -std=c11 -ffp-contract=off -Wall -Wextra -fopenmp -pthread

SRCS = \
	main.c \
	fft.c \
	resample.c \
	nn.c \
	retune.c \
	midi.c \
	tempo.c \
	enhance.c \
	independent.c

HDRS = \
	enhance.h \
	features.h \
	fft.h \
	independent.h \
	midi.h \
	nn.h \
	resample.h \
	retune.h \
	tempo.h \
	vendor/dr_mp3.h

OBJS = $(SRCS:%.c=o/%.o)
TARGET = o/mp3tomidi

.PHONY: all cosmocc check install clean distclean

all: $(TARGET)

# The standalone SDK ships CosmoAudio. Reuse the same decoder sources as
# Cosmopolitan's play command, with all objects built in this checkout.
COSMO_SRC ?= ../cosmopolitan
PLAY_DECODERS = o/play-miniaudio.o o/play-vorbis.o
PLAY_DEFS = -DMA_NO_ENGINE -DMA_NO_NODE_GRAPH -DMA_NO_RESOURCE_MANAGER -DMA_NO_ENCODING -DMA_NO_GENERATION
# Windows-hosted cosmocc 3.9.2/4.0.2 GCC cc1 can intermittently hit
# upstream Cosmopolitan issue #1522 on large TUs under heavy parallel load;
# override PLAY_DECODER_OPT (e.g. "-O2 -mclang") if needed.
PLAY_DECODER_OPT ?= -O2
# The player needs no OpenMP. It builds with Cosmopolitan's own language
# flags, and its sources use Cosmopolitan's root-relative includes: libc/
# comes from the SDK, dsp/midi/ from here, and miniaudio from the source
# checkout, searched last so it never shadows the SDK's headers.
PLAY_CFLAGS = -O2 -std=gnu23 -D_COSMO_SOURCE -Wall -Wextra -iquote . -idirafter$(COSMO_SRC)
PYTHON ?= $(if $(filter Windows_NT,$(OS)),python,python3)
.PHONY: play
play: o/play$(if $(filter Windows_NT,$(OS)),.exe)

o/play-miniaudio.o: $(COSMO_SRC)/third_party/miniaudio/miniaudio.c $(COSMO_SRC)/third_party/miniaudio/miniaudio.h $(COSMO_SRC)/third_party/stb/stb_vorbis.h Makefile | $(COSMOCC_DEP)
	@mkdir -p o
	$(COSMOCC) $(PLAY_DECODER_OPT) $(PLAY_DEFS) -iquote $(COSMO_SRC) -c $< -o $@

o/play-vorbis.o: $(COSMO_SRC)/third_party/stb/stb_vorbis.c | $(COSMOCC_DEP)
	@mkdir -p o
	$(COSMOCC) -O2 -c $< -o $@

PLAY_MIDI = o/dsp/midi/midisynth.o o/dsp/midi/smf.o

o/dsp/midi/%.o: dsp/midi/%.c dsp/midi/%.h Makefile | $(COSMOCC_DEP)
	@mkdir -p $(dir $@)
	$(COSMOCC) $(PLAY_CFLAGS) -c $< -o $@

o/play.o: dsp/prog/play.c dsp/midi/midisynth.h dsp/midi/smf.h $(COSMO_SRC)/third_party/miniaudio/miniaudio.h Makefile | $(COSMOCC_DEP)
	@mkdir -p o
	$(COSMOCC) $(PLAY_CFLAGS) $(PLAY_DEFS) -DMA_NO_DEVICE_IO -DMA_NO_RUNTIME_LINKING -c $< -o $@

o/play o/play.exe: o/play.o $(PLAY_MIDI) $(PLAY_DECODERS)
	$(COSMOCC) $(PLAY_CFLAGS) -o $@ $^

.PHONY: check-play
check-play: o/check-play$(if $(filter Windows_NT,$(OS)),.exe)
	$(PYTHON) tests/check_play.py $<

o/check-play o/check-play.exe: tests/play_sink.c o/play.o $(PLAY_MIDI) $(PLAY_DECODERS)
	$(COSMOCC) $(PLAY_CFLAGS) -o $@ $^

$(COSMOCC_DIR):
	sh build/download-cosmocc.sh $(COSMOCC_DIR) $(COSMOCC_VERSION) $(COSMOCC_SHA256SUM)

cosmocc: $(COSMOCC_DIR)

o/%.o: %.c $(HDRS) | $(COSMOCC_DEP)
	@mkdir -p $(dir $@)
	$(COSMOCC) $(CFLAGS) -c -o $@ $<

$(TARGET): $(OBJS) | $(COSMOCC_DEP)
	@mkdir -p $(dir $@)
	$(COSMOCC) $(CFLAGS) -o $@ $(OBJS)

check: $(TARGET)
	./$(TARGET) --help >/dev/null

install: $(TARGET)
	mkdir -p $(DESTDIR)$(PREFIX)/bin
	cp $(TARGET) $(DESTDIR)$(PREFIX)/bin/mp3tomidi
	chmod 755 $(DESTDIR)$(PREFIX)/bin/mp3tomidi

clean:
	rm -rf o

distclean: clean
	rm -rf .cosmocc

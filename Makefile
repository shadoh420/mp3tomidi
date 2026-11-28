#-*-mode:makefile-gmake;indent-tabs-mode:t;tab-width:8;coding:utf-8-*-┐
#── vi: set noet ft=make ts=8 sw=8 fenc=utf-8 :vi ────────────────────┘

COSMOCC_VERSION ?= 4.0.2
COSMOCC_SHA256SUM ?= 85b8c37a406d862e656ad4ec14be9f6ce474c1b436b9615e91a55208aced3f44
COSMOCC_DIR = .cosmocc/$(COSMOCC_VERSION)
COSMOCC ?= $(COSMOCC_DIR)/bin/cosmocc
COSMOCC_DEP := $(if $(findstring $(COSMOCC_DIR),$(COSMOCC)),$(COSMOCC_DIR),)

PREFIX ?= /usr/local
# Always build at -O2 (not -O3) to preserve bit-exact floating-point output across platforms.
CFLAGS ?= -O2 -std=c11 -Wall -Wextra -pthread

SRCS = \
	main.c \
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

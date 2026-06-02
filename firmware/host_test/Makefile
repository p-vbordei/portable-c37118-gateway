# Build and run the C-port codec tests on the host (no ESP-IDF needed).
#
#   make        # compile + run
#   make clean

CC ?= cc
CORE := ../components/c37118
CFLAGS := -std=c99 -Wall -Wextra -O2 -I$(CORE)/include
SRC := \
	$(CORE)/src/c37118_crc.c \
	$(CORE)/src/c37118_framing.c \
	$(CORE)/src/c37118_decoder.c \
	test_decoder.c

test_decoder: $(SRC)
	$(CC) $(CFLAGS) $(SRC) -lm -o $@

.PHONY: test
test: test_decoder
	./test_decoder

.PHONY: clean
clean:
	rm -f test_decoder

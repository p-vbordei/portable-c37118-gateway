# The portable protocol core. Pure C99 with no ESP-IDF dependencies, so the
# exact same sources compile under firmware/host_test/ with plain gcc.
idf_component_register(
    SRCS "src/c37118_crc.c"
         "src/c37118_framing.c"
         "src/c37118_decoder.c"
    INCLUDE_DIRS "include"
)

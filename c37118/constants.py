"""Magic numbers from IEEE Std C37.118.2-2011, in one place.

Keeping every bitmask and code here (rather than sprinkled through the codec)
means the parser reads like the standard's frame tables, and there is exactly
one place to look when something on the wire doesn't match.
"""

# --- SYNC word -------------------------------------------------------------
# Every frame begins with the byte 0xAA, followed by a type/version byte:
#   bit 7    : reserved (0)
#   bits 6-4 : frame type
#   bits 3-0 : version number
SYNC_BYTE = 0xAA

FRAME_TYPE_DATA = 0b000
FRAME_TYPE_HEADER = 0b001
FRAME_TYPE_CFG1 = 0b010
FRAME_TYPE_CFG2 = 0b011
FRAME_TYPE_CMD = 0b100
FRAME_TYPE_CFG3 = 0b101

VERSION_2005 = 1
VERSION_2011 = 2


def sync_second_byte(frame_type: int, version: int = VERSION_2011) -> int:
    """Build the second SYNC byte from a frame type + version."""
    return ((frame_type & 0x07) << 4) | (version & 0x0F)


def frame_type_from_sync(second_byte: int) -> int:
    """Extract the frame-type field from the second SYNC byte."""
    return (second_byte >> 4) & 0x07


# --- Command frame CMD codes (Table 8) ------------------------------------
CMD_DATA_OFF = 0x0001  # turn OFF transmission of data frames
CMD_DATA_ON = 0x0002   # turn ON transmission of data frames
CMD_SEND_HDR = 0x0003  # send the header frame
CMD_SEND_CFG1 = 0x0004  # send CFG-1
CMD_SEND_CFG2 = 0x0005  # send CFG-2
CMD_SEND_CFG3 = 0x0006  # send CFG-3 (2011)

# --- FORMAT word bitmasks (per-PMU, in CFG frames) ------------------------
# These four bits decide how every numeric field in the DATA frame is laid out,
# which is exactly why a data frame cannot be parsed without its config frame.
FORMAT_FREQ_FLOAT = 0x0001    # bit 0: FREQ/DFREQ  0=16-bit int, 1=float32
FORMAT_ANALOG_FLOAT = 0x0002  # bit 1: analogs     0=16-bit int, 1=float32
FORMAT_PHASOR_FLOAT = 0x0004  # bit 2: phasors     0=16-bit int, 1=float32
FORMAT_PHASOR_POLAR = 0x0008  # bit 3: phasors     0=rectangular, 1=polar

# --- FNOM word ------------------------------------------------------------
FNOM_50HZ = 0x0001  # bit 0: 0 => 60 Hz nominal, 1 => 50 Hz nominal

# --- PHUNIT word ----------------------------------------------------------
# Most significant byte = measurement kind; lower 24 bits = scale factor in
# units of 1e-5 (volts or amps) per integer count.
PHUNIT_CURRENT_FLAG = 0x01  # value of the MSB when the phasor is a current

# --- FRACSEC / TIME_BASE --------------------------------------------------
# FRACSEC is 32 bits: the top byte carries the Message Time Quality flags and
# the lower 24 bits are the raw fraction count. The actual fraction of a second
# is (raw & FRACSEC_MASK) / TIME_BASE.
FRACSEC_MASK = 0x00FFFFFF
TIME_BASE_MASK = 0x00FFFFFF
DEFAULT_TIME_BASE = 1_000_000  # 1 microsecond resolution -- the common choice

# --- STAT word (per-PMU, in DATA frames) ----------------------------------
# We only decode the two flags the dashboard cares about; the rest are left raw.
STAT_DATA_ERROR_SHIFT = 14  # bits 15-14: 00 = good measurement
STAT_DATA_ERROR_MASK = 0x3
STAT_SYNC_LOST_BIT = 13     # bit 13: 0 = PMU in sync with time source

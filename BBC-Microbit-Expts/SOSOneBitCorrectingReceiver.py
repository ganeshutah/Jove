"""Receive SOS in Morse over the micro:bit radio, correct one bit, and report.

Flash this to the SECOND micro:bit. It listens from the moment it powers on and
needs no buttons: the first board, running SOSOneBitCorrecting.py, broadcasts
every bit you press, and this one decodes the stream and shows the same three
verdicts.

NOT BLUETOOTH

The micro:bit radio is the Nordic chip's own 2.4 GHz packet mode, which
MicroPython exposes as the `radio` module. It is not Bluetooth: there is no
pairing, no connection and no acknowledgement. A sender broadcasts, and whoever
is tuned to the same group hears it. MicroPython cannot use BLE and this radio
at the same time, which is why micro:bit-to-micro:bit traffic goes this way.

Both boards must set the same RADIO_GROUP. Nothing here talks to a phone.

WHAT IT DOES WITH WHAT IT HEARS

The decoder in this file is the same machine as the transmitter's -- the same
DELTA, the same two reset edges, the same missing entries for a second error.
It is not told whether a block was good; it works that out itself, which is the
whole point: error correction belongs at the receiving end.

  clean block        a checkmark, held, then cleared, and a long happy melody
  one bit corrected  a checkmark then an X; one happy sound, one sad
  second wrong bit   two X in succession, then a long sad melody

While a block arrives the nine bits fill a 3x3 grid, one row per run -- the
first S, the O, the last S -- and the corrected bit stays dim.

A LOST PACKET IS NOT A BIT ERROR

The radio drops packets. That is an *erasure* at the packet level, and it is a
different thing from the bit errors this code corrects: lose one and every
later bit of the block sits at the wrong position, so a naive decoder would
report a confident, wrong verdict.

So each packet carries the position its bit belongs at. If that does not match
where this decoder has got to, a packet went missing: it shows "?" and waits
for the next block to start rather than decoding a shifted one. Position 0 is
always a safe place to re-lock, which is also how this board copes with being
switched on halfway through a block.

PLAYING

  nothing to press    it listens from power-on; a lit top-right pixel
                      means powered, radio on, nothing arriving yet
  Shake               forget any part-received block and wait for a fresh one

FLASHING IT

Copy this file to the second micro:bit as main.py -- with the Python editor at
python.microbit.org, with Mu, or with

    uflash SOSOneBitCorrectingReceiver.py "/Volumes/MICROBIT 1"

Mind the volume name: with two boards attached, the second mounts as
"MICROBIT 1". Needs a micro:bit V2 for audio.
"""

from microbit import *
import audio
import music
import radio


TARGET = "000111000"       # ... --- ...   with 1 a dash and 0 a dot
MAXD = 1                   # corrections allowed PER BLOCK
RUN_WIDTH = 3              # the codeword is three runs of three

RADIO_GROUP = 7            # must match the transmitter's
RADIO_POWER = 6

BIT_MSG_TAG = "B"          # B, the position in the block, then the bit
RESET_MSG = "R"            # the transmitter abandoned its run

HOLD_MS = 1200             # the clean-block checkmark is "held for long"
FLASH_MS = 400             # each glyph in the other two verdicts
GAP_MS = 180               # blank between glyphs, so two X read as two
LOST_MS = 300              # how long the "?" stays up

HAPPY_LONG = ["C5:4", "E5:4", "G5:4", "C6:8"]
SAD_LONG = ["G4:4", "E4:4", "C4:8", "A3:12"]

# The reachable part of the notebook's layered NFA -- identical to the
# transmitter's table, because it is the same machine. A state S_p<i>_d<k> is i
# bits into the block with k corrections spent; the start state is called I.
DELTA = {
    # bit 0 of the block -- first S, expecting '0' (dot)
    ("I", "0"): "S_p1_d0",
    ("I", "1"): "S_p1_d1",   # the one correction
    # bit 1 of the block -- first S, expecting '0' (dot)
    ("S_p1_d0", "0"): "S_p2_d0",
    ("S_p1_d0", "1"): "S_p2_d1",   # the one correction
    ("S_p1_d1", "0"): "S_p2_d1",
    #  ("S_p1_d1", "1") absent -- the second error, so the run dies
    # bit 2 of the block -- first S, expecting '0' (dot)
    ("S_p2_d0", "0"): "S_p3_d0",
    ("S_p2_d0", "1"): "S_p3_d1",   # the one correction
    ("S_p2_d1", "0"): "S_p3_d1",
    #  ("S_p2_d1", "1") absent -- the second error, so the run dies
    # bit 3 of the block -- O, expecting '1' (dash)
    ("S_p3_d0", "1"): "S_p4_d0",
    ("S_p3_d0", "0"): "S_p4_d1",   # the one correction
    ("S_p3_d1", "1"): "S_p4_d1",
    #  ("S_p3_d1", "0") absent -- the second error, so the run dies
    # bit 4 of the block -- O, expecting '1' (dash)
    ("S_p4_d0", "1"): "S_p5_d0",
    ("S_p4_d0", "0"): "S_p5_d1",   # the one correction
    ("S_p4_d1", "1"): "S_p5_d1",
    #  ("S_p4_d1", "0") absent -- the second error, so the run dies
    # bit 5 of the block -- O, expecting '1' (dash)
    ("S_p5_d0", "1"): "S_p6_d0",
    ("S_p5_d0", "0"): "S_p6_d1",   # the one correction
    ("S_p5_d1", "1"): "S_p6_d1",
    #  ("S_p5_d1", "0") absent -- the second error, so the run dies
    # bit 6 of the block -- last S, expecting '0' (dot)
    ("S_p6_d0", "0"): "S_p7_d0",
    ("S_p6_d0", "1"): "S_p7_d1",   # the one correction
    ("S_p6_d1", "0"): "S_p7_d1",
    #  ("S_p6_d1", "1") absent -- the second error, so the run dies
    # bit 7 of the block -- last S, expecting '0' (dot)
    ("S_p7_d0", "0"): "S_p8_d0",
    ("S_p7_d0", "1"): "S_p8_d1",   # the one correction
    ("S_p7_d1", "0"): "S_p8_d1",
    #  ("S_p7_d1", "1") absent -- the second error, so the run dies
    # bit 8 of the block -- last S, expecting '0' (dot)
    ("S_p8_d0", "0"): "F_p9_d0",
    ("S_p8_d0", "1"): "F_p9_d1",   # the one correction
    ("S_p8_d1", "0"): "F_p9_d1",
    #  ("S_p8_d1", "1") absent -- the second error, so the run dies
}

# The two reset edges, F_p9_d<k> : '' -> I. Taking one means a block landed.
EPS = {
    "F_p9_d0": "I",        # delivered clean
    "F_p9_d1": "I",        # delivered with its one correction spent
}

Q0 = "I"
WAIT = "wait"              # not a machine state: "waiting for a block to start"

# What one received bit did.
NOTHING = 0                # mid-block, nothing to report yet
CLEAN = 1
CORRECTED = 2
DEAD = 3
LOST = 4                   # a packet went missing; we are out of step


def pos_and_dings(state):
    """Recover (bits consumed, corrections spent) from a state name."""
    if state == Q0:
        return 0, 0
    return int(state[state.index("p") + 1]), int(state[state.index("d") + 1])


def step(state, symbol):
    """Take one bit. Returns (next state, cost of a finished block, dinged?).

    The next state is None exactly when the bit was a second error. The middle
    value is None unless this bit completed a block, in which case it is 0 for
    a clean block or 1 for a corrected one -- read off before the reset edge,
    because the reset is precisely what forgets it.

    No hardware here, so this is testable off the device.
    """
    _, before = pos_and_dings(state)

    key = (state, symbol)
    if key not in DELTA:
        return None, None, True            # second error: nowhere to go

    nxt = DELTA[key]
    _, after = pos_and_dings(nxt)
    dinged = after > before

    if nxt in EPS:
        return EPS[nxt], after, dinged     # block delivered; cost is `after`
    return nxt, None, dinged


def parse(msg):
    """Decode a packet. Returns ("bit", pos, bit), ("reset", 0, "") or None.

    None covers anything this program did not expect -- a stray packet from
    another group, or one that arrived mangled. Ignoring it is the right move:
    the position check below will catch any gap it leaves.
    """
    if msg == RESET_MSG:
        return "reset", 0, ""
    if (len(msg) == 3 and msg[0] == BIT_MSG_TAG
            and "0" <= msg[1] <= "8" and msg[2] in ("0", "1")):
        return "bit", int(msg[1]), msg[2]
    return None


def receive_bit(state, corrected_at, pos, bit):
    """Fold one received bit into the decoder.

    Returns (state, corrected_at, what happened).

    `pos` is where the sender says this bit belongs. Position 0 starts a block
    and is always a safe place to re-lock. Any other position that disagrees
    with where we have got to means a packet was lost, so we report LOST and
    wait for the next block rather than decode a shifted one.
    """
    if pos == 0:                           # a block is starting
        state, corrected_at = Q0, -1
    elif state == WAIT:
        return WAIT, -1, NOTHING           # still waiting for a boundary
    else:
        here, _ = pos_and_dings(state)
        if pos != here:
            return WAIT, -1, LOST          # a packet went missing

    nxt, cost, dinged = step(state, bit)

    if nxt is None:                        # the second error
        return WAIT, -1, DEAD
    if dinged:
        corrected_at = pos
    if cost is not None:                   # a block has landed
        return nxt, -1, CLEAN if cost == 0 else CORRECTED
    return nxt, corrected_at, NOTHING


def draw_block(pos, corrected_at, dings):
    """The nine bits as a 3x3 grid, one row per run; the corrected bit dim."""
    display.clear()
    for k in range(pos):
        display.set_pixel(k % RUN_WIDTH, k // RUN_WIDTH,
                          4 if k == corrected_at else 9)
    if dings:
        display.set_pixel(4, 4, 6)         # the allowance is spent


def draw_listening():
    """Nothing in flight: a bright corner pixel, so the board reads as alive.

    Full brightness, because a dim pixel is invisible in a lit room, which
    defeats the whole point of having an indicator.

    The top-right corner is deliberate: the 3x3 grid of a block in flight uses
    only columns 0..2 and rows 0..2, and the spent-allowance marker sits at
    (4, 4), so (4, 0) belongs to nothing else and cannot be mistaken for a bit.
    """
    display.clear()
    display.set_pixel(4, 0, 9)


def verdict_clean():
    display.show(Image.YES)
    sleep(HOLD_MS)
    display.clear()
    music.play(HAPPY_LONG, wait=False)


def verdict_corrected():
    display.show(Image.YES)
    audio.play(Sound.HAPPY, wait=True)
    sleep(GAP_MS)
    display.show(Image.NO)
    audio.play(Sound.SAD, wait=True)
    sleep(GAP_MS)
    display.clear()


def verdict_dead():
    for _ in range(2):
        display.show(Image.NO)
        sleep(FLASH_MS)
        display.clear()
        sleep(GAP_MS)
    music.play(SAD_LONG, wait=True)


def verdict_lost():
    """Not a bit error: a packet never arrived, so we cannot judge the block."""
    display.show("?")
    sleep(LOST_MS)
    display.clear()


def report(what):
    if what == CLEAN:
        verdict_clean()
    elif what == CORRECTED:
        verdict_corrected()
    elif what == DEAD:
        verdict_dead()
    elif what == LOST:
        verdict_lost()


def main():
    radio.config(group=RADIO_GROUP, power=RADIO_POWER)
    radio.on()

    display.scroll("RX", delay=90)
    draw_listening()

    state = WAIT               # we may have powered on mid-block
    corrected_at = -1
    blocks = 0

    while True:
        if accelerometer.was_gesture("shake"):
            state, corrected_at, blocks = WAIT, -1, 0
            draw_listening()

        msg = radio.receive()
        if msg is None:
            sleep(10)   # Yield briefly instead of busy-waiting continuously.
            continue

        parsed = parse(msg)
        if parsed is None:
            continue           # not ours, or mangled: let the position check catch it

        kind, pos, bit = parsed
        if kind == "reset":
            state, corrected_at = WAIT, -1
            draw_listening()
            continue

        state, corrected_at, what = receive_bit(state, corrected_at, pos, bit)

        if what in (CLEAN, CORRECTED):
            blocks += 1
        report(what)

        if state == WAIT:
            draw_listening()
        else:
            here, dings = pos_and_dings(state)
            draw_block(here, corrected_at, dings)


# "builtins" supports the Device Simulator Express environment used here.
if __name__ == "__main__" or __name__ == "builtins":
    main()

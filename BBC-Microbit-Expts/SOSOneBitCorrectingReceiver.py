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

The radio drops packets, and that is an *erasure*: a bit that never arrived,
which is a different animal from a bit that arrived wrong. Lose one and every
later bit of the block sits at the wrong position, so a decoder that ignored
the possibility would report a confident, wrong verdict -- the worst failure
available to it.

So each packet carries the position its bit belongs at, and comparing that with
where this decoder has got to is what makes a hole visible at all.

AND AN ERASURE IS CHEAPER THAN A SUBSTITUTION

Once a hole is visible it can usually be repaired for free, which is the real
lesson here. Two things are known about a missing bit: *where* it was, from the
positions in the surrounding packets, and *what* it had to be, because a block
has exactly one valid value. So the decoder supplies the codeword's bit and
carries on with its correction budget untouched.

That is the general rule, not a quirk of this board. Being told where the
damage is makes it about twice as cheap to repair: a code of minimum distance d
corrects (d-1)/2 substitutions but d-1 erasures.

Filling is capped at MAX_ERASED bits per block, which is a choice rather than a
limit -- with one valid codeword any number of known holes could be filled. Past
the cap the board shows "?" and declines to judge, because a verdict on a block
it mostly invented would be worse than admitting it cannot tell. Position 0 is
always a safe place to re-lock, which is also how this board copes with being
switched on halfway through a block.

  E then a digit     a block landed with that many bits filled in
  ?                  too much missing; no verdict offered

To see all of this without a second person, hold B on the transmitter at
startup: it runs the scripted demo over a channel that deliberately drops
packets.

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
MAXD = 1                   # substitutions corrected PER BLOCK
N_BITS = 9                 # bits in a block
RUN_WIDTH = 3              # the codeword is three runs of three

# Erasures filled in per block before we give up and refuse to judge it. This
# is a choice, not a limit the code imposes: with a single valid codeword any
# number of known-position erasures could be filled. The cap is there so the
# board never claims to have delivered a block it mostly invented.
MAX_ERASED = 2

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

# What a received bit did. An event is (kind, substitutions, erasures filled).
DELIVERED = 1              # a block landed; the two counts say what it cost
DEAD = 2                   # a second wrong bit: nothing can be done with it
LOST = 3                   # too much missing to reconstruct; cannot judge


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


def fill(state, frm, upto):
    """Supply the bits the codeword says belong at positions frm..upto-1.

    This is erasure decoding, and it is why a lost packet costs less than a
    wrong one. We know *where* the hole is, because the position rides in every
    packet, and we know *what* belongs there, because a block has exactly one
    valid value, TARGET. So we feed the expected bit: the machine takes its
    no-ding edge and the correction budget is untouched.

    Returns (state, the finished block's substitution count or None). The count
    is not None only when the fill ran to the end of a block.
    """
    cost = None
    for k in range(frm, upto):
        state, c, _ = step(state, TARGET[k])
        if c is not None:
            cost = c
    return state, cost


def receive_bit(state, corrected_at, erased, pos, bit):
    """Fold one received bit into the decoder.

    Returns (state, corrected_at, erasures so far this block, events), where
    events is a tuple -- empty mid-block, and able to hold two when one packet
    both finishes the previous block and starts the next.

    `pos` is where the sender says this bit belongs, and comparing it with
    where we have got to is what makes lost packets visible at all. A gap we
    are willing to guess at gets filled from the codeword; a gap too wide for
    MAX_ERASED is refused, because a verdict on a block we invented is worse
    than admitting we cannot judge it.
    """
    events = ()

    if state == WAIT:
        if pos != 0:
            return WAIT, -1, 0, ()         # still waiting for a boundary
        state, corrected_at, erased = Q0, -1, 0

    else:
        here, _ = pos_and_dings(state)

        if pos == 0 and here != 0:
            # A new block has begun while we were still in one: the tail of the
            # old block never arrived. Fill it if that is a small enough guess,
            # deliver it, and start the new block either way.
            missing = N_BITS - here
            if missing <= MAX_ERASED - erased:
                state, cost = fill(state, here, N_BITS)
                events += ((DELIVERED, cost, erased + missing),)
            else:
                events += ((LOST, 0, 0),)
            state, corrected_at, erased = Q0, -1, 0

        elif pos > here:
            # A hole inside this block.
            missing = pos - here
            if missing > MAX_ERASED - erased:
                return WAIT, -1, 0, ((LOST, 0, 0),)
            state, _ = fill(state, here, pos)
            erased += missing

        elif pos < here:
            # Out of order or duplicated: nothing sound to reconstruct from.
            return WAIT, -1, 0, ((LOST, 0, 0),)

    nxt, cost, dinged = step(state, bit)

    if nxt is None:                        # the second wrong bit
        return WAIT, -1, 0, events + ((DEAD, 0, 0),)
    if dinged:
        corrected_at = pos
    if cost is not None:                   # a block has landed
        return nxt, -1, 0, events + ((DELIVERED, cost, erased),)
    return nxt, corrected_at, erased, events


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


def verdict_filled(n):
    """A block landed, but n of its bits never arrived and we supplied them.

    Shown apart from the substitution verdict, and with its own sound, because
    it is a different event: not "a bit was wrong and we fixed it" but "a bit
    was missing and we knew what it had to be".
    """
    display.show("E")
    sleep(FLASH_MS)
    display.show(str(n))
    sleep(FLASH_MS)
    display.clear()
    audio.play(Sound.MYSTERIOUS, wait=True)


def verdict_lost():
    """Too much missing to reconstruct, so we decline to judge the block."""
    display.show("?")
    sleep(LOST_MS)
    display.clear()


def verdict_delivered(dings, erased):
    """Report a block that landed, and what it cost to land it."""
    if dings == 0 and erased == 0:
        verdict_clean()
        return
    if dings:
        verdict_corrected()
    if erased:
        verdict_filled(erased)


def report(event):
    kind, dings, erased = event
    if kind == DELIVERED:
        verdict_delivered(dings, erased)
    elif kind == DEAD:
        verdict_dead()
    elif kind == LOST:
        verdict_lost()


def main():
    radio.config(group=RADIO_GROUP, power=RADIO_POWER)
    radio.on()

    display.scroll("RX", delay=90)
    draw_listening()

    state = WAIT               # we may have powered on mid-block
    corrected_at = -1
    erased = 0
    blocks = 0

    while True:
        if accelerometer.was_gesture("shake"):
            state, corrected_at, erased, blocks = WAIT, -1, 0, 0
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
            state, corrected_at, erased = WAIT, -1, 0
            draw_listening()
            continue

        state, corrected_at, erased, events = receive_bit(
            state, corrected_at, erased, pos, bit)

        for event in events:
            if event[0] == DELIVERED:
                blocks += 1
            report(event)

        if state == WAIT:
            draw_listening()
        else:
            here, dings = pos_and_dings(state)
            draw_block(here, corrected_at, dings)


# "builtins" supports the Device Simulator Express environment used here.
if __name__ == "__main__" or __name__ == "builtins":
    main()

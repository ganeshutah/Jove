"""Send SOS in Morse to a BBC micro:bit V2, one bit at a time, and be forgiven once.

Button A sends a dot; Button B sends a dash.

SOS is `... --- ...`. Writing 1 for a dash and 0 for a dot, that is nine bits:

    0 0 0   1 1 1   0 0 0
      S       O       S

You transmit that block over and over. The receiver inside the micro:bit is the
machine of

    Concept-Notebooks/Chapter8-RE/Concept-SOS-Morse-Code-One-Bit-Correcting/

which forgives **one** wrong bit in each repetition and resets that allowance at
every block boundary. A second wrong bit in the same block cannot be corrected,
and the transmission dies there.

WHAT YOU SEE, PER BLOCK

  clean block        a checkmark, held, then cleared, and a long happy sound
  one bit corrected  a checkmark and then an X; one happy sound, one sad
  second wrong bit   two X in succession, and a long sad sound

Those are the machine's only three outcomes at a one-bit budget: a block
delivered at distance 0, a block delivered at distance 1, and a block that
cannot be delivered at all.

WHILE A BLOCK IS IN FLIGHT

The nine bits are laid out as a 3x3 grid, one row per run, which is exactly how
the codeword is built:

    row 0   the first S     . . .
    row 1   the O           - - -
    row 2   the last S      . . .

A bit lights up as it arrives. The corrected bit, if there is one, stays **dim**
rather than bright, so you can see where the receiver quietly put things right.
The pixel in the bottom-right corner is lit once the block's one correction has
been spent -- after that, any wrong bit is fatal.

THE MACHINE

DELTA is the reachable part of the notebook's layered NFA: a state name records
how far into the block we are and how many corrections are spent, so "S_p4_d1"
is four bits in with the correction used up. EPS holds the notebook's two reset
edges. The table is deliberately **partial** -- the eight (state, symbol) pairs
that would be a second correction are absent, and that absence is how a run
dies. It is the notebook's "the token has nowhere to go", in a dict.

PLAYING

  Button A           dot   (0)
  Button B           dash  (1)
  Shake              abandon this transmission and start a fresh one

The mode chosen is spelt out at startup: TX, DEMO or LOSSY.
  Hold A at startup  demo: a scripted stream that shows all three outcomes
                     without you pressing anything. A press held at power-on
                     or made while "SOS" scrolls both count
  Hold B at startup  the same demo, but over a channel that drops the packets
                     listed in DROPS, so a receiver has erasures to deal with

FLASHING IT

Copy this file to the micro:bit as main.py -- with the Python editor at
python.microbit.org, with Mu, or with

    uflash SOSOneBitCorrecting.py "/Volumes/MICROBIT"

Needs a micro:bit V2 for audio.

ON THE AIR

Every bit you send is also broadcast over the micro:bit radio, so a second
micro:bit running SOSOneBitCorrectingReceiver.py decodes the same stream and
shows the same verdicts. That radio is NOT Bluetooth -- it is the Nordic chip's
own 2.4 GHz packet mode, which MicroPython exposes as the `radio` module. No
pairing, no connection, no acknowledgement: `radio.send` simply puts a packet
in the air and returns.

Which means the thing you most want is free. With no second micro:bit, or with
it switched off or out of range, this program behaves exactly as it did before
-- nothing waits for a listener and nothing fails when there is none. You can
ignore the radio entirely and the game is unchanged.

Both boards must use the same RADIO_GROUP. The position of each bit travels
with it, so a receiver that drops a packet can tell, instead of silently
decoding a block that has shifted under it.
"""

from microbit import *
import audio
import music
import radio


TARGET = "000111000"       # ... --- ...   with 1 a dash and 0 a dot
MAXD = 1                   # corrections allowed PER BLOCK
RUN_WIDTH = 3              # the codeword is three runs of three

# How long the glyphs stay up, in milliseconds.  Tune to taste.
HOLD_MS = 1200             # the clean-block checkmark is "held for long"
FLASH_MS = 400             # each glyph in the other two verdicts
GAP_MS = 180               # blank between glyphs, so two X read as two
DEMO_MS = 260              # delay between symbols in demo mode

RADIO_GROUP = 7            # 0..255; the receiver must use the same number
RADIO_POWER = 6            # 0..7; 6 is the default, 7 for a bit more range

BIT_MSG = "B%d%s"          # B, the position in the block, then the bit
RESET_MSG = "R"            # the transmitter abandoned its run

HAPPY_LONG = ["C5:4", "E5:4", "G5:4", "C6:8"]
SAD_LONG = ["G4:4", "E4:4", "C4:8", "A3:12"]

# The reachable part of the notebook's layered NFA.  A state S_p<i>_d<k> is i
# bits into the block with k corrections spent, so k <= i always; the start
# state is called I rather than S_p0_d0.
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

# The notebook's two reset edges, F_p9_d<k> : '' -> I.  Taking one of these is
# what "delivering a block" means, and it is what refreshes the allowance.
EPS = {
    "F_p9_d0": "I",        # delivered clean
    "F_p9_d1": "I",        # delivered with its one correction spent
}

Q0 = "I"

# A feed returns one of: "0", "1", ABANDON or END.  The last two must be
# different values -- a scripted stream running out of bits is not the same
# event as the player shaking the device, and conflating them loses the score.
ABANDON = None             # the player shook: throw this run away
END = "end"                # a scripted feed is out of bits: run finished

DEMO = ("000111000"        # clean           -> checkmark, held, long happy
        "100111000"        # first bit wrong -> checkmark then X, happy then sad
        "100101000")       # two wrong       -> two X, long sad; dies on the 5th bit

# Packets the channel will "lose", in lossy demo mode: (block number, position).
# Scripted rather than random so the demo is identical every time it is run.
#
#   block 0  is clean, and loses the bit at position 4
#            -> the sender sees a clean block; a receiver that merely detects
#               the gap cannot judge it, and one that fills the erasure from
#               the codeword delivers it clean, having spent no budget
#   block 1  already has a wrong bit at position 0, and loses position 7
#            -> a substitution AND an erasure in one block: the budget pays for
#               the first, the codeword covers the second, and it still lands
#   block 2  loses nothing, and dies of its second wrong bit as before
DROPS = ((0, 4), (1, 7))


def pos_and_dings(state):
    """Recover (bits consumed, corrections spent) from a state name."""
    if state == Q0:
        return 0, 0
    return int(state[state.index("p") + 1]), int(state[state.index("d") + 1])


def step(state, symbol):
    """Take one bit.

    Returns (next state, cost of the block just finished, did this bit ding?).

    The next state is None exactly when the bit was a second error, i.e. when
    DELTA has no entry for it.  The middle value is None unless this bit
    completed a block, in which case it is 0 for a clean block or 1 for a
    corrected one -- read off the final state before the reset edge is taken,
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


def send_bit(pos, bit):
    """Put one bit on the air, with the position it belongs at.

    Fire and forget. Nothing acknowledges the packet and nothing waits for a
    listener, so this costs the same whether a second micro:bit is there or
    not. The position rides along so a receiver that misses a packet notices
    the gap rather than decoding a shifted block.
    """
    radio.send(BIT_MSG % (pos, bit))


def send_reset():
    """Tell any listener that this run is being thrown away."""
    radio.send(RESET_MSG)


def draw_block(pos, corrected_at, dings):
    """The nine bits as a 3x3 grid, one row per run; the corrected bit dim.

    corrected_at is the index of the bit the receiver put right, or -1.
    """
    display.clear()
    for k in range(pos):
        display.set_pixel(k % RUN_WIDTH, k // RUN_WIDTH,
                          4 if k == corrected_at else 9)
    if dings:
        display.set_pixel(4, 4, 6)         # the allowance is spent


def verdict_clean():
    """A block arrived with every bit right."""
    display.show(Image.YES)
    sleep(HOLD_MS)
    display.clear()
    music.play(HAPPY_LONG, wait=False)


def verdict_corrected():
    """A block arrived, but the receiver had to put one bit right."""
    display.show(Image.YES)
    audio.play(Sound.HAPPY, wait=True)
    sleep(GAP_MS)
    display.show(Image.NO)
    audio.play(Sound.SAD, wait=True)
    sleep(GAP_MS)
    display.clear()


def verdict_dead():
    """A second wrong bit in one block: nothing can be done with it."""
    for _ in range(2):
        display.show(Image.NO)
        sleep(FLASH_MS)
        display.clear()
        sleep(GAP_MS)
    music.play(SAD_LONG, wait=True)


def get_symbol():
    """Wait for one bit, or ABANDON when the player shakes to start over."""
    while True:
        if button_a.was_pressed():
            return "0"                     # dot
        if button_b.was_pressed():
            return "1"                     # dash
        if accelerometer.was_gesture("shake"):
            return ABANDON
        sleep(10)   # Yield briefly instead of busy-waiting continuously.


def transmit(feed, lossy=False):
    """Run one transmission.  Returns the number of blocks delivered, or None.

    None means the player shook the device, i.e. abandoned the run rather than
    losing it.  `feed` supplies bits: get_symbol for the buttons, or a scripted
    one for the demo.  A feed yielding ABANDON throws the run away; one yielding
    END means the bits simply ran out, which is a finished run with a score.

    With `lossy` set, the packets listed in DROPS are not put on the air. Note
    what that does and does not change: the bit is still read, still shown and
    still fed to this board's own machine, so the verdicts here are exactly
    what they would have been. Only the channel is damaged, which is the point
    -- a sender has no idea what the air lost.
    """
    state = Q0
    blocks = 0
    corrected_at = -1

    while True:
        pos, dings = pos_and_dings(state)
        draw_block(pos, corrected_at, dings)

        symbol = feed()
        if symbol is ABANDON:
            send_reset()
            return None
        if symbol == END:
            return blocks

        if not (lossy and (blocks, pos) in DROPS):
            send_bit(pos, symbol)          # also goes out over the radio

        state, cost, dinged = step(state, symbol)

        if state is None:                  # the second error
            verdict_dead()
            return blocks

        if dinged:
            corrected_at = pos             # the bit we just read is the wrong one

        if cost is not None:               # a block has landed
            blocks += 1
            if cost == 0:
                verdict_clean()
            else:
                verdict_corrected()
            corrected_at = -1


def scripted_feed(bits):
    """A feed that plays `bits` and then stops, for demo mode."""
    state = {"i": 0}

    def nxt():
        if state["i"] >= len(bits):
            return END                     # out of bits, not abandoned
        sleep(DEMO_MS)
        b = bits[state["i"]]
        state["i"] += 1
        return b

    return nxt


def wait_for_restart():
    """Sit on the score until the player asks for another run."""
    while True:
        if button_a.was_pressed() or button_b.was_pressed():
            return
        if accelerometer.was_gesture("shake"):
            return
        sleep(10)


def choose_mode():
    """Pick the run mode at startup.  Returns (demo, lossy).

    Hold A for the demo, or B for the same demo over a channel that drops the
    packets in DROPS. Both are scripted, so both repeat exactly.

    Sampled generously, because requiring someone to keep a button down for the
    whole of a scroll is a poor way to choose a mode: a press held at power-on
    counts, and so does one made and released while "SOS" is still going by.
    was_pressed() is cleared at both ends -- first so a latch left over from
    before this program started cannot pick the mode, and last so whatever was
    pressed to pick it is not then read as the first bit of the message.
    """
    button_a.was_pressed()
    button_b.was_pressed()
    held_a, held_b = button_a.is_pressed(), button_b.is_pressed()

    display.scroll("SOS", delay=90)
    sleep(300)

    lossy = held_b or button_b.is_pressed() or button_b.was_pressed()
    demo = lossy or held_a or button_a.is_pressed() or button_a.was_pressed()

    # Spelt out rather than initialled. "A" for "awaiting" was a bad label on a
    # board whose buttons are named A and B: it reads as an instruction.
    display.scroll("LOSSY" if lossy else ("DEMO" if demo else "TX"), delay=80)

    button_a.was_pressed()
    button_b.was_pressed()
    display.clear()
    return demo, lossy


def main():
    radio.config(group=RADIO_GROUP, power=RADIO_POWER)
    radio.on()

    demo, lossy = choose_mode()

    while True:
        blocks = transmit(scripted_feed(DEMO) if demo else get_symbol, lossy)
        display.clear()

        if blocks is None:                 # shaken: straight into a fresh run
            continue

        display.scroll("%d" % blocks, delay=120)
        wait_for_restart()
        demo = False                       # after the demo, it is your turn
        lossy = False


# "builtins" supports the Device Simulator Express environment used here.
if __name__ == "__main__" or __name__ == "builtins":
    main()

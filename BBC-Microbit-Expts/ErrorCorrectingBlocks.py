"""Play the resetting error-correcting decoder as a game on a BBC micro:bit V2.

Button A supplies the symbol "0"; Button B supplies "1".

You are a transmitter. The receiver inside the micro:bit is the NFA of

    Concept-Notebooks/Chapter8-RE/Concept-Error-Correcting-NFA-Resetting/

which decodes a stream of 4-symbol blocks, each of which should be the target
word "0101". The receiver silently corrects up to MAXD = 2 wrong symbols per
block. A third wrong symbol in the same block cannot be corrected, and the
transmission dies. Deliver as many blocks as you can.

The point of the game is the word "per". Reaching a final state fires an
epsilon-transition back to the initial state I, and because I is the layer-0
state, the correction budget is reborn at every block boundary. So "1111"
(distance 2) is a legal block, and so is "1111" again, even though "11111111"
is at distance 4 from "01010101" -- a budget a receiver with one global
allowance would have blown. Each block is judged on its own.

THE MACHINE

DELTA below is the reachable part of the notebook's layered NFA. A state name
records how far into the block we are and how many corrections ("dings") have
been spent: "S_p2_d1" is two symbols in, one ding spent. EPS is the notebook's
three reset edges. The NFA is deliberately *partial*: a (state, symbol) pair
missing from DELTA is the third ding, and that is how the run dies -- exactly
the notebook's remark that the token has nowhere to go.

TWO KINDS OF ERROR

Pressing the wrong button is a *substitution*: a symbol arrived, it was the
wrong one. Letting the clock run out is an *erasure*: no symbol arrived at all.
Coding theory treats these differently, and an erasure is the easier case,
because its position is known. This NFA has one counter and cannot tell them
apart, so both cost exactly one ding -- a limitation worth seeing rather than
hiding. The display distinguishes them even though the machine does not.

PLAYING

  Button A           symbol "0"
  Button B           symbol "1"
  Shake              abandon this transmission and start a fresh one
  Hold B at startup  free mode: no clock, so the game never ends by timeout
                     (the display confirms the mode: "T" timed, "F" free)

  top row       position in the current block, one pixel per symbol consumed
  bottom row    dings spent in this block, one pixel each (two is the limit)
  right column  time left for this symbol, draining downwards
  centre flash  a block was delivered; the budget has just reset

In timed mode the deadline starts at START_MS and tightens by STEP_MS for each
block delivered, never going below FLOOR_MS. When the run dies, the score (the
number of blocks delivered) scrolls by; shake or press a button to play again.

FLASHING IT

Copy this file to the micro:bit as main.py -- with the Python editor at
python.microbit.org (Load/Save -> the file becomes main.py), with Mu, or with

    uflash ErrorCorrectingBlocks.py "/Volumes/MICROBIT"

Needs a micro:bit V2 for audio.
"""

from microbit import *
import audio
import music


TARGET = "0101"  # The block every transmission is trying to deliver.
MAXD = 2  # Corrections allowed *per block*, not per transmission.

# The reachable part of the notebook's layered NFA.  "S_p<i>_d<k>" is i
# symbols into the block with k dings spent, so a state is reachable only
# when k <= i -- a run cannot have spent more corrections than it has read
# symbols.  That drops S_p0_d1, S_p0_d2 and S_p1_d2, which the notebook's
# generator emits but no run can enter.
#
# Two pairs are deliberately ABSENT -- ("S_p2_d2", "1") and ("S_p3_d2", "0").
# Those are the third ding, and their absence is what kills a run.
DELTA = {
    #                     state  symbol      next state        expected "0"
    ("I", "0"): "S_p1_d0",
    ("I", "1"): "S_p1_d1",  # ding 1
    #                                                          expected "1"
    ("S_p1_d0", "1"): "S_p2_d0",
    ("S_p1_d0", "0"): "S_p2_d1",  # ding 1
    ("S_p1_d1", "1"): "S_p2_d1",
    ("S_p1_d1", "0"): "S_p2_d2",  # ding 2
    #                                                          expected "0"
    ("S_p2_d0", "0"): "S_p3_d0",
    ("S_p2_d0", "1"): "S_p3_d1",  # ding 1
    ("S_p2_d1", "0"): "S_p3_d1",
    ("S_p2_d1", "1"): "S_p3_d2",  # ding 2
    ("S_p2_d2", "0"): "S_p3_d2",  # and ("S_p2_d2", "1") would be ding 3
    #                                                          expected "1"
    ("S_p3_d0", "1"): "F_p4_d0",
    ("S_p3_d0", "0"): "F_p4_d1",  # ding 1
    ("S_p3_d1", "1"): "F_p4_d1",
    ("S_p3_d1", "0"): "F_p4_d2",  # ding 2
    ("S_p3_d2", "1"): "F_p4_d2",  # and ("S_p3_d2", "0") would be ding 3
}

# The notebook's three reset edges: F_p4_d<k> : '' -> I.  Taking one of these
# is what "delivering a block" means, and what refreshes the budget.
EPS = {
    "F_p4_d0": "I",
    "F_p4_d1": "I",
    "F_p4_d2": "I",
}

Q0 = "I"

START_MS = 2000  # Time allowed for the first symbol.
STEP_MS = 100  # Taken away for each block already delivered.
FLOOR_MS = 600  # However many blocks, never tighter than this.

LOST = ""  # What get_symbol() returns for an erasure; never a DFA symbol.


def pos_and_dings(state):
    """Recover (symbols consumed, dings spent) from a state name.

    The initial state is called "I" rather than "S_p0_d0", so it is special
    cased; every other name carries its position after "p" and its ding count
    after "d".
    """
    if state == Q0:
        return 0, 0
    return int(state[state.index("p") + 1]), int(state[state.index("d") + 1])


def step(state, symbol):
    """Take one symbol. Return (next state, delivered a block?, dinged?).

    The next state is None exactly when the symbol was the third ding of the
    block, i.e. when DELTA has no entry for it. On delivering a block this
    follows the epsilon edge, so the state returned is already Q0 and the
    budget is already reset.

    Hardware is untouched here, so this function is testable off the device.
    """
    _, dings_before = pos_and_dings(state)

    key = (state, symbol)
    if key not in DELTA:
        return None, False, True  # third ding: nowhere to go

    state = DELTA[key]
    _, dings_after = pos_and_dings(state)
    dinged = dings_after > dings_before

    if state in EPS:
        return EPS[state], True, dinged  # the reset edge
    return state, False, dinged


def wrong_symbol(pos):
    """The symbol that is NOT expected at this position -- what an erasure costs.

    An erasure is a symbol that never arrived. The machine has no way to say
    so, so the game charges it as a substitution: feed the unexpected symbol
    and let the single ding counter absorb it.
    """
    return "1" if TARGET[pos] == "0" else "0"


def draw_state(pos, dings):
    """Top row: how far into the block. Bottom row: dings spent.

    The clock column is blanked too, so the bar left over from the previous
    symbol is not still on show while the next one is being waited for.
    """
    for x in range(5):
        display.set_pixel(x, 0, 9 if x < pos else 0)
        display.set_pixel(x, 4, 9 if x < dings else 0)
    for y in range(5):
        display.set_pixel(4, y, 0)


def draw_clock(level):
    """Right-hand column as a 0..5 time bar, draining from the top."""
    for y in range(5):
        display.set_pixel(4, y, 4 if y >= 5 - level else 0)


def flash_delivered():
    """A block got through, and the ding budget has just been reborn."""
    music.play(["C5:1", "E5:1", "G5:2"], wait=False)
    for _ in range(2):
        display.set_pixel(2, 2, 9)
        sleep(60)
        display.set_pixel(2, 2, 0)
        sleep(60)


def get_symbol(deadline_ms, timed):
    """Wait for one symbol.

    Returns "0" or "1" for a press, LOST when the deadline passes (an erasure),
    or None when the player shakes -- which means "start over", not a symbol.
    """
    started = running_time()
    shown = -1

    while True:
        if button_a.was_pressed():
            return "0"
        if button_b.was_pressed():
            return "1"
        if accelerometer.was_gesture("shake"):
            return None

        if timed:
            left = deadline_ms - (running_time() - started)
            if left <= 0:
                return LOST
            level = 1 + (left * 5 - 1) // deadline_ms  # 1..5, never 0 while alive
            if level != shown:
                draw_clock(level)
                shown = level

        sleep(10)  # Yield briefly instead of busy-waiting continuously.


def play(timed):
    """One transmission. Returns the number of blocks delivered, or None.

    None means the player shook the device, i.e. abandoned this run rather
    than losing it.
    """
    state = Q0
    blocks = 0

    while True:
        pos, dings = pos_and_dings(state)
        draw_state(pos, dings)
        deadline = max(FLOOR_MS, START_MS - STEP_MS * blocks)

        symbol = get_symbol(deadline, timed)
        if symbol is None:
            return None

        lost = symbol == LOST
        if lost:
            symbol = wrong_symbol(pos)

        state, delivered, dinged = step(state, symbol)

        if state is None:  # the third ding
            music.pitch(110, 300, wait=False)  # main() gives the verdict
            return blocks

        if lost:
            music.pitch(220, 120, wait=False)  # erasure: nothing arrived
        elif dinged:
            music.pitch(330, 80, wait=False)  # substitution: wrong symbol
        else:
            music.pitch(880, 40, wait=False)  # clean symbol

        if delivered:
            blocks += 1
            flash_delivered()


def wait_for_restart():
    """Sit on the score until the player asks for another run."""
    while True:
        if button_a.was_pressed() or button_b.was_pressed():
            return
        if accelerometer.was_gesture("shake"):
            return
        sleep(10)


def main():
    display.scroll(TARGET, delay=80)
    sleep(400)
    timed = not button_b.is_pressed()  # hold B at startup for free mode
    display.show("T" if timed else "F")  # timed, or free of the clock
    sleep(400)

    while True:
        blocks = play(timed)
        display.clear()

        if blocks is None:  # shaken: straight into a fresh run
            continue

        audio.play(Sound.HAPPY if blocks else Sound.SAD, wait=False)
        display.scroll("%d" % blocks, delay=120)
        wait_for_restart()


# "builtins" supports the Device Simulator Express environment used here.
if __name__ == "__main__" or __name__ == "builtins":
    main()

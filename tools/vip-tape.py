#!/usr/bin/env python3
"""Convert between COSMAC VIP memory images and timed .tap tapes.

encode: .bin -> .tap, cycle-exact to the VIP monitor's Tape Write (key F).
decode: .tap -> .bin, reading bits the way the monitor's Tape Read (key B)
        does, so a tape made from a WAV can be checked against a known
        binary.

VIP tape code (monitor ROM 816F write, 8183 read): every bit is one cycle
of Q, high then low. A 0 is a short cycle (about 2 kHz), a 1 a long one
(about 0.8 kHz). A recording is a leader of 0s, then per byte a start bit
1, eight data bits LSB first and an even parity bit (data plus parity have
an even number of 1s), and one closing 1 cycle. There is no header: the
reader loads as many pages as the user asks for.

The .tap format is the one rtl/vip_tape.sv plays: "VIP1", a little-endian
interval count, then 32-bit words, bit 31 = EF2 pin level, bits 30:0 =
microseconds.
"""

import argparse
from pathlib import Path
import struct
import sys


MAGIC = b"VIP1"
MAX_INTERVALS = 2_097_152
MAX_DURATION = 0x7FFFFFFF
CLOCK_HZ = 1_760_640  # 3.52128 MHz crystal / 2
MC = 8  # clocks per 1802 machine cycle; every ROM instruction here is 2 MC

# Delay-loop counts the write routine loads for a 0 and a 1 (816F, 8173).
LOOPS = (0x0A, 0x20)
# Leader length. The ROM counts R9 down from 40xx with R9.0 left over from
# elsewhere, so a real recording has between 3F01 and 4000 leader cycles.
LEADER_CYCLES = 0x4000
# Q is low before Tape Write starts and after it ends.
IDLE_US = 500_000


def write_cycles(data):
    """Yield (bit, caller) for each cycle the ROM writes.

    caller is the instruction count, SEP RC included, that the monitor runs
    between returning from one bit and calling the write routine for the
    next one (8097-80BC).
    """
    yield 0, 9  # 8091-8099 setup before the first leader bit (low is idle)
    for _ in range(LEADER_CYCLES - 1):
        yield 0, 6  # DEC R9, GHI R9, BNZ, GHI R3, SHR, SEP RC
    caller = 12  # leader exit and byte setup, 809A-80A8
    for index, byte in enumerate(data):
        yield 1, caller  # start bit
        caller = 7 if (index + 1) % 256 == 0 else 6  # page end adds DEC RE
        ones = 0
        for bit in range(8):
            value = (byte >> bit) & 1
            ones += value
            yield value, caller
            caller = 7  # DEC R9, GLO R9, BNZ, GHI R7, SHR, PHI R7, SEP RC
        yield ones & 1, 7  # parity: BNZ falls through, INC R7, GLO R7, SHR
        caller = 11  # GLO RE, BNZ, then 809E-80A8 for the next byte
    yield 1, 3  # GLO RE, BNZ, SEP RC; DF is 1 after the routine's SMI


def encode(data):
    """Return .tap interval words for a VIP Tape Write of data."""
    edges = []  # (time in clocks, new Q level)
    clocks = 0
    previous = None
    for bit, caller in write_cycles(data):
        loops = LOOPS[bit]
        if previous is not None:
            # Low half of the previous cycle: GHI RF, BR, its loop, BNQ,
            # SEP R3, the caller, then LDI, BNF, (LDI, INC R7 for a 1), SEQ.
            low = 2 * (2 + 2 * LOOPS[previous] + 2 + caller + 3 + 2 * bit)
            clocks += low * MC
        edges.append((clocks, 1))
        clocks += (2 * (1 + 2 * loops + 2)) * MC  # PHI RF, loop, BNQ, REQ
        edges.append((clocks, 0))
        previous = bit

    def us(c):
        return (c * 1_000_000 + CLOCK_HZ // 2) // CLOCK_HZ

    words = []

    def add(level, duration):
        while duration > 0:
            part = min(duration, MAX_DURATION)
            words.append((level << 31) | part)
            duration -= part

    start = IDLE_US
    add(0, start)
    for (t, level), (t_next, _) in zip(edges, edges[1:]):
        add(level, us(t_next) - us(t))
    add(0, IDLE_US)  # low after the final REQ
    if len(words) > MAX_INTERVALS:
        raise ValueError("Tape exceeds the 8 MiB playback buffer")
    return words


def read_tap(path):
    raw = path.read_bytes()
    if len(raw) < 8 or raw[:4] != MAGIC:
        raise ValueError("Not a VIP1 .tap file")
    count = struct.unpack_from("<I", raw, 4)[0]
    if len(raw) != 8 + 4 * count:
        raise ValueError("Truncated or oversized .tap file")
    return struct.unpack_from(f"<{count}I", raw, 8)


def split_threshold(durations):
    """Two-means split of half-cycle lengths into short (0) and long (1)."""
    ordered = sorted(durations)
    short = ordered[len(ordered) // 2]  # the leader dominates
    threshold = 2 * short
    for _ in range(20):
        low = [d for d in durations if short / 2 <= d < threshold]
        high = [d for d in durations if threshold <= d < short * 8]
        if not low or not high:
            break
        new = (sum(low) / len(low) + sum(high) / len(high)) / 2
        if abs(new - threshold) < 0.5:
            break
        threshold = new
    return threshold


def decode_level(words, level):
    """Decode using only the halves at one EF2 pin level, like the ROM."""
    halves = [w & MAX_DURATION for w in words if w >> 31 == level]
    if not halves:
        return [], [], 0
    threshold = split_threshold(halves)
    gap = threshold * 4
    blocks, errors = [], []
    bits = []
    for d in halves + [MAX_DURATION]:
        if d < gap:
            bits.append(1 if d >= threshold else 0)
            continue
        block, bad = frames(bits)
        if block:
            errors += [(len(blocks) + 1, offset) for offset in bad]
            blocks.append(block)
        bits = []
    return blocks, errors, threshold


def frames(bits):
    """Find the leader, then read start/8 data/parity frames until bits end.

    Between bytes the ROM waits for the next 1 (80CF), so stray 0s there
    are skipped the same way.
    """
    run = 0
    for i, bit in enumerate(bits):
        run = run + 1 if bit == 0 else 0
        if run >= 64:
            break
    else:
        return bytearray(), []
    i += 1
    data, errors = bytearray(), []
    while True:
        while i < len(bits) and bits[i] == 0:
            i += 1
        if i + 10 > len(bits):
            return data, errors  # what is left is the closing 1
        frame = bits[i + 1:i + 10]
        byte = sum(b << n for n, b in enumerate(frame[:8]))
        if sum(frame) & 1:
            errors.append(len(data))
        data.append(byte)
        i += 10


def decode(words, level):
    if level is not None:
        return decode_level(words, level)
    tries = [decode_level(words, lv) for lv in (0, 1)]
    # Prefer the level that yields data with the fewest parity errors; on a
    # tie use 0 (pin low is what the ROM times).
    return min(tries, key=lambda t: (not t[0], len(t[1])))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    enc = sub.add_parser("encode", help=".bin -> .tap")
    enc.add_argument("source", type=Path)
    enc.add_argument("output", type=Path, help="new .tap file")
    dec = sub.add_parser("decode", help=".tap -> .bin")
    dec.add_argument("source", type=Path)
    dec.add_argument("output", type=Path, help="new .bin file")
    dec.add_argument("--level", type=int, choices=(0, 1),
                     help="EF2 pin level to time (default: try both)")
    dec.add_argument("--block", type=int, default=1,
                     help="recording to extract when the tape has several")
    args = parser.parse_args()

    try:
        if args.command == "encode":
            data = args.source.read_bytes()
            if not data:
                raise ValueError("Empty source file")
            pages = (len(data) + 255) // 256
            data = data.ljust(pages * 256, b"\0")
            words = encode(data)
            with args.output.open("xb") as out:
                out.write(MAGIC + struct.pack("<I", len(words)))
                out.write(struct.pack(f"<{len(words)}I", *words))
            seconds = sum(w & MAX_DURATION for w in words) / 1e6
            print(f"{pages} page(s), {len(words)} intervals, {seconds:.1f} s;"
                  f" load with Tape Read, {pages:X} page(s)")
        else:
            blocks, errors, threshold = decode(read_tap(args.source),
                                               args.level)
            if not blocks:
                raise ValueError("No VIP recording found")
            for n, block in enumerate(blocks, 1):
                print(f"recording {n}: {len(block)} bytes"
                      f" ({len(block) / 256:.2f} pages)")
            for n, offset in errors[:8]:
                print(f"parity error: recording {n}, byte {offset:04X}",
                      file=sys.stderr)
            print(f"split at {threshold:.0f} us, {len(errors)} parity error(s)")
            if not 1 <= args.block <= len(blocks):
                raise ValueError(f"No recording {args.block}")
            with args.output.open("xb") as out:
                out.write(blocks[args.block - 1])
            if errors:
                return 1
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Convert PCM WAV to timed COSMAC VIP EF2 levels."""

import argparse
from collections import deque
from pathlib import Path
import struct
import wave


MAX_INTERVALS = 2_097_152
MAX_DURATION = 0x7FFFFFFF


def centred(samples, half):
    """Subtract a centred moving average of 2*half+1 samples.

    Recordings drift: DC offset and the wander an AC-coupled tape path adds
    after long cycles both move the zero line, so small lobes never cross a
    fixed threshold. Yields one value per input sample, in order.
    """
    if half <= 0:
        yield from samples
        return
    window = deque()
    total = first = out = 0  # first: index of window[0]; out: next to yield
    for index, sample in enumerate(samples):
        window.append(sample)
        total += sample
        if index - first > 2 * half:
            total -= window.popleft()
            first += 1
        if index - out == half:
            yield window[out - first] - total / len(window)
            out += 1
    while window and out < first + len(window):
        while out - first > half:
            total -= window.popleft()
            first += 1
        yield window[out - first] - total / len(window)
        out += 1


def read_runs(source, channel, threshold, hysteresis, invert, baseline_ms):
    runs = bytearray()
    with wave.open(str(source), "rb") as wav:
        channels, width, rate = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
        if channel > channels:
            raise ValueError(f"WAV has {channels} channel(s)")
        if width not in (1, 2, 3, 4) or not rate:
            raise ValueError("Unsupported PCM sample format")
        stride = channels * width
        offset = (channel - 1) * width
        scale = 1 << (8 * width - 1)
        low = (threshold - hysteresis) * scale
        high = (threshold + hysteresis) * scale
        frame = start_us = 0
        level = None
        half = round(baseline_ms * rate / 2000)

        def append_run(end_us):
            duration = end_us - start_us
            while duration > 0:
                if len(runs) == 4 * MAX_INTERVALS:
                    raise ValueError("Tape exceeds the 8 MiB playback buffer")
                part = min(duration, MAX_DURATION)
                runs.extend(struct.pack("<I", ((level ^ invert) << 31) | part))
                duration -= part

        def samples():
            while chunk := wav.readframes(8192):
                if len(chunk) % stride:
                    raise ValueError("Incomplete PCM frame")
                for pos in range(offset, len(chunk), stride):
                    pcm = chunk[pos:pos + width]
                    yield pcm[0] - 128 if width == 1 else int.from_bytes(pcm, "little", signed=True)

        for sample in centred(samples(), half):
            if level is None:
                level = int(sample >= threshold * scale)
            elif (level and sample < low) or (not level and sample >= high):
                end_us = (frame * 1_000_000 + rate // 2) // rate
                append_run(end_us)
                start_us = end_us
                level ^= 1
            frame += 1

        if frame != wav.getnframes():
            raise ValueError("Truncated WAV data")
        if frame:
            append_run((frame * 1_000_000 + rate // 2) // rate)
        if not runs:
            raise ValueError("WAV contains no tape intervals")
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="uncompressed PCM WAV")
    parser.add_argument("output", type=Path, help="new .tap file")
    parser.add_argument("--channel", type=int, default=1, help="input channel, starting at 1")
    parser.add_argument("--threshold", type=float, default=0, help="normalized center level")
    parser.add_argument("--hysteresis", type=float, default=0.02, help="normalized half-width")
    parser.add_argument("--invert", action="store_true", help="reverse EF2 polarity")
    parser.add_argument("--baseline-ms", type=float, default=1.5,
                        help="moving-average window removed before slicing; 0 = off")
    args = parser.parse_args()
    if args.channel < 1:
        parser.error("channel must be at least 1")
    if not (0 <= args.hysteresis <= 1 and abs(args.threshold) + args.hysteresis <= 1):
        parser.error("threshold +/- hysteresis must be within [-1, 1]")
    if args.baseline_ms < 0:
        parser.error("baseline-ms must not be negative")
    try:
        runs = read_runs(args.source, args.channel, args.threshold, args.hysteresis, args.invert,
                         args.baseline_ms)
        with args.output.open("xb") as output:
            output.write(struct.pack("<4sI", b"VIP1", len(runs) // 4))
            output.write(runs)
    except (OSError, EOFError, ValueError, wave.Error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()

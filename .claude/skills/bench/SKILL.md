---
name: bench
description: Time every QIP family on the standard benchmark image and compare with the documented numbers. Use when working on performance or checking for a regression.
argument-hint: "[image-file]"
allowed-tools: Bash(python tools/bench.py *)
---

1. Run `python tools/bench.py $ARGUMENTS --repeat 3` (without an argument it
   synthesises the standard 1024x768 image).
2. Compare with the table in `docs/performance.md`. Report each family as
   faster, unchanged (within 15 %) or slower, with both numbers.
3. For a family that got slower, profile it
   (`python -m cProfile -s cumtime tools/bench.py | head -40`) and name the
   function responsible.

Timings depend on the machine. Compare runs from the same machine only, and
say which machine the numbers come from.

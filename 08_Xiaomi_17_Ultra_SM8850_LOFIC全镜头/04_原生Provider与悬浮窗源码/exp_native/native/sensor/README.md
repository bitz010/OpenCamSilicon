# Experimental mode5 allocation

mode5_allocation.S adapts one exact original OS4 sensor allocator. The disabled process-local control word is0. Legacy word1 requests DCG HCG target16 and LOFIC analog minimum1 instead of the original1.7734375. Tagged A5 control words encode a paired Q8 DCG target and LOFIC minimum, each256..4096. A minimum is not a guarantee of fixed actual analog gain. No fusion/ISP brightness multiplier is used for these controls.

One allocator invocation snapshots and validates the whole pair once; later hooks use that snapshot. The original allocation arithmetic, integration-line path and register conversion remain in the original firmware. Q8-to-float conversion only satisfies the original allocator ABI; it is unrelated to RAW signal bit depth.

The generated image is identified by full SHA and exact mapped-segment/cave fingerprints. Original instructions, segment layout, padding, branch targets and resume addresses are checked. lease.h/.cpp pins the loaded candidate in the original loader namespace, validates ownership, uses compare-exchange for paired updates, and restores the exact pre-acquire0/1 value after the final holder releases. A foreign control write is reported and preserved.

Build from locally held original firmware with:

~~~sh
python tools/sensor/build-independent-mode5.py --stock /path/to/original-sensor.so --ndk /path/to/android-ndk --out /new/immutable/build
~~~

The generator refuses to overwrite a build and never deploys. Original firmware is not distributed with source. Mapped-loader tests and bounded AArch64 emulation validate software paths, register preservation and snapshot coherence. They do not establish real sensor gains, packet consumption, shutter synchronization, Android loader/unwind behavior, current image quality or power. The standalone candidate remains inactive until its validated lease is held.

# Fixed alignment and early linear RAW16 quantization

Input is one synchronized packed RAW14/DCG and RAW10/LOFIC pair. Four-phase calibration subtracts each branch's input pedestal and aligns its fractional readings into one radiometric domain. This core does not program sensor exposure or analog gain.

The active shader unpacks RAW, subtracts black without clamping negative residuals, applies fixed per-phase scales, blends and quantizes once. The output code is floor(clamp(signal/radiance_per_code+output_black,0,65535)+0.5). The default output black is4096 and white65535. The early range-derived step covers both the signed noise pedestal budget and the largest positive branch endpoint, shared by all phases. This is linear encoding, not a tone curve or an assertion of sensor effective bit depth.

Linear16Push is the matching128-byte GPU push ABI. Calibration uses host double to derive the fixed step. Per-pixel GPU FP32 stays in registers, with precise/no-contraction operations; no FP16, FP64 or floating-point output image is used. Only packed RAW16 is written. The earliest CPU quantizer performed its final division and rounding in double; half-boundary differences of one code from FP32 final encoding are a recorded numerical limit.

A maximum saturation weight is shared by the four positions of each2x2 Bayer cell. Each position blends only its own two readings, with no spatial averaging, noise reduction or random dither. At zero handover weight the LOFIC decode and blend are bypassed. Fixed code-domain alignment does not guarantee correct calibration at other physical gains or timings. Requests and physical gain adoption remain separate.

Vulkan resources are reused, with bounded fence waits and explicit upload/download memory barriers. Input upload and the final client copy remain. Production requests Vulkan1.4; software host fixtures explicitly request1.3 and do not establish Qualcomm acceptance.

Tests include the independently written early arithmetic oracle, packed lanes and padded rows, signed noise, changing per-frame parameters, common handover, coherent/noncoherent branch instrumentation, and retained full-size RAW pairs. The retained integer18 header and numeric tests describe a separate inactive alternative; the active runner does not convert to that ABI or round an18-bit intermediate.

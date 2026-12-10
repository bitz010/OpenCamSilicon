#pragma once
#include <cstddef>
namespace x17 {
// Bounded admission window for native capture plus fusion/client delivery.
// Native latency can span several output periods; this is neither an FPS
// promise nor an unbounded queue for a slower downstream consumer.
inline constexpr std::size_t kCaptureInFlightCapacity=6;
}

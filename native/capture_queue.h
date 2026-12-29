#pragma once
#include "tgcalls_native.h"
#include <array>
#include <chrono>
#include <limits>

namespace tgn {
using Pcm = std::array<int16_t, TGN_PCM_SAMPLES>;
using CaptureClock = std::chrono::steady_clock;
struct CaptureFrame {
    Pcm frame{};
    CaptureClock::time_point enqueued{};
    uint64_t sequence = 0;
};

inline bool advance_capture_sequence(uint64_t &last) {
    if (last == std::numeric_limits<uint64_t>::max()) return false;
    ++last;
    return true;
}

// Owner provides external synchronization under the shared mutex. The clock
// is injected for deterministic tests; production timestamps at callback entry.
template <size_t Capacity> class CaptureQueue {
    static_assert(Capacity > 0);
    std::array<CaptureFrame, Capacity> frames_{};
    size_t start_ = 0, size_ = 0;
    uint64_t last_ = 0;
public:
    bool push(const Pcm &frame, CaptureClock::time_point timestamp) {
        if (!advance_capture_sequence(last_)) return false;
        if (size_ == Capacity) {
            frames_[start_] = {};
            start_ = (start_ + 1) % Capacity;
            --size_;
        }
        frames_[(start_ + size_) % Capacity] = {frame, timestamp, last_};
        ++size_;
        return true;
    }
    bool pop(CaptureFrame &record) {
        if (!size_) return false;
        record = frames_[start_];
        frames_[start_] = {};
        start_ = (start_ + 1) % Capacity;
        --size_;
        return true;
    }
    bool pop_fresh(CaptureFrame &record, uint64_t &age_us,
                   CaptureClock::time_point now, uint32_t max_age_us) {
        CaptureFrame next{};
        while (pop(next)) {
            const auto elapsed = now - next.enqueued;
            if (elapsed < CaptureClock::duration::zero()) continue;
            // Round upward, never understate elapsed age.
            const auto age = std::chrono::ceil<std::chrono::microseconds>(elapsed).count();
            if (age > max_age_us) continue;
            record = next;
            age_us = static_cast<uint64_t>(age);
            return true;
        }
        return false;
    }
    void clear() {
        for (auto &record : frames_) record = {};
        start_ = size_ = 0;
        // Do not reset sequence: gaps remain visible.
    }
};
} // namespace tgn

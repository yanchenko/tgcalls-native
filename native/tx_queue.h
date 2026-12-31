#pragma once
#include "tgcalls_native.h"
#include <array>
#include <limits>

namespace tgn {
using TxPcm = std::array<int16_t, TGN_PCM_SAMPLES>;

inline bool next_tx_sequence(uint64_t &sequence) {
    if (sequence == std::numeric_limits<uint64_t>::max()) return false;
    ++sequence;
    return true;
}

// Only accessed under Shared::mutex. A receipt advances solely when the
// actual recording callback copies a queued frame, never on submission,
// rejected Full, underrun or discard. A nonterminal purge retires the
// exact generation; sequences are never compared across generations.
template <size_t Capacity> class TxQueue {
    static_assert(Capacity > 0);
    std::array<TxPcm, Capacity> frames_{};
    size_t start_ = 0, size_ = 0;
    uint64_t generation_ = 1, submitted_ = 0, consumed_ = 0;
    bool closed_ = false;
public:
    int push(const TxPcm &frame, uint64_t &sequence) {
        tgn_tx_position position{};
        const auto result = push_tagged(1, frame, position);
        sequence = position.sequence;
        return result;
    }
    int push_tagged(uint64_t expected, const TxPcm &frame, tgn_tx_position &position) {
        position = {};
        if (closed_) return TGN_CLOSED;
        if (expected != generation_) return TGN_STALE;
        if (size_ == Capacity) return TGN_FULL;
        if (!next_tx_sequence(submitted_)) return TGN_FAILED;
        frames_[(start_ + size_) % Capacity] = frame;
        ++size_;
        position = {generation_, submitted_};
        return TGN_OK;
    }
    bool pop(TxPcm &frame) {
        if (closed_ || !size_) return false;
        frame = frames_[start_];
        frames_[start_].fill(0);
        start_ = (start_ + 1) % Capacity;
        --size_;
        // Every queued frame has one accepted sequence, FIFO without gaps.
        // consumed_ cannot exceed submitted_ or wrap.
        ++consumed_;
        return true;
    }
    uint64_t consumed() const { return consumed_; }
    int legacy_consumed(uint64_t &sequence) const {
        sequence = 0;
        if (closed_) return TGN_CLOSED;
        if (generation_ != 1) return TGN_STALE;
        sequence = consumed_;
        return TGN_OK;
    }
    tgn_tx_position progress() const { return {generation_, consumed_}; }
    int purge(uint64_t expected, tgn_tx_purge_result &result) {
        result = {};
        if (closed_) return TGN_CLOSED;
        if (expected != generation_) return TGN_STALE;
        if (!next_tx_sequence(generation_)) return TGN_FAILED;
        result = {generation_, consumed_, static_cast<uint64_t>(size_)};
        for (auto &frame : frames_) frame.fill(0);
        start_ = size_ = 0;
        submitted_ = consumed_ = 0;
        return TGN_OK;
    }
    void close() {
        for (auto &frame : frames_) frame.fill(0);
        start_ = size_ = 0;
        closed_ = true;
    }
};
} // namespace tgn

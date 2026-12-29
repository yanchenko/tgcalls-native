#include "capture_queue.h"
#include <cassert>
#include <chrono>

using namespace std::chrono_literals;
using namespace tgn;
int main() {
    CaptureQueue<32> q;
    CaptureFrame record{};
    const auto t = CaptureClock::time_point{};
    uint64_t terminal = std::numeric_limits<uint64_t>::max() - 1;
    assert(advance_capture_sequence(terminal));
    assert(terminal == std::numeric_limits<uint64_t>::max());
    assert(!advance_capture_sequence(terminal));
    assert(terminal == std::numeric_limits<uint64_t>::max());
    Pcm frame{};
    for (int i = 0; i < 32; ++i) {
        frame.fill(static_cast<int16_t>(i));
        assert(q.push(frame, t + i * 10ms));
    }
    // Old FIFO would return frame 0 and re-stamp 320ms stale audio.
    uint64_t age = 0;
    assert(q.pop_fresh(record, age, t + 320ms, 20000));
    assert(record.sequence == 31 && record.frame[0] == 30 && age == 20000);
    assert(q.pop_fresh(record, age, t + 320ms, 20000));
    assert(record.sequence == 32 && record.frame[0] == 31 && age == 10000);
    assert(!q.pop_fresh(record, age, t + 320ms, 20000));
    assert(q.push(frame, t + 330ms));
    assert(!q.pop_fresh(record, age, t + 351ms, 20000));
    assert(q.push(frame, t + 352ms));
    assert(q.pop_fresh(record, age, t + 352ms, 20000));
    assert(record.sequence == 34 && age == 0); // discarded sequence33 is visible
    for (int i = 0; i < 33; ++i) assert(q.push(frame, t + 360ms));
    assert(q.pop_fresh(record, age, t + 360ms, 20000));
    assert(record.sequence == 36); // full queue discards oldest35
    q.clear();
    assert(!q.pop(record));
    assert(q.push(frame, t + 361ms));
    assert(q.pop(record) && record.sequence == 68); // clear not reset sequence
    assert(q.push(frame, t + 400ms));
    assert(!q.pop_fresh(record, age, t + 420ms + 1ns, 20000)); // round upward
}

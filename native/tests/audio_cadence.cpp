#include "audio_cadence.h"

#include <cassert>
#include <chrono>
#include <vector>

using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;

int main() {
    // A realistic 3 ms callback plus the old relative 10 ms sleep would
    // run at ~77 Hz. On the new absolute schedule the work is included.
    auto now = Clock::time_point{};
    std::vector<Clock::time_point> starts;
    std::vector<Clock::time_point> deadlines;
    tgn::run_audio_cadence(
        [&]() {
            if (starts.size() == 200) return -1.0;
            starts.push_back(now);
            now += 3ms;
            return 0.01;
        },
        [&] { return now; },
        [&](auto deadline) {
            assert(deadline >= now);
            deadlines.push_back(deadline);
            now = deadline;
        });
    assert(starts.size() == 200 && deadlines.size() == 200);
    for (size_t i = 0; i < starts.size(); ++i) {
        assert(starts[i] == Clock::time_point{} + 10ms * i);
        assert(deadlines[i] == starts[i] + 10ms);
    }

    // Actual callback overrun: the previous deadline is gone. Rebase
    // after completion instead of running several immediate catch-up calls.
    now = Clock::time_point{};
    starts.clear();
    deadlines.clear();
    tgn::run_audio_cadence(
        [&]() {
            if (starts.size() == 3) return -1.0;
            starts.push_back(now);
            now += starts.size() == 1 ? 23ms : 3ms;
            return 0.01;
        },
        [&] { return now; },
        [&](auto deadline) {
            assert(deadline >= now);
            deadlines.push_back(deadline);
            now = deadline;
        });
    assert(starts[0] == Clock::time_point{});
    assert(starts[1] == Clock::time_point{} + 33ms);
    assert(starts[2] == Clock::time_point{} + 43ms);
    assert(deadlines.size() == starts.size()); // no wait after terminal return

    // Exactly one full period of work is not an overrun or a catch-up.
    now = Clock::time_point{};
    starts.clear();
    tgn::run_audio_cadence(
        [&]() {
            if (starts.size() == 3) return -1.0;
            starts.push_back(now);
            now += 10ms;
            return 0.01;
        },
        [&] { return now; },
        [&](auto deadline) { assert(deadline == now); });
    assert(starts[2] == Clock::time_point{} + 20ms);
}

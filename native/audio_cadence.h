#pragma once

#include <chrono>

namespace tgn {

// FakeAudioDeviceModule::Task returns the desired callback interval in
// seconds, or a negative value when its own lifecycle says to stop. Pace
// against one monotonic deadline rather than sleeping for the full interval
// after recording/encoding/rendering work. A genuinely missed deadline is
// rebased; never spin through a backlog of missed audio callbacks.
template <typename Task, typename Now, typename Sleep>
void run_audio_cadence(Task&& task, Now&& now, Sleep&& sleep) {
    using Clock = std::chrono::steady_clock;
    auto deadline = now();
    for (;;) {
        const double seconds = task();
        if (seconds < 0.0) return;
        const auto interval =
            std::chrono::round<Clock::duration>(std::chrono::duration<double>(seconds));
        const auto completed = now();
        deadline += interval;
        if (deadline < completed) {
            // The period was actually missed. Do not issue a catch-up burst.
            deadline = completed + interval;
        }
        sleep(deadline);
    }
}

} // namespace tgn

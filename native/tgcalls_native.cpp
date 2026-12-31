#include "tgcalls_native.h"
#include "capture_queue.h"
#include "tx_queue.h"
#include "audio_cadence.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "Instance.h"
#include "FakeAudioDeviceModule.h"
#include "v2/InstanceV2ReferenceImpl.h"
#include "modules/audio_device/include/audio_device.h"

namespace {
using Pcm = std::array<int16_t, TGN_PCM_SAMPLES>;
constexpr size_t pcm_capacity = 32;
constexpr size_t signal_capacity = 32;
constexpr size_t max_servers = 32;
constexpr uint32_t sample_rate = 48000;

struct Shared {
    std::mutex mutex;
    std::condition_variable stopped;
    tgn::TxQueue<pcm_capacity> tx;
    tgn::CaptureQueue<pcm_capacity> rx;
    std::deque<std::vector<uint8_t>> signals;
    int state = 0;
    bool closing = false, did_stop = false, failed = false, stop_failed = false;
    void close_queues() {
        tx.close();
        rx.clear();
        signals.clear();
    }
    void fail() {
        failed = true;
        state = 3;
        close_queues();
    }
    int availability() const {
        if (closing) return TGN_CLOSED;
        return failed ? TGN_FAILED : TGN_OK;
    }
};

class Recorder final : public tgcalls::FakeAudioDeviceModule::Recorder {
    std::shared_ptr<Shared> shared_;
    Pcm frame_{};
public:
    explicit Recorder(std::shared_ptr<Shared> shared) : shared_(std::move(shared)) {}
    tgcalls::AudioFrame Record() override {
        // The upstream fake device calls Record synchronously on its recording
        // loop, then consumes this member's storage before the next Record.
        frame_.fill(0);
        {
            std::lock_guard lock(shared_->mutex);
            if (shared_->availability() == TGN_OK) shared_->tx.pop(frame_);
        }
        tgcalls::AudioFrame result{};
        result.audio_samples = frame_.data();
        result.num_samples = frame_.size();
        result.bytes_per_sample = sizeof(int16_t);
        result.num_channels = 1;
        result.samples_per_sec = sample_rate;
        return result;
    }
};

class Renderer final : public tgcalls::FakeAudioDeviceModule::Renderer {
    std::shared_ptr<Shared> shared_;
public:
    explicit Renderer(std::shared_ptr<Shared> shared) : shared_(std::move(shared)) {}
    bool Render(const tgcalls::AudioFrame &in) override {
        const auto captured_at = tgn::CaptureClock::now();
        // The upstream renderer receives an interleaved sample count. The
        // callback may negotiate stereo; downmix only a complete valid frame.
        if (!in.audio_samples || in.samples_per_sec != sample_rate ||
            (in.num_channels != 1 && in.num_channels != 2) ||
            in.num_samples != TGN_PCM_SAMPLES * in.num_channels ||
            in.bytes_per_sample != sizeof(int16_t) * in.num_channels) {
            return true;
        }
        Pcm frame{};
        for (size_t i = 0; i < frame.size(); ++i) {
            const auto offset = i * in.num_channels;
            const auto first = static_cast<int32_t>(in.audio_samples[offset]);
            frame[i] = in.num_channels == 1 ? static_cast<int16_t>(first)
                : static_cast<int16_t>((first + in.audio_samples[offset + 1]) / 2);
        }
        std::lock_guard lock(shared_->mutex);
        if (shared_->availability() != TGN_OK) return true;
        if (!shared_->rx.push(frame, captured_at)) shared_->fail();
        return true;
    }
};

void register_engine() {
    static std::once_flag initialized;
    std::call_once(initialized, [] {
        tgcalls::Register<tgcalls::InstanceV2ReferenceImpl>();
    });
}

bool supported_version(const char *version) {
    // Narrow surface: only the upstream reference implementation's 11.0.0
    // protocol. Do not claim compatibility with untested variants.
    if (!version || std::strcmp(version, "11.0.0") != 0) return false;
    register_engine();
    const auto versions = tgcalls::Meta::Versions();
    return std::find(versions.begin(), versions.end(), version) != versions.end();
}
int state_code(tgcalls::State state) {
    switch (state) {
    case tgcalls::State::WaitInit: return 0;
    case tgcalls::State::WaitInitAck: return 1;
    case tgcalls::State::Established: return 2;
    case tgcalls::State::Failed: return 3;
    case tgcalls::State::Reconnecting: return 4;
    }
    return 3;
}
} // namespace

struct tgn_call {
    std::shared_ptr<Shared> shared;
    std::unique_ptr<tgcalls::Instance> instance;
};

extern "C" uint32_t tgn_abi_version() { return TGN_ABI_VERSION; }
extern "C" int tgn_supported_version(const char *version) {
    try { return supported_version(version) ? TGN_OK : TGN_INVALID; }
    catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_create(const tgn_config *config, tgn_call **out) {
    if (!out) return TGN_INVALID;
    *out = nullptr;
    if (!config || !config->key || config->key_len != 256 ||
        config->max_api_layer <= 0 || config->server_count > max_servers ||
        (config->server_count && !config->servers) ||
        config->outgoing > 1 || config->enable_p2p > 1) return TGN_INVALID;
    try {
        if (!supported_version(config->version)) return TGN_INVALID;
        if (config->max_api_layer > tgcalls::Meta::MaxLayer()) return TGN_INVALID;
        auto shared = std::make_shared<Shared>();
        auto key = std::make_shared<std::array<uint8_t, 256>>();
        std::copy_n(config->key, key->size(), key->begin());
        std::vector<tgcalls::RtcServer> servers;
        servers.reserve(config->server_count);
        for (size_t i = 0; i < config->server_count; ++i) {
            const auto &s = config->servers[i];
            if (!s.host || !*s.host || !s.port || s.is_turn > 1 || s.is_tcp > 1 ||
                !s.login || !s.password) return TGN_INVALID;
            tgcalls::RtcServer native{};
            native.id = s.id;
            native.host = s.host;
            native.port = s.port;
            native.login = s.login;
            native.password = s.password;
            native.isTurn = s.is_turn;
            native.isTcp = s.is_tcp;
            servers.push_back(std::move(native));
        }
        tgcalls::FakeAudioDeviceModule::Options audio{};
        audio.samples_per_sec = sample_rate;
        audio.num_channels = 1;
        // The official fake device's default adds callback execution time
        // to each sleep. Use its public scheduler hook for the same Task
        // lifetime with absolute monotonic cadence, on each device thread.
        audio.scheduler_ = [](tgcalls::FakeAudioDeviceModule::Task task) {
            std::thread([task = std::move(task)]() mutable {
                tgn::run_audio_cadence(
                    task,
                    [] { return std::chrono::steady_clock::now(); },
                    [](auto deadline) { std::this_thread::sleep_until(deadline); });
            }).detach();
        };
        // Match official host CLI: disable the voice engine's built-in
        // EC/AGC/NS processing for supplied digital PCM. The producer owns
        // any preprocessing and must not assume microphone echo cancellation.
        audio.reports_builtin_processing = true;
        tgcalls::Descriptor descriptor{
            .version = config->version,
            .config = {
                .initializationTimeout = 10.0,
                .receiveTimeout = 10.0,
                .enableP2P = config->enable_p2p != 0,
                .allowTCP = true,
                .maxApiLayer = config->max_api_layer,
            },
            .rtcServers = std::move(servers),
            .encryptionKey = tgcalls::EncryptionKey(key, config->outgoing != 0),
            .stateUpdated = [shared](tgcalls::State state) {
                std::lock_guard lock(shared->mutex);
                if (shared->closing || shared->failed) return;
                shared->state = state_code(state);
                if (state == tgcalls::State::Failed) shared->fail();
            },
            .signalingDataEmitted = [shared](const std::vector<uint8_t> &data) {
                std::lock_guard lock(shared->mutex);
                if (shared->availability() != TGN_OK) return;
                if (data.empty() || data.size() > TGN_MAX_SIGNAL_BYTES ||
                    shared->signals.size() >= signal_capacity) {
                    shared->fail();
                    return;
                }
                try { shared->signals.push_back(data); }
                catch (...) { shared->fail(); }
            },
            .createAudioDeviceModule = tgcalls::FakeAudioDeviceModule::Creator(
                std::make_shared<Renderer>(shared), std::make_shared<Recorder>(shared), audio),
        };
        auto handle = std::make_unique<tgn_call>();
        handle->shared = shared;
        handle->instance = tgcalls::Meta::Create(config->version, std::move(descriptor));
        if (!handle->instance) return TGN_FAILED;
        *out = handle.release();
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_push_pcm_tracked(tgn_call *call, const int16_t *samples, size_t len,
                                     uint64_t *sequence) {
    if (!call || !samples || len != TGN_PCM_SAMPLES || !sequence) return TGN_INVALID;
    *sequence = 0;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        Pcm frame{};
        std::copy_n(samples, len, frame.begin());
        const auto result = call->shared->tx.push(frame, *sequence);
        if (result == TGN_FAILED) call->shared->fail();
        return result;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_push_pcm(tgn_call *call, const int16_t *samples, size_t len) {
    uint64_t sequence = 0;
    return tgn_push_pcm_tracked(call, samples, len, &sequence);
}
extern "C" int tgn_tx_consumed_sequence(tgn_call *call, uint64_t *sequence) {
    if (!call || !sequence) return TGN_INVALID;
    *sequence = 0;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        return call->shared->tx.legacy_consumed(*sequence);
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_push_pcm_tagged(tgn_call *call, const int16_t *samples, size_t len,
                                    uint64_t expected_generation, tgn_tx_position *position) {
    if (!position) return TGN_INVALID;
    *position = {};
    if (!call || !samples || len != TGN_PCM_SAMPLES || !expected_generation) return TGN_INVALID;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        Pcm frame{};
        std::copy_n(samples, len, frame.begin());
        const auto result = call->shared->tx.push_tagged(expected_generation, frame, *position);
        if (result == TGN_FAILED) call->shared->fail();
        return result;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_get_tx_progress(tgn_call *call, tgn_tx_position *position) {
    if (!position) return TGN_INVALID;
    *position = {};
    if (!call) return TGN_INVALID;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        *position = call->shared->tx.progress();
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_tx_purge(tgn_call *call, uint64_t expected_generation,
                             tgn_tx_purge_result *result) {
    if (!result) return TGN_INVALID;
    *result = {};
    if (!call || !expected_generation) return TGN_INVALID;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto available = call->shared->availability(); available != TGN_OK) return available;
        const auto status = call->shared->tx.purge(expected_generation, *result);
        if (status == TGN_FAILED) call->shared->fail();
        return status;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_pop_pcm(tgn_call *call, int16_t *samples, size_t len) {
    if (!call || !samples || len != TGN_PCM_SAMPLES) return TGN_INVALID;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        tgn::CaptureFrame record{};
        if (!call->shared->rx.pop(record)) return TGN_EMPTY;
        std::copy(record.frame.begin(), record.frame.end(), samples);
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_pop_pcm_fresh(tgn_call *call, int16_t *samples, size_t len,
                                 uint32_t max_age_us, uint64_t *sequence, uint64_t *age_us) {
    if (!call || !samples || len != TGN_PCM_SAMPLES || !sequence || !age_us ||
        !max_age_us || max_age_us > TGN_MAX_CAPTURE_AGE_US) return TGN_INVALID;
    *sequence = *age_us = 0;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        tgn::CaptureFrame record{};
        if (!call->shared->rx.pop_fresh(record, *age_us, tgn::CaptureClock::now(), max_age_us)) {
            return TGN_EMPTY;
        }
        std::copy(record.frame.begin(), record.frame.end(), samples);
        *sequence = record.sequence;
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_receive_signaling(tgn_call *call, const uint8_t *data, size_t len) {
    if (!call || !data || !len || len > TGN_MAX_SIGNAL_BYTES) return TGN_INVALID;
    try {
        {
            std::lock_guard lock(call->shared->mutex);
            if (auto result = call->shared->availability(); result != TGN_OK) return result;
        }
        call->instance->receiveSignalingData(std::vector<uint8_t>(data, data + len));
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_pop_signaling(tgn_call *call, uint8_t *data, size_t cap, size_t *written) {
    if (!call || !data || !written) return TGN_INVALID;
    *written = 0;
    try {
        std::lock_guard lock(call->shared->mutex);
        if (auto result = call->shared->availability(); result != TGN_OK) return result;
        if (call->shared->signals.empty()) return TGN_EMPTY;
        const auto &front = call->shared->signals.front();
        if (front.size() > cap) return TGN_INVALID;
        std::copy(front.begin(), front.end(), data);
        *written = front.size();
        call->shared->signals.pop_front();
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" int tgn_state(tgn_call *call, int *out) {
    if (!call || !out) return TGN_INVALID;
    try {
        std::lock_guard lock(call->shared->mutex);
        *out = call->shared->closing ? 5 : call->shared->state;
        return TGN_OK;
    } catch (...) { return TGN_FAILED; }
}

static void request_stop(tgn_call *call) {
    auto shared = call->shared;
    {
        std::lock_guard lock(shared->mutex);
        if (shared->closing) return;
        shared->closing = true;
        shared->close_queues();
    }
    // Only shared state crosses the asynchronous completion boundary.
    try {
        call->instance->stop([shared](tgcalls::FinalState) {
            {
                std::lock_guard lock(shared->mutex);
                shared->did_stop = true;
            }
            shared->stopped.notify_all();
        });
    } catch (...) {
        {
            std::lock_guard lock(shared->mutex);
            shared->stop_failed = true;
        }
        shared->stopped.notify_all();
    }
}
extern "C" int tgn_stop(tgn_call *call, uint32_t timeout_ms) {
    if (!call) return TGN_INVALID;
    try {
        request_stop(call);
        auto shared = call->shared;
        std::unique_lock lock(shared->mutex);
        if (!shared->stopped.wait_for(lock, std::chrono::milliseconds(timeout_ms),
            [&] { return shared->did_stop || shared->stop_failed; })) return TGN_TIMEOUT;
        return shared->stop_failed ? TGN_FAILED : TGN_OK;
    } catch (...) { return TGN_FAILED; }
}
extern "C" void tgn_destroy(tgn_call *call) {
    if (!call) return;
    // Intentionally wait for the upstream stop callback before destroying its
    // instance. A hung engine must be handled by a caller's process supervisor,
    // not by prematurely destroying a possibly-active instance. No Rust
    // callbacks or references can outlive the call.
    try {
        request_stop(call);
        auto shared = call->shared;
        {
            std::unique_lock lock(shared->mutex);
            shared->stopped.wait(lock, [&] { return shared->did_stop || shared->stop_failed; });
            if (shared->stop_failed) return; // quarantine uncertain native instance
        }
        delete call;
    } catch (...) {
        // No exceptions may cross the ABI. A native failure during teardown
        // leaves its opaque instance quarantined until the process exits.
    }
}

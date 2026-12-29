// TEST ONLY. Deterministic C ABI fixture: NOT a Telegram implementation.
// Only linked by scripts/test-abi-fixture.sh into a private test directory.
#include "tgcalls_native.h"
#include <stdlib.h>
#include <string.h>

struct tgn_call {
    int closed, has_frame, has_signal;
    size_t signal_len;
    uint64_t sequence, consumed;
    int16_t frame[TGN_PCM_SAMPLES];
    uint8_t signal[TGN_MAX_SIGNAL_BYTES];
};
#ifndef TGN_TEST_ABI_VERSION
#define TGN_TEST_ABI_VERSION TGN_ABI_VERSION
#endif
uint32_t tgn_abi_version(void) { return TGN_TEST_ABI_VERSION; }
int tgn_supported_version(const char *version) {
    return version && strcmp(version, "11.0.0") == 0 ? TGN_OK : TGN_INVALID;
}
int tgn_create(const tgn_config *c, tgn_call **out) {
    if (!out) return TGN_INVALID;
    *out = NULL;
    if (!c || !c->key || c->key_len != 256 || tgn_supported_version(c->version) || c->max_api_layer <= 0) return TGN_INVALID;
    *out = calloc(1, sizeof(tgn_call));
    return *out ? TGN_OK : TGN_FAILED;
}
int tgn_push_pcm_tracked(tgn_call *c, const int16_t *s, size_t n, uint64_t *sequence) {
    if (!c || !s || n != TGN_PCM_SAMPLES || !sequence) return TGN_INVALID;
    *sequence = 0;
    if (c->closed) return TGN_CLOSED;
    if (c->has_frame) return TGN_FULL;
    memcpy(c->frame, s, sizeof(c->frame));
    c->has_frame = 1;
    c->sequence++;
    *sequence = c->sequence;
    return TGN_OK;
}
int tgn_push_pcm(tgn_call *c, const int16_t *s, size_t n) {
    uint64_t seq = 0;
    return tgn_push_pcm_tracked(c, s, n, &seq);
}
int tgn_tx_consumed_sequence(tgn_call *c, uint64_t *sequence) {
    if (!c || !sequence) return TGN_INVALID;
    *sequence = 0;
    if (c->closed) return TGN_CLOSED;
    *sequence = c->consumed;
    return TGN_OK;
}
int tgn_pop_pcm(tgn_call *c, int16_t *s, size_t n) {
    if (!c || !s || n != TGN_PCM_SAMPLES) return TGN_INVALID;
    if (c->closed) return TGN_CLOSED;
    if (!c->has_frame) return TGN_EMPTY;
    memcpy(s, c->frame, sizeof(c->frame));
    c->has_frame = 0;
    c->consumed = c->sequence; /* simulated callback only */
    return TGN_OK;
}
// Deterministic one-millisecond fixture age; not actual media timing.
int tgn_pop_pcm_fresh(tgn_call *c, int16_t *s, size_t n, uint32_t max_age_us,
                      uint64_t *sequence, uint64_t *age_us) {
    if (!c || !s || n != TGN_PCM_SAMPLES || !sequence || !age_us ||
        !max_age_us || max_age_us > TGN_MAX_CAPTURE_AGE_US) return TGN_INVALID;
    *sequence = *age_us = 0;
    if (c->closed) return TGN_CLOSED;
    if (!c->has_frame) return TGN_EMPTY;
    if (max_age_us < 1000) {
        c->has_frame = 0;
        c->consumed = c->sequence; /* simulated callback before stale RX drop */
        return TGN_EMPTY;
    }
    int result = tgn_pop_pcm(c, s, n);
    if (result == TGN_OK) {
        *sequence = c->sequence;
        *age_us = 1000;
    }
    return result;
}
int tgn_receive_signaling(tgn_call *c, const uint8_t *s, size_t n) {
    if (!c || !s || !n || n > TGN_MAX_SIGNAL_BYTES) return TGN_INVALID;
    if (c->closed) return TGN_CLOSED;
    if (c->has_signal) return TGN_FULL;
    memcpy(c->signal, s, n);
    c->signal_len = n;
    c->has_signal = 1;
    return TGN_OK;
}
int tgn_pop_signaling(tgn_call *c, uint8_t *s, size_t cap, size_t *n) {
    if (!c || !s || !n) return TGN_INVALID;
    *n = 0;
    if (c->closed) return TGN_CLOSED;
    if (!c->has_signal) return TGN_EMPTY;
    if (c->signal_len > cap) return TGN_INVALID;
    memcpy(s, c->signal, c->signal_len);
    *n = c->signal_len;
    c->has_signal = 0;
    return TGN_OK;
}
int tgn_state(tgn_call *c, int *state) {
    if (!c || !state) return TGN_INVALID;
    *state = c->closed ? 5 : 2;
    return TGN_OK;
}
int tgn_stop(tgn_call *c, uint32_t timeout_ms) {
    if (!c) return TGN_INVALID;
    c->closed = 1;
    c->has_frame = c->has_signal = 0;
    return timeout_ms == 0 ? TGN_TIMEOUT : TGN_OK;
}
void tgn_destroy(tgn_call *c) { free(c); }

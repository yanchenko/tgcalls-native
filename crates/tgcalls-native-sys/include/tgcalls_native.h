#ifndef TGCALLS_NATIVE_H
#define TGCALLS_NATIVE_H
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif
#if defined(__GNUC__)
#define TGN_PUBLIC __attribute__((visibility("default")))
#else
#define TGN_PUBLIC
#endif

#define TGN_ABI_VERSION 4
#define TGN_PCM_SAMPLES 480
#define TGN_MAX_SIGNAL_BYTES 65536
#define TGN_MAX_CAPTURE_AGE_US 1000000
/* Single owning thread for all functions on one call. No concurrent calls
 * or destroy, no use after destroy; input buffers must remain valid for the
 * duration of the function. Create copies inputs; returned frame/packet
 * bytes are copied into caller-owned buffers. A stop timeout counts from
 * after stop submission, not a hard overall wall-clock deadline. Destroy
 * waits for completion; a supervisor is required for a bounded teardown. */
typedef struct tgn_call tgn_call;
typedef struct {
    uint8_t id;
    const char *host;
    uint16_t port;
    const char *login;
    const char *password;
    uint8_t is_turn;
    uint8_t is_tcp;
} tgn_server;

typedef struct {
    const char *version;
    const uint8_t *key;
    size_t key_len;
    uint8_t outgoing;
    uint8_t enable_p2p;
    int max_api_layer;
    const tgn_server *servers;
    size_t server_count;
} tgn_config;

enum { TGN_OK = 0, TGN_EMPTY = 1, TGN_CLOSED = 2, TGN_FULL = 3, TGN_TIMEOUT = 4, TGN_STALE = 5,
       TGN_INVALID = -1, TGN_FAILED = -2 };

TGN_PUBLIC uint32_t tgn_abi_version(void);
TGN_PUBLIC int tgn_supported_version(const char *version);
TGN_PUBLIC int tgn_create(const tgn_config *config, tgn_call **out);
TGN_PUBLIC int tgn_push_pcm(tgn_call *call, const int16_t *samples, size_t len);
/* ABI3-style scalar TX APIs accept generation 1 only. After a successful
 * purge they return TGN_STALE, so an old scalar cannot acknowledge a new frame.
 * Queue a copied 10ms frame and return its nonzero, call-local FIFO sequence.
 * All successful pushes, including legacy push_pcm, advance the same sequence.
 * Full rejects the offered frame; no sequence or retry permission is returned.
 * Output pointers must not overlap inputs. Only OK returns metadata.
 * Consumed is the last frame copied out by the native recording callback,
 * or zero before the first; not an encoder/network or remote playback ACK.
 * Terminal failure/stop/queue discard make receipt queries fail. */
TGN_PUBLIC int tgn_push_pcm_tracked(tgn_call *call, const int16_t *samples, size_t len,
                                    uint64_t *sequence);
TGN_PUBLIC int tgn_tx_consumed_sequence(tgn_call *call, uint64_t *sequence);
/* ABI4: sequence starts at 1 for each nonzero TX generation; a progress
 * position's sequence is the last frame actually copied by Recorder, or 0.
 * Compare only positions with the same generation. All output structs are
 * zeroed on a definite refusal; pointers must not overlap inputs. */
typedef struct {
    uint64_t generation, sequence;
} tgn_tx_position;
typedef struct {
    uint64_t generation, previous_consumed, discarded;
} tgn_tx_purge_result;
TGN_PUBLIC int tgn_push_pcm_tagged(tgn_call *call, const int16_t *samples, size_t len,
                                   uint64_t expected_generation, tgn_tx_position *position);
TGN_PUBLIC int tgn_get_tx_progress(tgn_call *call, tgn_tx_position *position);
/* Atomically zero/discard queued TX frames for the expected generation only.
 * Return a fresh generation, last actual old consumption and discarded count.
 * Never advance old consumption for discarded frames. RX and signaling are
 * unchanged. Frames already copied by Recorder cannot be recalled. */
TGN_PUBLIC int tgn_tx_purge(tgn_call *call, uint64_t expected_generation,
                            tgn_tx_purge_result *result);
TGN_PUBLIC int tgn_pop_pcm(tgn_call *call, int16_t *samples, size_t len);
/* Discard older frames under queue lock, return oldest remaining fresh frame.
 * EMPTY means no frame within max_age_us (1..1000000), including all discarded.
 * sequence starts at 1, grows per accepted capture; gaps indicate loss.
 * age_us is monotonic elapsed from renderer callback entry to pop, rounded up.
 * It does not include upstream media delay or elapsed time after this call.
 * Output pointers must not overlap. Only OK returns frame and metadata. */
TGN_PUBLIC int tgn_pop_pcm_fresh(tgn_call *call, int16_t *samples, size_t len,
                                uint32_t max_age_us, uint64_t *sequence, uint64_t *age_us);
TGN_PUBLIC int tgn_receive_signaling(tgn_call *call, const uint8_t *data, size_t len);
TGN_PUBLIC int tgn_pop_signaling(tgn_call *call, uint8_t *data, size_t cap, size_t *written);
TGN_PUBLIC int tgn_state(tgn_call *call, int *out);
TGN_PUBLIC int tgn_stop(tgn_call *call, uint32_t timeout_ms);
TGN_PUBLIC void tgn_destroy(tgn_call *call);

#ifdef __cplusplus
}
#endif
#endif

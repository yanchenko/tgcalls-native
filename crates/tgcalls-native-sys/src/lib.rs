//! Raw declarations for the hand-reviewed narrow C ABI, not Telegram's C++ ABI.
#![no_std]

use core::ffi::{c_char, c_int};

pub const ABI_VERSION: u32 = 4;
pub const MAX_CAPTURE_AGE_US: u32 = 1_000_000;
pub const PCM_SAMPLES: usize = 480;
pub const MAX_SIGNAL_BYTES: usize = 65_536;
pub const OK: c_int = 0;
pub const EMPTY: c_int = 1;
pub const CLOSED: c_int = 2;
pub const FULL: c_int = 3;
pub const TIMEOUT: c_int = 4;
pub const STALE: c_int = 5;
pub const INVALID: c_int = -1;
pub const FAILED: c_int = -2;

#[repr(C)]
pub struct Call {
    _private: [u8; 0],
}

#[repr(C)]
pub struct RtcServer {
    pub id: u8,
    pub host: *const c_char,
    pub port: u16,
    pub login: *const c_char,
    pub password: *const c_char,
    pub is_turn: u8,
    pub is_tcp: u8,
}

#[repr(C)]
pub struct Config {
    pub version: *const c_char,
    pub key: *const u8,
    pub key_len: usize,
    pub outgoing: u8,
    pub enable_p2p: u8,
    pub max_api_layer: c_int,
    pub servers: *const RtcServer,
    pub server_count: usize,
}

#[repr(C)]
#[derive(Default, Clone, Copy)]
pub struct TxPosition {
    pub generation: u64,
    pub sequence: u64,
}

#[repr(C)]
#[derive(Default, Clone, Copy)]
pub struct TxPurgeResult {
    pub generation: u64,
    pub previous_consumed: u64,
    pub discarded: u64,
}

#[cfg(feature = "native")]
unsafe extern "C" {
    pub fn tgn_abi_version() -> u32;
    pub fn tgn_supported_version(version: *const c_char) -> c_int;
    pub fn tgn_create(config: *const Config, out: *mut *mut Call) -> c_int;
    pub fn tgn_push_pcm(call: *mut Call, samples: *const i16, len: usize) -> c_int;
    pub fn tgn_push_pcm_tracked(
        call: *mut Call,
        samples: *const i16,
        len: usize,
        sequence: *mut u64,
    ) -> c_int;
    pub fn tgn_tx_consumed_sequence(call: *mut Call, sequence: *mut u64) -> c_int;
    pub fn tgn_push_pcm_tagged(
        call: *mut Call,
        samples: *const i16,
        len: usize,
        expected_generation: u64,
        position: *mut TxPosition,
    ) -> c_int;
    pub fn tgn_get_tx_progress(call: *mut Call, position: *mut TxPosition) -> c_int;
    pub fn tgn_tx_purge(
        call: *mut Call,
        expected_generation: u64,
        result: *mut TxPurgeResult,
    ) -> c_int;
    pub fn tgn_pop_pcm(call: *mut Call, samples: *mut i16, len: usize) -> c_int;
    pub fn tgn_pop_pcm_fresh(
        call: *mut Call,
        samples: *mut i16,
        len: usize,
        max_age_us: u32,
        sequence: *mut u64,
        age_us: *mut u64,
    ) -> c_int;
    pub fn tgn_receive_signaling(call: *mut Call, data: *const u8, len: usize) -> c_int;
    pub fn tgn_pop_signaling(
        call: *mut Call,
        data: *mut u8,
        cap: usize,
        written: *mut usize,
    ) -> c_int;
    pub fn tgn_state(call: *mut Call, out: *mut c_int) -> c_int;
    pub fn tgn_stop(call: *mut Call, timeout_ms: u32) -> c_int;
    pub fn tgn_destroy(call: *mut Call);
}

//! A small one-to-one audio boundary around the official Telegram call engine.
//! Telegram authentication, signaling transport and call-key negotiation are
//! deliberately outside this crate. No calls can occur with default features.
#![forbid(unsafe_op_in_unsafe_fn)]

pub const PCM_SAMPLES: usize = 480;
/// Ten milliseconds of mono signed 16-bit PCM at 48 kHz.
pub type PcmFrame = [i16; PCM_SAMPLES];

#[cfg(feature = "native")]
mod native;
#[cfg(feature = "native")]
pub use native::*;

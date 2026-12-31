use std::sync::atomic::{AtomicU64, Ordering};
use std::{ffi::CString, marker::PhantomData, ptr::NonNull, rc::Rc, time::Duration};
use tgcalls_native_sys as sys;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidInput,
    AbiMismatch,
    UnsupportedVersion,
    NativeFailure,
    Closed,
    Full,
    Timeout,
    StaleGeneration,
}

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{self:?}")
    }
}
impl std::error::Error for Error {}

/// TURN/STUN server data from the caller's already-authorized Telegram session.
/// No Debug implementation: server credentials must not leak into logs.
pub struct RtcServer<'a> {
    pub id: u8,
    pub host: &'a str,
    pub port: u16,
    pub login: &'a str,
    pub password: &'a str,
    pub is_turn: bool,
    pub is_tcp: bool,
}

/// A negotiated one-to-one call. The caller must supply the verified 256-byte
/// shared call key; this crate neither derives nor persists it.
pub struct Config<'a> {
    pub version: &'a str,
    pub key: &'a [u8; 256],
    pub outgoing: bool,
    pub enable_p2p: bool,
    pub max_api_layer: i32,
    pub servers: &'a [RtcServer<'a>],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Waiting,
    WaitingAck,
    Established,
    Failed,
    Reconnecting,
    Closed,
}

fn status(value: i32) -> Result<(), Error> {
    match value {
        sys::OK => Ok(()),
        sys::INVALID => Err(Error::InvalidInput),
        sys::CLOSED => Err(Error::Closed),
        sys::FULL => Err(Error::Full),
        sys::TIMEOUT => Err(Error::Timeout),
        sys::STALE => Err(Error::StaleGeneration),
        _ => Err(Error::NativeFailure),
    }
}

fn cstring(value: &str, max_bytes: usize) -> Result<CString, Error> {
    if value.len() > max_bytes {
        return Err(Error::InvalidInput);
    }
    CString::new(value).map_err(|_| Error::InvalidInput)
}

struct OwnedServer {
    host: CString,
    login: CString,
    password: CString,
}
/// One thread owns a call. Native media threads enqueue bounded copied frames;
/// no callbacks into Rust, borrowed callback buffers, or unwinding across FFI.
/// This type is intentionally neither Send nor Sync.
///
/// The upstream stop completion is asynchronous. Explicit stop accepts a
/// timeout; dropping the object waits for the native engine's stop completion.
/// Run in a supervised process when a bounded teardown is mandatory.
///
/// ```compile_fail
/// fn assert_send<T: Send>() {}
/// assert_send::<tgcalls_native::Call>();
/// ```
///
/// ```compile_fail
/// fn assert_sync<T: Sync>() {}
/// assert_sync::<tgcalls_native::Call>();
/// ```
pub struct Call {
    ptr: NonNull<sys::Call>,
    tx_identity: u64,
    _thread: PhantomData<Rc<()>>,
}

/// A physical TX enqueue receipt, valid only for its local generation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TxReceipt {
    generation: u64,
    sequence: u64,
    call_identity: u64,
}

impl TxReceipt {
    pub fn generation(self) -> u64 {
        self.generation
    }
    pub fn sequence(self) -> u64 {
        self.sequence
    }
}

/// The last actual Recorder copy within the current TX generation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TxProgress {
    generation: u64,
    sequence: u64,
    call_identity: u64,
}

impl TxProgress {
    pub fn generation(self) -> u64 {
        self.generation
    }
    pub fn sequence(self) -> u64 {
        self.sequence
    }

    /// Local native FIFO consumption only, never remote hearing.
    pub fn has_consumed(self, receipt: TxReceipt) -> bool {
        self.call_identity == receipt.call_identity
            && self.generation != 0
            && self.generation == receipt.generation
            && receipt.sequence != 0
            && self.sequence >= receipt.sequence
    }
}

/// Unconsumed old queued frames are discarded, not acknowledged. New
/// sequence starts at zero; old receipts cannot match this generation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TxPurge {
    pub generation: u64,
    pub previous_consumed: u64,
    pub discarded: u64,
}

/// Captured PCM with native queue freshness evidence. Age excludes upstream
/// media delay and increases after this result leaves the native boundary.
#[derive(Clone, PartialEq, Eq)]
pub struct CapturedPcm {
    pub frame: crate::PcmFrame,
    pub sequence: u64,
    pub age: Duration,
}
impl std::fmt::Debug for CapturedPcm {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("CapturedPcm")
            .field("sequence", &self.sequence)
            .field("age", &self.age)
            .finish_non_exhaustive()
    }
}

impl Call {
    pub fn new(config: Config<'_>) -> Result<Self, Error> {
        if config.version.is_empty() || config.max_api_layer <= 0 || config.servers.len() > 32 {
            return Err(Error::InvalidInput);
        }
        let version = cstring(config.version, 64)?;
        let owned: Vec<OwnedServer> = config
            .servers
            .iter()
            .map(|s| {
                if s.host.is_empty() || s.port == 0 {
                    return Err(Error::InvalidInput);
                }
                Ok(OwnedServer {
                    host: cstring(s.host, 255)?,
                    login: cstring(s.login, 1024)?,
                    password: cstring(s.password, 1024)?,
                })
            })
            .collect::<Result<_, Error>>()?;
        let servers: Vec<sys::RtcServer> = config
            .servers
            .iter()
            .zip(&owned)
            .map(|(s, o)| sys::RtcServer {
                id: s.id,
                host: o.host.as_ptr(),
                port: s.port,
                login: o.login.as_ptr(),
                password: o.password.as_ptr(),
                is_turn: u8::from(s.is_turn),
                is_tcp: u8::from(s.is_tcp),
            })
            .collect();
        // SAFETY: no arguments; checks the ABI before any other call.
        if unsafe { sys::tgn_abi_version() } != sys::ABI_VERSION {
            return Err(Error::AbiMismatch);
        }
        // SAFETY: version is a live NUL-terminated, bounded C string.
        match unsafe { sys::tgn_supported_version(version.as_ptr()) } {
            sys::OK => (),
            sys::INVALID => return Err(Error::UnsupportedVersion),
            _ => return Err(Error::NativeFailure),
        };
        let raw = sys::Config {
            version: version.as_ptr(),
            key: config.key.as_ptr(),
            key_len: config.key.len(),
            outgoing: u8::from(config.outgoing),
            enable_p2p: u8::from(config.enable_p2p),
            max_api_layer: config.max_api_layer,
            servers: servers.as_ptr(),
            server_count: servers.len(),
        };
        static NEXT_CALL_IDENTITY: AtomicU64 = AtomicU64::new(1);
        let tx_identity = NEXT_CALL_IDENTITY
            .fetch_update(Ordering::Relaxed, Ordering::Relaxed, |id| id.checked_add(1))
            .map_err(|_| Error::NativeFailure)?;
        let mut ptr = std::ptr::null_mut();
        // SAFETY: raw borrows live storage only for this call. The shim copies
        // all input into C++ owned storage before returning; out is writable.
        status(unsafe { sys::tgn_create(&raw, &mut ptr) })?;
        let ptr = NonNull::new(ptr).ok_or(Error::NativeFailure)?;
        Ok(Self {
            ptr,
            tx_identity,
            _thread: PhantomData,
        })
    }

    /// Queue one 10-ms TX frame in initial generation 1 only. After a
    /// successful purge, use the generation-tagged API.
    pub fn push_pcm(&mut self, frame: &crate::PcmFrame) -> Result<(), Error> {
        // SAFETY: exclusive owner; live exact-size input copied by the shim.
        status(unsafe { sys::tgn_push_pcm(self.ptr.as_ptr(), frame.as_ptr(), frame.len()) })
    }

    /// Queue one copied 10ms TX frame and return its nonzero call-local
    /// sequence in initial generation 1 only. Full rejects the offered
    /// frame, with no receipt. After purge, returns StaleGeneration.
    pub fn push_pcm_tracked(&mut self, frame: &crate::PcmFrame) -> Result<u64, Error> {
        let mut sequence = 0;
        // SAFETY: exclusive live handle, nonoverlapping valid buffers.
        status(unsafe {
            sys::tgn_push_pcm_tracked(
                self.ptr.as_ptr(),
                frame.as_ptr(),
                frame.len(),
                &mut sequence,
            )
        })?;
        if sequence == 0 {
            return Err(Error::NativeFailure);
        }
        Ok(sequence)
    }

    /// Last sequential TX frame copied out by the native recording callback
    /// (zero before any). Local queue consumption, not remote hearing,
    /// packet delivery or an encoder ACK. Terminal error invalidates receipt;
    /// after purge this scalar ABI3-style query returns StaleGeneration.
    pub fn tx_consumed_sequence(&mut self) -> Result<u64, Error> {
        let mut sequence = 0;
        // SAFETY: exclusive live handle and writable out parameter.
        status(unsafe { sys::tgn_tx_consumed_sequence(self.ptr.as_ptr(), &mut sequence) })?;
        Ok(sequence)
    }

    /// Queue a copied 10-ms TX frame in the exact current native generation.
    /// A stale generation or Full refuses the offer without a sequence.
    pub fn push_pcm_tagged(
        &mut self,
        expected_generation: u64,
        frame: &crate::PcmFrame,
    ) -> Result<TxReceipt, Error> {
        if expected_generation == 0 {
            return Err(Error::InvalidInput);
        }
        let mut position = sys::TxPosition::default();
        // SAFETY: exclusive live handle, exact-size nonoverlapping buffers.
        status(unsafe {
            sys::tgn_push_pcm_tagged(
                self.ptr.as_ptr(),
                frame.as_ptr(),
                frame.len(),
                expected_generation,
                &mut position,
            )
        })?;
        if position.generation != expected_generation || position.sequence == 0 {
            return Err(Error::NativeFailure);
        }
        Ok(TxReceipt {
            generation: position.generation,
            sequence: position.sequence,
            call_identity: self.tx_identity,
        })
    }

    /// Last actual local Recorder consumption in the current generation.
    pub fn tx_progress(&mut self) -> Result<TxProgress, Error> {
        let mut position = sys::TxPosition::default();
        // SAFETY: exclusive live handle and writable output.
        status(unsafe { sys::tgn_get_tx_progress(self.ptr.as_ptr(), &mut position) })?;
        if position.generation == 0 {
            return Err(Error::NativeFailure);
        }
        Ok(TxProgress {
            generation: position.generation,
            sequence: position.sequence,
            call_identity: self.tx_identity,
        })
    }

    /// Atomically discard queued old-generation TX audio only. Returns the
    /// true previously copied prefix and distinct discarded frame count.
    /// Audio the native Recorder already copied cannot be recalled. RX and
    /// signaling are unchanged. Do not retry an uncertain native failure.
    pub fn purge_tx(&mut self, expected_generation: u64) -> Result<TxPurge, Error> {
        if expected_generation == 0 {
            return Err(Error::InvalidInput);
        }
        let mut result = sys::TxPurgeResult::default();
        // SAFETY: exclusive live handle and writable output.
        status(unsafe { sys::tgn_tx_purge(self.ptr.as_ptr(), expected_generation, &mut result) })?;
        if expected_generation.checked_add(1) != Some(result.generation) {
            return Err(Error::NativeFailure);
        }
        Ok(TxPurge {
            generation: result.generation,
            previous_consumed: result.previous_consumed,
            discarded: result.discarded,
        })
    }

    /// Copy the next rendered frame. The native receive queue drops its oldest
    /// audio frame under backpressure; signals instead fail closed on overflow.
    pub fn pop_pcm(&mut self) -> Result<Option<crate::PcmFrame>, Error> {
        let mut frame = [0; crate::PCM_SAMPLES];
        // SAFETY: valid exclusive handle and initialized writable frame.
        let result =
            unsafe { sys::tgn_pop_pcm(self.ptr.as_ptr(), frame.as_mut_ptr(), frame.len()) };
        if result == sys::EMPTY {
            return Ok(None);
        }
        status(result)?;
        Ok(Some(frame))
    }

    /// Return the oldest remaining frame no older than max_age at native pop.
    /// Stale frames are discarded; None means no fresh frame, not a zero frame.
    /// The caller must account for elapsed handoff time and sequence gaps.
    pub fn pop_pcm_fresh(&mut self, max_age: Duration) -> Result<Option<CapturedPcm>, Error> {
        let max_age_us = u32::try_from(max_age.as_micros()).map_err(|_| Error::InvalidInput)?;
        if max_age_us == 0 || max_age > Duration::from_micros(u64::from(sys::MAX_CAPTURE_AGE_US)) {
            return Err(Error::InvalidInput);
        }
        let mut frame = [0; crate::PCM_SAMPLES];
        let (mut sequence, mut age_us) = (0, 0);
        // SAFETY: exclusive live owner, nonoverlapping initialized buffers.
        let result = unsafe {
            sys::tgn_pop_pcm_fresh(
                self.ptr.as_ptr(),
                frame.as_mut_ptr(),
                frame.len(),
                max_age_us,
                &mut sequence,
                &mut age_us,
            )
        };
        if result == sys::EMPTY {
            return Ok(None);
        }
        status(result)?;
        if sequence == 0 || age_us > u64::from(max_age_us) {
            return Err(Error::NativeFailure);
        }
        Ok(Some(CapturedPcm {
            frame,
            sequence,
            age: Duration::from_micros(age_us),
        }))
    }

    /// Deliver an already-authorized Telegram signaling packet.
    pub fn receive_signaling(&mut self, data: &[u8]) -> Result<(), Error> {
        if data.is_empty() || data.len() > sys::MAX_SIGNAL_BYTES {
            return Err(Error::InvalidInput);
        }
        // SAFETY: bounded live input slice; the shim takes a copy.
        status(unsafe { sys::tgn_receive_signaling(self.ptr.as_ptr(), data.as_ptr(), data.len()) })
    }

    pub fn pop_signaling(&mut self) -> Result<Option<Vec<u8>>, Error> {
        let mut data = vec![0; sys::MAX_SIGNAL_BYTES];
        let mut written = 0;
        // SAFETY: valid owned handle and writable initialized buffer.
        let result = unsafe {
            sys::tgn_pop_signaling(
                self.ptr.as_ptr(),
                data.as_mut_ptr(),
                data.len(),
                &mut written,
            )
        };
        if result == sys::EMPTY {
            return Ok(None);
        }
        status(result)?;
        if written == 0 || written > data.len() {
            return Err(Error::NativeFailure);
        }
        data.truncate(written);
        Ok(Some(data))
    }

    pub fn state(&mut self) -> Result<State, Error> {
        let mut value = 0;
        // SAFETY: valid handle; out points to one initialized integer.
        status(unsafe { sys::tgn_state(self.ptr.as_ptr(), &mut value) })?;
        match value {
            0 => Ok(State::Waiting),
            1 => Ok(State::WaitingAck),
            2 => Ok(State::Established),
            3 => Ok(State::Failed),
            4 => Ok(State::Reconnecting),
            5 => Ok(State::Closed),
            _ => Err(Error::NativeFailure),
        }
    }

    /// Request stop and clear queued PCM/signals. Wait at most timeout after
    /// the synchronous native stop request returns; this is not a hard
    /// overall wall-clock deadline.
    /// A timeout never reopens the call; the caller can retry waiting.
    pub fn stop(&mut self, timeout: Duration) -> Result<(), Error> {
        let ms = u32::try_from(timeout.as_millis()).map_err(|_| Error::InvalidInput)?;
        // SAFETY: owned live handle, no external callbacks into Rust.
        status(unsafe { sys::tgn_stop(self.ptr.as_ptr(), ms) })
    }
}

impl Drop for Call {
    fn drop(&mut self) {
        // SAFETY: pointer is uniquely owned and released exactly once.
        unsafe { sys::tgn_destroy(self.ptr.as_ptr()) }
    }
}

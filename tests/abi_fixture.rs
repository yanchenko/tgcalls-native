#![cfg(feature = "native")]
use std::time::Duration;
use tgcalls_native::{Call, Config, Error, State};

fn config(version: &str) -> Config<'_> {
    static KEY: [u8; 256] = [17; 256];
    Config {
        version,
        key: &KEY,
        outgoing: false,
        enable_p2p: true,
        max_api_layer: 92,
        servers: &[],
    }
}

#[test]
#[ignore = "must use explicit isolated C ABI fixture, never real native library"]
fn rejects_invalid_version_strings_before_native_create() {
    assert!(matches!(Call::new(config("")), Err(Error::InvalidInput)));
    assert!(matches!(
        Call::new(config("11.0.0\0not-a-version")),
        Err(Error::InvalidInput)
    ));
    assert!(matches!(
        Call::new(config("99.0.0")),
        Err(Error::UnsupportedVersion)
    ));
}

#[test]
#[ignore = "must use explicit isolated C ABI fixture, never real native library"]
fn copied_frames_signals_status_and_stop_are_sound_across_c_abi() {
    let mut call = Call::new(config("11.0.0")).unwrap();
    assert_eq!(call.state().unwrap(), State::Established);
    assert_eq!(call.pop_pcm(), Ok(None));
    let mut pcm = [123; 480];
    call.push_pcm(&pcm).unwrap();
    pcm.fill(42);
    assert_eq!(call.push_pcm(&pcm), Err(Error::Full));
    assert_eq!(call.pop_pcm(), Ok(Some([123; 480])));
    assert_eq!(call.pop_pcm(), Ok(None));
    assert_eq!(call.receive_signaling(&[]), Err(Error::InvalidInput));
    assert_eq!(
        call.receive_signaling(&vec![0u8; 65_537]),
        Err(Error::InvalidInput)
    );
    let mut packet = vec![1, 2, 3];
    call.receive_signaling(&packet).unwrap();
    packet.clear();
    assert_eq!(call.pop_signaling().unwrap(), Some(vec![1, 2, 3]));
    assert_eq!(call.pop_signaling(), Ok(None));
    assert_eq!(call.stop(Duration::ZERO), Err(Error::Timeout));
    assert_eq!(call.state().unwrap(), State::Closed);
    assert_eq!(call.push_pcm(&[0; 480]), Err(Error::Closed));
    assert_eq!(call.pop_signaling(), Err(Error::Closed));
    assert_eq!(call.stop(Duration::from_millis(100)), Ok(()));
}

#[test]
#[ignore = "must use explicit isolated C ABI fixture, never real native library"]
fn repeated_creation_and_drop() {
    for _ in 0..100 {
        let mut call = Call::new(config("11.0.0")).unwrap();
        call.push_pcm(&[12; 480]).unwrap();
        assert_eq!(call.pop_pcm(), Ok(Some([12; 480])));
    }
}

#[test]
#[ignore = "must use explicit isolated C ABI fixture, never real native library"]
fn capture_freshness_metadata_and_gaps_across_abi() {
    let mut call = Call::new(config("11.0.0")).unwrap();
    assert_eq!(call.pop_pcm_fresh(Duration::ZERO), Err(Error::InvalidInput));
    assert_eq!(
        call.pop_pcm_fresh(Duration::from_nanos(1)),
        Err(Error::InvalidInput)
    );
    assert_eq!(
        call.pop_pcm_fresh(Duration::from_micros(1_000_001)),
        Err(Error::InvalidInput)
    );
    assert_eq!(call.pop_pcm_fresh(Duration::from_millis(20)), Ok(None));
    call.push_pcm(&[1; 480]).unwrap();
    let first = call
        .pop_pcm_fresh(Duration::from_millis(20))
        .unwrap()
        .unwrap();
    assert_eq!(first.sequence, 1);
    assert_eq!(first.age, Duration::from_millis(1));
    assert_eq!(first.frame, [1; 480]);
    call.push_pcm(&[2; 480]).unwrap();
    assert_eq!(call.pop_pcm_fresh(Duration::from_micros(999)), Ok(None));
    call.push_pcm(&[3; 480]).unwrap();
    let next = call
        .pop_pcm_fresh(Duration::from_millis(20))
        .unwrap()
        .unwrap();
    assert_eq!(next.sequence, 3);
    assert_eq!(next.frame, [3; 480]);
    call.stop(Duration::from_millis(100)).unwrap();
    assert_eq!(
        call.pop_pcm_fresh(Duration::from_millis(20)),
        Err(Error::Closed)
    );
}

#[test]
#[ignore = "must use explicit isolated C ABI fixture, never real native library"]
fn tx_receipt_only_advances_on_simulated_callback_and_revokes_on_stop() {
    let mut call = Call::new(config("11.0.0")).unwrap();
    assert_eq!(call.tx_consumed_sequence(), Ok(0));
    assert_eq!(call.push_pcm_tracked(&[1; 480]), Ok(1));
    assert_eq!(call.tx_consumed_sequence(), Ok(0));
    assert_eq!(call.push_pcm_tracked(&[2; 480]), Err(Error::Full));
    assert_eq!(call.tx_consumed_sequence(), Ok(0));
    assert_eq!(call.pop_pcm(), Ok(Some([1; 480])));
    assert_eq!(call.tx_consumed_sequence(), Ok(1));
    call.push_pcm(&[2; 480]).unwrap();
    assert_eq!(call.pop_pcm(), Ok(Some([2; 480])));
    assert_eq!(call.tx_consumed_sequence(), Ok(2));
    assert_eq!(call.push_pcm_tracked(&[3; 480]), Ok(3));
    call.stop(Duration::from_millis(100)).unwrap();
    assert_eq!(call.tx_consumed_sequence(), Err(Error::Closed));
    assert_eq!(call.push_pcm_tracked(&[4; 480]), Err(Error::Closed));
}

#[test]
#[ignore = "must use explicit isolated C ABI fixture, never real native library"]
fn tx_purge_is_generation_bound_and_never_acknowledges_discarded_frames() {
    let mut call = Call::new(config("11.0.0")).unwrap();
    let mut unrelated = Call::new(config("11.0.0")).unwrap();
    let initial = call.tx_progress().unwrap();
    assert_eq!((initial.generation(), initial.sequence()), (1, 0));
    let first = call
        .push_pcm_tagged(initial.generation(), &[1; 480])
        .unwrap();
    assert_eq!((first.generation(), first.sequence()), (1, 1));
    let capture = call
        .pop_pcm_fresh(Duration::from_millis(20))
        .unwrap()
        .unwrap();
    assert_eq!(capture.sequence, 1);
    unrelated.push_pcm_tagged(1, &[9; 480]).unwrap();
    assert_eq!(unrelated.pop_pcm(), Ok(Some([9; 480])));
    assert!(!unrelated.tx_progress().unwrap().has_consumed(first));
    let discarded = call.push_pcm_tagged(1, &[2; 480]).unwrap();
    assert_eq!(discarded.sequence(), 2);
    let reset = call.purge_tx(1).unwrap();
    assert_eq!(
        (reset.generation, reset.previous_consumed, reset.discarded),
        (2, 1, 1)
    );
    let progress = call.tx_progress().unwrap();
    assert_eq!((progress.generation(), progress.sequence()), (2, 0));
    assert!(!progress.has_consumed(discarded));
    assert_eq!(call.pop_pcm(), Ok(None));
    assert_eq!(call.purge_tx(1), Err(Error::StaleGeneration));
    assert_eq!(
        call.push_pcm_tagged(1, &[3; 480]),
        Err(Error::StaleGeneration)
    );
    assert_eq!(call.push_pcm(&[3; 480]), Err(Error::StaleGeneration));
    assert_eq!(
        call.push_pcm_tracked(&[3; 480]),
        Err(Error::StaleGeneration)
    );
    assert_eq!(call.tx_consumed_sequence(), Err(Error::StaleGeneration));
    let next = call.push_pcm_tagged(2, &[3; 480]).unwrap();
    assert_eq!((next.generation(), next.sequence()), (2, 1));
    assert!(!call.tx_progress().unwrap().has_consumed(next));
    let capture = call
        .pop_pcm_fresh(Duration::from_millis(20))
        .unwrap()
        .unwrap();
    assert_eq!(
        capture.sequence, 2,
        "TX purge must not reset the independent RX sequence"
    );
    assert_eq!(capture.frame, [3; 480]);
    let progress = call.tx_progress().unwrap();
    assert!(progress.has_consumed(next));
    assert!(!progress.has_consumed(first) && !progress.has_consumed(discarded));
    call.stop(Duration::from_millis(100)).unwrap();
    assert_eq!(call.purge_tx(2), Err(Error::Closed));
    assert_eq!(call.tx_progress(), Err(Error::Closed));
}

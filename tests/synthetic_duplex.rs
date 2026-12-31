#![cfg(feature = "native")]
use std::time::{Duration, Instant};
use tgcalls_native::{Call, Config, Error, PcmFrame, State};

fn tone(freq: f64, index: usize) -> PcmFrame {
    let mut samples = [0i16; 480];
    for (i, sample) in samples.iter_mut().enumerate() {
        let phase = std::f64::consts::TAU * freq * (index * 480 + i) as f64 / 48000.;
        *sample = (phase.sin() * 3000.) as i16;
    }
    samples
}

fn energy(frame: &PcmFrame, freq: f64) -> f64 {
    let (mut sin, mut cos) = (0., 0.);
    for (i, sample) in frame.iter().enumerate() {
        let p = std::f64::consts::TAU * freq * i as f64 / 48000.;
        sin += f64::from(*sample) * p.sin();
        cos += f64::from(*sample) * p.cos();
    }
    (sin * sin + cos * cos).sqrt() / frame.len() as f64
}

fn relay(from: &mut Call, to: &mut Call) {
    while let Some(p) = from.pop_signaling().unwrap() {
        to.receive_signaling(&p).unwrap();
    }
}

#[test]
#[ignore = "official native loopback; run in a separate process with a watchdog"]
fn official_reference_engine_distinct_two_way_audio() {
    // Synthetic test vector only. No Telegram identity, WebRTC relay server,
    // or real authentication/service access.
    let key = [17u8; 256];
    let config = |outgoing| Config {
        version: "11.0.0",
        key: &key,
        outgoing,
        enable_p2p: true,
        max_api_layer: 92,
        servers: &[],
    };
    let mut a = Call::new(config(true)).unwrap();
    let mut b = Call::new(config(false)).unwrap();
    let mut both_established = false;
    let mut received_a = 0;
    let mut received_b = 0;
    let (mut last_a, mut last_b) = (0, 0);
    let (mut sent_a, mut sent_b, mut consumed_a, mut consumed_b) = (0, 0, 0, 0);
    assert_eq!(a.tx_consumed_sequence(), Ok(0));
    assert_eq!(b.tx_consumed_sequence(), Ok(0));
    let max_capture_age = Duration::from_millis(100);
    let deadline = Instant::now() + Duration::from_secs(20);
    let mut tick = 0;
    while Instant::now() < deadline {
        let next = Instant::now() + Duration::from_millis(10);
        relay(&mut a, &mut b);
        relay(&mut b, &mut a);
        if a.state().unwrap() == State::Established && b.state().unwrap() == State::Established {
            both_established = true;
        }
        for (call, frame, submitted) in [
            (&mut a, tone(400., tick), &mut sent_a),
            (&mut b, tone(700., tick), &mut sent_b),
        ] {
            match call.push_pcm_tracked(&frame) {
                Ok(sequence) => {
                    assert_eq!(sequence, *submitted + 1);
                    *submitted = sequence;
                }
                Err(error) => assert_eq!(error, Error::Full),
            }
        }
        let seen_a = a.tx_consumed_sequence().unwrap();
        let seen_b = b.tx_consumed_sequence().unwrap();
        assert!(consumed_a <= seen_a && seen_a <= sent_a);
        assert!(consumed_b <= seen_b && seen_b <= sent_b);
        consumed_a = seen_a;
        consumed_b = seen_b;
        while let Some(capture) = a.pop_pcm_fresh(max_capture_age).unwrap() {
            assert!(capture.sequence > last_a && capture.age <= max_capture_age);
            last_a = capture.sequence;
            let frame = capture.frame;
            if energy(&frame, 700.) > 200. && energy(&frame, 700.) > 3. * energy(&frame, 400.) {
                received_a += 1;
            }
        }
        while let Some(capture) = b.pop_pcm_fresh(max_capture_age).unwrap() {
            assert!(capture.sequence > last_b && capture.age <= max_capture_age);
            last_b = capture.sequence;
            let frame = capture.frame;
            if energy(&frame, 400.) > 200. && energy(&frame, 400.) > 3. * energy(&frame, 700.) {
                received_b += 1;
            }
        }
        if both_established && received_a >= 30 && received_b >= 30 {
            break;
        }
        tick += 1;
        std::thread::sleep(next.saturating_duration_since(Instant::now()));
    }
    assert!(both_established, "both peers must establish");
    assert!(
        received_a >= 30 && received_b >= 30,
        "opposite tone received: {received_a}/{received_b}"
    );
    // Stop offering new PCM, and require receipt for the last accepted
    // sequence from each *real* Recorder callback, not an assumed delay.
    let drain_deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < drain_deadline {
        relay(&mut a, &mut b);
        relay(&mut b, &mut a);
        consumed_a = a.tx_consumed_sequence().unwrap();
        consumed_b = b.tx_consumed_sequence().unwrap();
        assert!(consumed_a <= sent_a && consumed_b <= sent_b);
        if consumed_a == sent_a && consumed_b == sent_b {
            break;
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    assert!(sent_a >= 30 && sent_b >= 30);
    assert_eq!(consumed_a, sent_a);
    assert_eq!(consumed_b, sent_b);
    eprintln!("Native TX consumed exact final sequence: {consumed_a}/{consumed_b}");
    // Exercise ABI4 through real native Recorder callbacks on this already
    // established synthetic peer, not an assumed sleep or a fixture.
    let old = a.push_pcm_tagged(1, &tone(400., tick)).unwrap();
    let reset = a.purge_tx(1).unwrap();
    assert_eq!(reset.generation, 2);
    assert!(reset.previous_consumed >= consumed_a);
    assert_eq!(reset.previous_consumed + reset.discarded, old.sequence());
    assert_eq!(a.push_pcm_tagged(1, &[0; 480]), Err(Error::StaleGeneration));
    assert_eq!(a.tx_consumed_sequence(), Err(Error::StaleGeneration));
    let fresh = a.push_pcm_tagged(2, &tone(400., tick + 1)).unwrap();
    assert_eq!((fresh.generation(), fresh.sequence()), (2, 1));
    let purge_deadline = Instant::now() + Duration::from_secs(3);
    loop {
        relay(&mut a, &mut b);
        relay(&mut b, &mut a);
        let progress = a.tx_progress().unwrap();
        assert!(!progress.has_consumed(old));
        if progress.has_consumed(fresh) {
            break;
        }
        assert!(
            Instant::now() < purge_deadline,
            "new TX generation was not consumed"
        );
        std::thread::sleep(Duration::from_millis(5));
    }
    eprintln!("Native TX purge retired old generation and consumed exact new receipt");
    let first = a.stop(Duration::from_secs(5));
    let second = b.stop(Duration::from_secs(5));
    assert_eq!(a.push_pcm(&[0; 480]), Err(Error::Closed));
    assert_eq!(b.pop_pcm(), Err(Error::Closed));
    assert_eq!(a.tx_consumed_sequence(), Err(Error::Closed));
    assert_eq!(b.push_pcm_tracked(&[0; 480]), Err(Error::Closed));
    assert_eq!(b.pop_pcm_fresh(max_capture_age), Err(Error::Closed));
    assert_eq!(first, Ok(()));
    assert_eq!(second, Ok(()));
}

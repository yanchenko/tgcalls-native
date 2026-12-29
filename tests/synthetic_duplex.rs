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
        for result in [a.push_pcm(&tone(400., tick)), b.push_pcm(&tone(700., tick))] {
            if let Err(error) = result {
                assert_eq!(error, Error::Full);
            }
        }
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
    let first = a.stop(Duration::from_secs(5));
    let second = b.stop(Duration::from_secs(5));
    assert_eq!(a.push_pcm(&[0; 480]), Err(Error::Closed));
    assert_eq!(b.pop_pcm(), Err(Error::Closed));
    assert_eq!(b.pop_pcm_fresh(max_capture_age), Err(Error::Closed));
    assert_eq!(first, Ok(()));
    assert_eq!(second, Ok(()));
}

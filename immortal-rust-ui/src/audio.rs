//! Lightweight procedural GuoFeng sound effects synthesizer (zero external crates).
//! Plays gentle pentatonic chimes, wooden-fish meditation ticks, bamboo fortune rattles,
//! and breakthrough gongs asynchronously via Windows `winmm.dll` when sound is enabled.

use std::f32::consts::TAU;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SfxKind {
    /// 玉磬清音：成丹、购入典籍、投喂灵宠、佩戴称号
    JadeChime,
    /// 静心木鱼：打坐起修、微步确认
    WoodenFish,
    /// 灵签竹筒：摇签问天机
    FortuneRattle,
    /// 破境编钟：打坐收功、重大操作完成
    BreakthroughGong,
}

const SAMPLE_RATE: u32 = 22_050;

pub fn build_wav_bytes(kind: SfxKind) -> Vec<u8> {
    let duration_secs: f32 = match kind {
        SfxKind::JadeChime => 0.45,
        SfxKind::WoodenFish => 0.22,
        SfxKind::FortuneRattle => 0.30,
        SfxKind::BreakthroughGong => 0.75,
    };
    let num_samples = (SAMPLE_RATE as f32 * duration_secs) as usize;
    let mut pcm: Vec<i16> = Vec::with_capacity(num_samples);

    for i in 0..num_samples {
        let t = i as f32 / SAMPLE_RATE as f32;
        let sample = match kind {
            SfxKind::JadeChime => {
                // Soft pentatonic bell: 528Hz + 792Hz + 1056Hz with smooth attack/decay
                let env = (t * 45.0).min(1.0) * (-t * 6.5).exp();
                let s = (TAU * 528.0 * t).sin() * 0.55
                    + (TAU * 792.0 * t).sin() * 0.28
                    + (TAU * 1056.0 * t).sin() * 0.14;
                s * env * 0.38
            }
            SfxKind::WoodenFish => {
                // Warm hollow wooden percussion with pitch glide 230Hz -> 165Hz
                let env = (t * 90.0).min(1.0) * (-t * 16.0).exp();
                let freq = 165.0 + 65.0 * (-t * 28.0).exp();
                let s = (TAU * freq * t).sin() * 0.72 + (TAU * freq * 2.02 * t).sin() * 0.22;
                s * env * 0.45
            }
            SfxKind::FortuneRattle => {
                // Three quick gentle bamboo clicks
                let mut acc = 0.0_f32;
                for &offset in &[0.0_f32, 0.085, 0.175] {
                    if t >= offset {
                        let dt = t - offset;
                        let env = (dt * 120.0).min(1.0) * (-dt * 42.0).exp();
                        acc += ((TAU * 680.0 * dt).sin() * 0.6 + (TAU * 1120.0 * dt).sin() * 0.3)
                            * env;
                    }
                }
                acc * 0.36
            }
            SfxKind::BreakthroughGong => {
                // Warm pentatonic chord: C5 (523), E5 (659), G5 (784), A5 (880) staggered softly
                let notes = [(0.0_f32, 523.25_f32), (0.07, 659.25), (0.14, 783.99), (0.21, 880.0)];
                let mut acc = 0.0_f32;
                for (start, freq) in notes {
                    if t >= start {
                        let dt = t - start;
                        let env = (dt * 40.0).min(1.0) * (-dt * 4.5).exp();
                        acc += ((TAU * freq * dt).sin() * 0.65
                            + (TAU * freq * 1.5 * dt).sin() * 0.20)
                            * env;
                    }
                }
                acc * 0.24
            }
        };
        let clamped = (sample.clamp(-0.95, 0.95) * i16::MAX as f32) as i16;
        pcm.push(clamped);
    }

    let data_bytes = (pcm.len() * 2) as u32;
    let riff_size = 36 + data_bytes;
    let mut wav = Vec::with_capacity(44 + data_bytes as usize);
    wav.extend_from_slice(b"RIFF");
    wav.extend_from_slice(&riff_size.to_le_bytes());
    wav.extend_from_slice(b"WAVE");
    wav.extend_from_slice(b"fmt ");
    wav.extend_from_slice(&16u32.to_le_bytes()); // PCM chunk size
    wav.extend_from_slice(&1u16.to_le_bytes());  // PCM format
    wav.extend_from_slice(&1u16.to_le_bytes());  // Mono
    wav.extend_from_slice(&SAMPLE_RATE.to_le_bytes());
    wav.extend_from_slice(&(SAMPLE_RATE * 2).to_le_bytes()); // Byte rate
    wav.extend_from_slice(&2u16.to_le_bytes());  // Block align
    wav.extend_from_slice(&16u16.to_le_bytes()); // Bits per sample
    wav.extend_from_slice(b"data");
    wav.extend_from_slice(&data_bytes.to_le_bytes());
    for s in pcm {
        wav.extend_from_slice(&s.to_le_bytes());
    }
    wav
}

#[cfg(target_os = "windows")]
mod win_audio {
    use std::ffi::c_void;

    const SND_SYNC: u32 = 0x0000;
    const SND_MEMORY: u32 = 0x0004;
    const SND_NODEFAULT: u32 = 0x0002;

    #[link(name = "winmm")]
    extern "system" {
        fn PlaySoundW(psz_sound: *const u8, hmod: *const c_void, fdw_sound: u32) -> i32;
    }

    pub fn play_wav_blocking(wav: Vec<u8>) {
        // Memory stays owned on this worker thread until PlaySoundW finishes (SND_SYNC).
        unsafe {
            let _ = PlaySoundW(
                wav.as_ptr(),
                std::ptr::null(),
                SND_MEMORY | SND_SYNC | SND_NODEFAULT,
            );
        }
    }
}

pub fn play_sfx(kind: SfxKind, enabled: bool) {
    if !enabled {
        return;
    }
    #[cfg(target_os = "windows")]
    {
        let wav = build_wav_bytes(kind);
        std::thread::spawn(move || {
            win_audio::play_wav_blocking(wav);
        });
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = kind;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wav_header_and_payload_are_valid() {
        for kind in [
            SfxKind::JadeChime,
            SfxKind::WoodenFish,
            SfxKind::FortuneRattle,
            SfxKind::BreakthroughGong,
        ] {
            let wav = build_wav_bytes(kind);
            assert!(wav.len() > 44);
            assert_eq!(&wav[0..4], b"RIFF");
            assert_eq!(&wav[8..12], b"WAVE");
            assert_eq!(&wav[36..40], b"data");
        }
    }
}

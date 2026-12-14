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

/// Procedural GuoFeng ambient soundscapes inspired by Moodist / Blanket / serenIT / Ambio.
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize, Default)]
pub enum AmbientScene {
    #[default]
    Silent,
    BambooRain,
    MountainStream,
    TempleDrone,
    NightBreeze,
}

impl AmbientScene {
    pub fn label(self) -> &'static str {
        match self {
            Self::Silent => "🔇 静谧无声",
            Self::BambooRain => "🌧 竹林夜雨",
            Self::MountainStream => "🌊 清溪漱石",
            Self::TempleDrone => "🔔 古刹禅鸣",
            Self::NightBreeze => "🍵 松风煮茶",
        }
    }

    pub fn short_label(self) -> &'static str {
        match self {
            Self::Silent => "🔇 静谧",
            Self::BambooRain => "🌧 竹雨",
            Self::MountainStream => "🌊 清溪",
            Self::TempleDrone => "🔔 禅鸣",
            Self::NightBreeze => "🍵 松风",
        }
    }

    pub fn all() -> [Self; 5] {
        [
            Self::Silent,
            Self::BambooRain,
            Self::MountainStream,
            Self::TempleDrone,
            Self::NightBreeze,
        ]
    }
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

/// Builds a seamless 3.5-second looping procedural ambient soundscape WAV in pure Rust DSP.
pub fn build_ambient_wav_bytes(scene: AmbientScene) -> Vec<u8> {
    let duration_secs: f32 = 3.5;
    let num_samples = (SAMPLE_RATE as f32 * duration_secs) as usize;
    let mut raw: Vec<f32> = Vec::with_capacity(num_samples);
    let mut rng: u32 = 0x5EED_CAFE;
    let mut lp1: f32 = 0.0;
    let mut lp2: f32 = 0.0;

    for i in 0..num_samples {
        let t = i as f32 / SAMPLE_RATE as f32;
        // Fast deterministic xorshift32 white noise in [-1, 1]
        rng ^= rng << 13;
        rng ^= rng >> 17;
        rng ^= rng << 5;
        let white = ((rng & 0xFFFF) as f32 / 32768.0) - 1.0;

        let s = match scene {
            AmbientScene::Silent => 0.0,
            AmbientScene::BambooRain => {
                // Soft pink-ish rain patter + slow breeze swell
                lp1 = lp1 * 0.92 + white * 0.08;
                lp2 = lp2 * 0.65 + white * 0.35;
                let swell = 0.72 + 0.28 * (TAU * t / duration_secs).sin();
                (lp1 * 0.65 + lp2 * 0.14) * swell * 0.22
            }
            AmbientScene::MountainStream => {
                // Gentle babbling brook: band-shaped noise with dual slow modulations
                lp1 = lp1 * 0.86 + white * 0.14;
                let mod_a = 0.65 + 0.35 * (TAU * 2.0 * t / duration_secs).sin();
                let mod_b = 0.75 + 0.25 * (TAU * 3.0 * t / duration_secs + 1.2).cos();
                lp1 * mod_a * mod_b * 0.26
            }
            AmbientScene::TempleDrone => {
                // Warm singing bowl harmonic drone: 216Hz + 324Hz + 432Hz + gentle breathing LFO
                let lfo = 0.75 + 0.25 * (TAU * t / duration_secs).sin();
                let drone = (TAU * 216.0 * t).sin() * 0.48
                    + (TAU * 324.0 * t).sin() * 0.28
                    + (TAU * 432.0 * t).sin() * 0.14;
                drone * lfo * 0.14
            }
            AmbientScene::NightBreeze => {
                // Cozy pine wind + soft tea-hearth warmth
                lp1 = lp1 * 0.96 + white * 0.04;
                let wind = 0.6 + 0.4 * (TAU * t / duration_secs).sin();
                let crackle = if (rng & 0x03FF) == 0 { white * 0.18 } else { 0.0 };
                (lp1 * wind * 0.32 + crackle) * 0.7
            }
        };
        raw.push(s);
    }

    // Smooth 120ms crossfade at loop boundaries so looping has zero click
    let fade = (SAMPLE_RATE as usize * 12) / 100;
    for i in 0..fade.min(num_samples / 2) {
        let k = i as f32 / fade as f32;
        raw[i] *= k;
        raw[num_samples - 1 - i] *= k;
    }

    let data_bytes = (num_samples * 2) as u32;
    let riff_size = 36 + data_bytes;
    let mut wav = Vec::with_capacity(44 + data_bytes as usize);
    wav.extend_from_slice(b"RIFF");
    wav.extend_from_slice(&riff_size.to_le_bytes());
    wav.extend_from_slice(b"WAVE");
    wav.extend_from_slice(b"fmt ");
    wav.extend_from_slice(&16u32.to_le_bytes());
    wav.extend_from_slice(&1u16.to_le_bytes());
    wav.extend_from_slice(&1u16.to_le_bytes());
    wav.extend_from_slice(&SAMPLE_RATE.to_le_bytes());
    wav.extend_from_slice(&(SAMPLE_RATE * 2).to_le_bytes());
    wav.extend_from_slice(&2u16.to_le_bytes());
    wav.extend_from_slice(&16u16.to_le_bytes());
    wav.extend_from_slice(b"data");
    wav.extend_from_slice(&data_bytes.to_le_bytes());
    for s in raw {
        let clamped = (s.clamp(-0.95, 0.95) * i16::MAX as f32) as i16;
        wav.extend_from_slice(&clamped.to_le_bytes());
    }
    wav
}

#[cfg(target_os = "windows")]
mod win_audio {
    use std::ffi::c_void;
    use std::sync::Mutex;

    const SND_SYNC: u32 = 0x0000;
    const SND_ASYNC: u32 = 0x0001;
    const SND_NODEFAULT: u32 = 0x0002;
    const SND_MEMORY: u32 = 0x0004;
    const SND_LOOP: u32 = 0x0008;

    static AMBIENT_BUF: Mutex<Option<Vec<u8>>> = Mutex::new(None);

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

    pub fn start_ambient_loop(wav: Vec<u8>) {
        if let Ok(mut guard) = AMBIENT_BUF.lock() {
            // Stop previous playback before replacing backing buffer
            unsafe {
                let _ = PlaySoundW(std::ptr::null(), std::ptr::null(), 0);
            }
            *guard = Some(wav);
            if let Some(ref buf) = *guard {
                unsafe {
                    let _ = PlaySoundW(
                        buf.as_ptr(),
                        std::ptr::null(),
                        SND_MEMORY | SND_ASYNC | SND_LOOP | SND_NODEFAULT,
                    );
                }
            }
        }
    }

    pub fn stop_ambient_loop() {
        if let Ok(mut guard) = AMBIENT_BUF.lock() {
            unsafe {
                let _ = PlaySoundW(std::ptr::null(), std::ptr::null(), 0);
            }
            *guard = None;
        }
    }
}

pub fn set_ambient_scene(scene: AmbientScene, enabled: bool) {
    #[cfg(target_os = "windows")]
    {
        if !enabled || scene == AmbientScene::Silent {
            win_audio::stop_ambient_loop();
            return;
        }
        let wav = build_ambient_wav_bytes(scene);
        win_audio::start_ambient_loop(wav);
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = (scene, enabled);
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

pub fn wuxing_note_label(element_idx: usize) -> &'static str {
    match element_idx % 5 {
        0 => "角音·木（清亮生发）",
        1 => "徵音·火（明快舒展）",
        2 => "宫音·土（醇厚沉稳）",
        3 => "商音·金（清越肃朗）",
        _ => "羽音·水（空灵流动）",
    }
}

/// 纯 Rust 离线合成 1.8 秒古风五音（宫商角徵羽）拨弦琶音和弦 WAV
pub fn build_wuxing_chord_wav(element_idx: usize) -> Vec<u8> {
    let freqs: [f32; 3] = match element_idx % 5 {
        0 => [329.63, 493.88, 659.25], // 木 · 角 (Mi)
        1 => [392.00, 587.33, 783.99], // 火 · 徵 (Sol)
        2 => [261.63, 392.00, 523.25], // 土 · 宫 (Do)
        3 => [293.66, 440.00, 587.33], // 金 · 商 (Re)
        _ => [440.00, 659.25, 880.00], // 水 · 羽 (La)
    };
    let duration_secs = 1.8_f32;
    let num_samples = (SAMPLE_RATE as f32 * duration_secs) as usize;
    let mut raw = Vec::with_capacity(num_samples);
    for i in 0..num_samples {
        let t = i as f32 / SAMPLE_RATE as f32;
        let mut s = 0.0_f32;
        for (k, &f) in freqs.iter().enumerate() {
            let onset = k as f32 * 0.16;
            if t >= onset {
                let dt = t - onset;
                let env = (-dt * 2.6).exp() * (dt / 0.012).min(1.0);
                s += ((TAU * f * dt).sin() * 0.65 + (TAU * f * 2.0 * dt).sin() * 0.22) * env;
            }
        }
        raw.push(s * 0.24);
    }
    let data_bytes = (num_samples * 2) as u32;
    let riff_size = 36 + data_bytes;
    let mut wav = Vec::with_capacity(44 + data_bytes as usize);
    wav.extend_from_slice(b"RIFF");
    wav.extend_from_slice(&riff_size.to_le_bytes());
    wav.extend_from_slice(b"WAVE");
    wav.extend_from_slice(b"fmt ");
    wav.extend_from_slice(&16u32.to_le_bytes());
    wav.extend_from_slice(&1u16.to_le_bytes());
    wav.extend_from_slice(&1u16.to_le_bytes());
    wav.extend_from_slice(&SAMPLE_RATE.to_le_bytes());
    wav.extend_from_slice(&(SAMPLE_RATE * 2).to_le_bytes());
    wav.extend_from_slice(&2u16.to_le_bytes());
    wav.extend_from_slice(&16u16.to_le_bytes());
    wav.extend_from_slice(b"data");
    wav.extend_from_slice(&data_bytes.to_le_bytes());
    for s in raw {
        let clamped = (s.clamp(-0.95, 0.95) * i16::MAX as f32) as i16;
        wav.extend_from_slice(&clamped.to_le_bytes());
    }
    wav
}

pub fn play_wuxing_chord(element_idx: usize, enabled: bool) {
    if !enabled {
        return;
    }
    #[cfg(target_os = "windows")]
    {
        let wav = build_wuxing_chord_wav(element_idx);
        std::thread::spawn(move || {
            win_audio::play_wav_blocking(wav);
        });
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = element_idx;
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

    #[test]
    fn ambient_soundscapes_build_valid_wavs() {
        for scene in [
            AmbientScene::BambooRain,
            AmbientScene::MountainStream,
            AmbientScene::TempleDrone,
            AmbientScene::NightBreeze,
        ] {
            let wav = build_ambient_wav_bytes(scene);
            assert!(wav.len() > 10_000);
            assert_eq!(&wav[0..4], b"RIFF");
            assert_eq!(&wav[8..12], b"WAVE");
            assert_eq!(&wav[36..40], b"data");
        }
    }
}

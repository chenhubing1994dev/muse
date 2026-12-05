//! 字幕时间轴切分技能（Slice 2：首个实现 `Skill` trait 的真实业务技能）。
//!
//! 遵循 `docs/BLOCKERS.md` RB-004「SubtitleTimelineSkill 修正版设计」的全部约束：
//! 1. **纯函数无副作用执行**：`SubtitleTimelineSkill::execute()` 不读写 `ProjectContext`
//!    SQLite 连接；来源链登记由编排辅助函数 [`execute_and_record_provenance`] 在执行
//!    成功返回后统一写入。
//! 2. **Unicode 字符计数与空白语义保留**：字符上限按 `.chars().count()` 计算（非字节长）；
//!    保留输入词原有的前导/尾随空白，仅在两侧均为无空白 ASCII 字母数字/常见标点词之间
//!    自动补单个空格，中文与 emoji 词语之间不插入多余空格。
//! 3. **严格输入校验与确定性边界处理**：
//!    - `max_chars == 0` 或 `max_duration_ms == 0` 立即返回 [`SkillError::InvalidInput`]。
//!    - 任意词 `start_ms > end_ms`、空白文本、`start_ms` 倒退（`< prev.start_ms`）立即报错。
//!    - 相邻词轻微重叠（`prev.end_ms > next.start_ms` 且 `next.start_ms >= prev.start_ms`）
//!      在断句处将前一条字幕的 `end_ms` 截断到 `next.start_ms.max(cue_start_ms)`，保证输出
//!      字幕单调不重叠、不丢词、不死循环。
//!    - 单个超长词（超出 `max_chars` 或 `max_duration_ms`）独占一条字幕，保证推进收敛。

use semver::Version;
use serde::{Deserialize, Serialize};

use crate::project_context::{ProjectContext, ProvenanceRecord};
use crate::skill::{CostKind, ResourceKind, RetryPolicy, Skill, SkillError, SkillHealth, SkillId};

pub const SUBTITLE_TIMELINE_SKILL_ID: &str = "skill.subtitle.timeline";

fn default_max_chars() -> usize {
    24
}

fn default_max_duration_ms() -> u64 {
    4_000
}

/// 单个对齐词及其起止毫秒时间戳（来自真实 TTS/ASR 对齐结果，绝不凭字数估算）。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WordTimestamp {
    pub text: String,
    pub start_ms: u64,
    pub end_ms: u64,
}

/// 字幕时间轴切分输入参数。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SubtitleTimelineInput {
    pub words: Vec<WordTimestamp>,
    #[serde(default = "default_max_chars")]
    pub max_chars: usize,
    #[serde(default = "default_max_duration_ms")]
    pub max_duration_ms: u64,
}

/// 切分后的单条字幕条目（`index` 从 1 开始，与 SRT 序号一致）。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SubtitleCue {
    pub index: usize,
    pub start_ms: u64,
    pub end_ms: u64,
    pub text: String,
    pub char_count: usize,
}

/// 字幕时间轴切分输出结果。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SubtitleTimelineOutput {
    pub entries: Vec<SubtitleCue>,
    pub total_duration_ms: u64,
}

impl SubtitleTimelineOutput {
    /// 将字幕时间轴渲染为标准 SRT 文本（纯内存格式化，无文件 I/O）。
    pub fn to_srt(&self) -> String {
        let mut blocks = Vec::with_capacity(self.entries.len());
        for cue in &self.entries {
            blocks.push(format!(
                "{}\n{} --> {}\n{}\n",
                cue.index,
                format_srt_timestamp(cue.start_ms),
                format_srt_timestamp(cue.end_ms),
                cue.text
            ));
        }
        blocks.join("\n")
    }
}

fn format_srt_timestamp(ms: u64) -> String {
    let hours = ms / 3_600_000;
    let minutes = (ms % 3_600_000) / 60_000;
    let seconds = (ms % 60_000) / 1_000;
    let millis = ms % 1_000;
    format!("{hours:02}:{minutes:02}:{seconds:02},{millis:03}")
}

fn is_ascii_word_tail(ch: char) -> bool {
    ch.is_ascii_alphanumeric() || matches!(ch, ',' | '.' | ';' | ':' | '!' | '?' | '\'' | '"')
}

fn append_word_text(current: &str, next: &str) -> String {
    if current.is_empty() {
        return next.to_string();
    }
    if current.ends_with(char::is_whitespace) || next.starts_with(char::is_whitespace) {
        return format!("{current}{next}");
    }
    let prev_last = current.chars().last();
    let next_first = next.chars().next();
    if let (Some(left), Some(right)) = (prev_last, next_first) {
        if is_ascii_word_tail(left) && right.is_ascii_alphanumeric() {
            return format!("{current} {next}");
        }
    }
    format!("{current}{next}")
}

/// 纯函数无状态字幕时间轴切分技能。
#[derive(Debug, Default, Clone, Copy)]
pub struct SubtitleTimelineSkill;

impl SubtitleTimelineSkill {
    pub fn new() -> Self {
        Self
    }

    /// 纯函数执行入口：不依赖 `ProjectContext`，便于并发与纯内存调用。
    pub fn build_timeline(
        input: &SubtitleTimelineInput,
    ) -> Result<SubtitleTimelineOutput, SkillError> {
        if input.max_chars == 0 {
            return Err(SkillError::InvalidInput(
                "max_chars must be greater than 0".to_string(),
            ));
        }
        if input.max_duration_ms == 0 {
            return Err(SkillError::InvalidInput(
                "max_duration_ms must be greater than 0".to_string(),
            ));
        }
        if input.words.is_empty() {
            return Ok(SubtitleTimelineOutput {
                entries: Vec::new(),
                total_duration_ms: 0,
            });
        }

        for (idx, word) in input.words.iter().enumerate() {
            if word.text.trim().is_empty() {
                return Err(SkillError::InvalidInput(format!(
                    "word[{idx}] text must not be empty or whitespace-only"
                )));
            }
            if word.start_ms > word.end_ms {
                return Err(SkillError::InvalidInput(format!(
                    "word[{idx}] has start_ms ({}) > end_ms ({})",
                    word.start_ms, word.end_ms
                )));
            }
            if idx > 0 && word.start_ms < input.words[idx - 1].start_ms {
                return Err(SkillError::InvalidInput(format!(
                    "word[{idx}] start_ms ({}) precedes previous word start_ms ({})",
                    word.start_ms,
                    input.words[idx - 1].start_ms
                )));
            }
        }

        let mut entries: Vec<SubtitleCue> = Vec::new();
        let first = &input.words[0];
        let mut cue_start_ms = first.start_ms;
        let mut cue_end_ms = first.end_ms;
        let mut cue_text = first.text.clone();

        for word in input.words.iter().skip(1) {
            let candidate_text = append_word_text(&cue_text, &word.text);
            let candidate_chars = candidate_text.chars().count();
            let candidate_end_ms = cue_end_ms.max(word.end_ms);
            let candidate_duration_ms = candidate_end_ms.saturating_sub(cue_start_ms);

            if candidate_chars <= input.max_chars && candidate_duration_ms <= input.max_duration_ms
            {
                cue_text = candidate_text;
                cue_end_ms = candidate_end_ms;
            } else {
                // 相邻词轻微重叠时截断前一条字幕末尾至新词起点（且不早于前一条起点），保证字幕不重叠。
                let finalized_end_ms = if cue_end_ms > word.start_ms {
                    word.start_ms.max(cue_start_ms)
                } else {
                    cue_end_ms
                };
                let char_count = cue_text.chars().count();
                entries.push(SubtitleCue {
                    index: entries.len() + 1,
                    start_ms: cue_start_ms,
                    end_ms: finalized_end_ms,
                    text: cue_text,
                    char_count,
                });
                cue_start_ms = word.start_ms.max(finalized_end_ms);
                cue_end_ms = word.end_ms.max(cue_start_ms);
                cue_text = word.text.clone();
            }
        }

        let char_count = cue_text.chars().count();
        entries.push(SubtitleCue {
            index: entries.len() + 1,
            start_ms: cue_start_ms,
            end_ms: cue_end_ms,
            text: cue_text,
            char_count,
        });

        let total_duration_ms = entries.last().map_or(0, |last| last.end_ms);
        Ok(SubtitleTimelineOutput {
            entries,
            total_duration_ms,
        })
    }
}

impl Skill for SubtitleTimelineSkill {
    type Input = SubtitleTimelineInput;
    type Output = SubtitleTimelineOutput;

    fn id(&self) -> SkillId {
        SkillId::new(SUBTITLE_TIMELINE_SKILL_ID)
    }

    fn version(&self) -> Version {
        Version::new(0, 1, 0)
    }

    fn resource_kind(&self) -> ResourceKind {
        ResourceKind::Cpu
    }

    fn cost_kind(&self) -> CostKind {
        CostKind::LocalFree
    }

    fn health_check(&self) -> SkillHealth {
        // 纯内存确定性算法，无外部可执行文件或模型文件依赖。
        SkillHealth::Healthy
    }

    fn retry_policy(&self) -> RetryPolicy {
        RetryPolicy {
            max_attempts: 1,
            timeout_ms: 5_000,
            ..RetryPolicy::default()
        }
    }

    fn execute(
        &self,
        input: Self::Input,
        _ctx: &ProjectContext,
    ) -> Result<Self::Output, SkillError> {
        Self::build_timeline(&input)
    }
}

/// 标准 FIPS 180-4 SHA-256（纯 Rust 实现，零额外外部 crate 依赖），用于计算确定性 `input_hash`。
pub fn sha256_hex(data: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut state: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];
    let bit_len = (data.len() as u64) * 8;
    let mut padded = data.to_vec();
    padded.push(0x80);
    while (padded.len() % 64) != 56 {
        padded.push(0x00);
    }
    padded.extend_from_slice(&bit_len.to_be_bytes());

    for chunk in padded.chunks_exact(64) {
        let mut w = [0u32; 64];
        for (i, word_bytes) in chunk.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([word_bytes[0], word_bytes[1], word_bytes[2], word_bytes[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }

        let mut a = state[0];
        let mut b = state[1];
        let mut c = state[2];
        let mut d = state[3];
        let mut e = state[4];
        let mut f = state[5];
        let mut g = state[6];
        let mut h = state[7];

        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let temp1 = h
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let temp2 = s0.wrapping_add(maj);

            h = g;
            g = f;
            f = e;
            e = d.wrapping_add(temp1);
            d = c;
            c = b;
            b = a;
            a = temp1.wrapping_add(temp2);
        }

        state[0] = state[0].wrapping_add(a);
        state[1] = state[1].wrapping_add(b);
        state[2] = state[2].wrapping_add(c);
        state[3] = state[3].wrapping_add(d);
        state[4] = state[4].wrapping_add(e);
        state[5] = state[5].wrapping_add(f);
        state[6] = state[6].wrapping_add(g);
        state[7] = state[7].wrapping_add(h);
    }

    let mut out = String::with_capacity(64);
    for word in state {
        use std::fmt::Write as _;
        let _ = write!(&mut out, "{word:08x}");
    }
    out
}

/// 编排辅助层：先以纯函数执行 [`SubtitleTimelineSkill`]，成功后再向 [`ProjectContext`]
/// 写入产物来源链记录（遵循 RB-004「技能内部不持有/不调用数据库连接」的边界）。
pub fn execute_and_record_provenance(
    skill: &SubtitleTimelineSkill,
    input: SubtitleTimelineInput,
    ctx: &ProjectContext,
    project_id: &str,
    artifact_id: &str,
    upstream_artifact_ids: &[String],
) -> Result<(SubtitleTimelineOutput, ProvenanceRecord), SkillError> {
    let serialized =
        serde_json::to_vec(&input).map_err(|e| SkillError::InputDecode(e.to_string()))?;
    let input_hash = format!("sha256:{}", sha256_hex(&serialized));
    let output = skill.execute(input, ctx)?;
    let provenance = ctx.record_provenance(
        project_id,
        artifact_id,
        skill.id().as_str(),
        &skill.version().to_string(),
        &input_hash,
        upstream_artifact_ids,
    )?;
    Ok((output, provenance))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::registry::SkillRegistry;
    use std::sync::Arc;

    fn word(text: &str, start_ms: u64, end_ms: u64) -> WordTimestamp {
        WordTimestamp {
            text: text.to_string(),
            start_ms,
            end_ms,
        }
    }

    #[test]
    fn sha256_matches_nist_test_vector() {
        assert_eq!(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }

    #[test]
    fn empty_words_returns_empty_entries_without_error() {
        let out = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: Vec::new(),
            max_chars: 20,
            max_duration_ms: 3_000,
        })
        .expect("empty words should succeed");
        assert!(out.entries.is_empty());
        assert_eq!(out.total_duration_ms, 0);
        assert_eq!(out.to_srt(), "");
    }

    #[test]
    fn duration_limit_splits_cues_and_keeps_short_trailing_cue() {
        let out = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![
                word("让灵感", 0, 1_200),
                word("成为问题", 1_200, 2_500),
                word("让研究", 2_600, 4_200),
                word("沉淀", 4_300, 4_700),
            ],
            max_chars: 30,
            max_duration_ms: 3_000,
        })
        .expect("timeline split by duration");

        assert_eq!(out.entries.len(), 2);
        assert_eq!(
            out.entries[0],
            SubtitleCue {
                index: 1,
                start_ms: 0,
                end_ms: 2_500,
                text: "让灵感成为问题".to_string(),
                char_count: 7,
            }
        );
        // 尾条仅 2_100ms、5 个字符，低于阈值但完整保留。
        assert_eq!(
            out.entries[1],
            SubtitleCue {
                index: 2,
                start_ms: 2_600,
                end_ms: 4_700,
                text: "让研究沉淀".to_string(),
                char_count: 5,
            }
        );
        assert_eq!(out.total_duration_ms, 4_700);
        assert!(out.to_srt().contains("00:00:00,000 --> 00:00:02,500"));
    }

    #[test]
    fn unicode_char_count_handles_cjk_emoji_and_mixed_english_spacing() {
        let out = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![
                word("Muse", 0, 400),
                word("AI", 400, 800),
                word("🔥", 800, 1_000),
                word("万象", 1_000, 1_500),
                word("融合", 1_500, 2_000),
            ],
            // "Muse AI🔥万象" 共 10 个 Unicode 字符（字节数为 17），第 5 个词将触发断句。
            max_chars: 10,
            max_duration_ms: 10_000,
        })
        .expect("unicode char count split");

        assert_eq!(out.entries.len(), 2);
        assert_eq!(out.entries[0].text, "Muse AI🔥万象");
        assert_eq!(out.entries[0].char_count, 10);
        assert_eq!(out.entries[1].text, "融合");
        assert_eq!(out.entries[1].char_count, 2);
    }

    #[test]
    fn pre_spaced_tokens_preserve_caller_whitespace_without_double_spaces() {
        let out = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![
                word("Hello", 0, 300),
                word("  world", 300, 700),
                word("!", 700, 900),
            ],
            max_chars: 32,
            max_duration_ms: 5_000,
        })
        .expect("preserve explicit whitespace");
        assert_eq!(out.entries.len(), 1);
        assert_eq!(out.entries[0].text, "Hello  world!");
    }

    #[test]
    fn rejects_zero_max_chars_or_zero_max_duration_ms() {
        let err_chars = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![word("测试", 0, 500)],
            max_chars: 0,
            max_duration_ms: 3_000,
        });
        assert!(matches!(err_chars, Err(SkillError::InvalidInput(_))));

        let err_duration = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![word("测试", 0, 500)],
            max_chars: 10,
            max_duration_ms: 0,
        });
        assert!(matches!(err_duration, Err(SkillError::InvalidInput(_))));
    }

    #[test]
    fn rejects_inverted_or_regressing_timestamps_and_blank_words() {
        let inverted = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![word("非法", 1_200, 900)],
            max_chars: 20,
            max_duration_ms: 4_000,
        });
        assert!(matches!(inverted, Err(SkillError::InvalidInput(_))));

        let regressing = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![word("第一", 1_000, 1_500), word("倒退", 800, 1_600)],
            max_chars: 20,
            max_duration_ms: 4_000,
        });
        assert!(matches!(regressing, Err(SkillError::InvalidInput(_))));

        let blank = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![word("   ", 0, 500)],
            max_chars: 20,
            max_duration_ms: 4_000,
        });
        assert!(matches!(blank, Err(SkillError::InvalidInput(_))));
    }

    #[test]
    fn slight_adjacent_word_overlap_clamps_boundary_without_dropping_words() {
        // ASR/TTS 对齐常见：词 A (0..1050ms) 的尾端轻微盖过词 B (1000..1900ms) 的起点。
        let out = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![word("第一句词", 0, 1_050), word("第二句词", 1_000, 1_900)],
            max_chars: 4,
            max_duration_ms: 4_000,
        })
        .expect("overlapping words must resolve deterministically");

        assert_eq!(out.entries.len(), 2);
        assert_eq!(out.entries[0].start_ms, 0);
        assert_eq!(out.entries[0].end_ms, 1_000);
        assert_eq!(out.entries[0].text, "第一句词");
        assert_eq!(out.entries[1].start_ms, 1_000);
        assert_eq!(out.entries[1].end_ms, 1_900);
        assert_eq!(out.entries[1].text, "第二句词");
    }

    #[test]
    fn oversized_single_word_is_preserved_as_standalone_cue_and_converges() {
        let out = SubtitleTimelineSkill::build_timeline(&SubtitleTimelineInput {
            words: vec![
                word("短词", 0, 400),
                word("Supercalifragilisticexpialidocious", 500, 6_500),
                word("收尾", 6_600, 7_000),
            ],
            max_chars: 8,
            max_duration_ms: 2_000,
        })
        .expect("oversized single word must not be dropped or hang");

        assert_eq!(out.entries.len(), 3);
        assert_eq!(out.entries[0].text, "短词");
        assert_eq!(out.entries[1].text, "Supercalifragilisticexpialidocious");
        assert_eq!(out.entries[1].start_ms, 500);
        assert_eq!(out.entries[1].end_ms, 6_500);
        assert_eq!(out.entries[2].text, "收尾");
    }

    #[test]
    fn registers_in_skill_registry_and_records_provenance_after_pure_execution() {
        let mut registry = SkillRegistry::new();
        registry
            .register(Arc::new(SubtitleTimelineSkill::new()))
            .expect("register SubtitleTimelineSkill");

        let health = registry.health_report();
        assert_eq!(health.entries.len(), 1);
        assert!(!health.entries[0].blocked);
        assert_eq!(health.entries[0].health, SkillHealth::Healthy);

        let ctx = ProjectContext::open_in_memory().expect("open in-memory context");
        let project = ctx
            .create_project("粤语科普短片", Some("反证闭环"), None)
            .expect("create project");
        ctx.record_provenance(
            &project.id,
            "narration-align-001",
            "skill.tts.alignment",
            "0.1.0",
            "sha256:upstream",
            &[],
        )
        .expect("seed upstream provenance");

        // 1) 通过注册中心对象安全接口直接执行，确认无任何 provenance 副作用写入。
        let erased = registry
            .get(&SkillId::new(SUBTITLE_TIMELINE_SKILL_ID))
            .expect("get skill");
        let json_out = erased
            .execute_erased(
                serde_json::json!({
                    "words": [
                        { "text": "先核验", "start_ms": 0, "end_ms": 800 },
                        { "text": "再找反例", "start_ms": 800, "end_ms": 1800 }
                    ],
                    "max_chars": 12,
                    "max_duration_ms": 3000
                }),
                &ctx,
            )
            .expect("execute via ErasedSkill");
        let parsed: SubtitleTimelineOutput =
            serde_json::from_value(json_out).expect("decode SubtitleTimelineOutput");
        assert_eq!(parsed.entries.len(), 1);
        assert_eq!(parsed.entries[0].text, "先核验再找反例");
        assert!(ctx
            .trace_provenance_chain(&project.id, "subtitle-srt-001")
            .unwrap()
            .is_empty());

        // 2) 通过编排辅助函数执行并记录来源链，验证可递归追溯到上游旁白对齐产物。
        let (typed_out, prov) = execute_and_record_provenance(
            &SubtitleTimelineSkill::new(),
            SubtitleTimelineInput {
                words: vec![word("先核验", 0, 800), word("再找反例", 800, 1_800)],
                max_chars: 12,
                max_duration_ms: 3_000,
            },
            &ctx,
            &project.id,
            "subtitle-srt-001",
            &["narration-align-001".to_string()],
        )
        .expect("execute and record provenance");
        assert_eq!(typed_out, parsed);
        assert!(prov.input_hash.starts_with("sha256:"));
        assert_eq!(prov.skill_id, SUBTITLE_TIMELINE_SKILL_ID);

        let chain = ctx
            .trace_provenance_chain(&project.id, "subtitle-srt-001")
            .expect("trace provenance");
        assert_eq!(chain.len(), 2);
        assert_eq!(chain[0].skill_id, SUBTITLE_TIMELINE_SKILL_ID);
        assert_eq!(chain[1].skill_id, "skill.tts.alignment");
    }
}

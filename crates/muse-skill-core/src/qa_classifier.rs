//! 视频质检故障分类与局部返工路由技能（Slice 4：第三个纯函数业务技能）。
//!
//! 对应路线图「场景 B：质检失败 → 定向局部返工（严禁整片推倒重来）」：
//! 纯内存确定性算法，根据实测 EBU R128 响度（LUFS / True Peak）、黑帧率、解码状态、
//! 字幕条数与质检诊断消息，将失败报告分类到精确故障环节（`subtitle_timing` /
//! `audio_loudness` / `visual_shot` / `container_decode` / `none`），并支持通过
//! [`classify_and_record_qa_report`] 向 [`ProjectContext`] 登记质检报告与来源链。

use semver::Version;
use serde::{Deserialize, Serialize};

use crate::project_context::{ProjectContext, ProvenanceRecord, QaReportRecord};
use crate::skill::{CostKind, ResourceKind, RetryPolicy, Skill, SkillError, SkillHealth, SkillId};
use crate::subtitle_timeline::sha256_hex;

pub const VIDEO_QA_CLASSIFY_SKILL_ID: &str = "skill.video.qa_classify";

fn default_lufs_min() -> f64 {
    -24.0
}

fn default_lufs_max() -> f64 {
    -14.0
}

fn default_true_peak_max_dbfs() -> f64 {
    -1.0
}

fn default_black_frame_ratio_max() -> f64 {
    0.15
}

/// 视频技术质检分类输入（来自 FFprobe / FFmpeg 全片解码 / EBU R128 实测指标）。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct VideoQaClassifyInput {
    #[serde(default)]
    pub passed: bool,
    #[serde(default)]
    pub decode_ok: Option<bool>,
    #[serde(default)]
    pub integrated_lufs: Option<f64>,
    #[serde(default)]
    pub true_peak_dbfs: Option<f64>,
    #[serde(default)]
    pub black_frame_ratio: Option<f64>,
    #[serde(default)]
    pub subtitle_cue_count: Option<usize>,
    #[serde(default)]
    pub errors: Vec<String>,
    #[serde(default)]
    pub warnings: Vec<String>,
    #[serde(default)]
    pub issues: Vec<String>,
    #[serde(default)]
    pub reason: Option<String>,
    #[serde(default)]
    pub affected_scene_ids: Vec<String>,
    #[serde(default = "default_lufs_min")]
    pub lufs_min: f64,
    #[serde(default = "default_lufs_max")]
    pub lufs_max: f64,
    #[serde(default = "default_true_peak_max_dbfs")]
    pub true_peak_max_dbfs: f64,
    #[serde(default = "default_black_frame_ratio_max")]
    pub black_frame_ratio_max: f64,
}

/// 视频技术质检分类与局部返工路由输出。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct VideoQaClassifyOutput {
    pub rework_required: bool,
    pub failure_stage: String,
    pub recommended_handler: Option<String>,
    pub quality_score: f64,
    pub affected_scene_ids: Vec<String>,
    pub reasons: Vec<String>,
}

fn contains_any(haystack_lower: &str, needles: &[&str]) -> bool {
    needles.iter().any(|k| haystack_lower.contains(k))
}

fn validate_finite_opt(val: Option<f64>, field: &str) -> Result<(), SkillError> {
    if let Some(v) = val {
        if !v.is_finite() {
            return Err(SkillError::InvalidInput(format!(
                "{field} must be a finite number"
            )));
        }
    }
    Ok(())
}

/// 纯函数无状态视频质检故障分类技能。
#[derive(Debug, Default, Clone, Copy)]
pub struct VideoQaClassifierSkill;

impl VideoQaClassifierSkill {
    pub fn new() -> Self {
        Self
    }

    pub fn classify(input: &VideoQaClassifyInput) -> Result<VideoQaClassifyOutput, SkillError> {
        validate_finite_opt(input.integrated_lufs, "integrated_lufs")?;
        validate_finite_opt(input.true_peak_dbfs, "true_peak_dbfs")?;
        validate_finite_opt(input.black_frame_ratio, "black_frame_ratio")?;
        if !input.lufs_min.is_finite()
            || !input.lufs_max.is_finite()
            || input.lufs_min >= input.lufs_max
        {
            return Err(SkillError::InvalidInput(
                "lufs_min and lufs_max must be finite with lufs_min < lufs_max".to_string(),
            ));
        }
        if !input.true_peak_max_dbfs.is_finite() {
            return Err(SkillError::InvalidInput(
                "true_peak_max_dbfs must be finite".to_string(),
            ));
        }
        if !input.black_frame_ratio_max.is_finite()
            || !(0.0..=1.0).contains(&input.black_frame_ratio_max)
        {
            return Err(SkillError::InvalidInput(
                "black_frame_ratio_max must be in [0.0, 1.0]".to_string(),
            ));
        }
        if let Some(r) = input.black_frame_ratio {
            if !(0.0..=1.0).contains(&r) {
                return Err(SkillError::InvalidInput(
                    "black_frame_ratio must be in [0.0, 1.0]".to_string(),
                ));
            }
        }

        let mut messages: Vec<String> = Vec::new();
        for item in input
            .errors
            .iter()
            .chain(input.warnings.iter())
            .chain(input.issues.iter())
        {
            let trimmed = item.trim();
            if !trimmed.is_empty() {
                messages.push(trimmed.to_string());
            }
        }
        if let Some(reason) = &input.reason {
            let trimmed = reason.trim();
            if !trimmed.is_empty() {
                messages.push(trimmed.to_string());
            }
        }

        let mut metric_fault: Option<&str> = None;
        let mut penalty = 0.0_f64;

        if input.decode_ok == Some(false) {
            metric_fault = Some("container_decode");
            messages.push("full_decode_failed".to_string());
            penalty += 0.7;
        }
        if input.subtitle_cue_count == Some(0) {
            if metric_fault.is_none() {
                metric_fault = Some("subtitle_timing");
            }
            messages.push("subtitle_cue_count_zero".to_string());
            penalty += 0.35;
        }
        if let Some(lufs) = input.integrated_lufs {
            if lufs < input.lufs_min || lufs > input.lufs_max {
                if metric_fault.is_none() {
                    metric_fault = Some("audio_loudness");
                }
                messages.push(format!(
                    "integrated_lufs_out_of_bounds:{lufs:.2}[{:.1},{:.1}]",
                    input.lufs_min, input.lufs_max
                ));
                penalty += 0.3;
            }
        }
        if let Some(tp) = input.true_peak_dbfs {
            if tp > input.true_peak_max_dbfs {
                if metric_fault.is_none() {
                    metric_fault = Some("audio_loudness");
                }
                messages.push(format!(
                    "true_peak_exceeded:{tp:.2}>{:.2}",
                    input.true_peak_max_dbfs
                ));
                penalty += 0.3;
            }
        }
        if let Some(bf) = input.black_frame_ratio {
            if bf > input.black_frame_ratio_max {
                if metric_fault.is_none() {
                    metric_fault = Some("visual_shot");
                }
                messages.push(format!(
                    "black_frame_ratio_exceeded:{bf:.3}>{:.3}",
                    input.black_frame_ratio_max
                ));
                penalty += 0.4;
            }
        }

        let affected_scene_ids: Vec<String> = input
            .affected_scene_ids
            .iter()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .collect();

        if input.passed && messages.is_empty() && metric_fault.is_none() {
            return Ok(VideoQaClassifyOutput {
                rework_required: false,
                failure_stage: "none".to_string(),
                recommended_handler: None,
                quality_score: 1.0,
                affected_scene_ids: Vec::new(),
                reasons: Vec::new(),
            });
        }

        let joined_lower = messages.join(" ").to_lowercase();
        let stage = if contains_any(&joined_lower, &["subtitle", "srt", "caption", "字幕"]) {
            "subtitle_timing"
        } else if contains_any(
            &joined_lower,
            &[
                "loudness",
                "lufs",
                "true_peak",
                "audio",
                "silence",
                "clipping",
                "响度",
                "音频",
                "削波",
            ],
        ) {
            "audio_loudness"
        } else if contains_any(
            &joined_lower,
            &[
                "black", "freeze", "blur", "shot", "frame", "scene", "画面", "黑帧", "冻结",
            ],
        ) {
            "visual_shot"
        } else {
            metric_fault.unwrap_or("container_decode")
        };

        let recommended_handler = match stage {
            "subtitle_timing" => Some("video_p0.synthesize_narration".to_string()),
            "audio_loudness" | "visual_shot" | "container_decode" => {
                Some("video_p0.compose_video".to_string())
            }
            _ => None,
        };

        if penalty == 0.0 {
            penalty = 0.25 + 0.05 * (messages.len().min(5) as f64);
        }
        let quality_score = ((1.0 - penalty).clamp(0.0, 0.95) * 1000.0).round() / 1000.0;
        let reasons: Vec<String> = messages.into_iter().take(10).collect();

        Ok(VideoQaClassifyOutput {
            rework_required: true,
            failure_stage: stage.to_string(),
            recommended_handler,
            quality_score,
            affected_scene_ids,
            reasons,
        })
    }
}

impl Skill for VideoQaClassifierSkill {
    type Input = VideoQaClassifyInput;
    type Output = VideoQaClassifyOutput;

    fn id(&self) -> SkillId {
        SkillId::new(VIDEO_QA_CLASSIFY_SKILL_ID)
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
        Self::classify(&input)
    }
}

/// 编排辅助层：纯函数执行分类后，向 [`ProjectContext`] 写入 [`QaReportRecord`] 与 [`ProvenanceRecord`]。
pub fn classify_and_record_qa_report(
    skill: &VideoQaClassifierSkill,
    input: VideoQaClassifyInput,
    ctx: &ProjectContext,
    project_id: &str,
    target_id: Option<&str>,
    upstream_artifact_ids: &[String],
) -> Result<(VideoQaClassifyOutput, QaReportRecord, ProvenanceRecord), SkillError> {
    let serialized =
        serde_json::to_vec(&input).map_err(|e| SkillError::InputDecode(e.to_string()))?;
    let input_hash = format!("sha256:{}", sha256_hex(&serialized));
    let output = skill.execute(input, ctx)?;
    let passed = !output.rework_required;
    let failure_stage = if passed {
        None
    } else {
        Some(output.failure_stage.as_str())
    };
    let details_json =
        serde_json::to_string(&output).map_err(|e| SkillError::OutputEncode(e.to_string()))?;
    let qa_record = ctx.add_qa_report(
        project_id,
        "video_product",
        target_id,
        Some(output.quality_score),
        passed,
        failure_stage,
        Some(&details_json),
    )?;
    let provenance = ctx.record_provenance(
        project_id,
        &qa_record.id,
        skill.id().as_str(),
        &skill.version().to_string(),
        &input_hash,
        upstream_artifact_ids,
    )?;
    Ok((output, qa_record, provenance))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn clean_input() -> VideoQaClassifyInput {
        VideoQaClassifyInput {
            passed: true,
            decode_ok: Some(true),
            integrated_lufs: Some(-16.8),
            true_peak_dbfs: Some(-1.8),
            black_frame_ratio: Some(0.0),
            subtitle_cue_count: Some(3),
            errors: Vec::new(),
            warnings: Vec::new(),
            issues: Vec::new(),
            reason: None,
            affected_scene_ids: Vec::new(),
            lufs_min: -24.0,
            lufs_max: -14.0,
            true_peak_max_dbfs: -1.0,
            black_frame_ratio_max: 0.15,
        }
    }

    #[test]
    fn clean_report_requires_no_rework() {
        let out = VideoQaClassifierSkill::classify(&clean_input()).expect("clean classify");
        assert!(!out.rework_required);
        assert_eq!(out.failure_stage, "none");
        assert_eq!(out.recommended_handler, None);
        assert_eq!(out.quality_score, 1.0);
    }

    #[test]
    fn classifies_subtitle_audio_visual_and_decode_stages() {
        let mut sub_in = clean_input();
        sub_in.passed = false;
        sub_in.errors = vec!["SRT subtitle overlap at cue 2".to_string()];
        let sub_out = VideoQaClassifierSkill::classify(&sub_in).expect("subtitle classify");
        assert_eq!(sub_out.failure_stage, "subtitle_timing");
        assert_eq!(
            sub_out.recommended_handler.as_deref(),
            Some("video_p0.synthesize_narration")
        );

        let mut aud_in = clean_input();
        aud_in.passed = false;
        aud_in.true_peak_dbfs = Some(-0.2);
        let aud_out = VideoQaClassifierSkill::classify(&aud_in).expect("audio classify");
        assert_eq!(aud_out.failure_stage, "audio_loudness");
        assert!(aud_out.quality_score < 1.0);

        let mut vis_in = clean_input();
        vis_in.passed = false;
        vis_in.black_frame_ratio = Some(0.42);
        vis_in.affected_scene_ids = vec!["scene_02".to_string()];
        let vis_out = VideoQaClassifierSkill::classify(&vis_in).expect("visual classify");
        assert_eq!(vis_out.failure_stage, "visual_shot");
        assert_eq!(vis_out.affected_scene_ids, vec!["scene_02"]);

        let mut dec_in = clean_input();
        dec_in.passed = false;
        dec_in.decode_ok = Some(false);
        let dec_out = VideoQaClassifierSkill::classify(&dec_in).expect("decode classify");
        assert_eq!(dec_out.failure_stage, "container_decode");
    }

    #[test]
    fn rejects_non_finite_or_invalid_bounds() {
        let mut bad = clean_input();
        bad.integrated_lufs = Some(f64::NAN);
        assert!(VideoQaClassifierSkill::classify(&bad).is_err());

        let mut bad_bounds = clean_input();
        bad_bounds.lufs_min = -12.0;
        bad_bounds.lufs_max = -16.0;
        assert!(VideoQaClassifierSkill::classify(&bad_bounds).is_err());
    }

    #[test]
    fn records_qa_report_and_provenance_in_project_context() {
        let ctx = ProjectContext::open_in_memory().expect("in-memory context");
        let proj = ctx
            .create_project("QA 路由测试", Some("粤语成片质检"), None)
            .expect("create project");
        let skill = VideoQaClassifierSkill::new();
        let mut failing = clean_input();
        failing.passed = false;
        failing.warnings = vec!["黑帧比例偏高".to_string()];
        failing.affected_scene_ids = vec!["scene_03".to_string()];

        let (out, qa_rec, prov) = classify_and_record_qa_report(
            &skill,
            failing,
            &ctx,
            &proj.id,
            Some("final.mp4"),
            &["artifact-compose-1".to_string()],
        )
        .expect("classify and record");
        assert!(out.rework_required);
        assert_eq!(qa_rec.failure_stage.as_deref(), Some("visual_shot"));
        assert!(!qa_rec.passed);
        assert_eq!(prov.skill_id, VIDEO_QA_CLASSIFY_SKILL_ID);

        let failing_list = ctx
            .list_failing_qa_reports(&proj.id)
            .expect("list failing reports");
        assert_eq!(failing_list.len(), 1);
        assert_eq!(failing_list[0].id, qa_rec.id);
    }
}

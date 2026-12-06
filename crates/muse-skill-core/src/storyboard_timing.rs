//! 分镜精确时间轴与帧数计算技能（Slice 3：第二个纯函数业务技能）。
//!
//! 遵循「配音真实时间戳驱动镜头时长，严禁凭字数估算」原则：
//! 输入为各镜头对应的实测音频时长（毫秒）与目标帧率，纯函数输出精确起止毫秒与帧数。

use semver::Version;
use serde::{Deserialize, Serialize};

use crate::project_context::ProjectContext;
use crate::skill::{CostKind, ResourceKind, RetryPolicy, Skill, SkillError, SkillHealth, SkillId};

pub const STORYBOARD_TIMING_SKILL_ID: &str = "skill.storyboard.timing";

fn default_fps() -> u32 {
    24
}

/// 单个镜头对应的实测配音时长。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SceneAudioTiming {
    pub scene_id: String,
    pub audio_duration_ms: u64,
}

/// 分镜时间轴输入。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct StoryboardTimingInput {
    pub scenes: Vec<SceneAudioTiming>,
    #[serde(default = "default_fps")]
    pub fps: u32,
    #[serde(default)]
    pub min_shot_ms: u64,
}

/// 计算后的单个镜头时间轴与帧数。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScheduledShot {
    pub scene_id: String,
    pub index: usize,
    pub start_ms: u64,
    pub end_ms: u64,
    pub duration_ms: u64,
    pub frame_count: u64,
}

/// 分镜时间轴输出。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct StoryboardTimingOutput {
    pub shots: Vec<ScheduledShot>,
    pub total_duration_ms: u64,
    pub total_frames: u64,
    pub fps: u32,
}

#[derive(Debug, Default, Clone, Copy)]
pub struct StoryboardTimingSkill;

impl StoryboardTimingSkill {
    pub fn new() -> Self {
        Self
    }

    pub fn compute(input: &StoryboardTimingInput) -> Result<StoryboardTimingOutput, SkillError> {
        if input.fps == 0 || input.fps > 120 {
            return Err(SkillError::InvalidInput(
                "fps must be between 1 and 120".to_string(),
            ));
        }
        if input.scenes.is_empty() {
            return Ok(StoryboardTimingOutput {
                shots: Vec::new(),
                total_duration_ms: 0,
                total_frames: 0,
                fps: input.fps,
            });
        }

        let mut shots = Vec::with_capacity(input.scenes.len());
        let mut cursor_ms = 0u64;
        let mut total_frames = 0u64;

        for (idx, scene) in input.scenes.iter().enumerate() {
            if scene.scene_id.trim().is_empty() {
                return Err(SkillError::InvalidInput(format!(
                    "scenes[{idx}].scene_id must not be empty"
                )));
            }
            if scene.audio_duration_ms == 0 {
                return Err(SkillError::InvalidInput(format!(
                    "scenes[{idx}].audio_duration_ms must be > 0"
                )));
            }
            let duration_ms = scene.audio_duration_ms.max(input.min_shot_ms);
            let start_ms = cursor_ms;
            let end_ms = cursor_ms.saturating_add(duration_ms);
            // 向上取整帧数，避免音频尾部被截断
            let frame_count = (duration_ms * u64::from(input.fps)).div_ceil(1_000).max(1);
            total_frames = total_frames.saturating_add(frame_count);
            shots.push(ScheduledShot {
                scene_id: scene.scene_id.clone(),
                index: idx + 1,
                start_ms,
                end_ms,
                duration_ms,
                frame_count,
            });
            cursor_ms = end_ms;
        }

        Ok(StoryboardTimingOutput {
            shots,
            total_duration_ms: cursor_ms,
            total_frames,
            fps: input.fps,
        })
    }
}

impl Skill for StoryboardTimingSkill {
    type Input = StoryboardTimingInput;
    type Output = StoryboardTimingOutput;

    fn id(&self) -> SkillId {
        SkillId::new(STORYBOARD_TIMING_SKILL_ID)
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
        Self::compute(&input)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn computes_exact_ms_and_frames_from_measured_audio() {
        let out = StoryboardTimingSkill::compute(&StoryboardTimingInput {
            scenes: vec![
                SceneAudioTiming {
                    scene_id: "scene_hook".to_string(),
                    audio_duration_ms: 1_500,
                },
                SceneAudioTiming {
                    scene_id: "scene_core".to_string(),
                    audio_duration_ms: 2_250,
                },
            ],
            fps: 24,
            min_shot_ms: 1_000,
        })
        .expect("valid storyboard timing");

        assert_eq!(out.shots.len(), 2);
        assert_eq!(out.shots[0].start_ms, 0);
        assert_eq!(out.shots[0].end_ms, 1_500);
        assert_eq!(out.shots[0].frame_count, 36);
        assert_eq!(out.shots[1].start_ms, 1_500);
        assert_eq!(out.shots[1].end_ms, 3_750);
        assert_eq!(out.shots[1].frame_count, 54);
        assert_eq!(out.total_duration_ms, 3_750);
        assert_eq!(out.total_frames, 90);
    }

    #[test]
    fn rejects_zero_fps_or_zero_audio_duration() {
        let err_fps = StoryboardTimingSkill::compute(&StoryboardTimingInput {
            scenes: vec![],
            fps: 0,
            min_shot_ms: 0,
        });
        assert!(matches!(err_fps, Err(SkillError::InvalidInput(_))));

        let err_dur = StoryboardTimingSkill::compute(&StoryboardTimingInput {
            scenes: vec![SceneAudioTiming {
                scene_id: "s1".to_string(),
                audio_duration_ms: 0,
            }],
            fps: 24,
            min_shot_ms: 0,
        });
        assert!(matches!(err_dur, Err(SkillError::InvalidInput(_))));
    }
}

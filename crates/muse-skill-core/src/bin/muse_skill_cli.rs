//! Pure-local stdin/stdout JSON CLI bridge for `muse-skill-core`.
//!
//! Invoked by Python `muse.rust_skill_bridge` with bounded stdin (1 MiB) and zero network access.

use std::io::{self, Read};
use std::sync::Arc;

use serde::Deserialize;
use serde_json::json;

use muse_skill_core::{
    next_batch, validate_plan, Plan, PlanStep, ProjectContext, ResourceSnapshot, SkillId,
    SkillRegistry, StoryboardTimingSkill, SubtitleTimelineSkill, VideoQaClassifierSkill,
};

const MAX_STDIN_BYTES: usize = 1024 * 1024;

#[derive(Deserialize)]
struct NextBatchRequest {
    ready: Vec<PlanStep>,
    resources: ResourceSnapshot,
    hard_cap: u32,
}

fn default_registry() -> SkillRegistry {
    let mut reg = SkillRegistry::new();
    reg.register(Arc::new(SubtitleTimelineSkill::new()))
        .expect("register subtitle timeline skill");
    reg.register(Arc::new(StoryboardTimingSkill::new()))
        .expect("register storyboard timing skill");
    reg.register(Arc::new(VideoQaClassifierSkill::new()))
        .expect("register video QA classifier skill");
    reg
}

fn read_bounded_stdin() -> Result<String, String> {
    let mut buf = Vec::new();
    io::stdin()
        .take((MAX_STDIN_BYTES + 1) as u64)
        .read_to_end(&mut buf)
        .map_err(|e| format!("failed to read stdin: {e}"))?;
    if buf.len() > MAX_STDIN_BYTES {
        return Err("stdin exceeds 1 MiB limit".to_string());
    }
    String::from_utf8(buf).map_err(|e| format!("stdin is not valid UTF-8: {e}"))
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let Some(cmd) = args.first().map(String::as_str) else {
        eprintln!("usage: muse_skill_cli <health-report|validate-plan|next-batch|run-skill>");
        std::process::exit(2);
    };

    let registry = default_registry();
    let result: Result<serde_json::Value, String> = match cmd {
        "health-report" => serde_json::to_value(registry.health_report())
            .map_err(|e| format!("serialize health report: {e}")),
        "validate-plan" => read_bounded_stdin().and_then(|raw| {
            let plan: Plan =
                serde_json::from_str(&raw).map_err(|e| format!("invalid plan JSON: {e}"))?;
            match validate_plan(&plan, &registry) {
                Ok(waves) => Ok(json!({ "ok": true, "waves": waves })),
                Err(err) => Ok(json!({ "ok": false, "error": err.to_string() })),
            }
        }),
        "next-batch" => read_bounded_stdin().and_then(|raw| {
            let req: NextBatchRequest =
                serde_json::from_str(&raw).map_err(|e| format!("invalid next-batch JSON: {e}"))?;
            let selected = next_batch(&req.ready, &registry, &req.resources, req.hard_cap);
            Ok(json!({ "ok": true, "selected": selected }))
        }),
        "run-skill" => {
            let Some(skill_id) = args.get(1) else {
                eprintln!("usage: muse_skill_cli run-skill <skill_id>");
                std::process::exit(2);
            };
            read_bounded_stdin().and_then(|raw| {
                let input: serde_json::Value =
                    serde_json::from_str(&raw).map_err(|e| format!("invalid input JSON: {e}"))?;
                let Ok(skill) = registry.get(&SkillId::new(skill_id.as_str())) else {
                    return Ok(
                        json!({ "ok": false, "error": format!("unknown skill: {skill_id}") }),
                    );
                };
                let ctx = ProjectContext::open_in_memory()
                    .map_err(|e| format!("open in-memory context: {e}"))?;
                match skill.execute_erased(input, &ctx) {
                    Ok(output) => Ok(json!({
                        "ok": true,
                        "skill_id": skill_id,
                        "version": skill.metadata().version.to_string(),
                        "output": output
                    })),
                    Err(err) => Ok(json!({ "ok": false, "error": err.to_string() })),
                }
            })
        }
        other => Err(format!("unknown subcommand: {other}")),
    };

    match result {
        Ok(val) => {
            println!("{}", serde_json::to_string(&val).unwrap_or_default());
        }
        Err(err) => {
            eprintln!("{err}");
            std::process::exit(2);
        }
    }
}

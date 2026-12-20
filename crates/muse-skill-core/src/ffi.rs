//! In-process C-ABI FFI bridge for `muse-skill-core`.
//!
//! Eliminates Windows subprocess spawn overhead (~15-30ms per call) when invoked
//! from Python `muse.rust_skill_bridge`, while preserving identical JSON contracts
//! and 1 MiB payload bounds as `muse_skill_cli`.

use std::sync::{Arc, OnceLock};

use serde::Deserialize;
use serde_json::json;

use crate::{
    next_batch, validate_plan, Plan, PlanStep, ProjectContext, ResourceSnapshot, SkillId,
    SkillRegistry, StoryboardTimingSkill, SubtitleTimelineSkill, VideoQaClassifierSkill,
};

const MAX_PAYLOAD_BYTES: usize = 1024 * 1024;

#[derive(Deserialize)]
struct NextBatchRequest {
    ready: Vec<PlanStep>,
    resources: ResourceSnapshot,
    hard_cap: u32,
}

fn shared_registry() -> &'static SkillRegistry {
    static REGISTRY: OnceLock<SkillRegistry> = OnceLock::new();
    REGISTRY.get_or_init(|| {
        let mut reg = SkillRegistry::new();
        reg.register(Arc::new(SubtitleTimelineSkill::new()))
            .expect("register subtitle timeline skill");
        reg.register(Arc::new(StoryboardTimingSkill::new()))
            .expect("register storyboard timing skill");
        reg.register(Arc::new(VideoQaClassifierSkill::new()))
            .expect("register video QA classifier skill");
        reg
    })
}

fn shared_ephemeral_context() -> Result<&'static ProjectContext, String> {
    static EPHEMERAL_CTX: OnceLock<ProjectContext> = OnceLock::new();
    if let Some(ctx) = EPHEMERAL_CTX.get() {
        return Ok(ctx);
    }
    let fresh = ProjectContext::open_in_memory()
        .map_err(|e| format!("open in-memory context: {e}"))?;
    let _ = EPHEMERAL_CTX.set(fresh);
    EPHEMERAL_CTX
        .get()
        .ok_or_else(|| "failed to initialize shared ephemeral context".to_string())
}

fn dispatch_json(cmd: &str, arg: &str, payload: &str) -> Result<String, String> {
    if payload.len() > MAX_PAYLOAD_BYTES {
        return Err("stdin exceeds 1 MiB limit".to_string());
    }
    let registry = shared_registry();
    let val: serde_json::Value = match cmd {
        "health-report" => serde_json::to_value(registry.health_report())
            .map_err(|e| format!("serialize health report: {e}"))?,
        "validate-plan" => {
            let plan: Plan =
                serde_json::from_str(payload).map_err(|e| format!("invalid plan JSON: {e}"))?;
            match validate_plan(&plan, registry) {
                Ok(waves) => json!({ "ok": true, "waves": waves }),
                Err(err) => json!({ "ok": false, "error": err.to_string() }),
            }
        }
        "next-batch" => {
            let req: NextBatchRequest = serde_json::from_str(payload)
                .map_err(|e| format!("invalid next-batch JSON: {e}"))?;
            let selected = next_batch(&req.ready, registry, &req.resources, req.hard_cap);
            json!({ "ok": true, "selected": selected })
        }
        "run-skill" => {
            if arg.is_empty() {
                return Err("usage: run-skill <skill_id>".to_string());
            }
            let input: serde_json::Value =
                serde_json::from_str(payload).map_err(|e| format!("invalid input JSON: {e}"))?;
            let Ok(skill) = registry.get(&SkillId::new(arg)) else {
                return serde_json::to_string(&json!({
                    "ok": false,
                    "error": format!("unknown skill: {arg}")
                }))
                .map_err(|e| format!("serialize error: {e}"));
            };
            let ctx = shared_ephemeral_context()?;
            match skill.execute_erased(input, ctx) {
                Ok(output) => json!({
                    "ok": true,
                    "skill_id": arg,
                    "version": skill.metadata().version.to_string(),
                    "output": output
                }),
                Err(err) => json!({ "ok": false, "error": err.to_string() }),
            }
        }
        other => return Err(format!("unknown subcommand: {other}")),
    };
    let encoded = serde_json::to_string(&val).map_err(|e| format!("serialize output: {e}"))?;
    if encoded.len() > MAX_PAYLOAD_BYTES {
        return Err("Rust skill output exceeded 1 MiB limit".to_string());
    }
    Ok(encoded)
}

fn write_boxed_utf8(text: String, out_ptr: *mut *mut u8, out_len: *mut usize) {
    let mut boxed = text.into_bytes().into_boxed_slice();
    let ptr = boxed.as_mut_ptr();
    let len = boxed.len();
    std::mem::forget(boxed);
    unsafe {
        *out_ptr = ptr;
        *out_len = len;
    }
}

/// Invoke a `muse-skill-core` command in-process.
///
/// Returns `0` on success (UTF-8 JSON written to `*out_ptr`/`*out_len`) or `2` on error
/// (UTF-8 error message written to `*out_ptr`/`*out_len`). Caller MUST free `*out_ptr`
/// via `muse_skill_core_free_string`.
#[no_mangle]
pub unsafe extern "C" fn muse_skill_core_invoke_json(
    cmd_ptr: *const u8,
    cmd_len: usize,
    arg_ptr: *const u8,
    arg_len: usize,
    payload_ptr: *const u8,
    payload_len: usize,
    out_ptr: *mut *mut u8,
    out_len: *mut usize,
) -> i32 {
    if out_ptr.is_null() || out_len.is_null() {
        return 2;
    }
    *out_ptr = std::ptr::null_mut();
    *out_len = 0;

    let cmd = if cmd_ptr.is_null() || cmd_len == 0 {
        ""
    } else {
        match std::str::from_utf8(std::slice::from_raw_parts(cmd_ptr, cmd_len)) {
            Ok(s) => s,
            Err(e) => {
                write_boxed_utf8(format!("cmd is not valid UTF-8: {e}"), out_ptr, out_len);
                return 2;
            }
        }
    };

    let arg = if arg_ptr.is_null() || arg_len == 0 {
        ""
    } else {
        match std::str::from_utf8(std::slice::from_raw_parts(arg_ptr, arg_len)) {
            Ok(s) => s,
            Err(e) => {
                write_boxed_utf8(format!("arg is not valid UTF-8: {e}"), out_ptr, out_len);
                return 2;
            }
        }
    };

    let payload = if payload_ptr.is_null() || payload_len == 0 {
        ""
    } else {
        match std::str::from_utf8(std::slice::from_raw_parts(payload_ptr, payload_len)) {
            Ok(s) => s,
            Err(e) => {
                write_boxed_utf8(format!("payload is not valid UTF-8: {e}"), out_ptr, out_len);
                return 2;
            }
        }
    };

    match dispatch_json(cmd, arg, payload) {
        Ok(json_out) => {
            write_boxed_utf8(json_out, out_ptr, out_len);
            0
        }
        Err(err) => {
            write_boxed_utf8(err, out_ptr, out_len);
            2
        }
    }
}

/// Free a UTF-8 buffer allocated by `muse_skill_core_invoke_json`.
#[no_mangle]
pub unsafe extern "C" fn muse_skill_core_free_string(ptr: *mut u8, len: usize) {
    if !ptr.is_null() {
        let _ = Box::from_raw(std::ptr::slice_from_raw_parts_mut(ptr, len));
    }
}

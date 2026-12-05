import { $, call, el, guarded, pre, readFile, table, toast } from "./omega-common.js";

$("vf-run").addEventListener("click", () => guarded($("vf-run"), async () => {
  const topic = $("vf-topic").value.trim();
  if (!topic) throw new Error("请先填写视频主题");
  const data = await call("/omega/film/plan", { body: { topic } });
  const manifest = data.manifest || {};
  const dag = $("vf-dag");
  dag.replaceChildren();
  for (const name of manifest.dag || []) {
    const node = (manifest.nodes || {})[name] || {};
    dag.append(el("span", name + " · " + (node.status || "?"), node.status || ""));
  }
  const nodes = manifest.nodes || {};
  table($("vf-hooks"), ((nodes.hook_matrix || {}).output || {}).top || [], [["hook_id", "编号"], ["line_yue", "粤语钩子"], ["visual_interrupt", "视觉打断"], ["score", "评分"]]);
  table($("vf-shots"), (nodes.shot_director || {}).output || [], [["shot_id", "镜头"], ["size", "景别"], ["focal_length_mm", "焦段"], ["camera_move", "运镜"], ["lighting", "布光"]]);
  const submitted = await call("/studio/render", { body: {
    topic: topic.slice(0, 160),
    style: "hk-retro",
    narration_style: "yujie_canto",
    aspect_ratio: $("vf-aspect").value,
    duration_seconds: Number($("vf-duration").value),
    research_text: "",
    inspiration: "港式霓虹、克制懸念、自然粵語旁白；所有事實需經核對。",
  }});
  const job = submitted.job || {};
  const result = job.result || {};
  pre($("vf-submission"), {
    job_id: job.id,
    status: job.status,
    stage: job.stage,
    approval_task_id: result.approval_task_id,
    attempt_id: result.attempt_id,
    dispatch_authority: result.dispatch_authority,
    gpu_execution: result.gpu_execution,
    artifact_paths: result.artifact_paths,
    next_step: "到主控台「任务中心 → Video Admission」批准这一次生成；批准前不会启动 GPU。",
  });
  toast(job.status === "waiting_approval" ? "制作包已提交 Commander 待审批队列" : "制作请求状态：" + (job.status || "unknown"), job.status === "waiting_approval" ? "ok" : "info");
}));

$("vf-retention").addEventListener("click", () => guarded($("vf-retention"), async () => {
  const file = await readFile($("vf-retention-file"));
  const data = await call("/omega/film/retention", { body: { csv_text: file.text(), hook_id: $("vf-hook-id").value.trim(), video_id: $("vf-video-id").value.trim() } });
  pre($("vf-retention-result"), data);
}));

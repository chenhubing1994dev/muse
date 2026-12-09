import type {
  AgentRecord,
  InitiativeTimelineEvent,
  MuseEvent,
  ProductRecord,
} from "./api";

export function daemonAgeLabel(age: number | null | undefined): string {
  if (age === null || age === undefined) return "—";
  if (age < 60) return `${age}s`;
  return `${Math.floor(age / 60)}m`;
}

export function percent(value: number | null | undefined): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : "—";
}

export function aggregateRate(
  rows: AgentRecord[],
  numerator: "succeeded" | "review_approved",
  denominator: "completed" | "reviewed",
): number | null {
  let top = 0;
  let bottom = 0;
  for (const agent of rows) {
    const stats = agent.effectiveness ?? {};
    top += Number(stats[numerator] ?? 0);
    bottom += Number(stats[denominator] ?? 0);
  }
  return bottom > 0 ? top / bottom : null;
}

export function relativeTime(value?: string | null): string {
  if (!value) return "从未收到心跳";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "心跳时间未知";
  const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (seconds < 60) return `${seconds} 秒前`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} 分钟前`;
  return `${Math.floor(seconds / 3600)} 小时前`;
}

export function eventTime(event: MuseEvent): string {
  const value = event.created_at ?? event.timestamp ?? event.time;
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleTimeString();
}

export function eventTitle(event: MuseEvent): string {
  return event.summary || event.message || event.event_type || event.kind || "系统事件";
}

export function eventSource(event: MuseEvent): string {
  return event.source || event.entity_id || event.task_id || "";
}

export function timelineInitiativeId(product: ProductRecord): string {
  return product.creator_initiative_id || product.initiative_id;
}

export function initiativeEventLabel(event: InitiativeTimelineEvent): string {
  switch (event.event_type) {
    case "created": return "创意已创建";
    case "status_changed": return "开发阶段变化";
    case "feedback_recorded": return "评审反馈：" + String(event.details.decision ?? "已记录");
    case "product_built": return "作品已生成并通过完整性检查";
    case "product_failed": return "视频任务失败 · 已记录待复现问题";
    case "knowledge_linked": return "研究知识已关联 · " + String(event.details.relationship ?? "related");
    default: return event.event_type;
  }
}

export function initiativeEventDetail(event: InitiativeTimelineEvent): string {
  if (event.event_type === "product_built") {
    const digest = String(event.details.package_sha256 ?? "");
    return String(event.details.relative_path ?? "") + (digest ? " · SHA-256 " + digest.slice(0, 16) : "");
  }
  if (event.event_type === "status_changed") {
    return String(event.from_status ?? "—") + " → " + String(event.to_status ?? "—");
  }
  if (event.event_type === "product_failed") {
    return String(event.details.failure_code ?? "video failure") + " · " + String(event.details.error_type ?? "unknown error");
  }
  if (event.event_type === "knowledge_linked") {
    const nodeId = String(event.details.knowledge_node_id ?? "");
    return String(event.details.node_type ?? "knowledge") + (nodeId ? " · " + nodeId.slice(0, 8) : "");
  }
  return "";
}

export function qualityWarningLabel(code: string): string {
  const labels: Record<string, string> = {
    sustained_black: "持续黑帧 / 暗场",
    frozen_frames: "疑似画面冻结",
    sustained_silence: "持续静音",
    audio_loudness_low: "音频响度偏低",
  };
  return labels[code] ?? code;
}

export function cameraMoveLabel(move?: string): string {
  const labels: Record<string, string> = {
    push_in: "缓慢推进",
    drift_left: "向左漂移",
    pull_out: "缓慢拉远",
    rise: "向上升起",
    drift_right: "向右漂移",
  };
  return move ? labels[move] ?? "未指定运镜" : "静态 / 未指定";
}

export function subtitleCueTime(seconds: number): string {
  const safe = Math.max(0, seconds);
  const minutes = Math.floor(safe / 60);
  const remainder = (safe - minutes * 60).toFixed(2).padStart(5, "0");
  return minutes + ":" + remainder;
}

use crate::models::{
    ActionEnvelope, CommanderTicketsResponse, ImmortalSnapshot, LoreNoteDetail, LoreNoteResponse,
    LoreVaultResponse, MentorModelsDiscovery,
};
use serde_json::Value;
use std::sync::OnceLock;
use std::time::Duration;

static STANDARD_AGENT: OnceLock<ureq::Agent> = OnceLock::new();
static STREAMING_AGENT: OnceLock<ureq::Agent> = OnceLock::new();

#[derive(Debug, Clone)]
pub struct ImmortalClient {
    pub base_url: String,
    pub token: String,
}

impl ImmortalClient {
    pub fn new(base_url: impl Into<String>, token: impl Into<String>) -> Self {
        Self {
            base_url: base_url.into().trim_end_matches('/').to_string(),
            token: token.into().trim().to_string(),
        }
    }

    fn agent(&self) -> &'static ureq::Agent {
        STANDARD_AGENT.get_or_init(|| {
            ureq::AgentBuilder::new()
                .timeout_connect(Duration::from_secs(5))
                .timeout_read(Duration::from_secs(150))
                .timeout_write(Duration::from_secs(10))
                .build()
        })
    }

    fn streaming_agent(&self) -> &'static ureq::Agent {
        STREAMING_AGENT.get_or_init(|| {
            ureq::AgentBuilder::new()
                .timeout_connect(Duration::from_secs(5))
                .timeout_read(Duration::from_secs(300))
                .timeout_write(Duration::from_secs(10))
                .build()
        })
    }

    fn apply_headers(&self, mut req: ureq::Request) -> ureq::Request {
        req = req.set("Accept", "application/json");
        if !self.token.is_empty() {
            req = req.set("Authorization", &format!("Bearer {}", self.token));
        }
        req
    }

    fn parse_error(err: ureq::Error) -> String {
        match err {
            ureq::Error::Status(code, resp) => {
                let body = resp.into_string().unwrap_or_default();
                if let Ok(v) = serde_json::from_str::<Value>(&body) {
                    if let Some(msg) = v.get("error").and_then(|e| e.as_str()) {
                        return format!("HTTP {code}: {msg}");
                    }
                }
                if body.trim().is_empty() {
                    format!("HTTP {code}")
                } else {
                    format!("HTTP {code}: {}", body.chars().take(180).collect::<String>())
                }
            }
            ureq::Error::Transport(t) => format!("连接失败（请确认本地 Muse 服务已启动）: {t}"),
        }
    }

    pub fn fetch_snapshot(&self, profile_id: Option<&str>) -> Result<ImmortalSnapshot, String> {
        let mut url = format!("{}/api/v1/immortal/snapshot", self.base_url);
        if let Some(pid) = profile_id {
            if !pid.trim().is_empty() {
                url.push_str(&format!(
                    "?profile_id={}",
                    Self::encode_query_component(pid.trim())
                ));
            }
        }
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        resp.into_json::<ImmortalSnapshot>()
            .map_err(|e| format!("解析快照失败: {e}"))
    }

    pub fn fetch_mentor_models(&self, custom_base: Option<&str>) -> Result<MentorModelsDiscovery, String> {
        let mut url = format!("{}/api/v1/immortal/mentor/models", self.base_url);
        if let Some(b) = custom_base {
            if !b.trim().is_empty() {
                url.push_str(&format!(
                    "?base_url={}",
                    Self::encode_query_component(b.trim())
                ));
            }
        }
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        resp.into_json::<MentorModelsDiscovery>()
            .map_err(|e| format!("解析模型列表失败: {e}"))
    }

    pub(crate) fn encode_query_component(input: &str) -> String {
        let mut out = String::with_capacity(input.len() * 3);
        for &b in input.as_bytes() {
            if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') {
                out.push(b as char);
            } else {
                out.push_str(&format!("%{b:02X}"));
            }
        }
        out
    }

    pub fn fetch_lore_vault(
        &self,
        query: &str,
        persona: &str,
        domain: &str,
    ) -> Result<LoreVaultResponse, String> {
        let mut url = format!("{}/api/v1/immortal/mentor/lore", self.base_url);
        let mut params: Vec<String> = Vec::new();
        let q = query.trim();
        let p = persona.trim();
        let d = domain.trim();
        if !q.is_empty() {
            params.push(format!("q={}", Self::encode_query_component(q)));
        }
        if !p.is_empty() {
            params.push(format!("persona={}", Self::encode_query_component(p)));
        }
        if !d.is_empty() && d != "all" {
            params.push(format!("domain={}", Self::encode_query_component(d)));
        }
        if !params.is_empty() {
            url.push('?');
            url.push_str(&params.join("&"));
        }
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        resp.into_json::<LoreVaultResponse>()
            .map_err(|e| format!("解析私藏秘阁失败: {e}"))
    }

    pub fn fetch_lore_note(&self, domain: &str, filename: &str) -> Result<LoreNoteDetail, String> {
        let url = format!(
            "{}/api/v1/immortal/mentor/lore/note?domain={}&filename={}",
            self.base_url,
            Self::encode_query_component(domain.trim()),
            Self::encode_query_component(filename.trim())
        );
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        let env = resp
            .into_json::<LoreNoteResponse>()
            .map_err(|e| format!("解析秘阁笔记全文失败: {e}"))?;
        Ok(env.note)
    }

    pub fn post_action(&self, endpoint: &str, payload: Value) -> Result<ActionEnvelope, String> {
        let url = format!("{}{}", self.base_url, endpoint);
        let req = self
            .apply_headers(self.agent().post(&url))
            .set("Content-Type", "application/json");
        let resp = req.send_json(payload).map_err(Self::parse_error)?;
        resp.into_json::<ActionEnvelope>()
            .map_err(|e| format!("解析操作响应失败: {e}"))
    }

    pub fn fetch_export(&self, profile_id: &str) -> Result<Value, String> {
        let url = format!(
            "{}/api/v1/immortal/data/export?profile_id={}",
            self.base_url,
            Self::encode_query_component(profile_id.trim())
        );
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        resp.into_json::<Value>()
            .map_err(|e| format!("解析导出数据失败: {e}"))
    }

    pub fn decide_control_approval(
        &self,
        ticket_id: &str,
        decision: &str,
        reason: &str,
    ) -> Result<Value, String> {
        let url = format!(
            "{}/api/v1/control/approvals/{}/decide",
            self.base_url,
            Self::encode_query_component(ticket_id.trim())
        );
        let confirmation = if decision == "approve" {
            "APPROVE-TICKET"
        } else {
            "REJECT-TICKET"
        };
        let req = self
            .apply_headers(self.agent().post(&url))
            .set("Content-Type", "application/json");
        let resp = req
            .send_json(serde_json::json!({
                "decision": decision,
                "confirmation": confirmation,
                "reason": reason
            }))
            .map_err(Self::parse_error)?;
        resp.into_json::<Value>()
            .map_err(|e| format!("解析审批响应失败: {e}"))
    }

    pub fn fetch_action_draft(&self, profile_id: &str, action_id: &str) -> Result<Value, String> {
        let url = format!(
            "{}/api/v1/immortal/actions/draft?profile_id={}&action_id={}",
            self.base_url,
            Self::encode_query_component(profile_id.trim()),
            Self::encode_query_component(action_id.trim())
        );
        let resp = self
            .apply_headers(self.agent().get(&url))
            .call()
            .map_err(Self::parse_error)?;
        resp.into_json::<Value>()
            .map_err(|e| format!("解析草稿响应失败: {e}"))
    }

    pub fn get_commander_tickets(
        &self,
        status: &str,
        limit: usize,
    ) -> Result<CommanderTicketsResponse, String> {
        let url = format!(
            "{}/api/v1/immortal/tickets?status={}&limit={}",
            self.base_url,
            Self::encode_query_component(status.trim()),
            limit.clamp(1, 60)
        );
        let resp = self
            .apply_headers(self.agent().get(&url))
            .call()
            .map_err(Self::parse_error)?;
        resp.into_json::<CommanderTicketsResponse>()
            .map_err(|e| format!("解析 Commander 工单队列失败: {e}"))
    }

    pub fn post_mentor_ask_stream<F>(&self, payload: Value, mut on_event: F) -> Result<(), String>
    where
        F: FnMut(Value),
    {
        use std::io::{BufRead, BufReader};
        let url = format!("{}/api/v1/immortal/mentor/ask_stream", self.base_url);
        let req = self.apply_headers(self.streaming_agent().post(&url));
        let resp = req.send_json(payload).map_err(Self::parse_error)?;
        let reader = BufReader::new(resp.into_reader());
        for line in reader.lines() {
            let line = line.map_err(|e| format!("流式读取中断: {e}"))?;
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            if let Ok(val) = serde_json::from_str::<Value>(trimmed) {
                on_event(val);
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::ImmortalSnapshot;

    #[test]
    fn client_trims_trailing_slash() {
        let c = ImmortalClient::new("http://127.0.0.1:8765/", "  tok  ");
        assert_eq!(c.base_url, "http://127.0.0.1:8765");
        assert_eq!(c.token, "tok");
    }

    #[test]
    fn encode_query_component_handles_unicode_and_urls() {
        let enc = ImmortalClient::encode_query_component("http://127.0.0.1:1234/v1?a=1&b=山海");
        assert!(!enc.contains('&'));
        assert!(!enc.contains('?'));
        assert!(enc.contains("%3A"));
        assert!(enc.contains("%E5%B1%B1"));
    }

    #[test]
    fn snapshot_deserializes_with_custom_sects_and_ecosystem() {
        let raw = r#"{
            "api_version": 1,
            "ok": true,
            "needs_onboarding": false,
            "sect_founding_status": {
                "eligible": true,
                "required_score": 120,
                "required_realm": "筑基凝元",
                "current_score": 150,
                "current_realm": "筑基凝元",
                "points_needed": 0,
                "max_disciples": 3
            },
            "custom_sects": [{
                "sect_id": "csect_1",
                "name": "百草炼丹阁",
                "invite_code": "SECT-AABB1122",
                "disciples": [{"disciple_id": "d1", "disciple_name": "青囊", "disciple_kind": "ai_avatar"}]
            }],
            "ecosystem": {
                "knowledge_nodes": [{"id": "kn1", "title": "本草笔记"}],
                "money_bridge": {"available": true, "real_orders_count": 2}
            }
        }"#;
        let snap: ImmortalSnapshot = serde_json::from_str(raw).expect("valid snapshot json");
        assert!(snap.ok);
        assert!(snap.sect_founding_status.unwrap().eligible);
        assert_eq!(snap.custom_sects[0].invite_code, "SECT-AABB1122");
        assert_eq!(snap.ecosystem.unwrap().money_bridge.real_orders_count, 2);
    }
}

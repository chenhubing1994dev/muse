use crate::models::{ActionEnvelope, ImmortalSnapshot, MentorModelsDiscovery};
use serde_json::Value;
use std::time::Duration;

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

    fn agent(&self) -> ureq::Agent {
        ureq::AgentBuilder::new()
            .timeout_connect(Duration::from_secs(5))
            .timeout_read(Duration::from_secs(30))
            .timeout_write(Duration::from_secs(10))
            .build()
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
                url.push_str(&format!("?profile_id={}", pid.trim()));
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
                url.push_str(&format!("?base_url={}", b.trim()));
            }
        }
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        resp.into_json::<MentorModelsDiscovery>()
            .map_err(|e| format!("解析模型列表失败: {e}"))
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
            self.base_url, profile_id
        );
        let req = self.apply_headers(self.agent().get(&url));
        let resp = req.call().map_err(Self::parse_error)?;
        resp.into_json::<Value>()
            .map_err(|e| format!("解析导出数据失败: {e}"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn client_trims_trailing_slash() {
        let c = ImmortalClient::new("http://127.0.0.1:8765/", "  tok  ");
        assert_eq!(c.base_url, "http://127.0.0.1:8765");
        assert_eq!(c.token, "tok");
    }
}

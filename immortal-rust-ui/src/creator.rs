use crate::adventure::AdventurePost;
use crate::inspiration::FusedIdea;
use crate::market::{AssetCategory, MarketState};
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, RichText, Rounding, Stroke};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ProductFormat {
    GuidePack,
    TemplateKit,
    CodeTool,
    StoryZine,
}

impl ProductFormat {
    pub fn label(self) -> &'static str {
        match self {
            Self::GuidePack => "🗺 攻略/路线合集包",
            Self::TemplateKit => "📋 效率模板/清单包",
            Self::CodeTool => "⚙ 迷你工具/脚本包",
            Self::StoryZine => "📖 治愈手札/电子小报",
        }
    }

    pub fn asset_category(self) -> AssetCategory {
        match self {
            Self::GuidePack => AssetCategory::Book,
            Self::TemplateKit => AssetCategory::Doc,
            Self::CodeTool => AssetCategory::Code,
            Self::StoryZine => AssetCategory::Treasure,
        }
    }

    pub fn all() -> [Self; 4] {
        [
            Self::GuidePack,
            Self::TemplateKit,
            Self::CodeTool,
            Self::StoryZine,
        ]
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DigitalProductPack {
    pub id: String,
    pub title: String,
    pub format: ProductFormat,
    pub audience: String,
    pub price_rmb: f64,
    pub price_stones: i64,
    pub pitch: String,
    pub deliverables: String,
    pub content_body: String,
    #[serde(default)]
    pub contact_or_pay_note: String,
    pub exported_dir: Option<String>,
    pub created_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IncomeRecord {
    pub id: String,
    pub product_title: String,
    pub channel: String,
    pub amount_rmb: f64,
    pub joy_note: String,
    pub recorded_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct CreatorState {
    pub packs: Vec<DigitalProductPack>,
    pub income_records: Vec<IncomeRecord>,
    pub shop_name: String,
    pub shop_bio: String,
    pub shop_contact: String,
    pub shop_pay_url: String,
    pub shop_qr_image_path: String,
}

impl Default for CreatorState {
    fn default() -> Self {
        Self {
            packs: Vec::new(),
            income_records: Vec::new(),
            shop_name: "我的万道灵感小店".into(),
            shop_bio: "分享真诚实用的攻略、效率工具与治愈手札，愿每一份作品都带来快乐与价值。".into(),
            shop_contact: "私信小红书 / 小报童 / 爱发电 / 微信获取完整作品包".into(),
            shop_pay_url: String::new(),
            shop_qr_image_path: String::new(),
        }
    }
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

fn sanitize_slug(raw: &str) -> String {
    let mut out = String::new();
    for ch in raw.chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch.to_ascii_lowercase());
        } else if ch == ' ' || ch == '-' || ch == '_' {
            if !out.ends_with('_') {
                out.push('_');
            }
        }
        if out.len() >= 28 {
            break;
        }
    }
    let trimmed = out.trim_matches('_');
    if trimmed.is_empty() {
        "creator_pack".to_string()
    } else {
        trimmed.to_string()
    }
}

fn csv_escape(raw: &str) -> String {
    if raw.contains(',') || raw.contains('"') || raw.contains('\n') || raw.contains('\r') {
        format!("\"{}\"", raw.replace('"', "\"\""))
    } else {
        raw.to_string()
    }
}

fn html_escape(raw: &str) -> String {
    raw.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}

fn sanitize_http_url(raw: &str) -> Option<String> {
    let trimmed = raw.trim();
    if trimmed.starts_with("https://") || trimmed.starts_with("http://") {
        Some(trimmed.to_string())
    } else {
        None
    }
}

fn copy_qr_asset(src_path: &str, out_dir: &Path) -> Option<String> {
    let trimmed = src_path.trim().trim_matches('"');
    if trimmed.is_empty() {
        return None;
    }
    let src = Path::new(trimmed);
    if !src.is_file() {
        return None;
    }
    let ext = src
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.to_ascii_lowercase())?;
    if !matches!(ext.as_str(), "png" | "jpg" | "jpeg" | "webp" | "gif" | "svg") {
        return None;
    }
    let filename = format!("creator_qr.{ext}");
    let dst = out_dir.join(&filename);
    std::fs::copy(src, &dst).ok()?;
    Some(filename)
}

pub fn render_landing_page_html(
    pack: &DigitalProductPack,
    pay_url: Option<&str>,
    qr_rel_path: Option<&str>,
) -> String {
    let price_label = if pack.price_rmb <= 0.0 {
        "免费结缘 / 随喜打赏".to_string()
    } else {
        format!("¥{:.2}", pack.price_rmb)
    };
    let contact = if pack.contact_or_pay_note.trim().is_empty() {
        "欢迎私信作者（小红书 / 微信 / 小报童 / 爱发电）获取完整交付包".to_string()
    } else {
        pack.contact_or_pay_note.trim().to_string()
    };
    let deliverables_html: String = pack
        .deliverables
        .lines()
        .filter(|l| !l.trim().is_empty())
        .map(|l| format!("<li>{}</li>", html_escape(l.trim())))
        .collect::<Vec<_>>()
        .join("\n        ");
    let body_preview: String = pack
        .content_body
        .lines()
        .map(|l| format!("<p>{}</p>", html_escape(l)))
        .collect::<Vec<_>>()
        .join("\n      ");
    let share_copy = format!(
        "【{}】{}｜适合：{}｜建议价：{}｜获取方式：{}",
        pack.title, pack.pitch, pack.audience, price_label, contact
    );
    let share_copy_js = serde_json::to_string(&share_copy).unwrap_or_else(|_| "\"\"".into());
    let pay_btn_html = pay_url
        .and_then(sanitize_http_url)
        .map(|u| {
            format!(
                "<a class=\"pay-btn\" href=\"{}\" target=\"_blank\" rel=\"noopener noreferrer\">💳 直达下单 / 打赏支持</a>",
                html_escape(&u)
            )
        })
        .unwrap_or_default();
    let qr_card_html = qr_rel_path
        .map(|qr| {
            format!(
                "<div class=\"qr-box\"><img src=\"{}\" alt=\"扫码支持或联系作者\" /><span>微信 / 支付宝扫码支持或联系作者</span></div>",
                html_escape(qr)
            )
        })
        .unwrap_or_default();

    format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title} · 万道纪元造物坊</title>
<style>
  body {{ margin:0; font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background:#0f1218; color:#ece6d8; line-height:1.7; }}
  .wrap {{ max-width:760px; margin:36px auto; padding:24px; }}
  .card {{ background:linear-gradient(145deg,#181d27,#131720); border:1px solid rgba(212,175,95,0.38); border-radius:16px; padding:30px; box-shadow:0 18px 50px rgba(0,0,0,0.45); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(212,175,95,0.16); color:#f2cf7e; font-size:13px; border:1px solid rgba(212,175,95,0.4); }}
  h1 {{ margin:14px 0 10px; font-size:28px; color:#f7df9c; }}
  .pitch {{ font-size:16px; color:#d9e2ec; margin-bottom:20px; }}
  .price-row {{ display:flex; flex-wrap:wrap; gap:12px; align-items:center; margin:18px 0 24px; }}
  .price {{ font-size:26px; font-weight:700; color:#6ee7b7; }}
  .stones {{ padding:4px 10px; border-radius:8px; background:rgba(56,189,248,0.15); color:#7dd3fc; font-size:13px; }}
  .sec {{ margin-top:22px; padding-top:18px; border-top:1px solid rgba(255,255,255,0.08); }}
  .sec h2 {{ font-size:16px; color:#f2cf7e; margin:0 0 10px; }}
  ul {{ padding-left:20px; margin:8px 0; }}
  li {{ margin:6px 0; }}
  .cta {{ margin-top:24px; padding:18px; border-radius:12px; background:rgba(110,231,183,0.08); border:1px solid rgba(110,231,183,0.35); }}
  .cta-actions {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-top:12px; }}
  button, .pay-btn {{ padding:10px 18px; border:none; border-radius:8px; font-weight:700; cursor:pointer; font-size:14px; text-decoration:none; display:inline-block; }}
  button {{ background:#e2b857; color:#11151d; }}
  .pay-btn {{ background:#34d399; color:#0c1712; }}
  button:hover, .pay-btn:hover {{ filter:brightness(1.08); }}
  .qr-box {{ margin-top:16px; display:inline-flex; flex-direction:column; align-items:center; gap:6px; padding:12px; border-radius:12px; background:#ffffff; color:#1f2937; font-size:12px; font-weight:600; }}
  .qr-box img {{ width:168px; height:168px; object-fit:contain; border-radius:6px; }}
  .foot {{ margin-top:22px; font-size:12px; color:#8b95a5; text-align:center; }}
</style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <span class="badge">{format_label}</span>
      <h1>{title}</h1>
      <p class="pitch">{pitch}</p>
      <div class="price-row">
        <span class="price">{price_label}</span>
        <span class="stones">万道纪元下山坊市：{stones} 灵石</span>
        <span class="badge">适合：{audience}</span>
      </div>
      <div class="sec">
        <h2>📦 你将获得</h2>
        <ul>
        {deliverables_html}
        </ul>
      </div>
      <div class="sec">
        <h2>✨ 作品亮点与正文预览</h2>
        {body_preview}
      </div>
      <div class="cta">
        <strong>🤝 获取与支持方式</strong>
        <p style="margin:6px 0 0;">{contact}</p>
        <div class="cta-actions">
          {pay_btn_html}
          <button id="copyBtn" onclick="copyShare()">📋 一键复制小红书 / 朋友圈推荐文案</button>
        </div>
        {qr_card_html}
      </div>
      <div class="foot">由万道纪元 · 造物坊生成 · 愿好作品带来真实价值与好心情</div>
    </div>
  </div>
  <script>
    const shareText = {share_copy_js};
    function copyShare() {{
      if (navigator.clipboard) {{
        navigator.clipboard.writeText(shareText).then(() => {{
          document.getElementById('copyBtn').textContent = '✓ 已复制推荐文案，去分享给同好吧！';
        }});
      }} else {{
        alert(shareText);
      }}
    }}
  </script>
</body>
</html>
"#,
        title = html_escape(&pack.title),
        format_label = html_escape(pack.format.label()),
        pitch = html_escape(&pack.pitch),
        price_label = html_escape(&price_label),
        stones = pack.price_stones,
        audience = html_escape(&pack.audience),
        deliverables_html = deliverables_html,
        body_preview = body_preview,
        contact = html_escape(&contact),
        pay_btn_html = pay_btn_html,
        qr_card_html = qr_card_html,
        share_copy_js = share_copy_js,
    )
}

fn open_path_in_os(path: &str) {
    #[cfg(target_os = "windows")]
    {
        let _ = std::process::Command::new("cmd")
            .args(["/C", "start", "", path])
            .spawn();
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = path;
    }
}

impl CreatorState {
    pub fn storage_dir() -> PathBuf {
        std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"))
    }

    pub fn storage_path() -> PathBuf {
        Self::storage_dir().join("immortal_creator_state.json")
    }

    pub fn load() -> Self {
        let p = Self::storage_path();
        std::fs::read_to_string(p)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }

    pub fn save(&self) {
        let p = Self::storage_path();
        if let Some(parent) = p.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        if let Ok(text) = serde_json::to_string_pretty(self) {
            let _ = std::fs::write(p, text);
        }
    }

    pub fn total_rmb(&self) -> f64 {
        self.income_records.iter().map(|r| r.amount_rmb).sum()
    }

    /// Aggregates honest real recorded revenue and order counts by channel, sorted descending.
    pub fn channel_breakdown(&self) -> Vec<(String, f64, usize)> {
        let mut map: std::collections::BTreeMap<&str, (f64, usize)> =
            std::collections::BTreeMap::new();
        for rec in &self.income_records {
            let entry = map.entry(rec.channel.as_str()).or_insert((0.0, 0));
            entry.0 += rec.amount_rmb;
            entry.1 += 1;
        }
        let mut list: Vec<(String, f64, usize)> = map
            .into_iter()
            .map(|(ch, (sum, cnt))| (ch.to_string(), sum, cnt))
            .collect();
        list.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
        list
    }

    pub fn milestone_badge(&self) -> (&'static str, &'static str) {
        let total = self.total_rmb();
        if total >= 10_000.0 {
            ("自由道途 ¥10,000+", "作品已形成稳定复利，愿你在热爱与自由中继续远行！")
        } else if total >= 1_000.0 {
            ("副业初成 ¥1,000+", "你的经验已经帮到不少人，正走在可持续的生财路上！")
        } else if total >= 100.0 {
            ("奶茶自由 ¥100+", "从零到百是最难也最甜的一步，继续把好玩的事做成作品！")
        } else if total > 0.0 {
            ("破冰第一单 ✨", "恭喜赚到第一笔真实收入！每一份真诚作品都值得被回报。")
        } else if !self.packs.is_empty() {
            ("待售初成 📦", "作品包已经准备好了，发给同好或上架坊市试试水吧！")
        } else {
            ("灵光萌芽 🌱", "零压力起步：挑一个你熟悉的小经验，打包成你的第一个数字作品。")
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub fn create_pack(
        &mut self,
        title: &str,
        format: ProductFormat,
        audience: &str,
        price_rmb: f64,
        price_stones: i64,
        pitch: &str,
        deliverables: &str,
        content_body: &str,
        contact_or_pay_note: &str,
    ) -> Result<DigitalProductPack, String> {
        let clean_title = title.trim();
        if clean_title.is_empty() {
            return Err("请先填写作品包名称".into());
        }
        let pack = DigitalProductPack {
            id: format!("pack_{}_{}", now_epoch(), self.packs.len() + 1),
            title: clean_title.to_string(),
            format,
            audience: if audience.trim().is_empty() {
                "正在寻找省心方案的同好与朋友".into()
            } else {
                audience.trim().to_string()
            },
            price_rmb: price_rmb.max(0.0),
            price_stones: price_stones.max(0),
            pitch: if pitch.trim().is_empty() {
                "把踩过的坑与实用经验整理成开箱即用的轻量作品包。".into()
            } else {
                pitch.trim().to_string()
            },
            deliverables: if deliverables.trim().is_empty() {
                "1. 核心实操清单\n2. 避坑指南\n3. 开箱即用模板".into()
            } else {
                deliverables.trim().to_string()
            },
            content_body: if content_body.trim().is_empty() {
                "（在此补充你的独家心得、步骤、代码或食谱清单，导出后即可直接交付给买家。）"
                    .into()
            } else {
                content_body.trim().to_string()
            },
            contact_or_pay_note: if contact_or_pay_note.trim().is_empty() {
                "私信小红书 / 小报童 / 爱发电或道友直联获取完整交付包".into()
            } else {
                contact_or_pay_note.trim().to_string()
            },
            exported_dir: None,
            created_at_epoch: now_epoch(),
        };
        self.packs.insert(0, pack.clone());
        self.save();
        Ok(pack)
    }

    /// Bundles up to 4 existing digital packs into a discounted value collection pack
    /// to help creators raise average order value effortlessly.
    pub fn create_bundle_pack(&mut self, discount_ratio: f64) -> Result<DigitalProductPack, String> {
        if self.packs.len() < 2 {
            return Err("至少需要先打包 2 件作品，才能合成优惠合集大礼包哦！".into());
        }
        let ratio = discount_ratio.clamp(0.5, 0.95);
        let picked: Vec<DigitalProductPack> = self
            .packs
            .iter()
            .filter(|p| !p.title.contains("合集大礼包"))
            .take(4)
            .cloned()
            .collect();
        let source_packs = if picked.len() >= 2 {
            picked
        } else {
            self.packs.iter().take(4).cloned().collect()
        };
        let orig_rmb: f64 = source_packs.iter().map(|p| p.price_rmb).sum();
        let orig_stones: i64 = source_packs.iter().map(|p| p.price_stones).sum();
        let bundle_rmb = ((orig_rmb * ratio) * 10.0).round() / 10.0;
        let bundle_stones = ((orig_stones as f64 * ratio).round() as i64).max(10);
        let discount_pct = (ratio * 10.0).round();

        let deliverables = source_packs
            .iter()
            .enumerate()
            .map(|(i, p)| format!("{}. 《{}》（单买 ¥{:.1}）", i + 1, p.title, p.price_rmb))
            .collect::<Vec<_>>()
            .join("\n");
        let content_body = source_packs
            .iter()
            .map(|p| format!("## 《{}》\n{}\n\n{}", p.title, p.pitch, p.content_body))
            .collect::<Vec<_>>()
            .join("\n\n---\n\n");
        let title = format!(
            "{} · {}合1 精选合集大礼包",
            if self.shop_name.trim().is_empty() {
                "万道造物"
            } else {
                self.shop_name.trim()
            },
            source_packs.len()
        );
        let pitch = format!(
            "一次打包带走 {} 份精选原创作品（原价 ¥{:.1}，合集专享 {:.0} 折特惠 ¥{:.1}），省心又划算！",
            source_packs.len(),
            orig_rmb,
            discount_pct,
            bundle_rmb
        );
        let contact = self.shop_contact.clone();
        self.create_pack(
            &title,
            ProductFormat::GuidePack,
            "希望一次系统获取全部精选攻略、模板与工具的同好",
            bundle_rmb,
            bundle_stones,
            &pitch,
            &deliverables,
            &content_body,
            &contact,
        )
    }

    pub fn export_pack_to_dir(
        &mut self,
        pack_id: &str,
        base_dir: &Path,
    ) -> Result<PathBuf, String> {
        let idx = self
            .packs
            .iter()
            .position(|p| p.id == pack_id)
            .ok_or_else(|| "未找到对应的作品包".to_string())?;
        let pack = self.packs[idx].clone();
        let folder_name = format!("{}_{}", sanitize_slug(&pack.title), pack.created_at_epoch);
        let out_dir = base_dir.join("creator_packs").join(folder_name);
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建导出目录失败: {e}"))?;

        let price_label = if pack.price_rmb <= 0.0 {
            "免费结缘 / 随喜打赏".to_string()
        } else {
            format!("¥{:.2}", pack.price_rmb)
        };

        let deliverable_md = format!(
            "# {}\n\n> 品类：{} ｜ 适合人群：{} ｜ 建议定价：{}\n\n## 📦 你将获得\n\n{}\n\n## ✨ 详细内容与实操\n\n{}\n\n---\n*由万道纪元 · 造物坊打包生成，愿这份作品为你带来真实价值与好心情。*\n",
            pack.title,
            pack.format.label(),
            pack.audience,
            price_label,
            pack.deliverables,
            pack.content_body
        );

        let sales_copy_md = format!(
            "# 商品卖点与发布文案：{}\n\n**一句话亮点**\n{}\n\n**最适合谁**\n{}\n\n**包含内容**\n{}\n\n**建议定价**\n- 现实平台（小红书 / 小报童 / 爱发电 / 闲鱼 / Gumroad）：{}\n- 万道纪元下山坊市：{} 灵石\n\n**发布小贴士**\n发图时配一张你真实使用或制作过程的照片，真诚讲清“它帮我省了什么麻烦”，比硬广更容易成交。\n",
            pack.title,
            pack.pitch,
            pack.audience,
            pack.deliverables,
            price_label,
            pack.price_stones
        );

        let manifest_json =
            serde_json::to_string_pretty(&pack).map_err(|e| format!("序列化清单失败: {e}"))?;

        let qr_rel = copy_qr_asset(&self.shop_qr_image_path, &out_dir);
        let landing_html = render_landing_page_html(
            &pack,
            Some(self.shop_pay_url.as_str()),
            qr_rel.as_deref(),
        );

        std::fs::write(out_dir.join("DELIVERABLE.md"), deliverable_md)
            .map_err(|e| format!("写入交付正文失败: {e}"))?;
        std::fs::write(out_dir.join("SALES_COPY.md"), sales_copy_md)
            .map_err(|e| format!("写入卖点文案失败: {e}"))?;
        std::fs::write(out_dir.join("LANDING_PAGE.html"), landing_html)
            .map_err(|e| format!("写入展示落地页失败: {e}"))?;
        std::fs::write(out_dir.join("pack_manifest.json"), manifest_json)
            .map_err(|e| format!("写入作品清单失败: {e}"))?;

        self.packs[idx].exported_dir = Some(out_dir.display().to_string());
        self.save();
        Ok(out_dir)
    }

    pub fn record_income(
        &mut self,
        product_title: &str,
        channel: &str,
        amount_rmb: f64,
        joy_note: &str,
    ) -> Result<IncomeRecord, String> {
        let title = product_title.trim();
        if title.is_empty() {
            return Err("请填写成交的作品或服务名称".into());
        }
        if amount_rmb <= 0.0 {
            return Err("实收金额需大于 0 元".into());
        }
        let rec = IncomeRecord {
            id: format!("inc_{}_{}", now_epoch(), self.income_records.len() + 1),
            product_title: title.to_string(),
            channel: if channel.trim().is_empty() {
                "同好直购".into()
            } else {
                channel.trim().to_string()
            },
            amount_rmb,
            joy_note: if joy_note.trim().is_empty() {
                "真诚分享换来一份真实回报，开心！".into()
            } else {
                joy_note.trim().to_string()
            },
            recorded_at_epoch: now_epoch(),
        };
        self.income_records.insert(0, rec.clone());
        self.save();
        Ok(rec)
    }

    pub fn export_income_csv(&self, base_dir: &Path) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建账本目录失败: {e}"))?;
        let mut out = String::from("\u{FEFF}记录ID,成交作品,成交渠道,实收金额_RMB,买家好评与正能量,记录时间戳\n");
        for rec in &self.income_records {
            out.push_str(&format!(
                "{},{},{},{:.2},{},{}\n",
                csv_escape(&rec.id),
                csv_escape(&rec.product_title),
                csv_escape(&rec.channel),
                rec.amount_rmb,
                csv_escape(&rec.joy_note),
                rec.recorded_at_epoch
            ));
        }
        let path = out_dir.join("CREATOR_INCOME_LEDGER.csv");
        std::fs::write(&path, out).map_err(|e| format!("写入收益 CSV 账本失败: {e}"))?;
        Ok(path)
    }

    /// Exports a Linktree + Gumroad style standalone storefront HTML page (`SHOP_HOME.html`).
    /// Publicly showcases all packaged digital products and real buyer positive notes without leaking private revenue totals.
    pub fn export_shop_home_html(&self, base_dir: &Path) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建小店目录失败: {e}"))?;
        let shop_title = if self.shop_name.trim().is_empty() {
            "我的万道灵感小店"
        } else {
            self.shop_name.trim()
        };
        let shop_bio = if self.shop_bio.trim().is_empty() {
            "分享真诚实用的攻略、效率工具与治愈手札，愿每一份作品都带来快乐与价值。"
        } else {
            self.shop_bio.trim()
        };
        let shop_contact = if self.shop_contact.trim().is_empty() {
            "私信小红书 / 小报童 / 爱发电 / 微信获取完整作品包"
        } else {
            self.shop_contact.trim()
        };

        let mut cards_html = String::new();
        for (idx, p) in self.packs.iter().enumerate() {
            let price_label = if p.price_rmb <= 0.0 {
                "免费结缘 / 随喜打赏".to_string()
            } else {
                format!("¥{:.2}", p.price_rmb)
            };
            let cat_key = match p.format {
                ProductFormat::GuidePack => "guide",
                ProductFormat::TemplateKit => "template",
                ProductFormat::CodeTool => "tool",
                ProductFormat::StoryZine => "zine",
            };
            let msg = format!(
                "你好，我想了解/获取「{}」（建议价 {}），请问怎么领取？",
                p.title, price_label
            );
            let msg_js = serde_json::to_string(&msg).unwrap_or_else(|_| "\"\"".into());
            let deliv_lines: String = p
                .deliverables
                .lines()
                .filter(|l| !l.trim().is_empty())
                .map(|l| format!("<li>{}</li>", html_escape(l.trim())))
                .collect::<Vec<_>>()
                .join("");
            cards_html.push_str(&format!(
                r#"<div class="pcard" data-cat="{cat_key}">
  <div class="ptop"><span class="badge">{fmt}</span><span class="price">{price}</span></div>
  <h3>{title}</h3>
  <p class="pitch">{pitch}</p>
  <p class="aud">适合：{aud} ｜ 坊市：{stones} 灵石</p>
  <ul class="deliv">{deliv}</ul>
  <button id="btn_{idx}" onclick='copyMsg("btn_{idx}", {msg_js})'>📋 复制咨询 / 购买话术</button>
</div>
"#,
                cat_key = cat_key,
                fmt = html_escape(p.format.label()),
                price = html_escape(&price_label),
                title = html_escape(&p.title),
                pitch = html_escape(&p.pitch),
                aud = html_escape(&p.audience),
                stones = p.price_stones,
                deliv = deliv_lines,
                idx = idx,
                msg_js = msg_js,
            ));
        }
        if cards_html.is_empty() {
            cards_html = "<p class=\"empty\">小店刚刚开张，正在精心打磨第一件数字作品包，敬请期待！</p>".into();
        }

        let mut feedback_html = String::new();
        for rec in self.income_records.iter().take(6) {
            feedback_html.push_str(&format!(
                "<div class=\"fcard\"><span class=\"fprod\">{}</span> <span class=\"fchan\">{}</span><p>☀ {}</p></div>\n",
                html_escape(&rec.product_title),
                html_escape(&rec.channel),
                html_escape(&rec.joy_note)
            ));
        }

        let qr_rel = copy_qr_asset(&self.shop_qr_image_path, &out_dir);
        let hero_pay_btn = sanitize_http_url(&self.shop_pay_url)
            .map(|u| {
                format!(
                    "<a class=\"pay-link\" href=\"{}\" target=\"_blank\" rel=\"noopener noreferrer\">💳 直达下单 / 打赏支持</a>",
                    html_escape(&u)
                )
            })
            .unwrap_or_default();
        let hero_qr_html = qr_rel
            .as_deref()
            .map(|qr| {
                format!(
                    "<div class=\"qr-card\"><img src=\"{}\" alt=\"创作者收款或联系二维码\" /><span>扫码支持或直接联系作者</span></div>",
                    html_escape(qr)
                )
            })
            .unwrap_or_default();

        let feedback_section = if feedback_html.is_empty() {
            String::new()
        } else {
            format!(
                "<section class=\"wall\"><h2>☀ 真实道友与买家回音墙</h2><div class=\"fgrid\">{}</div></section>",
                feedback_html
            )
        };

        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{shop_title} · 创作者作品小店</title>
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0d1016; color:#ece6d8; line-height:1.65; }}
  .wrap {{ max-width:960px; margin:32px auto; padding:20px; }}
  .hero {{ background:linear-gradient(145deg,#1a1f2b,#121620); border:1px solid rgba(212,175,95,0.42); border-radius:18px; padding:28px; text-align:center; box-shadow:0 18px 46px rgba(0,0,0,0.45); }}
  .hero h1 {{ margin:6px 0 8px; font-size:30px; color:#f7df9c; }}
  .hero p {{ margin:6px auto; max-width:680px; color:#d5dde7; }}
  .hero-actions {{ display:flex; flex-wrap:wrap; gap:10px; justify-content:center; align-items:center; margin-top:12px; }}
  .contact {{ display:inline-block; padding:8px 16px; border-radius:999px; background:rgba(110,231,183,0.12); border:1px solid rgba(110,231,183,0.4); color:#6ee7b7; font-size:13.5px; }}
  .pay-link {{ display:inline-block; padding:8px 18px; border-radius:999px; background:#34d399; color:#0b1712; font-weight:700; text-decoration:none; font-size:13.5px; }}
  .pay-link:hover {{ filter:brightness(1.08); }}
  .qr-card {{ margin:14px auto 0; display:inline-flex; flex-direction:column; align-items:center; gap:6px; padding:10px 14px; border-radius:12px; background:#ffffff; color:#1f2937; font-size:12px; font-weight:600; }}
  .qr-card img {{ width:148px; height:148px; object-fit:contain; border-radius:6px; }}
  .tabs {{ display:flex; flex-wrap:wrap; gap:8px; justify-content:center; margin:22px 0; }}
  .tab {{ padding:7px 14px; border-radius:999px; border:1px solid rgba(212,175,95,0.3); background:#171c26; color:#d9e2ec; cursor:pointer; font-size:13px; }}
  .tab.active {{ background:#e2b857; color:#11151d; font-weight:700; border-color:#e2b857; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:16px; }}
  .pcard {{ background:#151a24; border:1px solid rgba(255,255,255,0.09); border-radius:14px; padding:18px; display:flex; flex-direction:column; justify-content:space-between; }}
  .ptop {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .badge {{ padding:3px 10px; border-radius:999px; background:rgba(56,189,248,0.14); color:#7dd3fc; font-size:12px; }}
  .price {{ font-size:20px; font-weight:700; color:#6ee7b7; }}
  .pcard h3 {{ margin:10px 0 6px; color:#f7df9c; font-size:18px; }}
  .pitch {{ font-size:13.5px; color:#dce3ec; margin:4px 0 8px; }}
  .aud {{ font-size:12px; color:#9aa6b5; margin:0 0 8px; }}
  .deliv {{ margin:6px 0 14px; padding-left:18px; font-size:12.5px; color:#c8d2de; }}
  .pcard button {{ padding:9px 12px; border:none; border-radius:8px; background:#e2b857; color:#11151d; font-weight:700; cursor:pointer; font-size:13px; }}
  .wall {{ margin-top:30px; }}
  .wall h2 {{ color:#f2cf7e; font-size:18px; text-align:center; margin-bottom:14px; }}
  .fgrid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(260px,1fr)); gap:12px; }}
  .fcard {{ background:rgba(110,231,183,0.06); border:1px solid rgba(110,231,183,0.25); border-radius:12px; padding:14px; }}
  .fprod {{ font-weight:700; color:#f7df9c; font-size:13px; }}
  .fchan {{ font-size:11.5px; color:#7dd3fc; margin-left:6px; }}
  .fcard p {{ margin:6px 0 0; font-size:13px; color:#e6efe9; }}
  .empty {{ text-align:center; color:#8b95a5; grid-column:1/-1; }}
  .foot {{ margin-top:28px; text-align:center; font-size:12px; color:#7d8898; }}
</style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div class="badge">万道纪元 · 造物坊认证小店</div>
      <h1>{shop_title}</h1>
      <p>{shop_bio}</p>
      <div class="hero-actions">
        <div class="contact">🤝 {shop_contact}</div>
        {hero_pay_btn}
      </div>
      {hero_qr_html}
    </header>
    <div class="tabs">
      <button class="tab active" onclick="filterCat('all', this)">全部作品</button>
      <button class="tab" onclick="filterCat('guide', this)">🗺 攻略合集</button>
      <button class="tab" onclick="filterCat('template', this)">📋 效率模板</button>
      <button class="tab" onclick="filterCat('tool', this)">⚙ 工具脚本</button>
      <button class="tab" onclick="filterCat('zine', this)">📖 治愈手札</button>
    </div>
    <main class="grid">
      {cards_html}
    </main>
    {feedback_section}
    <footer class="foot">由万道纪元 · 造物坊一键生成 · 零门槛分享热爱与价值</footer>
  </div>
  <script>
    function filterCat(cat, el) {{
      document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
      el.classList.add('active');
      document.querySelectorAll('.pcard').forEach(c => {{
        c.style.display = (cat === 'all' || c.dataset.cat === cat) ? 'flex' : 'none';
      }});
    }}
    function copyMsg(id, text) {{
      if (navigator.clipboard) {{
        navigator.clipboard.writeText(text).then(() => {{
          document.getElementById(id).textContent = '✓ 已复制话术，去私信作者吧！';
        }});
      }} else {{
        alert(text);
      }}
    }}
  </script>
</body>
</html>
"#,
            shop_title = html_escape(shop_title),
            shop_bio = html_escape(shop_bio),
            shop_contact = html_escape(shop_contact),
            hero_pay_btn = hero_pay_btn,
            hero_qr_html = hero_qr_html,
            cards_html = cards_html,
            feedback_section = feedback_section,
        );

        let out_path = out_dir.join("SHOP_HOME.html");
        std::fs::write(&out_path, &html).map_err(|e| format!("写入个人小店主页失败: {e}"))?;
        // Also write index.html + 60-second zero-cost deployment guide for Cloudflare Pages / Netlify Drop / GitHub Pages
        let _ = std::fs::write(out_dir.join("index.html"), &html);
        let deploy_guide = format!(
            "=== 万道纪元 · 个人小店 60 秒免费上线指南 ===\n\n小店名称：{}\n目录位置：{}\n\n【方式一：最简单（无需代码，30秒免费获得 HTTPS 网址）】\n1. 打开 https://app.netlify.com/drop 或 Cloudflare Pages (Direct Upload)\n2. 直接把整个 creator_shop 文件夹拖进网页\n3. 立刻获得免费永久访问链接，把链接放进小红书/公众号/朋友圈简介即可开始收单！\n\n【方式二：GitHub Pages】\n1. 新建仓库并将 index.html 上传至仓库根目录\n2. Settings -> Pages -> Branch 选择 main 保存即可。\n",
            shop_title,
            out_dir.display()
        );
        let _ = std::fs::write(out_dir.join("DEPLOY_GUIDE.txt"), deploy_guide);
        Ok(out_path)
    }

    /// Exports a public-safe HTML Buyer Echo & Testimonial Wall (`creator_shop/TESTIMONIAL_WALL.html`).
    /// Strictly hides all private RMB revenue amounts; shows only real buyer notes, product titles, and channels.
    pub fn export_testimonial_wall_html(&self, base_dir: &Path) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建回音墙目录失败: {e}"))?;
        let shop_title = if self.shop_name.trim().is_empty() {
            "万道创作者"
        } else {
            self.shop_name.trim()
        };
        let echoes: Vec<&IncomeRecord> = self
            .income_records
            .iter()
            .filter(|r| !r.joy_note.trim().is_empty())
            .collect();
        let cards_html = if echoes.is_empty() {
            "<p class=\"empty\">暂无公开回音。每记录一笔真实成交与买家反馈，这里会自动点亮一条真诚见证！</p>".to_string()
        } else {
            echoes
                .iter()
                .map(|r| {
                    format!(
                        "<article class=\"echo-card\"><p class=\"quote\">“{}”</p><div class=\"meta\"><span>📦 {}</span><span class=\"ch\">{}</span></div></article>",
                        html_escape(r.joy_note.trim()),
                        html_escape(r.product_title.trim()),
                        html_escape(r.channel.trim()),
                    )
                })
                .collect::<Vec<_>>()
                .join("\n      ")
        };
        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{shop_title} · 真实买家回音墙</title>
<style>
  :root {{ --bg:#0c0f16; --card:#151b26; --gold:#e8c470; --jade:#5cd1a4; --text:#f0f3f9; --muted:#9aa8be; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:32px 20px 56px; background:radial-gradient(circle at top,#221d18 0%,var(--bg) 68%);
          color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
  .wrap {{ max-width:900px; margin:0 auto; }}
  header {{ text-align:center; margin-bottom:28px; }}
  .badge {{ display:inline-block; padding:4px 14px; border-radius:999px; font-size:12px;
            background:rgba(232,196,112,0.14); color:var(--gold); border:1px solid rgba(232,196,112,0.35); }}
  h1 {{ margin:12px 0 8px; font-size:30px; color:var(--gold); }}
  .sub {{ color:var(--muted); font-size:14px; margin:0; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:14px; margin-top:24px; }}
  .echo-card {{ background:var(--card); border:1px solid rgba(92,209,164,0.28); border-radius:14px; padding:18px;
                display:flex; flex-direction:column; justify-content:space-between; gap:12px; }}
  .quote {{ margin:0; font-size:14.5px; line-height:1.7; color:#edf5f2; }}
  .meta {{ display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:12px; color:var(--muted); flex-wrap:wrap; }}
  .ch {{ padding:2px 8px; border-radius:999px; background:rgba(92,209,164,0.12); color:var(--jade); }}
  .empty {{ text-align:center; color:var(--muted); grid-column:1/-1; padding:24px 0; }}
  footer {{ margin-top:36px; text-align:center; font-size:12px; color:var(--muted); }}
  a {{ color:var(--gold); text-decoration:none; margin:0 6px; }}
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <span class="badge">🌟 真诚创作 · 零刷单 · 真实见证</span>
      <h1>{shop_title} · 真实买家回音墙</h1>
      <p class="sub">累计收录 {count} 条真实回音（严格隐藏所有私密成交金额，只留真诚口碑）</p>
    </header>
    <main class="grid">
      {cards_html}
    </main>
    <footer>
      <a href="index.html">🏮 前往作品小店</a> ｜ <a href="PORTAL.html">🌌 返回个人数字门户</a>
    </footer>
  </div>
</body>
</html>"#,
            shop_title = html_escape(shop_title),
            count = echoes.len(),
            cards_html = cards_html,
        );
        let out_path = out_dir.join("TESTIMONIAL_WALL.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入回音墙失败: {e}"))?;
        Ok(out_path)
    }

    /// Exports a public-safe Creator Services & Collaboration Rate Card (`creator_shop/SERVICES_CARD.html`)
    /// with 1-click copy for business/collaboration intro. Strictly hides private RMB revenue totals.
    pub fn export_services_card_html(&self, base_dir: &Path) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建合作价目单目录失败: {e}"))?;
        let shop_title = if self.shop_name.trim().is_empty() {
            "万道创作者"
        } else {
            self.shop_name.trim()
        };
        let shop_bio = if self.shop_bio.trim().is_empty() {
            "专注实用攻略、效率工具与真诚内容创作，欢迎轻量化合作与交流。"
        } else {
            self.shop_bio.trim()
        };
        let shop_contact = if self.shop_contact.trim().is_empty() {
            "欢迎通过主页或小店私信联系"
        } else {
            self.shop_contact.trim()
        };
        let pay_btn = sanitize_http_url(&self.shop_pay_url)
            .map(|u| {
                format!(
                    "<a class=\"pay-btn\" href=\"{}\" target=\"_blank\" rel=\"noopener noreferrer\">💎 直达支持 / 预约入口</a>",
                    html_escape(&u)
                )
            })
            .unwrap_or_default();

        let pack_preview = if self.packs.is_empty() {
            "精选攻略、模板或效率工具包（持续上新中）".to_string()
        } else {
            self.packs
                .iter()
                .take(3)
                .map(|p| format!("《{}》(¥{:.1})", p.title, p.price_rmb))
                .collect::<Vec<_>>()
                .join(" / ")
        };
        let intro_copy = format!(
            "你好，我是「{}」！\n{}\n目前可提供的合作与支持：\n1. 数字作品自取：{}\n2. 30 分钟真诚 1v1 答疑/方案梳理\n3. 轻量效率脚本、模板或专题内容定制\n🤝 联系我：{}",
            shop_title, shop_bio, pack_preview, shop_contact
        );
        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{shop_title} · 创作者合作与服务价目单</title>
<style>
  :root {{ --bg:#0c1018; --card:#151c29; --gold:#e8c470; --jade:#5cd1a4; --text:#f0f3f9; --muted:#9aa8be; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:32px 20px 56px; background:radial-gradient(circle at top,#211f1a 0%,var(--bg) 68%);
          color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
  .wrap {{ max-width:860px; margin:0 auto; }}
  header {{ text-align:center; margin-bottom:26px; }}
  .badge {{ display:inline-block; padding:4px 14px; border-radius:999px; font-size:12px;
            background:rgba(232,196,112,0.14); color:var(--gold); border:1px solid rgba(232,196,112,0.35); }}
  h1 {{ margin:12px 0 8px; font-size:30px; color:var(--gold); }}
  .sub {{ max-width:600px; margin:0 auto 14px; color:var(--muted); font-size:14px; line-height:1.7; }}
  .tiers {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:16px; margin:24px 0; }}
  .tier {{ background:var(--card); border:1px solid rgba(232,196,112,0.28); border-radius:16px; padding:22px; }}
  .tier h3 {{ margin:0 0 8px; color:var(--gold); font-size:17px; }}
  .tag {{ display:inline-block; font-size:11.5px; padding:2px 9px; border-radius:999px; margin-bottom:10px;
          background:rgba(92,209,164,0.14); color:var(--jade); }}
  .tier p {{ margin:0; font-size:13.5px; line-height:1.7; color:#dce4f0; }}
  .cta {{ text-align:center; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08);
          border-radius:16px; padding:22px; margin-top:20px; }}
  .pay-btn, button {{ display:inline-block; cursor:pointer; border:none; border-radius:999px; padding:10px 18px;
                      font-weight:700; font-size:13.5px; text-decoration:none; margin:5px; }}
  .pay-btn {{ background:#5cd1a4; color:#0f1714; }}
  button {{ background:linear-gradient(135deg,#e8c470,#cfa042); color:#141923; }}
  .tip {{ display:block; margin-top:8px; font-size:12px; color:var(--jade); min-height:16px; }}
  #svc-copy-src {{ display:none; }}
  footer {{ margin-top:32px; text-align:center; font-size:12px; color:var(--muted); }}
  footer a {{ color:var(--gold); text-decoration:none; margin:0 6px; }}
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <span class="badge">🤝 透明合作 · 零套路 · 交付导向</span>
      <h1>{shop_title} · 合作与服务价目单</h1>
      <p class="sub">{shop_bio}</p>
    </header>
    <section class="tiers">
      <article class="tier">
        <span class="tag">📦 轻量自取</span>
        <h3>现成数字作品包</h3>
        <p>{pack_preview}。拍下即得完整交付文件与说明，适合快速解决具体小痛点。</p>
      </article>
      <article class="tier">
        <span class="tag">☕ 1对1 交流</span>
        <h3>30 分钟真诚答疑 / 梳理</h3>
        <p>针对你的真实场景一起拆解卡点、给出一份可执行行动清单，不贩卖焦虑，聊透为止。</p>
      </article>
      <article class="tier">
        <span class="tag">🛠 专题定制</span>
        <h3>小工具 / 模板 / 内容共创</h3>
        <p>按需定制轻量效率脚本、专属知识库模板或真诚体验图文合作，先对齐目标再开工。</p>
      </article>
    </section>
    <section class="cta">
      <p style="margin:0 0 12px;color:#d7e0ea;">🤝 联系方式：{shop_contact}</p>
      {pay_btn}
      <button onclick="copyIntro()">📋 一键复制商务合作自我介绍</button>
      <span class="tip" id="svc-tip"></span>
      <pre id="svc-copy-src">{intro_copy}</pre>
    </section>
    <footer>
      <a href="index.html">🏮 浏览作品小店</a> ｜ <a href="TESTIMONIAL_WALL.html">🌟 查看真实回音墙</a> ｜ <a href="PORTAL.html">🌌 返回个人门户</a>
    </footer>
  </div>
<script>
function copyIntro() {{
  const text = document.getElementById('svc-copy-src').textContent;
  const tip = document.getElementById('svc-tip');
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => {{ tip.textContent = '已复制合作自我介绍，可直接发给客户或品牌方！'; }});
  }} else {{
    tip.textContent = '请手动复制上方合作介绍';
  }}
}}
</script>
</body>
</html>"#,
            shop_title = html_escape(shop_title),
            shop_bio = html_escape(shop_bio),
            pack_preview = html_escape(&pack_preview),
            shop_contact = html_escape(shop_contact),
            pay_btn = pay_btn,
            intro_copy = html_escape(&intro_copy),
        );
        let out_path = out_dir.join("SERVICES_CARD.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入合作价目单失败: {e}"))?;
        Ok(out_path)
    }

    /// Exports a screenshot-ready positive energy & creator milestone poster card (`JOY_REPORT.html`).
    pub fn export_joy_report_html(
        &self,
        base_dir: &Path,
        sparks_count: usize,
        fused_count: usize,
        serendipity_stamps: u32,
    ) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建喜报目录失败: {e}"))?;
        let (mile_title, mile_desc) = self.milestone_badge();
        let shop_title = if self.shop_name.trim().is_empty() {
            "万道创作者"
        } else {
            self.shop_name.trim()
        };
        let notes_html: String = self
            .income_records
            .iter()
            .take(3)
            .map(|r| {
                format!(
                    "<li><strong>{}</strong>：{}</li>",
                    html_escape(&r.product_title),
                    html_escape(&r.joy_note)
                )
            })
            .collect::<Vec<_>>()
            .join("\n        ");
        let notes_block = if notes_html.is_empty() {
            "<li>每一个灵光闪现、每一杯热茶、每一次真诚分享，都是现实生活变好的开始。</li>".into()
        } else {
            notes_html
        };

        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{shop_title} · 灵感与生财喜报卡</title>
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; display:flex; justify-content:center; align-items:center; min-height:100vh; padding:20px; box-sizing:border-box; }}
  .poster {{ width:100%; max-width:520px; background:radial-gradient(circle at top right,#262018,#141822 65%); border:1.5px solid rgba(226,184,87,0.55); border-radius:20px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.55); }}
  .tag {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12.5px; border:1px solid rgba(226,184,87,0.4); }}
  h1 {{ margin:14px 0 6px; font-size:26px; color:#f7df9c; }}
  .sub {{ margin:0 0 18px; font-size:13.5px; color:#9adbc2; }}
  .stats {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; margin:18px 0; }}
  .st {{ background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); border-radius:12px; padding:14px; }}
  .st .num {{ font-size:24px; font-weight:700; color:#f7df9c; }}
  .st .lbl {{ font-size:12px; color:#a5b1c2; margin-top:2px; }}
  .mile {{ padding:14px; border-radius:12px; background:rgba(110,231,183,0.09); border:1px solid rgba(110,231,183,0.35); margin:16px 0; }}
  .mile strong {{ color:#6ee7b7; font-size:16px; }}
  .mile p {{ margin:6px 0 0; font-size:13px; color:#e5efe9; }}
  .notes {{ margin-top:16px; font-size:13px; color:#dce3ec; padding-left:18px; }}
  .notes li {{ margin:6px 0; }}
  .foot {{ margin-top:20px; text-align:center; font-size:11.5px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="poster">
    <span class="tag">☀ 万道纪元 · 快乐与生财喜报</span>
    <h1>{shop_title}</h1>
    <p class="sub">零限制、顺心意：把热爱酿成作品，把微光变成收益</p>
    <div class="stats">
      <div class="st"><div class="num">{sparks}</div><div class="lbl">⚡ 随手捕获灵光</div></div>
      <div class="st"><div class="num">{fused}</div><div class="lbl">🔮 跨界发酵创意</div></div>
      <div class="st"><div class="num">{packs}</div><div class="lbl">📦 打包数字作品</div></div>
      <div class="st"><div class="num">{stamps}</div><div class="lbl">🎁 点亮奇遇印章</div></div>
    </div>
    <div class="mile">
      <strong>🏆 当前里程碑：{mile_title}</strong>
      <p>{mile_desc}</p>
    </div>
    <ul class="notes">
      {notes_block}
    </ul>
    <div class="foot">万道纪元 · 造物坊生成 · 愿你今天也轻松、富足、有光</div>
  </div>
</body>
</html>
"#,
            shop_title = html_escape(shop_title),
            sparks = sparks_count,
            fused = fused_count,
            packs = self.packs.len(),
            stamps = serendipity_stamps,
            mile_title = html_escape(mile_title),
            mile_desc = html_escape(mile_desc),
            notes_block = notes_block,
        );

        let out_path = out_dir.join("JOY_REPORT.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入喜报卡失败: {e}"))?;
        Ok(out_path)
    }
}

pub struct CreatorRuntime {
    pub state: CreatorState,
    // Pack builder form
    pub title_input: String,
    pub format_input: ProductFormat,
    pub audience_input: String,
    pub price_rmb_input: f64,
    pub price_stones_input: i64,
    pub pitch_input: String,
    pub deliverables_input: String,
    pub body_input: String,
    pub contact_input: String,
    // Income logger form
    pub inc_title_input: String,
    pub inc_channel_input: String,
    pub inc_amount_input: f64,
    pub inc_joy_input: String,
    // Pack shelf search
    pub pack_search_query: String,
    // Toast
    pub toast: String,
    pub toast_err: bool,
}

pub fn build_social_post_copy(
    pack: &DigitalProductPack,
    shop_contact: &str,
    pay_url: &str,
) -> String {
    let price_label = if pack.price_rmb <= 0.0 {
        "免费结缘 / 随喜打赏".to_string()
    } else {
        format!("¥{:.1}", pack.price_rmb)
    };
    let contact = if !pack.contact_or_pay_note.trim().is_empty() {
        pack.contact_or_pay_note.trim()
    } else if !shop_contact.trim().is_empty() {
        shop_contact.trim()
    } else {
        "私信获取完整交付包"
    };
    let pay_line = sanitize_http_url(pay_url)
        .map(|u| format!("\n🔗 直达链接：{}", u))
        .unwrap_or_default();
    format!(
        "✨ 终于把《{}》整理好啦！\n\n💡 为什么做这份小作品：\n{}\n\n🎯 最适合：{}\n📦 你将拿到：\n{}\n\n🏷 建议支持价：{}（诚意分享，零套路）\n🤝 获取方式：{}{}\n\n#灵感变现 #数字作品 #效率生活 #真诚分享",
        pack.title,
        pack.pitch,
        pack.audience,
        pack.deliverables,
        price_label,
        contact,
        pay_line
    )
}

/// Builds a 4-channel authentic, zero-hype Markdown Launch Kit (小红书 / 朋友圈 / 知乎·B站 / 闲鱼·爱发电)
/// so creators can publish and monetize their digital product without writing spammy ads.
pub fn build_multi_platform_launch_kit(
    pack: &DigitalProductPack,
    shop_contact: &str,
    pay_url: &str,
) -> String {
    let price_label = if pack.price_rmb <= 0.0 {
        "免费结缘 / 随喜打赏".to_string()
    } else {
        format!("¥{:.1}", pack.price_rmb)
    };
    let contact = if !pack.contact_or_pay_note.trim().is_empty() {
        pack.contact_or_pay_note.trim()
    } else if !shop_contact.trim().is_empty() {
        shop_contact.trim()
    } else {
        "私信获取完整交付包"
    };
    let pay_line = sanitize_http_url(pay_url)
        .map(|u| format!("\n- 直达链接：{u}"))
        .unwrap_or_default();
    let short_pitch = pack.pitch.trim();
    format!(
        "# 📣 全平台真诚发售宣发包 · 《{title}》\n\n\
> 零套路、不制造焦虑，讲清「帮人省了什么麻烦」就是最好的转化。\n\n\
## ① 小红书图文笔记版\n\
**封面主标题**：花了一个周末整理的《{title}》，直接拿去用！\n\
**封面副标题**：适合{audience} · 亲测省时省心\n\n\
**正文**：\n\
一直想找一份真正顺手、不废话的方案，索性自己把实战经验整理成了《{title}》✨\n\n\
💡 **核心亮点**：\n{pitch}\n\n\
📦 **里面包含**：\n{deliverables}\n\n\
🏷 **随喜/支持价**：{price}（一杯奶茶钱，换来省心好几天）\n\
🤝 **怎么拿**：{contact}{pay_line}\n\n\
💬 评论区告诉我你目前最卡壳的一步，我顺手帮你看～\n\
#数字作品 #效率工具 #真诚分享 #副业灵感\n\n\
## ② 微信朋友圈 / 同好社群版（自然聊天风）\n\
最近顺手把平时积累的经验打包成了《{title}》，主要是为了帮「{audience}」少走弯路。\n\
一句话介绍：{pitch}\n\
定价 {price}，感兴趣的朋友直接戳我或看简介链接就行，随时欢迎提建议！{pay_line}\n\n\
## ③ 知乎 / B站简介 / 公众号干货引流版\n\
如果你也是「{audience}」，建议先从这 3 件事入手：\n\
1. 先跑通最小闭环，不要一上来追求完美；\n\
2. 把高频重复步骤沉淀成固定模板或清单；\n\
3. 每次实践后记下 1 条真实踩坑点，持续迭代。\n\n\
我把完整的实操清单与成品文件打包成了《{title}》（含：{deliverables_inline}），有需要可以直接自取（{price}）：{contact}{pay_line}\n\n\
## ④ 闲鱼 / 爱发电 / 轻商品详情页版\n\
- **商品名称**：【原创数字交付】{title}\n\
- **适用人群**：{audience}\n\
- **交付清单**：\n{deliverables}\n\
- **支持价格**：{price}\n\
- **交付与售后**：拍下后按「{contact}」获取完整包，支持合理使用疑问答疑，零套路、不夸大。{pay_line}\n",
        title = pack.title,
        audience = pack.audience,
        pitch = short_pitch,
        deliverables = pack.deliverables,
        deliverables_inline = pack.deliverables.replace('\n', " / "),
        price = price_label,
        contact = contact,
        pay_line = pay_line,
    )
}

/// Exports the 4-channel Markdown Launch Kit to `creator_shop/LAUNCH_KIT_<id>.md`.
pub fn export_launch_kit_md(
    pack: &DigitalProductPack,
    shop_contact: &str,
    pay_url: &str,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建宣发包目录失败: {e}"))?;
    let safe_id: String = pack
        .id
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_' || *c == '-')
        .collect();
    let fname = if safe_id.is_empty() {
        "LAUNCH_KIT.md".to_string()
    } else {
        format!("LAUNCH_KIT_{safe_id}.md")
    };
    let content = build_multi_platform_launch_kit(pack, shop_contact, pay_url);
    let out_path = out_dir.join(fname);
    std::fs::write(&out_path, &content).map_err(|e| format!("写入宣发包失败: {e}"))?;
    Ok(out_path)
}

impl CreatorRuntime {
    pub fn apply_starter_template(&mut self, fmt: ProductFormat) {
        self.format_input = fmt;
        match fmt {
            ProductFormat::GuidePack => {
                self.title_input = "周末不挤人 · 6 条宝藏慢走与美食路线图鉴".into();
                self.audience_input = "想在周末放松充电、不想去网红景点排队的同城朋友".into();
                self.price_rmb_input = 14.9;
                self.price_stones_input = 25;
                self.pitch_input = "亲测 6 条步行舒适的小巷路线，附带人均 30 元的本地口碑小店与避坑时间点。".into();
                self.deliverables_input = "1. 6 条完整步行时间线\n2. 本地小店必点菜单\n3. 避开人流与停车贴士".into();
                self.body_input = "### 路线一：老街梧桐与糖水铺半日游\n- 14:30 地铁口出发，避开正午暴晒\n- 15:10 巷口手作绿豆沙（建议少糖）\n- 16:40 江边落日机位与回程路线".into();
            }
            ProductFormat::TemplateKit => {
                self.title_input = "零内耗 · 15 分钟极简周复盘与副业推进清单".into();
                self.audience_input = "想法很多但总拖延、希望每周稳步产出一点成果的创作者".into();
                self.price_rmb_input = 19.9;
                self.price_stones_input = 30;
                self.pitch_input = "把复杂目标拆成 3 个 15 分钟小动作，每周日轻松复盘不焦虑。".into();
                self.deliverables_input = "1. 极简周复盘 Markdown 模板\n2. 灵感变现筛选 5 问表\n3. 30 天轻打卡记录卡".into();
                self.body_input = "### 本周 3 问（不批判，只看进步）\n1. 本周哪件小事让我觉得开心或有成就感？\n2. 我帮别人解决了什么具体小麻烦？\n3. 下周最顺手、15 分钟就能动手的 1 个小作品是什么？".into();
            }
            ProductFormat::CodeTool => {
                self.title_input = "创作者效率小脚本 · 素材自动归类与命名工具包".into();
                self.audience_input = "经常整理截图、音频、视频素材的自媒体与独立开发者".into();
                self.price_rmb_input = 29.9;
                self.price_stones_input = 45;
                self.pitch_input = "双击运行，3 秒把乱糟糟的桌面素材按日期与类型自动归档，每天省下 20 分钟。".into();
                self.deliverables_input = "1. 开箱即用脚本源码\n2. 3 分钟小白图文配置指南\n3. 常见报错自查清单".into();
                self.body_input = "### 使用步骤\n1. 将待整理文件夹拖入脚本目录\n2. 运行整理命令（默认先预览不删除原文件）\n3. 按需自定义分类规则与命名格式".into();
            }
            ProductFormat::StoryZine => {
                self.title_input = "四季舒心饮 · 7 款 5 分钟搞定的家常养生甜茶手札".into();
                self.audience_input = "加班熬夜后想喝口温和热饮、又怕麻烦的打工人与养生新手".into();
                self.price_rmb_input = 16.8;
                self.price_stones_input = 25;
                self.pitch_input = "超市就能买齐的 7 款温和食疗茶方，不苦口、5 分钟冲泡，换季喝着特别舒服。".into();
                self.deliverables_input = "1. 7 款应季甜茶精准配比卡\n2. 超市平价食材采购清单\n3. 体质微调小贴士".into();
                self.body_input = "### 第一款：陈皮红枣暖胃茶\n- 配料：3 年陈皮 1 小瓣 + 去核红枣 3 颗 + 温热水 400ml\n- 冲泡：焖泡 5 分钟，饭后饮用清香解腻。".into();
            }
        }
        self.set_ok(format!("已填入「{}」实战起步模板，按你的真实经验微调即可导出！", fmt.label()));
    }

    pub fn new() -> Self {
        Self {
            state: CreatorState::load(),
            title_input: String::new(),
            format_input: ProductFormat::TemplateKit,
            audience_input: "想省时省心、直接上手的同道中人".into(),
            price_rmb_input: 19.9,
            price_stones_input: 35,
            pitch_input: String::new(),
            deliverables_input: "1. 开箱即用核心清单 / 模板\n2. 真实踩坑避雷笔记\n3. 10 分钟上手指引"
                .into(),
            body_input: String::new(),
            contact_input: "私信小红书 / 小报童主页 / 微信同号获取完整交付包".into(),
            inc_title_input: String::new(),
            inc_channel_input: "小红书 / 小报童".into(),
            inc_amount_input: 19.9,
            inc_joy_input: String::new(),
            pack_search_query: String::new(),
            toast: String::new(),
            toast_err: false,
        }
    }

    pub fn prefill_from_idea(&mut self, idea: &FusedIdea) {
        self.title_input = idea.title.clone();
        self.format_input = if idea.twist_card.contains("工具") {
            ProductFormat::CodeTool
        } else if idea.twist_card.contains("故事") || idea.twist_card.contains("暖心") {
            ProductFormat::StoryZine
        } else {
            ProductFormat::TemplateKit
        };
        self.pitch_input = format!("{}｜{}", idea.spark_summary, idea.value_path);
        self.body_input = format!(
            "### 核心灵感来源\n- 原料 A：{}\n- 原料 B：{}\n- 变现视角：{}\n\n### 实操与交付内容\n{}\n\n### 创作者正能量寄语\n{}",
            idea.ingredient_a,
            idea.ingredient_b,
            idea.twist_card,
            idea.value_path,
            idea.positive_note
        );
        self.inc_title_input = idea.title.clone();
        self.set_ok(format!(
            "已从天机灵感炉载入「{}」，微调后即可一键打包导出！",
            idea.title
        ));
    }

    pub fn prefill_from_draft(&mut self, title: &str, pitch: &str, body: &str) {
        self.title_input = title.to_string();
        self.format_input = if title.contains("工具") || body.contains("工具") {
            ProductFormat::CodeTool
        } else if title.contains("故事") || body.contains("故事") {
            ProductFormat::StoryZine
        } else {
            ProductFormat::TemplateKit
        };
        self.pitch_input = pitch.to_string();
        self.body_input = body.to_string();
        self.inc_title_input = title.to_string();
        self.set_ok(format!(
            "已从万象玄学盘载入「{}」，微调后即可一键打包导出！",
            title
        ));
    }

    fn set_ok(&mut self, msg: String) {
        self.toast = msg;
        self.toast_err = false;
    }

    fn set_err(&mut self, msg: String) {
        self.toast = msg;
        self.toast_err = true;
    }
}

pub struct CreatorOutcome {
    pub celebrate: bool,
    pub ask_llm_prompt: Option<String>,
}

pub fn render_creator_tab(
    ui: &mut egui::Ui,
    rt: &mut CreatorRuntime,
    market: &mut MarketState,
    adventure_posts: &[AdventurePost],
    sparks_count: usize,
    fused_count: usize,
    serendipity_stamps: u32,
) -> CreatorOutcome {
    let mut out = CreatorOutcome {
        celebrate: false,
        ask_llm_prompt: None,
    };
    let total_rmb = rt.state.total_rmb();
    let (mile_title, mile_desc) = rt.state.milestone_badge();

    // Header Banner & Honest Creator Revenue KPIs
    theme::xianxia_card(ui, GOLD, |ui| {
        ui.horizontal(|ui| {
            theme::draw_cinnabar_seal(ui, "造", 34.0);
            ui.vertical(|ui| {
                ui.label(theme::kai_text(
                    "造物坊 · 可售数字作品包与创作者收益看板",
                    20.0,
                    GOLD_BRIGHT,
                ));
                ui.label(
                    RichText::new(
                        "把灵感和经验一键打包成可交付的 Markdown 正文 + 商品卖点文案，支持同步上架坊市并诚实记录你的每一笔真实收益与好评。",
                    )
                    .size(11.5)
                    .color(TEXT_PARCHMENT),
                );
            });
        });
        ui.add_space(8.0);
        ui.horizontal_wrapped(|ui| {
            theme::pill(
                ui,
                &format!("📦 已打包作品 {} 件", rt.state.packs.len()),
                AZURE_SOFT,
                AZURE,
            );
            theme::pill(
                ui,
                &format!("💰 现实累计实收 ¥{:.2}", total_rmb),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
            theme::pill(
                ui,
                &format!("🧾 真实成交 {} 笔", rt.state.income_records.len()),
                JADE_SOFT,
                JADE,
            );
            theme::pill(ui, &format!("🏆 {}", mile_title), CRIMSON_SOFT, GOLD);
        });
        ui.add_space(4.0);
        ui.label(RichText::new(mile_desc).size(11.5).color(JADE));
        ui.add_space(6.0);
        let launch_wins = crate::metaphysics::deduce_quick_launch_windows(market);
        let render_win = |ui: &mut egui::Ui, w: &crate::metaphysics::LaunchWindowHint, rt: &mut CreatorRuntime| {
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::symmetric(8.0, 6.0))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(
                            ui,
                            &format!("⏰ 今日吉时 · {}", w.window_label),
                            GOLD_SOFT,
                            GOLD_BRIGHT,
                        );
                        theme::pill(ui, &w.gate_badge, AZURE_SOFT, AZURE);
                        if ui.small_button("📋 复制开篇钩子").clicked() {
                            ui.ctx().copy_text(w.hook_opener.clone());
                            rt.set_ok(format!(
                                "📋 已复制「{}」吉时发布开篇钩子！",
                                w.window_label
                            ));
                        }
                    });
                    ui.label(
                        RichText::new(&w.hook_opener)
                            .size(11.2)
                            .color(TEXT_PARCHMENT),
                    );
                });
        };
        if launch_wins.len() >= 2 {
            crate::responsive_two_cols!(ui, 680.0, |ui| {
                render_win(ui, &launch_wins[0], rt);
            }, |ui| {
                render_win(ui, &launch_wins[1], rt);
            });
        } else {
            for w in &launch_wins {
                render_win(ui, w, rt);
            }
        }
        ui.add_space(4.0);
        let bonus = crate::metaphysics::deduce_quick_creator_bonus_hint(market);
        egui::Frame::none()
            .fill(BG_CARD_ALT)
            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
            .rounding(Rounding::same(8.0))
            .inner_margin(egui::Margin::symmetric(8.0, 5.0))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    theme::pill(ui, bonus.price_nudge, GOLD_SOFT, GOLD_BRIGHT);
                    ui.label(
                        RichText::new(&bonus.buyer_note)
                            .size(11.3)
                            .color(TEXT_PARCHMENT),
                    );
                    if ui.small_button("📋 复制赠品彩蛋文案").clicked() {
                        ui.ctx().copy_text(bonus.buyer_note.clone());
                        rt.set_ok(format!("🎁 已复制「{}」赠品彩蛋文案！", bonus.bonus_title));
                    }
                });
            });
        ui.add_space(6.0);
        // Personal Storefront & Joy Poster Toolbar
        let shop_avail = ui.available_width();
        ui.horizontal_wrapped(|ui| {
            ui.label(RichText::new("小店名：").size(11.5).color(TEXT_MUTED));
            let r1 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_name)
                    .hint_text("如：青云手札铺")
                    .desired_width((shop_avail * 0.18).clamp(120.0, 190.0)),
            );
            ui.label(RichText::new("简介：").size(11.5).color(TEXT_MUTED));
            let r2 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_bio)
                    .hint_text("一句话介绍你能帮同好解决什么")
                    .desired_width((shop_avail * 0.28).clamp(160.0, 280.0)),
            );
            ui.label(RichText::new("联系/收款：").size(11.5).color(TEXT_MUTED));
            let r3 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_contact)
                    .hint_text("微信 / 小红书 / 邮箱")
                    .desired_width((shop_avail * 0.24).clamp(150.0, 250.0)),
            );
            if r1.lost_focus() || r2.lost_focus() || r3.lost_focus() {
                rt.state.save();
            }
            if ui.small_button("📋 复制小店名片").clicked() {
                let name = if rt.state.shop_name.trim().is_empty() {
                    "我的万道创作者小店"
                } else {
                    rt.state.shop_name.trim()
                };
                let mut md = format!("# 🏮 {name}\n\n");
                if !rt.state.shop_bio.trim().is_empty() {
                    md.push_str(&format!("{}\n\n", rt.state.shop_bio.trim()));
                }
                if !rt.state.shop_contact.trim().is_empty() {
                    md.push_str(&format!("- 联系/收款：{}\n", rt.state.shop_contact.trim()));
                }
                if !rt.state.shop_pay_url.trim().is_empty() {
                    md.push_str(&format!("- 直达链接：{}\n", rt.state.shop_pay_url.trim()));
                }
                ui.ctx().copy_text(md);
                rt.set_ok(format!("已复制「{name}」小店名片（Markdown）！"));
            }
        });
        ui.add_space(3.0);
        ui.horizontal_wrapped(|ui| {
            let link_w = (shop_avail * 0.32).clamp(180.0, 320.0);
            ui.label(RichText::new("直达下单/打赏链接：").size(11.5).color(TEXT_MUTED));
            let r4 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_pay_url)
                    .hint_text("https://afdian.com/... 或小报童/闲鱼/Gumroad 链接")
                    .desired_width(link_w),
            );
            ui.label(RichText::new("收款/联系二维码图片：").size(11.5).color(TEXT_MUTED));
            let r5 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_qr_image_path)
                    .hint_text("可选本地 .png/.jpg 路径，导出时自动打包嵌入小店与落地页")
                    .desired_width(link_w),
            );
            if r4.lost_focus() || r5.lost_focus() {
                rt.state.save();
            }
        });
        ui.add_space(4.0);
        ui.horizontal_wrapped(|ui| {
            if ui.button("🏮 生成并预览个人小店聚合页 (SHOP_HOME.html)").clicked() {
                rt.state.save();
                let base = CreatorState::storage_dir();
                match rt.state.export_shop_home_html(&base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "个人小店主页已生成并在浏览器打开：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if ui.button("🎉 生成快乐与生财喜报卡 (JOY_REPORT.html)").clicked() {
                rt.state.save();
                let base = CreatorState::storage_dir();
                match rt.state.export_joy_report_html(
                    &base,
                    sparks_count,
                    fused_count,
                    serendipity_stamps,
                ) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "正能量喜报卡已生成并在浏览器打开：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if ui.button("📂 打开小店部署目录（拖进免费托管即上线）").clicked() {
                let shop_dir = CreatorState::storage_dir().join("creator_shop");
                let _ = std::fs::create_dir_all(&shop_dir);
                open_path_in_os(&shop_dir.display().to_string());
                rt.set_ok("已打开 creator_shop 部署目录（内含 index.html 与 60 秒免费上线指南）！".into());
            }
            if ui.button("🌟 导出真实回音墙 (TESTIMONIAL_WALL.html)").clicked() {
                let base = CreatorState::storage_dir();
                match rt.state.export_testimonial_wall_html(&base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "真实买家回音墙已生成并在浏览器打开（门户将自动收录）：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if ui.button("🤝 导出合作价目单 (SERVICES_CARD.html)").clicked() {
                let base = CreatorState::storage_dir();
                match rt.state.export_services_card_html(&base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "创作者合作与服务价目单已生成并在浏览器打开（门户将自动收录）：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
        });

        if !rt.toast.is_empty() {
            ui.add_space(6.0);
            let (bg, fg) = if rt.toast_err {
                (CRIMSON_SOFT, CRIMSON)
            } else {
                (JADE_SOFT, JADE)
            };
            theme::pill(ui, &rt.toast, bg, fg);
        }
    });

    ui.add_space(10.0);

    // Row 1: Pack Builder (Left) + Real Income Logger & Positive Feedback Wall (Right)
    crate::responsive_two_cols!(ui, 760.0, |ui| {
        theme::xianxia_card(ui, JADE, |ui| {
            ui.label(
                RichText::new("🛠 打包可售数字作品包（生成可交付文件 + 卖点文案）")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                if !market.vault.is_empty() && ui.small_button("📚 从藏经阁载入").clicked()
                {
                    let v = &market.vault[0];
                    rt.title_input = format!("{} · 实战分享包", v.title);
                    rt.pitch_input = v.summary.clone();
                    rt.body_input = format!(
                        "### 核心沉淀\n{}\n\n### 参考索引\n{}",
                        v.summary, v.resource_ref
                    );
                    rt.set_ok(format!("已从藏经阁载入「{}」", v.title));
                }
                if !adventure_posts.is_empty() && ui.small_button("🗺 从历练攻略载入").clicked()
                {
                    let g = &adventure_posts[0];
                    rt.title_input = format!("{} · 完整游玩手札", g.title);
                    rt.format_input = ProductFormat::GuidePack;
                    rt.pitch_input = format!("{}｜真实踩点路线与避坑实操", g.location);
                    rt.body_input = format!(
                        "### 地点：{}\n\n#### 亮点推荐\n{}\n\n#### 避坑贴士\n{}",
                        g.location, g.highlights, g.pitfall_tips
                    );
                    rt.set_ok(format!("已从历练攻略茶馆载入「{}」", g.title));
                }
                for fmt in ProductFormat::all() {
                    ui.selectable_value(&mut rt.format_input, fmt, fmt.label());
                }
                if ui.small_button("✨ 一键填入实战模板").clicked() {
                    let fmt = rt.format_input;
                    rt.apply_starter_template(fmt);
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("作品名称：");
                let w = (ui.available_width() - 76.0).clamp(160.0, 460.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.title_input)
                        .hint_text("如：药食同源 7 日舒心茶饮手札 / 本地 AI 剪辑提效脚本包")
                        .desired_width(w),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("适合人群：");
                let w = (ui.available_width() - 76.0).clamp(160.0, 460.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.audience_input)
                        .desired_width(w),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("现实定价 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.price_rmb_input)
                        .speed(1.0)
                        .range(0.0..=9999.0)
                        .fixed_decimals(1),
                );
                ui.add_space(8.0);
                ui.label("坊市灵石价：");
                ui.add(egui::DragValue::new(&mut rt.price_stones_input).range(0..=5000));
            });
            ui.label(RichText::new("一句话卖点（用来发小红书/坊市摊位）：").size(11.5).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::singleline(&mut rt.pitch_input)
                    .hint_text("它能帮对方省什么时间、避什么坑或获得什么快乐？")
                    .desired_width(f32::INFINITY),
            );
            ui.label(RichText::new("买家将获得（交付清单）：").size(11.5).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::multiline(&mut rt.deliverables_input)
                    .desired_rows(2)
                    .desired_width(f32::INFINITY),
            );
            ui.label(RichText::new("核心正文 / 模板 / 攻略内容：").size(11.5).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::multiline(&mut rt.body_input)
                    .desired_rows(3)
                    .hint_text("写下干货步骤、食谱配方、代码用法或避坑清单...")
                    .desired_width(f32::INFINITY),
            );
            let mut submit_pack = false;
            ui.horizontal_wrapped(|ui| {
                ui.label("收款/联系说明：");
                let w = (ui.available_width() - 108.0).clamp(160.0, 460.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut rt.contact_input)
                        .hint_text("如：小报童链接 / 小红书私信 / 爱发电主页（回车生成）")
                        .desired_width(w),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    submit_pack = true;
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if theme::gold_button(ui, "📦 生成并导出 (MD + 文案 + 网页落地页)").clicked()
                    || submit_pack
                {
                    match rt.state.create_pack(
                        &rt.title_input,
                        rt.format_input,
                        &rt.audience_input,
                        rt.price_rmb_input,
                        rt.price_stones_input,
                        &rt.pitch_input,
                        &rt.deliverables_input,
                        &rt.body_input,
                        &rt.contact_input,
                    ) {
                        Ok(pack) => {
                            let base = CreatorState::storage_dir();
                            match rt.state.export_pack_to_dir(&pack.id, &base) {
                                Ok(dir) => {
                                    rt.inc_title_input = pack.title.clone();
                                    rt.title_input.clear();
                                    rt.pitch_input.clear();
                                    rt.body_input.clear();
                                    rt.set_ok(format!(
                                        "作品包「{}」已生成并导出 MD + 文案 + HTML落地页至 {}",
                                        pack.title,
                                        dir.display()
                                    ));
                                    out.celebrate = true;
                                }
                                Err(e) => rt.set_err(e),
                            }
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.button("🧠 唤本地AI润色卖点与定价").clicked() {
                    let t = if rt.title_input.trim().is_empty() {
                        "我的原创轻量数字作品包"
                    } else {
                        rt.title_input.trim()
                    };
                    out.ask_llm_prompt = Some(format!(
                        "请帮我把下面这个数字作品包打磨得更真诚吸引人（给出 3 条不油腻的小红书/朋友圈卖点标题、合理定价梯度建议，以及买家最关心的 3 个交付亮点）：\n作品：{}\n适合人群：{}\n当前卖点：{}\n交付清单：{}",
                        t, rt.audience_input, rt.pitch_input, rt.deliverables_input
                    ));
                    rt.set_ok("已唤醒本地大模型帮你润色卖点与定价...".into());
                }
            });
        });
    }, |ui| {
        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.label(
                RichText::new("💰 创作者真实收益与正能量回音壁")
                    .size(14.5)
                    .color(VIOLET)
                    .strong(),
            );
            ui.label(
                RichText::new(
                    "绝不伪造虚拟销量：你在现实平台或同好私域每成交一单，都可在此记一笔，顺便留住买家的夸赞与好心情。",
                )
                .size(11.5)
                .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("成交作品：");
                let w = (ui.available_width() - 76.0).clamp(160.0, 420.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_title_input)
                        .hint_text("如：7 日舒心茶饮手札")
                        .desired_width(w),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("渠道：");
                let cw = (ui.available_width() * 0.35).clamp(110.0, 200.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_channel_input)
                        .desired_width(cw),
                );
                ui.label("实收 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.inc_amount_input)
                        .speed(1.0)
                        .range(0.1..=99999.0)
                        .fixed_decimals(2),
                );
            });
            let mut submit_income = false;
            ui.horizontal_wrapped(|ui| {
                ui.label("买家好评/正能量：");
                let jw = (ui.available_width() - 124.0).clamp(160.0, 460.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_joy_input)
                        .hint_text("如：对方说照着做省了两小时，特别开心！（回车记录）")
                        .desired_width(jw),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    submit_income = true;
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                if ui.button("✨ 记一笔真实收益与好评").clicked() || submit_income {
                    match rt.state.record_income(
                        &rt.inc_title_input,
                        &rt.inc_channel_input,
                        rt.inc_amount_input,
                        &rt.inc_joy_input,
                    ) {
                        Ok(rec) => {
                            rt.inc_joy_input.clear();
                            rt.set_ok(format!(
                                "已记录「{}」真实实收 ¥{:.2}！继续稳步生财！",
                                rec.product_title, rec.amount_rmb
                            ));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.small_button("📊 导出收益账本 (CSV/Excel)").clicked() {
                    let base = CreatorState::storage_dir();
                    match rt.state.export_income_csv(&base) {
                        Ok(path) => {
                            open_path_in_os(&path.display().to_string());
                            rt.set_ok(format!(
                                "已导出 UTF-8 Excel 兼容收益账本：{}",
                                path.display()
                            ));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
            ui.add_space(8.0);
            if rt.state.income_records.is_empty() {
                ui.label(
                    RichText::new("尚未记录现实成交——先打包一个 9.9~29.9 元的小作品发给同好试试看吧！")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            } else {
                // Honest per-channel real revenue bar chart
                let breakdown = rt.state.channel_breakdown();
                let max_ch = breakdown
                    .first()
                    .map(|(_, v, _)| *v)
                    .unwrap_or(1.0)
                    .max(0.01);
                if !breakdown.is_empty() {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new("📊 真实收益渠道分布（一眼看出哪条路最顺手）")
                                .size(11.5)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        if ui.small_button("📋 复制收益复盘 (MD)").clicked() {
                            use std::fmt::Write as _;
                            let mut md = String::from("# 造物坊真实收益复盘\n\n## 渠道汇总\n");
                            for (ch, sum, cnt) in &breakdown {
                                let _ = writeln!(md, "- {}：¥{:.2}（{} 笔）", ch, sum, cnt);
                            }
                            md.push_str("\n## 最近入账记录\n");
                            for rec in rt.state.income_records.iter().take(5) {
                                let _ = writeln!(
                                    md,
                                    "- +¥{:.2} · **{}** [{}] — {}",
                                    rec.amount_rmb, rec.product_title, rec.channel, rec.joy_note
                                );
                            }
                            ui.ctx().copy_text(md);
                            rt.set_ok("已复制造物坊收益复盘为 Markdown".into());
                        }
                    });
                    let bar_w = (ui.available_width() * 0.45).clamp(110.0, 220.0);
                    for (ch, sum, cnt) in breakdown.iter().take(4) {
                        let frac = (*sum / max_ch).clamp(0.05, 1.0) as f32;
                        ui.horizontal_wrapped(|ui| {
                            ui.label(
                                RichText::new(format!("{} ({}笔)", ch, cnt))
                                    .size(11.0)
                                    .color(TEXT_PARCHMENT),
                            );
                            ui.add(
                                egui::ProgressBar::new(frac)
                                    .desired_width(bar_w)
                                    .fill(GOLD)
                                    .text(format!("¥{:.1}", sum)),
                            );
                        });
                    }
                    ui.add_space(6.0);
                }
                let mut copied_joy_toast: Option<String> = None;
                for rec in rt.state.income_records.iter().take(5) {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(6.0))
                        .inner_margin(egui::Margin::same(7.0))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                theme::pill(
                                    ui,
                                    &format!("+¥{:.2}", rec.amount_rmb),
                                    GOLD_SOFT,
                                    GOLD_BRIGHT,
                                );
                                ui.label(
                                    RichText::new(&rec.product_title)
                                        .size(12.5)
                                        .color(TEXT_MAIN)
                                        .strong(),
                                );
                                theme::pill(ui, &rec.channel, AZURE_SOFT, AZURE);
                                let joy = rec.joy_note.trim();
                                if !joy.is_empty() && ui.small_button("📋 复制好评").clicked() {
                                    ui.ctx().copy_text(format!(
                                        "「{}」——《{}》真实买家反馈（{}）",
                                        joy, rec.product_title, rec.channel
                                    ));
                                    copied_joy_toast = Some(format!(
                                        "已复制《{}》的买家好评文案，可直接用作晒单素材",
                                        rec.product_title
                                    ));
                                }
                            });
                            if !rec.joy_note.trim().is_empty() {
                                ui.label(
                                    RichText::new(format!("☀ {}", rec.joy_note))
                                        .size(11.5)
                                        .color(TEXT_PARCHMENT),
                                );
                            }
                        });
                    ui.add_space(4.0);
                }
                let total_income_cnt = rt.state.income_records.len();
                if total_income_cnt > 5 {
                    ui.label(
                        RichText::new(format!(
                            "当前展示最近 5 笔入账（累计共 {} 笔）",
                            total_income_cnt
                        ))
                        .size(11.0)
                        .color(TEXT_MUTED),
                    );
                }
                if let Some(msg) = copied_joy_toast {
                    rt.set_ok(msg);
                }
            }
        });
    });

    ui.add_space(10.0);

    // Row 2: My Packaged Digital Products List
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new(format!(
                    "📚 我的可售数字作品架（{} 件 · 支持一键重新导出 / 同步上架坊市）",
                    rt.state.packs.len()
                ))
                .size(14.5)
                .color(AZURE)
                .strong(),
            );
            if rt.state.packs.len() >= 2
                && ui.small_button("🎁 一键合成优惠合集包 (7.5折提客单价)").clicked()
            {
                match rt.state.create_bundle_pack(0.75) {
                    Ok(bundle) => {
                        let base = CreatorState::storage_dir();
                        let _ = rt.state.export_pack_to_dir(&bundle.id, &base);
                        rt.set_ok(format!(
                            "已合成并导出合集包「{}」（¥{:.1}）！快重新导出个人小店上架吧！",
                            bundle.title, bundle.price_rmb
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
        });
        ui.add_space(6.0);
        if rt.state.packs.is_empty() {
            ui.label(
                RichText::new("这里还空着——在上方填写或从 Ctrl+2 天机灵感炉一键送入你的第一个作品包吧。")
                    .size(12.0)
                    .color(TEXT_MUTED),
            );
        } else {
            let mut reexport_pack_id: Option<String> = None;
            let mut toast_ok_pending: Option<String> = None;
            let mut toast_err_pending: Option<String> = None;
            let total_packs = rt.state.packs.len();
            ui.horizontal_wrapped(|ui| {
                let sw = (ui.available_width() * 0.34).clamp(170.0, 300.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.pack_search_query)
                        .desired_width(sw)
                        .hint_text("🔍 搜作品标题 / 卖点 / 形态..."),
                );
                if !rt.pack_search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    rt.pack_search_query.clear();
                }
            });
            let pack_q = rt.pack_search_query.trim().to_lowercase();
            let matched_packs: Vec<_> = rt
                .state
                .packs
                .iter()
                .filter(|p| {
                    pack_q.is_empty()
                        || theme::contains_ignore_case(&p.title, &pack_q)
                        || theme::contains_ignore_case(&p.pitch, &pack_q)
                        || theme::contains_ignore_case(p.format.label(), &pack_q)
                })
                .collect();
            let matched_count = matched_packs.len();
            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!("显示 {} / {} 件作品", matched_count, total_packs),
                    AZURE_SOFT,
                    AZURE,
                );
                if matched_count > 0 && ui.small_button("📋 复制作品目录 (MD)").clicked() {
                    use std::fmt::Write as _;
                    let mut md = format!("# 可售数字作品目录（{} 件）\n\n", matched_count);
                    for p in &matched_packs {
                        let _ = writeln!(
                            md,
                            "- **{}** [{}] — ¥{:.1} / {} 灵石\n  - 卖点：{}",
                            p.title,
                            p.format.label(),
                            p.price_rmb,
                            p.price_stones,
                            p.pitch
                        );
                    }
                    ui.ctx().copy_text(md);
                    toast_ok_pending = Some(format!("已复制 {} 件作品目录为 Markdown", matched_count));
                }
            });
            ui.add_space(4.0);
            if matched_count == 0 {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("当前关键词下暂无匹配作品，可清空搜索词查看全部可售作品。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    if !rt.pack_search_query.is_empty() && ui.small_button("🔄 重置筛选").clicked()
                    {
                        rt.pack_search_query.clear();
                    }
                });
            }
            for pack in matched_packs {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(ui, pack.format.label(), AZURE_SOFT, AZURE);
                            ui.label(
                                RichText::new(&pack.title)
                                    .size(14.0)
                                    .color(GOLD_BRIGHT)
                                    .strong(),
                            );
                            theme::pill(
                                ui,
                                &format!("¥{:.1} / {} 灵石", pack.price_rmb, pack.price_stones),
                                GOLD_SOFT,
                                GOLD,
                            );
                        });
                        ui.label(
                            RichText::new(format!("卖点：{}", pack.pitch))
                                .size(12.0)
                                .color(TEXT_MAIN),
                        );
                        if let Some(dir) = &pack.exported_dir {
                            ui.label(
                                RichText::new(format!("📁 已导出目录：{}", dir))
                                    .size(11.0)
                                    .color(JADE),
                            );
                        }
                        ui.add_space(4.0);
                        ui.horizontal_wrapped(|ui| {
                            if ui.small_button("📤 重新导出全套文件").clicked() {
                                reexport_pack_id = Some(pack.id.clone());
                            }
                            if let Some(dir) = &pack.exported_dir {
                                if ui.small_button("🌐 浏览器预览落地页").clicked() {
                                    let html_path = PathBuf::from(dir).join("LANDING_PAGE.html");
                                    if html_path.exists() {
                                        open_path_in_os(&html_path.display().to_string());
                                        toast_ok_pending = Some(
                                            "已在默认浏览器打开作品展示落地页，可直接截图发小红书或部署上线！".into(),
                                        );
                                    } else {
                                        toast_err_pending = Some(
                                            "尚未找到 LANDING_PAGE.html，请先点击「重新导出全套文件」。".into(),
                                        );
                                    }
                                }
                                if ui.small_button("📂 打开导出目录").clicked() {
                                    open_path_in_os(dir);
                                }
                            }
                            if ui.small_button("📋 复制小红书/朋友圈文案").clicked() {
                                let copy_text = build_social_post_copy(
                                    pack,
                                    &rt.state.shop_contact,
                                    &rt.state.shop_pay_url,
                                );
                                ui.ctx().copy_text(copy_text);
                                toast_ok_pending = Some(format!(
                                    "已复制「{}」的小红书/朋友圈发布文案到剪贴板！",
                                    pack.title
                                ));
                                out.celebrate = true;
                            }
                            if ui.small_button("📣 导出4平台宣发包 (LAUNCH_KIT.md)").clicked() {
                                let base = CreatorState::storage_dir();
                                match export_launch_kit_md(
                                    pack,
                                    &rt.state.shop_contact,
                                    &rt.state.shop_pay_url,
                                    &base,
                                ) {
                                    Ok(path) => {
                                        open_path_in_os(&path.display().to_string());
                                        toast_ok_pending = Some(format!(
                                            "4 平台发售宣发包（小红书/朋友圈/知乎B站/闲鱼爱发电）已生成：{}",
                                            path.display()
                                        ));
                                        out.celebrate = true;
                                    }
                                    Err(e) => toast_err_pending = Some(e),
                                }
                            }
                            if ui.small_button("🏮 收入藏经阁并准备上架坊市").clicked() {
                                let res_ref = pack
                                    .exported_dir
                                    .clone()
                                    .unwrap_or_else(|| format!("creator://{}", pack.id));
                                let sum = format!(
                                    "{}｜定价 ¥{:.1}｜包含：{}",
                                    pack.pitch,
                                    pack.price_rmb,
                                    pack.deliverables.replace('\n', " / ")
                                );
                                if market
                                    .add_vault_item(
                                        &pack.title,
                                        pack.format.asset_category(),
                                        &sum,
                                        &res_ref,
                                        "造物坊原创,可售作品",
                                        "造物坊出品",
                                    )
                                    .is_ok()
                                {
                                    toast_ok_pending = Some(format!(
                                        "已将「{}」收入藏经阁，可在「藏经阁」或「下山市集」直接上架！",
                                        pack.title
                                    ));
                                    out.celebrate = true;
                                }
                            }
                        });
                    });
                ui.add_space(6.0);
            }
            if let Some(pid) = reexport_pack_id {
                let base = CreatorState::storage_dir();
                match rt.state.export_pack_to_dir(&pid, &base) {
                    Ok(dir) => {
                        rt.set_ok(format!("已导出至 {}", dir.display()));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            } else if let Some(ok_msg) = toast_ok_pending {
                rt.set_ok(ok_msg);
            } else if let Some(err_msg) = toast_err_pending {
                rt.set_err(err_msg);
            }
        }
    });

    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn create_and_export_pack_writes_deliverable_and_sales_copy() {
        let mut st = CreatorState::default();
        let pack = st
            .create_pack(
                "药食同源舒心茶饮手札",
                ProductFormat::StoryZine,
                "加班后想喝口热饮放松的上班族",
                19.9,
                30,
                "7 款不苦口的中式养生甜饮，5 分钟就能泡好",
                "1. 7 日配方卡\n2. 食材选购清单",
                "陈皮配红枣温水冲泡，解腻安神。",
                "私信小红书 @青云食客 获取",
            )
            .expect("pack created");
        let tmp = std::env::temp_dir().join(format!("muse_creator_test_{}", now_epoch()));
        let dir = st
            .export_pack_to_dir(&pack.id, &tmp)
            .expect("pack exported");
        assert!(dir.join("DELIVERABLE.md").exists());
        assert!(dir.join("SALES_COPY.md").exists());
        assert!(dir.join("LANDING_PAGE.html").exists());
        assert!(dir.join("pack_manifest.json").exists());
        let sales = std::fs::read_to_string(dir.join("SALES_COPY.md")).unwrap();
        assert!(sales.contains("药食同源舒心茶饮手札"));
        assert!(sales.contains("¥19.90"));
        let html = std::fs::read_to_string(dir.join("LANDING_PAGE.html")).unwrap();
        assert!(html.contains("药食同源舒心茶饮手札"));
        assert!(html.contains("copyShare()"));
        assert!(html.contains("私信小红书 @青云食客 获取"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn record_real_income_updates_totals_and_milestone() {
        let mut st = CreatorState::default();
        assert_eq!(st.total_rmb(), 0.0);
        st.record_income("效率脚本包", "小红书", 29.9, "买家说省了半天活！")
            .expect("first sale");
        assert!((st.total_rmb() - 29.9).abs() < 0.01);
        assert!(st.milestone_badge().0.contains("破冰第一单"));

        st.record_income("定制自动化", "道友私域", 99.0, "开心收款")
            .expect("second sale");
        assert!((st.total_rmb() - 128.9).abs() < 0.01);
        assert!(st.milestone_badge().0.contains("奶茶自由"));
    }

    #[test]
    fn export_shop_home_includes_products_and_hides_private_total_rmb() {
        let mut st = CreatorState::default();
        st.shop_name = "青云自在造物铺".into();
        st.create_pack(
            "周末冷门城市漫步图鉴",
            ProductFormat::GuidePack,
            "喜欢慢节奏逛街的朋友",
            12.8,
            20,
            "6 条不挤人的小巷与糖水店路线",
            "1. 步行路线图\n2. 糖水店清单",
            "从老街口出发...",
            "小红书私信 @青云漫游",
        )
        .expect("pack created");
        st.record_income("周末冷门城市漫步图鉴", "小红书", 777.77, "照着逛太治愈了！")
            .expect("income");

        let tmp = std::env::temp_dir().join(format!("muse_shop_test_{}", now_epoch()));
        let shop_path = st.export_shop_home_html(&tmp).expect("shop exported");
        let html = std::fs::read_to_string(&shop_path).unwrap();
        assert!(html.contains("青云自在造物铺"));
        assert!(html.contains("周末冷门城市漫步图鉴"));
        assert!(html.contains("照着逛太治愈了！"));
        assert!(!html.contains("777.77"));
        assert!(tmp.join("creator_shop").join("index.html").exists());
        assert!(tmp.join("creator_shop").join("DEPLOY_GUIDE.txt").exists());

        let joy_path = st
            .export_joy_report_html(&tmp, 18, 6, 4)
            .expect("joy exported");
        let joy_html = std::fs::read_to_string(&joy_path).unwrap();
        assert!(joy_html.contains("奶茶自由"));
        assert!(joy_html.contains("照着逛太治愈了！"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn storefront_and_landing_page_embed_safe_pay_url_and_qr_image() {
        let tmp = std::env::temp_dir().join(format!("muse_qr_pay_test_{}", now_epoch()));
        let _ = std::fs::create_dir_all(&tmp);
        let qr_src = tmp.join("my_wechat_qr.png");
        // Write minimal valid PNG header bytes for copy test
        std::fs::write(&qr_src, b"\x89PNG\r\n\x1a\nfakeqr").expect("qr written");

        let mut st = CreatorState::default();
        st.shop_pay_url = "https://afdian.com/a/muse_creator".into();
        st.shop_qr_image_path = qr_src.display().to_string();
        let pack = st
            .create_pack(
                "AI 极简效率脚本包",
                ProductFormat::CodeTool,
                "想省时间的创作者",
                29.9,
                40,
                "一键自动整理素材",
                "1. 脚本源码\n2. 使用说明",
                "双击即可运行",
                "微信直联",
            )
            .expect("pack created");

        let pack_dir = st.export_pack_to_dir(&pack.id, &tmp).expect("pack exported");
        assert!(pack_dir.join("creator_qr.png").exists());
        let landing_html = std::fs::read_to_string(pack_dir.join("LANDING_PAGE.html")).unwrap();
        assert!(landing_html.contains("https://afdian.com/a/muse_creator"));
        assert!(landing_html.contains("creator_qr.png"));

        let shop_path = st.export_shop_home_html(&tmp).expect("shop exported");
        assert!(tmp.join("creator_shop").join("creator_qr.png").exists());
        let shop_html = std::fs::read_to_string(&shop_path).unwrap();
        assert!(shop_html.contains("https://afdian.com/a/muse_creator"));
        assert!(shop_html.contains("creator_qr.png"));

        // Verify unsafe URL schemes are rejected
        assert!(sanitize_http_url("javascript:alert(1)").is_none());
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn social_post_copy_and_starter_templates_work() {
        let mut rt = CreatorRuntime::new();
        rt.apply_starter_template(ProductFormat::StoryZine);
        assert!(rt.title_input.contains("四季舒心饮"));
        assert!(rt.price_rmb_input > 0.0);

        let mut st = CreatorState::default();
        let pack = st
            .create_pack(
                &rt.title_input,
                rt.format_input,
                &rt.audience_input,
                rt.price_rmb_input,
                rt.price_stones_input,
                &rt.pitch_input,
                &rt.deliverables_input,
                &rt.body_input,
                "微信私信获取",
            )
            .expect("pack created");
        let copy = build_social_post_copy(&pack, "默认联系", "https://afdian.com/a/test");
        assert!(copy.contains("四季舒心饮"));
        assert!(copy.contains("https://afdian.com/a/test"));
        assert!(copy.contains("#灵感变现"));
    }

    #[test]
    fn channel_breakdown_aggregates_and_sorts_honestly() {
        let mut st = CreatorState::default();
        st.record_income("A", "小红书", 19.9, "棒").unwrap();
        st.record_income("B", "爱发电", 99.0, "赞").unwrap();
        st.record_income("C", "小红书", 29.9, "好").unwrap();
        let bd = st.channel_breakdown();
        assert_eq!(bd.len(), 2);
        assert_eq!(bd[0].0, "爱发电");
        assert!((bd[0].1 - 99.0).abs() < 0.01);
        assert_eq!(bd[0].2, 1);
        assert_eq!(bd[1].0, "小红书");
        assert!((bd[1].1 - 49.8).abs() < 0.01);
        assert_eq!(bd[1].2, 2);
    }

    #[test]
    fn export_income_csv_writes_bom_and_escaped_rows() {
        let mut st = CreatorState::default();
        st.record_income("攻略,精华版", "小红书", 29.9, "买家说\"太实用了\"")
            .unwrap();
        let tmp = std::env::temp_dir().join(format!("muse_csv_test_{}", now_epoch()));
        let path = st.export_income_csv(&tmp).expect("csv exported");
        let raw = std::fs::read_to_string(&path).unwrap();
        assert!(raw.starts_with('\u{FEFF}'));
        assert!(raw.contains("\"攻略,精华版\""));
        assert!(raw.contains("\"买家说\"\"太实用了\"\"\""));
        assert!(raw.contains("29.90"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn create_bundle_pack_merges_and_discounts_honestly() {
        let mut st = CreatorState::default();
        assert!(st.create_bundle_pack(0.75).is_err());
        st.create_pack("作品A", ProductFormat::GuidePack, "同好", 20.0, 20, "卖点A", "1. A", "正文A", "微信").unwrap();
        st.create_pack("作品B", ProductFormat::TemplateKit, "同好", 40.0, 40, "卖点B", "1. B", "正文B", "微信").unwrap();
        let bundle = st.create_bundle_pack(0.75).expect("bundle created");
        assert!(bundle.title.contains("2合1"));
        assert!((bundle.price_rmb - 45.0).abs() < 0.01);
        assert!(bundle.deliverables.contains("作品A"));
        assert!(bundle.deliverables.contains("作品B"));
    }

    #[test]
    fn multi_platform_launch_kit_covers_four_channels_and_exports_md() {
        let mut st = CreatorState::default();
        st.shop_contact = "微信号 muse_demo".into();
        st.shop_pay_url = "https://afdian.com/a/muse_demo".into();
        let pack = st
            .create_pack(
                "30天极简副业启动清单",
                ProductFormat::TemplateKit,
                "想利用下班时间做轻资产产品的上班族",
                19.9,
                30,
                "不熬夜不内卷，每天 20 分钟跑通第一单",
                "1. 选题模板\n2. 交付SOP",
                "正文详情",
                "爱发电直拍",
            )
            .unwrap();
        let tmp = std::env::temp_dir().join(format!("muse_launch_kit_{}", now_epoch()));
        let path = export_launch_kit_md(&pack, &st.shop_contact, &st.shop_pay_url, &tmp)
            .expect("launch kit exported");
        assert!(path.exists());
        let md = std::fs::read_to_string(&path).unwrap();
        assert!(md.contains("小红书图文笔记版"));
        assert!(md.contains("微信朋友圈"));
        assert!(md.contains("知乎 / B站简介"));
        assert!(md.contains("闲鱼 / 爱发电"));
        assert!(md.contains("https://afdian.com/a/muse_demo"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn export_testimonial_wall_html_hides_rmb_and_shows_feedback() {
        let mut st = CreatorState::default();
        st.shop_name = "清风回音铺".into();
        st.record_income("效率清单包", "小红书", 123.45, "省了我整整两小时，超赞！")
            .unwrap();
        let tmp = std::env::temp_dir().join(format!("muse_testimonial_test_{}", now_epoch()));
        let path = st.export_testimonial_wall_html(&tmp).expect("wall exported");
        assert!(path.exists());
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("清风回音铺"));
        assert!(html.contains("效率清单包"));
        assert!(html.contains("省了我整整两小时，超赞！"));
        assert!(!html.contains("123.45"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn export_services_card_html_writes_tiers_and_hides_private_rmb() {
        let mut st = CreatorState::default();
        st.shop_name = "星河创作者工坊".into();
        st.shop_contact = "微信号 star_creator".into();
        st.shop_pay_url = "https://afdian.com/a/star_creator".into();
        st.record_income("私密收益", "私域", 999.99, "棒").unwrap();
        let tmp = std::env::temp_dir().join(format!("muse_services_card_{}", now_epoch()));
        let path = st.export_services_card_html(&tmp).expect("services card exported");
        assert!(path.exists());
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("星河创作者工坊"));
        assert!(html.contains("https://afdian.com/a/star_creator"));
        assert!(html.contains("copyIntro"));
        assert!(!html.contains("999.99"));
        let _ = std::fs::remove_dir_all(&tmp);
    }
}

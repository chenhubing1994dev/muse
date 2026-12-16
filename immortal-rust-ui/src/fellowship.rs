use crate::models::ImmortalSnapshot;
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, RichText, Rounding, Stroke};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum BondKind {
    Kindred,    // 同道中人
    StudyBuddy, // 互助同修
    DaoFriend,  // 知己道友
    DaoPartner, // 仙途道侣
}

impl BondKind {
    pub fn label(self) -> &'static str {
        match self {
            Self::Kindred => "同道中人",
            Self::StudyBuddy => "互助同修",
            Self::DaoFriend => "知己道友",
            Self::DaoPartner => "仙途道侣",
        }
    }

    pub fn desc(self) -> &'static str {
        match self {
            Self::Kindred => "志趣相投，共享技艺、阅读、美食与灵感",
            Self::StudyBuddy => "互相监督打坐、作息与目标推进的同修搭子",
            Self::DaoFriend => "下山历练、逛坊市、交换珍藏与攻略的挚友",
            Self::DaoPartner => "深度相伴、双修共进、约定共同愿景的道侣",
        }
    }

    pub fn all() -> [Self; 4] {
        [
            Self::Kindred,
            Self::StudyBuddy,
            Self::DaoFriend,
            Self::DaoPartner,
        ]
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FellowshipCard {
    pub card_id: String,
    pub format_version: String,
    pub nickname: String,
    pub realm_name: String,
    pub spirit_root: String,
    pub dao_paths: Vec<String>,
    pub seeking: BondKind,
    pub city_or_zone: String,
    pub rhythm_note: String,
    pub manifesto: String,
    pub source_badge: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BondedCompanion {
    pub id: String,
    pub card: FellowshipCard,
    pub relation: BondKind,
    pub resonance_pct: u8,
    pub synergy_tip: String,
    pub active_vow: String,
    pub co_sessions_count: u32,
    pub last_message: String,
    pub bonded_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct FellowshipState {
    pub my_seeking: BondKind,
    pub my_city: String,
    pub my_rhythm: String,
    pub my_manifesto: String,
    pub companions: Vec<BondedCompanion>,
}

impl Default for FellowshipState {
    fn default() -> Self {
        Self {
            my_seeking: BondKind::StudyBuddy,
            my_city: "线上共修 · 随缘同城".to_string(),
            my_rhythm: "晚间 21:00 聚灵打坐 · 喜技术、阅读与药膳美食".to_string(),
            my_manifesto: "不卷不内耗，寻几位真诚同行的道友一起稳步精进。".to_string(),
            companions: Vec::new(),
        }
    }
}

fn html_escape(raw: &str) -> String {
    raw.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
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

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

/// Cached view of `sample_fellowship_cards()` so 60 FPS UI rendering avoids
/// per-frame heap allocations across all sample cards.
pub fn cached_sample_fellowship_cards() -> &'static [FellowshipCard] {
    static SAMPLE_CARDS: OnceLock<Vec<FellowshipCard>> = OnceLock::new();
    SAMPLE_CARDS.get_or_init(sample_fellowship_cards)
}

/// Curated sample cards transparently labeled as `名帖范例` (never pretending to be live online players).
pub fn sample_fellowship_cards() -> Vec<FellowshipCard> {
    vec![
        FellowshipCard {
            card_id: "sample_kindred_01".into(),
            format_version: "muse_immortal_fellowship_v1".into(),
            nickname: "林间煮茶客（范例）".into(),
            realm_name: "筑基凝元".into(),
            spirit_root: "木水双灵根".into(),
            dao_paths: vec!["yangsheng_dao".into(), "xinjing_dao".into()],
            seeking: BondKind::StudyBuddy,
            city_or_zone: "杭州 · 线上晚间共修".into(),
            rhythm_note: "每晚 21:30 打坐 15 分钟，周末爱逛茶山与糖水铺".into(),
            manifesto: "寻一位不焦虑的养生同修搭子，互相提醒早睡喝温水。".into(),
            source_badge: "名帖范例".into(),
        },
        FellowshipCard {
            card_id: "sample_friend_02".into(),
            format_version: "muse_immortal_fellowship_v1".into(),
            nickname: "星河铸剑师（范例）".into(),
            realm_name: "炼气圆满".into(),
            spirit_root: "金火灵根".into(),
            dao_paths: vec!["chuangzuo_dao".into(), "jiyi_dao".into()],
            seeking: BondKind::DaoFriend,
            city_or_zone: "深圳 · 开源与创作同好".into(),
            rhythm_note: "业余写 Rust/AI 工具，常在坊市分享代码阵法".into(),
            manifesto: "寻同道中人一起打磨独立作品，互通藏经阁笔记与踩坑攻略。".into(),
            source_badge: "名帖范例".into(),
        },
        FellowshipCard {
            card_id: "sample_partner_03".into(),
            format_version: "muse_immortal_fellowship_v1".into(),
            nickname: "清风伴月（范例）".into(),
            realm_name: "筑基初期".into(),
            spirit_root: "水木灵根".into(),
            dao_paths: vec!["yangsheng_dao".into(), "tansuo_dao".into()],
            seeking: BondKind::DaoPartner,
            city_or_zone: "成都 · 烟火人间".into(),
            rhythm_note: "喜欢慢旅行、寻味探店与互相鼓励成长".into(),
            manifesto: "愿得一心人，下山看遍山河美食，归来共守一盏灯火。".into(),
            source_badge: "名帖范例".into(),
        },
    ]
}

/// Computes deterministic, transparent Dao-resonance score (62..=98%) and co-cultivation tip.
pub fn compute_resonance(
    my_paths: &[String],
    my_seeking: BondKind,
    other: &FellowshipCard,
) -> (u8, String) {
    let overlap = my_paths
        .iter()
        .filter(|p| other.dao_paths.iter().any(|op| op == *p))
        .count();
    let seeking_bonus: u8 = if my_seeking == other.seeking { 14 } else { 6 };
    let path_bonus: u8 = (overlap as u8).saturating_mul(11).min(24);
    let pct = (64 + seeking_bonus + path_bonus).min(98);

    let tip = if overlap >= 1 {
        format!(
            "双方共修 {} 条同源大道，契合度 {}%：最适合发起「七日聚灵同修契约」并互换藏经阁笔记。",
            overlap, pct
        )
    } else if my_seeking == other.seeking {
        format!(
            "双方同寻「{}」，灵脉互补（契合度 {}%）：可互相分享不同领域的下山攻略与破局视角。",
            my_seeking.label(),
            pct
        )
    } else {
        format!(
            "异脉相逢（契合度 {}%）：适合以茶会友、轻松交流生活灵感与探店清单。",
            pct
        )
    };
    (pct, tip)
}

impl FellowshipState {
    pub fn storage_dir() -> PathBuf {
        std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"))
    }

    pub fn storage_path() -> PathBuf {
        Self::storage_dir().join("immortal_fellowship_state.json")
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

    pub fn build_my_card(&self, snap: &ImmortalSnapshot) -> FellowshipCard {
        let (nick, root, paths) = if let Some(ref p) = snap.profile {
            (
                p.nickname.clone(),
                if p.spirit_root.label.is_empty() {
                    "混沌初开灵根".to_string()
                } else {
                    p.spirit_root.label.clone()
                },
                p.selected_paths.clone(),
            )
        } else {
            (
                "青云散修".to_string(),
                "待测灵根".to_string(),
                vec!["yangsheng_dao".to_string()],
            )
        };
        let realm = snap
            .growth_summary
            .as_ref()
            .map(|g| format!("Lv.{} {}", g.realm.level, g.realm.name))
            .unwrap_or_else(|| "Lv.1 炼气初阶".to_string());

        FellowshipCard {
            card_id: format!("card_{}", now_epoch()),
            format_version: "muse_immortal_fellowship_v1".into(),
            nickname: nick,
            realm_name: realm,
            spirit_root: root,
            dao_paths: paths,
            seeking: self.my_seeking,
            city_or_zone: self.my_city.clone(),
            rhythm_note: self.my_rhythm.clone(),
            manifesto: self.my_manifesto.clone(),
            source_badge: "真实道友玉简".into(),
        }
    }

    pub fn export_my_card(&self, snap: &ImmortalSnapshot) -> Result<(String, PathBuf), String> {
        let card = self.build_my_card(snap);
        let json = serde_json::to_string_pretty(&card).map_err(|e| e.to_string())?;
        let out_path = Self::storage_dir().join("my_fellowship_card.json");
        if let Some(parent) = out_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let _ = std::fs::write(&out_path, &json);
        Ok((json, out_path))
    }

    pub fn bond_with_card(
        &mut self,
        card: FellowshipCard,
        relation: BondKind,
        my_paths: &[String],
    ) -> Result<BondedCompanion, String> {
        if self
            .companions
            .iter()
            .any(|c| c.card.nickname == card.nickname)
        {
            return Err(format!("「{}」已在你的结缘名录中", card.nickname));
        }
        let (pct, tip) = compute_resonance(my_paths, self.my_seeking, &card);
        let comp = BondedCompanion {
            id: format!("bond_{}_{}", now_epoch(), self.companions.len() + 1),
            card,
            relation,
            resonance_pct: pct,
            synergy_tip: tip,
            active_vow: "本周共修：各自完成 3 次 15 分钟专注打坐或一次下山散步".into(),
            co_sessions_count: 0,
            last_message: "初见结缘，愿往后仙途互相照应！".into(),
            bonded_at_epoch: now_epoch(),
        };
        self.companions.insert(0, comp.clone());
        self.save();
        Ok(comp)
    }

    pub fn import_peer_card(
        &mut self,
        json_str: &str,
        relation: BondKind,
        my_paths: &[String],
    ) -> Result<BondedCompanion, String> {
        let mut card: FellowshipCard = serde_json::from_str(json_str.trim())
            .map_err(|e| format!("结缘玉简 JSON 格式无效: {e}"))?;
        if card.source_badge.is_empty() {
            card.source_badge = "真实道友玉简".into();
        }
        self.bond_with_card(card, relation, my_paths)
    }

    pub fn record_co_session(&mut self, comp_id: &str, note: &str) -> Result<String, String> {
        let Some(c) = self.companions.iter_mut().find(|c| c.id == comp_id) else {
            return Err("未找到该结缘道友".into());
        };
        c.co_sessions_count += 1;
        if !note.trim().is_empty() {
            c.last_message = note.trim().to_string();
        }
        let msg = format!(
            "已与「{}」（{}）记录第 {} 次同修默契！",
            c.card.nickname,
            c.relation.label(),
            c.co_sessions_count
        );
        self.save();
        Ok(msg)
    }

    pub fn update_relation(&mut self, comp_id: &str, new_rel: BondKind) {
        if let Some(c) = self.companions.iter_mut().find(|c| c.id == comp_id) {
            c.relation = new_rel;
            self.save();
        }
    }
}

pub struct FellowshipRuntime {
    pub state: FellowshipState,
    pub filter_kind: Option<BondKind>,
    pub import_card_json: String,
    pub import_relation: BondKind,
    pub exported_card_preview: String,
    // Manual add real-life friend / partner
    pub manual_name: String,
    pub manual_city: String,
    pub manual_note: String,
    pub manual_relation: BondKind,
    // Co-session message input
    pub co_note_input: String,
    pub companion_search_query: String,
    pub toast_msg: String,
    pub toast_is_err: bool,
}

impl FellowshipRuntime {
    pub fn build_invite_post(state: &FellowshipState, snap: &ImmortalSnapshot) -> String {
        let nick = snap
            .profile
            .as_ref()
            .map(|p| p.nickname.as_str())
            .filter(|s| !s.trim().is_empty())
            .unwrap_or("无名散修");
        let realm = snap
            .growth_summary
            .as_ref()
            .map(|g| g.realm.name.as_str())
            .unwrap_or("初入仙途");
        format!(
            "🌿 寻一位同频的【{}】一起轻松成长！\n\n✦ 道号：{}（{}）\n✦ 常驻：{}\n✦ 节奏：{}\n✦ 宣言：{}\n\n不内卷、不说教，一起分享灵感、搞钱小项目、探店美食和正能量日常～\n欢迎评论或私信交换「万道纪元结缘玉简」测灵根契合度！\n\n#寻找搭子 #同修 #道友 #灵感变现 #正能量生活",
            state.my_seeking.label(),
            nick,
            realm,
            state.my_city,
            state.my_rhythm,
            state.my_manifesto
        )
    }

    pub fn export_fellowship_card_html(
        state: &FellowshipState,
        snap: &ImmortalSnapshot,
        base_dir: &std::path::Path,
    ) -> Result<PathBuf, String> {
        let (card_json, _) = state.export_my_card(snap)?;
        let card: FellowshipCard =
            serde_json::from_str(&card_json).map_err(|e| format!("解析名帖失败: {e}"))?;
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建名片目录失败: {e}"))?;
        let card_json_js = serde_json::to_string(&card_json).unwrap_or_else(|_| "\"\"".into());
        let paths_html = if card.dao_paths.is_empty() {
            "<span class=\"chip\">万道自由探索</span>".to_string()
        } else {
            card.dao_paths
                .iter()
                .map(|p| format!("<span class=\"chip\">{}</span>", html_escape(p)))
                .collect::<Vec<_>>()
                .join(" ")
        };

        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{nick} · 万道纪元寻缘名片</title>
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; display:flex; justify-content:center; align-items:center; min-height:100vh; padding:20px; box-sizing:border-box; }}
  .card {{ width:100%; max-width:520px; background:radial-gradient(circle at top right,#231f2e,#121620 68%); border:1.5px solid rgba(212,175,95,0.55); border-radius:20px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.55); }}
  .tag {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(110,231,183,0.14); color:#6ee7b7; font-size:12.5px; border:1px solid rgba(110,231,183,0.4); }}
  h1 {{ margin:14px 0 4px; font-size:28px; color:#f7df9c; }}
  .meta {{ font-size:13px; color:#93c5fd; margin:0 0 14px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:6px; margin:10px 0 16px; }}
  .chip {{ padding:3px 10px; border-radius:999px; background:rgba(212,175,95,0.14); color:#f2cf7e; font-size:12px; border:1px solid rgba(212,175,95,0.35); }}
  .box {{ padding:14px; border-radius:12px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.09); margin:10px 0; font-size:13.5px; }}
  .box strong {{ color:#f2cf7e; display:block; margin-bottom:4px; font-size:12.5px; }}
  button {{ width:100%; margin-top:16px; padding:11px 16px; border:none; border-radius:10px; background:#e2b857; color:#11151d; font-weight:700; cursor:pointer; font-size:14px; }}
  button:hover {{ filter:brightness(1.08); }}
  .foot {{ margin-top:16px; text-align:center; font-size:11.5px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="card">
    <span class="tag">🤝 寻缘意向：{seeking}</span>
    <h1>{nick}</h1>
    <p class="meta">境界：{realm} ｜ 灵根：{root} ｜ 常驻：{city}</p>
    <div class="chips">{paths_html}</div>
    <div class="box"><strong>🕰 同修节奏</strong>{rhythm}</div>
    <div class="box"><strong>✨ 结缘宣言</strong>{manifesto}</div>
    <button id="copyBtn" onclick="copyJade()">📋 复制我的结缘玉简（粘贴到万道纪元寻缘阁测契合度）</button>
    <div class="foot">万道纪元 · 寻缘阁生成 · 愿你在山海间遇见同频同行之人</div>
  </div>
  <script>
    const jadeJson = {card_json_js};
    function copyJade() {{
      if (navigator.clipboard) {{
        navigator.clipboard.writeText(jadeJson).then(() => {{
          document.getElementById('copyBtn').textContent = '✓ 已复制结缘玉简，快发给有缘人吧！';
        }});
      }} else {{
        alert(jadeJson);
      }}
    }}
  </script>
</body>
</html>
"#,
            seeking = html_escape(card.seeking.label()),
            nick = html_escape(&card.nickname),
            realm = html_escape(&card.realm_name),
            root = html_escape(&card.spirit_root),
            city = html_escape(&card.city_or_zone),
            paths_html = paths_html,
            rhythm = html_escape(&card.rhythm_note),
            manifesto = html_escape(&card.manifesto),
            card_json_js = card_json_js,
        );

        let out_path = out_dir.join("FELLOWSHIP_CARD.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入寻缘名片网页失败: {e}"))?;
        Ok(out_path)
    }

    pub fn new() -> Self {
        Self {
            state: FellowshipState::load(),
            filter_kind: None,
            import_card_json: String::new(),
            import_relation: BondKind::DaoFriend,
            exported_card_preview: String::new(),
            manual_name: String::new(),
            manual_city: String::new(),
            manual_note: String::new(),
            manual_relation: BondKind::DaoPartner,
            co_note_input: String::new(),
            companion_search_query: String::new(),
            toast_msg: String::new(),
            toast_is_err: false,
        }
    }

    fn set_ok(&mut self, msg: String) {
        self.toast_msg = msg;
        self.toast_is_err = false;
    }

    fn set_err(&mut self, msg: String) {
        self.toast_msg = msg;
        self.toast_is_err = true;
    }
}

pub fn render_fellowship_tab(
    ui: &mut egui::Ui,
    rt: &mut FellowshipRuntime,
    snap: &ImmortalSnapshot,
) -> bool {
    let mut celebrate = false;
    let my_paths: Vec<String> = snap
        .profile
        .as_ref()
        .map(|p| p.selected_paths.clone())
        .unwrap_or_default();

    if !rt.toast_msg.is_empty() {
        let (bg, fg) = if rt.toast_is_err {
            (CRIMSON_SOFT, CRIMSON)
        } else {
            (JADE_SOFT, JADE)
        };
        theme::pill(ui, &rt.toast_msg, bg, fg);
        ui.add_space(6.0);
    }

    // Daily Fellowship Icebreaker Strip
    let ice = crate::metaphysics::deduce_quick_fellowship_icebreaker(snap);
    egui::Frame::none()
        .fill(BG_CARD_ALT)
        .rounding(Rounding::same(8.0))
        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
        .inner_margin(egui::Margin::symmetric(10.0, 6.0))
        .show(ui, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("🏯 今日同修破冰签：{}", ice.headline))
                        .size(11.8)
                        .color(TEXT_PARCHMENT),
                );
                if ui.small_button("📋 复制同修破冰签").clicked() {
                    ui.ctx().copy_text(ice.copy_card.clone());
                    rt.set_ok("🏯 已复制今日同修破冰签，发进道友群/学习群轻松暖场！".to_string());
                    celebrate = true;
                }
            });
        });
    ui.add_space(8.0);

    // Row 1: My Fellowship Card + Import/Add Real Companion
    crate::responsive_two_cols!(ui, 760.0, |ui| {
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.label(
                RichText::new("🪪 我的寻缘名帖（发给道友测契合度）")
                    .size(14.5)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            ui.horizontal(|ui| {
                ui.label("寻缘意向");
                for k in BondKind::all() {
                    if ui
                        .selectable_value(&mut rt.state.my_seeking, k, k.label())
                        .clicked()
                    {
                        rt.state.save();
                    }
                }
            });
            ui.label(
                RichText::new(rt.state.my_seeking.desc())
                    .size(11.0)
                    .color(TEXT_MUTED),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("常驻地");
                let w = (ui.available_width() - 60.0).clamp(140.0, 260.0);
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut rt.state.my_city)
                            .desired_width(w),
                    )
                    .lost_focus()
                {
                    rt.state.save();
                }
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("同修节奏");
                let w = (ui.available_width() - 72.0).clamp(160.0, 320.0);
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut rt.state.my_rhythm)
                            .desired_width(w),
                    )
                    .lost_focus()
                {
                    rt.state.save();
                }
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("结缘宣言");
                let w = (ui.available_width() - 72.0).clamp(160.0, 320.0);
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut rt.state.my_manifesto)
                            .desired_width(w),
                    )
                    .lost_focus()
                {
                    rt.state.save();
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if theme::gold_button(ui, "📜 生成并导出我的结缘玉简").clicked() {
                    match rt.state.export_my_card(snap) {
                        Ok((json, path)) => {
                            rt.exported_card_preview = json;
                            rt.set_ok(format!("已生成结缘玉简至 {}", path.display()));
                            celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.small_button("🌐 寻缘名片海报 (HTML)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match FellowshipRuntime::export_fellowship_card_html(&rt.state, snap, &base) {
                        Ok(path) => {
                            open_path_in_os(&path.display().to_string());
                            rt.set_ok(format!("寻缘名片海报已生成并在浏览器打开：{}", path.display()));
                            celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.small_button("📋 复制小红书寻缘帖").clicked() {
                    let post = FellowshipRuntime::build_invite_post(&rt.state, snap);
                    ui.ctx().copy_text(post);
                    rt.set_ok("已复制寻缘招人帖到剪贴板，发小红书/朋友圈即可遇见同频道友！".into());
                    celebrate = true;
                }
                if !rt.exported_card_preview.is_empty() && ui.small_button("📋 复制玉简").clicked() {
                    ui.ctx().copy_text(rt.exported_card_preview.clone());
                    rt.set_ok("已复制结缘玉简 JSON，发给朋友粘贴即可测灵根契合度并结缘".into());
                }
            });
        });
    }, |ui| {
        theme::xianxia_card(ui, JADE, |ui| {
            ui.label(
                RichText::new("🤝 导入道友玉简 / 登记身边道侣同修")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.add(
                egui::TextEdit::multiline(&mut rt.import_card_json)
                    .desired_rows(2)
                    .desired_width(f32::INFINITY)
                    .hint_text("粘贴对方发来的结缘玉简 JSON，自动测算道脉契合度..."),
            );
            ui.horizontal_wrapped(|ui| {
                for k in BondKind::all() {
                    ui.selectable_value(&mut rt.import_relation, k, k.label());
                }
                let card_ready = !rt.import_card_json.trim().is_empty();
                if ui
                    .add_enabled(
                        card_ready,
                        egui::Button::new(RichText::new("导入结缘").color(theme::BG_DEEP).strong())
                            .fill(JADE),
                    )
                    .clicked()
                {
                    let rel = rt.import_relation;
                    match rt.state.import_peer_card(&rt.import_card_json, rel, &my_paths) {
                        Ok(c) => {
                            rt.import_card_json.clear();
                            rt.set_ok(format!(
                                "已与「{}」结为{}（契合度 {}%）！",
                                c.card.nickname,
                                c.relation.label(),
                                c.resonance_pct
                            ));
                            celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
            ui.add_space(6.0);
            ui.separator();
            ui.add_space(4.0);
            ui.label(
                RichText::new("或直接登记现实中的好友 / 伴侣为同修：")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            let mw = ui.available_width();
            let mut enter_manual_bond = false;
            ui.horizontal_wrapped(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut rt.manual_name)
                        .desired_width((mw * 0.28).clamp(110.0, 180.0))
                        .hint_text("对方道号/昵称"),
                );
                ui.add(
                    egui::TextEdit::singleline(&mut rt.manual_city)
                        .desired_width((mw * 0.24).clamp(100.0, 160.0))
                        .hint_text("城市/备注"),
                );
                let note_resp = ui.add(
                    egui::TextEdit::singleline(&mut rt.manual_note)
                        .desired_width((mw * 0.36).clamp(140.0, 240.0))
                        .hint_text("共同目标或约定（Enter 登记）"),
                );
                if note_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    enter_manual_bond = true;
                }
            });
            ui.horizontal_wrapped(|ui| {
                for k in BondKind::all() {
                    ui.selectable_value(&mut rt.manual_relation, k, k.label());
                }
                if (ui.small_button("✨ 登记结缘").clicked() || enter_manual_bond)
                    && !rt.manual_name.trim().is_empty()
                {
                    let card = FellowshipCard {
                        card_id: format!("manual_{}", now_epoch()),
                        format_version: "muse_immortal_fellowship_v1".into(),
                        nickname: rt.manual_name.trim().to_string(),
                        realm_name: "现实同行道友".into(),
                        spirit_root: "灵脉相合".into(),
                        dao_paths: my_paths.clone(),
                        seeking: rt.manual_relation,
                        city_or_zone: if rt.manual_city.trim().is_empty() {
                            "现实相伴".into()
                        } else {
                            rt.manual_city.trim().to_string()
                        },
                        rhythm_note: if rt.manual_note.trim().is_empty() {
                            "一起坚持健康作息与成长目标".into()
                        } else {
                            rt.manual_note.trim().to_string()
                        },
                        manifesto: "现实中的同行者，彼此见证每一步成长。".into(),
                        source_badge: "现实结缘".into(),
                    };
                    let rel = rt.manual_relation;
                    match rt.state.bond_with_card(card, rel, &my_paths) {
                        Ok(c) => {
                            rt.manual_name.clear();
                            rt.manual_city.clear();
                            rt.manual_note.clear();
                            rt.set_ok(format!(
                                "已将「{}」登记为你的{}！",
                                c.card.nickname,
                                c.relation.label()
                            ));
                            celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
        });
    });

    ui.add_space(10.0);

    // Row 2: My Bonded Companions (道友 / 道侣 / 同修名录)
    theme::xianxia_card(ui, VIOLET, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new(format!(
                    "💞 我的结缘名录（共 {} 位道友/道侣/同修）",
                    rt.state.companions.len()
                ))
                .size(14.5)
                .color(VIOLET)
                .strong(),
            );
            ui.add_space(8.0);
            if ui.selectable_label(rt.filter_kind.is_none(), "全部").clicked() {
                rt.filter_kind = None;
            }
            for k in BondKind::all() {
                if ui
                    .selectable_label(rt.filter_kind == Some(k), k.label())
                    .clicked()
                {
                    rt.filter_kind = Some(k);
                }
            }
            if !rt.state.companions.is_empty() && ui.small_button("📋 复制同修录 (MD)").clicked() {
                let mut md = format!("# 我的结缘同修名录（共 {} 位）\n\n", rt.state.companions.len());
                for c in &rt.state.companions {
                    md.push_str(&format!(
                        "- **{}**（{} · 契合度 {}% · 同修 {} 次）— 契约：{}\n",
                        c.card.nickname,
                        c.relation.label(),
                        c.resonance_pct,
                        c.co_sessions_count,
                        c.active_vow
                    ));
                }
                ui.ctx().copy_text(md);
                rt.set_ok(format!(
                    "📋 已复制 {} 位道友的结缘名录为 Markdown！",
                    rt.state.companions.len()
                ));
            }
        });
        ui.add_space(6.0);

        if rt.state.companions.is_empty() {
            ui.label(
                RichText::new("名录尚空。你可以在上方导入道友的结缘玉简、登记身边的伴侣好友，或在下方体验名帖范例测算契合度。")
                    .size(12.0)
                    .color(TEXT_MUTED),
            );
        } else {
            ui.horizontal_wrapped(|ui| {
                let avail_w = ui.available_width();
                ui.label(RichText::new("传音/同修便签：").size(11.5).color(TEXT_MUTED));
                ui.add(
                    egui::TextEdit::singleline(&mut rt.co_note_input)
                        .desired_width((avail_w * 0.36).clamp(180.0, 320.0))
                        .hint_text("例：今晚 21:30 一起打坐 15 分钟，加油！"),
                );
                ui.add(
                    egui::TextEdit::singleline(&mut rt.companion_search_query)
                        .desired_width((avail_w * 0.26).clamp(150.0, 240.0))
                        .hint_text("🔍 搜道号 / 城市 / 契约 / 传音..."),
                );
                if !rt.companion_search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    rt.companion_search_query.clear();
                }
            });
            ui.add_space(6.0);

            let filter_kind = rt.filter_kind;
            let comp_q = rt.companion_search_query.trim().to_lowercase();
            let total_comp = rt.state.companions.len();
            let list: Vec<&BondedCompanion> = rt
                .state
                .companions
                .iter()
                .filter(|c| filter_kind.map(|k| k == c.relation).unwrap_or(true))
                .filter(|c| {
                    comp_q.is_empty()
                        || theme::contains_ignore_case(&c.card.nickname, &comp_q)
                        || theme::contains_ignore_case(&c.card.city_or_zone, &comp_q)
                        || theme::contains_ignore_case(&c.active_vow, &comp_q)
                        || theme::contains_ignore_case(&c.last_message, &comp_q)
                })
                .collect();

            let mut record_id: Option<String> = None;
            let mut rel_change: Option<(String, BondKind)> = None;
            let mut toast_ok_pending: Option<String> = None;

            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!("匹配 {} / {} 位道友", list.len(), total_comp),
                    AZURE_SOFT,
                    AZURE,
                );
                if !list.is_empty() && ui.small_button("📋 复制道友名录 (MD)").clicked() {
                    use std::fmt::Write as _;
                    let mut md = format!("# 结缘道友名录（{} 位）\n\n", list.len());
                    for c in &list {
                        let _ = writeln!(
                            md,
                            "- **{}**（{} · {} · 契合 {}% · 共修 {} 次）\n  - 契约：{}",
                            c.card.nickname,
                            c.card.city_or_zone,
                            c.relation.label(),
                            c.resonance_pct,
                            c.co_sessions_count,
                            c.active_vow
                        );
                        if !c.last_message.is_empty() {
                            let _ = writeln!(md, "  - 最近传音：{}", c.last_message);
                        }
                    }
                    ui.ctx().copy_text(md);
                    toast_ok_pending = Some(format!("已复制 {} 位结缘道友名录为 Markdown", list.len()));
                }
            });
            ui.add_space(4.0);

            if list.is_empty() {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("当前筛选条件下暂无匹配的道友，可清空搜索词或切换「全部」查看。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    if (rt.filter_kind.is_some() || !rt.companion_search_query.is_empty())
                        && ui.small_button("🔄 重置筛选").clicked()
                    {
                        rt.filter_kind = None;
                        rt.companion_search_query.clear();
                    }
                });
            }

            for comp in list {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(ui, comp.relation.label(), GOLD_SOFT, GOLD_BRIGHT);
                            theme::pill(
                                ui,
                                &format!("契合度 {}%", comp.resonance_pct),
                                JADE_SOFT,
                                JADE,
                            );
                            theme::pill(
                                ui,
                                &format!("同修默契 {} 次", comp.co_sessions_count),
                                AZURE_SOFT,
                                AZURE,
                            );
                            ui.label(
                                RichText::new(format!(
                                    "{} · {} · {}",
                                    comp.card.nickname, comp.card.realm_name, comp.card.city_or_zone
                                ))
                                .size(13.5)
                                .color(TEXT_MAIN)
                                .strong(),
                            );
                        });
                        ui.label(
                            RichText::new(format!("✨ {}", comp.synergy_tip))
                                .size(11.5)
                                .color(TEXT_PARCHMENT),
                        );
                        let (match_badge, match_idea) =
                            crate::metaphysics::deduce_companion_match_snippet(
                                &comp.card.nickname,
                                &comp.card.spirit_root,
                                snap,
                            );
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(ui, &match_badge, GOLD_SOFT, GOLD_BRIGHT);
                            ui.label(
                                RichText::new(&match_idea)
                                    .size(11.2)
                                    .color(JADE),
                            );
                            if ui.small_button("💌 复制约共创开场白").clicked() {
                                ui.ctx().copy_text(format!(
                                    "哈喽 {}！今天起盘看咱俩「{}」，突发奇想：{}\n有空一起轻松玩一玩嘛？",
                                    comp.card.nickname, match_badge, match_idea
                                ));
                                toast_ok_pending = Some(format!(
                                    "💌 已复制给「{}」的合参约共创开场白！",
                                    comp.card.nickname
                                ));
                                celebrate = true;
                            }
                        });
                        ui.label(
                            RichText::new(format!("📜 共修契约：{}  |  💬 最近传音：{}", comp.active_vow, comp.last_message))
                                .size(11.5)
                                .color(TEXT_MUTED),
                        );
                        ui.add_space(4.0);
                        ui.horizontal_wrapped(|ui| {
                            if theme::jade_button(ui, "✨ 记一次同修打卡/传音").clicked() {
                                record_id = Some(comp.id.clone());
                            }
                            ui.label(RichText::new("调整关系：").size(11.0).color(TEXT_MUTED));
                            for k in BondKind::all() {
                                if ui.selectable_label(comp.relation == k, k.label()).clicked()
                                    && comp.relation != k
                                {
                                    rel_change = Some((comp.id.clone(), k));
                                }
                            }
                        });
                    });
                ui.add_space(6.0);
            }

            if let Some(msg) = toast_ok_pending {
                rt.set_ok(msg);
            }

            if let Some(cid) = record_id {
                let note = rt.co_note_input.clone();
                match rt.state.record_co_session(&cid, &note) {
                    Ok(msg) => {
                        rt.co_note_input.clear();
                        rt.set_ok(msg);
                        celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if let Some((cid, new_rel)) = rel_change {
                rt.state.update_relation(&cid, new_rel);
                rt.set_ok(format!("已将结缘关系调整为「{}」", new_rel.label()));
            }
        }
    });

    ui.add_space(10.0);

    // Row 3: Sample Fellowship Cards (Transparently labeled as sample/demo)
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.label(
            RichText::new("🏮 寻缘名帖范例（不虚构在线真人 · 用于体验契合度测算与结缘流程）")
                .size(13.5)
                .color(AZURE)
                .strong(),
        );
        ui.add_space(6.0);
        for sample in cached_sample_fellowship_cards() {
            let (pct, tip) = compute_resonance(&my_paths, rt.state.my_seeking, sample);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::same(8.0))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, &sample.source_badge, AZURE_SOFT, AZURE);
                        theme::pill(ui, sample.seeking.label(), GOLD_SOFT, GOLD);
                        theme::pill(ui, &format!("预估契合 {}%", pct), JADE_SOFT, JADE);
                        ui.label(
                            RichText::new(format!("{} · {}", sample.nickname, sample.city_or_zone))
                                .size(12.5)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        if ui.small_button("体验结缘").clicked() {
                            let rel = sample.seeking;
                            match rt.state.bond_with_card(sample.clone(), rel, &my_paths) {
                                Ok(c) => {
                                    rt.set_ok(format!(
                                        "已添加范例名帖「{}」体验结缘（契合度 {}%）",
                                        c.card.nickname, c.resonance_pct
                                    ));
                                    celebrate = true;
                                }
                                Err(e) => rt.set_err(e),
                            }
                        }
                    });
                    ui.label(
                        RichText::new(format!("{} — {}", sample.manifesto, tip))
                            .size(11.5)
                            .color(TEXT_PARCHMENT),
                    );
                });
            ui.add_space(5.0);
        }
    });

    celebrate
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resonance_scales_with_shared_dao_paths_and_seeking() {
        let other = sample_fellowship_cards()[0].clone(); // yangsheng_dao, xinjing_dao, StudyBuddy
        let (high, _) = compute_resonance(
            &["yangsheng_dao".into(), "xinjing_dao".into()],
            BondKind::StudyBuddy,
            &other,
        );
        let (low, _) = compute_resonance(&["caifu_dao".into()], BondKind::DaoPartner, &other);
        assert!(high > low);
        assert!(high <= 98);
    }

    #[test]
    fn fellowship_card_export_import_and_co_session_work() {
        let snap = ImmortalSnapshot::default();
        let my = FellowshipState::default();
        let (json, _) = my.export_my_card(&snap).unwrap();

        let mut peer = FellowshipState::default();
        let comp = peer
            .import_peer_card(&json, BondKind::DaoPartner, &["yangsheng_dao".into()])
            .unwrap();
        assert_eq!(comp.relation, BondKind::DaoPartner);
        assert!(peer.record_co_session(&comp.id, "今晚共修！").is_ok());
        assert_eq!(peer.companions[0].co_sessions_count, 1);
    }

    #[test]
    fn fellowship_html_card_and_invite_copy_export_cleanly() {
        let snap = ImmortalSnapshot::default();
        let my = FellowshipState::default();
        let post = FellowshipRuntime::build_invite_post(&my, &snap);
        assert!(post.contains(my.my_seeking.label()));
        assert!(post.contains("#寻找搭子"));

        let tmp = std::env::temp_dir().join(format!("muse_fellow_html_{}", now_epoch()));
        let path = FellowshipRuntime::export_fellowship_card_html(&my, &snap, &tmp)
            .expect("html exported");
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("万道纪元寻缘名片"));
        assert!(html.contains("copyJade()"));
        let _ = std::fs::remove_dir_all(&tmp);
    }
}

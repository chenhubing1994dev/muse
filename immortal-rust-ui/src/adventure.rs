use crate::market::{AssetCategory, MarketState};
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, RichText, Rounding, Stroke};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum GuideCategory {
    Travel,
    Food,
    Play,
    Tips,
}

impl GuideCategory {
    pub fn label(self) -> &'static str {
        match self {
            Self::Travel => "山河游记",
            Self::Food => "寻味探店",
            Self::Play => "游玩攻略",
            Self::Tips => "历练避坑",
        }
    }

    pub fn all() -> [Self; 4] {
        [Self::Travel, Self::Food, Self::Play, Self::Tips]
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GuideComment {
    pub author: String,
    pub body: String,
    pub created_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AdventurePost {
    pub post_id: String,
    pub title: String,
    pub category: GuideCategory,
    pub location: String,
    pub highlights: String,
    pub pitfall_tips: String,
    pub rating: u8,
    pub author_name: String,
    pub source_badge: String,
    pub base_likes: u32,
    pub created_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AdventureSharePack {
    pub format_version: String,
    pub exporter_name: String,
    pub posts: Vec<AdventurePost>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct AdventureState {
    pub user_posts: Vec<AdventurePost>,
    pub imported_posts: Vec<AdventurePost>,
    pub liked_post_ids: Vec<String>,
    pub comments_by_post: HashMap<String, Vec<GuideComment>>,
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

pub fn build_adventure_social_copy(post: &AdventurePost) -> String {
    let stars = "★".repeat(post.rating as usize);
    format!(
        "🗺 {}（{}）\n\n📍 地点：{}\n⭐ 推荐指数：{}\n✨ 亲测亮点：{}\n🧭 避坑贴士：{}\n\n来自万道纪元 · 下山历练茶馆（作者：{}），祝你周末逛得开心吃得舒心！\n#周末去哪儿 #探店攻略 #城市漫步 #{} #真实体验",
        post.title,
        post.category.label(),
        post.location,
        stars,
        post.highlights,
        post.pitfall_tips,
        post.author_name,
        post.category.label()
    )
}

pub fn export_adventure_guide_html(
    post: &AdventurePost,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建攻略导出目录失败: {e}"))?;
    let safe_id: String = post
        .post_id
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_' || *c == '-')
        .take(36)
        .collect();
    let file_name = if safe_id.is_empty() {
        "ADVENTURE_GUIDE.html".to_string()
    } else {
        format!("ADVENTURE_{safe_id}.html")
    };
    let stars = "★".repeat(post.rating as usize);
    let social_copy = build_adventure_social_copy(post);
    let social_copy_js = serde_json::to_string(&social_copy).unwrap_or_else(|_| "\"\"".into());

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title} · 万道历练攻略图鉴</title>
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0d1117; color:#f1ebe0; padding:24px; line-height:1.75; }}
  .zine {{ max-width:680px; margin:16px auto; background:linear-gradient(155deg,#1b2230,#121620); border:1.5px solid rgba(226,184,87,0.48); border-radius:20px; padding:30px; box-shadow:0 22px 54px rgba(0,0,0,0.5); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(56,189,248,0.14); color:#7dd3fc; font-size:12.5px; border:1px solid rgba(56,189,248,0.38); margin-right:6px; }}
  .stars {{ color:#fbbf24; font-size:15px; letter-spacing:2px; }}
  h1 {{ margin:14px 0 8px; font-size:26px; color:#f7df9c; }}
  .meta {{ color:#a5b4c7; font-size:13.5px; margin-bottom:18px; }}
  .sec {{ margin-top:16px; padding:16px; border-radius:12px; background:rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.08); }}
  .sec h2 {{ margin:0 0 6px; font-size:15.5px; color:#6ee7b7; }}
  .sec.tip h2 {{ color:#f7df9c; }}
  button {{ width:100%; margin-top:20px; padding:11px 16px; border:none; border-radius:10px; background:#e2b857; color:#11151d; font-weight:700; cursor:pointer; font-size:14px; }}
  button:hover {{ filter:brightness(1.08); }}
  .foot {{ margin-top:18px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="zine">
    <div>
      <span class="badge">🗺 {category}</span>
      <span class="badge">{source_badge}</span>
      <span class="stars">{stars}</span>
    </div>
    <h1>{title}</h1>
    <div class="meta">📍 地点：{location} ｜ ✍ 执笔：{author}</div>
    <div class="sec">
      <h2>✨ 玩法与寻味亮点</h2>
      <p style="margin:0;">{highlights}</p>
    </div>
    <div class="sec tip">
      <h2>🧭 真实避坑贴士</h2>
      <p style="margin:0;">{pitfall_tips}</p>
    </div>
    <button id="copyBtn" onclick="copyNote()">📋 一键复制小红书 / 朋友圈探店攻略文案</button>
    <div class="foot">由万道纪元 · 下山历练茶馆生成 · 愿你在山河烟火里收获好心情</div>
  </div>
  <script>
    const noteText = {social_copy_js};
    function copyNote() {{
      if (navigator.clipboard) {{
        navigator.clipboard.writeText(noteText).then(() => {{
          document.getElementById('copyBtn').textContent = '✓ 已复制攻略文案，去分享给同好吧！';
        }});
      }} else {{
        alert(noteText);
      }}
    }}
  </script>
</body>
</html>
"#,
        title = html_escape(&post.title),
        category = html_escape(post.category.label()),
        source_badge = html_escape(&post.source_badge),
        stars = stars,
        location = html_escape(&post.location),
        author = html_escape(&post.author_name),
        highlights = html_escape(&post.highlights),
        pitfall_tips = html_escape(&post.pitfall_tips),
        social_copy_js = social_copy_js,
    );

    let out_path = out_dir.join(file_name);
    std::fs::write(&out_path, html).map_err(|e| format!("写入攻略网页失败: {e}"))?;
    Ok(out_path)
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

pub fn cached_starter_guides() -> &'static [AdventurePost] {
    static CACHE: std::sync::OnceLock<Vec<AdventurePost>> = std::sync::OnceLock::new();
    CACHE.get_or_init(builtin_starter_guides)
}

pub fn builtin_starter_guides() -> Vec<AdventurePost> {
    vec![
        AdventurePost {
            post_id: "starter_travel_01".into(),
            title: "周末半日清幽城市漫步：老街茶馆 + 公园慢走动线".into(),
            category: GuideCategory::Travel,
            location: "本地老城区 · 半日轻历练".into(),
            highlights: "避开网红主街，清晨 9 点前从老街巷口进，找一家老字号早茶坐 40 分钟，再沿河岸绿道慢走 3 公里，最适合给高强度工作周换气。".into(),
            pitfall_tips: "别带沉重背包，一瓶温水 + 轻便耳机即可；中午 11:30 前错峰吃饭不排队。".into(),
            rating: 5,
            author_name: "青云茶馆执事".into(),
            source_badge: "茶馆示帖".into(),
            base_likes: 12,
            created_at_epoch: 1_700_000_100,
        },
        AdventurePost {
            post_id: "starter_food_02".into(),
            title: "寻味药食同源：加班后的暖胃糖水与广式老火汤自选思路".into(),
            category: GuideCategory::Food,
            location: "烟火巷陌 · 深夜食疗".into(),
            highlights: "晚上不想吃重油夜宵时，优先选陈皮红豆沙、杏仁糊、雪梨银耳羹或菌菇瘦肉炖盅，暖胃又不影响睡眠节奏。".into(),
            pitfall_tips: "点糖水记得备注“微甜/少糖”，避免临睡前血糖过山车。".into(),
            rating: 5,
            author_name: "药王灵厨掌勺".into(),
            source_badge: "茶馆示帖".into(),
            base_likes: 18,
            created_at_epoch: 1_700_000_200,
        },
        AdventurePost {
            post_id: "starter_play_03".into(),
            title: "低预算周末好玩清单：博物馆夜场 + 二手书店淘孤本".into(),
            category: GuideCategory::Play,
            location: "城市文化街区 · 灵感采风".into(),
            highlights: "很多市级博物馆周五/周六有夜间延时开放，人少光影极佳；逛完顺路去独立书店翻半小时冷门画册，常能给手头项目带来意外灵感。".into(),
            pitfall_tips: "提前 1 天查预约入口，带一件薄外套防展厅冷气过足。".into(),
            rating: 4,
            author_name: "问道书院游学录".into(),
            source_badge: "茶馆示帖".into(),
            base_likes: 9,
            created_at_epoch: 1_700_000_300,
        },
        AdventurePost {
            post_id: "starter_tips_04".into(),
            title: "短途轻露营 / 郊野徒步防踩坑 5 条极简原则".into(),
            category: GuideCategory::Tips,
            location: "近郊山林 · 一日往返".into(),
            highlights: "新手先走成熟步道 + 带折叠椅与手冲挂耳，重在听风晒太阳而不是背全套重装折腾自己。".into(),
            pitfall_tips: "务必带离线地图、防风外壳和垃圾袋；下午 4 点前开始下撤，不摸黑走野路。".into(),
            rating: 5,
            author_name: "天机行者札记".into(),
            source_badge: "茶馆示帖".into(),
            base_likes: 15,
            created_at_epoch: 1_700_000_400,
        },
    ]
}

impl AdventureState {
    pub fn storage_dir() -> PathBuf {
        std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"))
    }

    pub fn storage_path() -> PathBuf {
        Self::storage_dir().join("immortal_adventure_state.json")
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

    pub fn publish_post(
        &mut self,
        title: &str,
        category: GuideCategory,
        location: &str,
        highlights: &str,
        pitfall_tips: &str,
        rating: u8,
        author_name: &str,
    ) -> Result<AdventurePost, String> {
        let clean_title = title.trim();
        if clean_title.is_empty() {
            return Err("攻略标题不能为空".into());
        }
        let clean_hl = highlights.trim();
        if clean_hl.is_empty() {
            return Err("请至少写一句亮点或玩法心得".into());
        }
        let post = AdventurePost {
            post_id: format!("adv_{}_{}", now_epoch(), self.user_posts.len() + 1),
            title: clean_title.to_string(),
            category,
            location: if location.trim().is_empty() {
                "下山游历 · 随记".into()
            } else {
                location.trim().to_string()
            },
            highlights: clean_hl.to_string(),
            pitfall_tips: if pitfall_tips.trim().is_empty() {
                "暂无特别避坑项，保持好心情出发即可。".into()
            } else {
                pitfall_tips.trim().to_string()
            },
            rating: rating.clamp(1, 5),
            author_name: author_name.to_string(),
            source_badge: "我的历练帖".into(),
            base_likes: 1,
            created_at_epoch: now_epoch(),
        };
        self.user_posts.insert(0, post.clone());
        self.save();
        Ok(post)
    }

    pub fn toggle_like(&mut self, post_id: &str) -> bool {
        if let Some(pos) = self.liked_post_ids.iter().position(|id| id == post_id) {
            self.liked_post_ids.remove(pos);
            self.save();
            false
        } else {
            self.liked_post_ids.push(post_id.to_string());
            self.save();
            true
        }
    }

    pub fn is_liked(&self, post_id: &str) -> bool {
        self.liked_post_ids.iter().any(|id| id == post_id)
    }

    pub fn add_comment(&mut self, post_id: &str, author: &str, body: &str) -> Result<(), String> {
        let clean = body.trim();
        if clean.is_empty() {
            return Err("跟帖内容不能为空".into());
        }
        let entry = self
            .comments_by_post
            .entry(post_id.to_string())
            .or_default();
        entry.push(GuideComment {
            author: author.to_string(),
            body: clean.to_string(),
            created_at_epoch: now_epoch(),
        });
        self.save();
        Ok(())
    }

    pub fn export_pack(&self, author_name: &str) -> Result<(String, PathBuf), String> {
        if self.user_posts.is_empty() {
            return Err("你还没有发布历练攻略帖，先写一篇再导出分享吧".into());
        }
        let pack = AdventureSharePack {
            format_version: "muse_immortal_adventure_v1".into(),
            exporter_name: author_name.to_string(),
            posts: self.user_posts.clone(),
        };
        let json = serde_json::to_string_pretty(&pack).map_err(|e| e.to_string())?;
        let out_path = Self::storage_dir().join("my_adventure_guides.json");
        if let Some(parent) = out_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let _ = std::fs::write(&out_path, &json);
        Ok((json, out_path))
    }

    pub fn import_pack(&mut self, json_str: &str) -> Result<usize, String> {
        let pack: AdventureSharePack = serde_json::from_str(json_str.trim())
            .map_err(|e| format!("攻略玉简 JSON 格式无效: {e}"))?;
        let mut added = 0usize;
        for mut p in pack.posts {
            p.source_badge = format!("道友分享 · {}", pack.exporter_name);
            p.post_id = format!("peer_{}_{}", pack.exporter_name, p.post_id);
            if !self
                .imported_posts
                .iter()
                .any(|existing| existing.post_id == p.post_id)
            {
                self.imported_posts.insert(0, p);
                added += 1;
            }
        }
        self.save();
        Ok(added)
    }
}

pub struct AdventureRuntime {
    pub state: AdventureState,
    pub filter_cat: Option<GuideCategory>,
    pub search_query: String,
    pub new_title: String,
    pub new_cat: GuideCategory,
    pub new_location: String,
    pub new_highlights: String,
    pub new_pitfalls: String,
    pub new_rating: u8,
    pub comment_drafts: HashMap<String, String>,
    pub import_json: String,
    pub exported_preview: String,
    pub toast_msg: String,
    pub toast_is_err: bool,
}

impl AdventureRuntime {
    pub fn new() -> Self {
        Self {
            state: AdventureState::load(),
            filter_cat: None,
            search_query: String::new(),
            new_title: String::new(),
            new_cat: GuideCategory::Travel,
            new_location: String::new(),
            new_highlights: String::new(),
            new_pitfalls: String::new(),
            new_rating: 5,
            comment_drafts: HashMap::new(),
            import_json: String::new(),
            exported_preview: String::new(),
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

pub fn render_adventure_tab(
    ui: &mut egui::Ui,
    adv: &mut AdventureRuntime,
    market: &mut MarketState,
    author_name: &str,
) -> bool {
    let mut celebrate = false;

    if !adv.toast_msg.is_empty() {
        let (bg, fg) = if adv.toast_is_err {
            (CRIMSON_SOFT, CRIMSON)
        } else {
            (JADE_SOFT, JADE)
        };
        theme::pill(ui, &adv.toast_msg, bg, fg);
        ui.add_space(6.0);
    }

    // Top Oracle Outing Direction Strip (奇门落宫 × 五行补缺微出游建议)
    let outing = crate::metaphysics::deduce_quick_outing_oracle(market);
    theme::xianxia_card(ui, GOLD, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new("🧭 今日出游散步吉方 · 奇门 × 五行微方向")
                    .size(13.5)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            theme::pill(ui, &outing.direction, GOLD_SOFT, GOLD_BRIGHT);
            ui.label(RichText::new(&outing.spot_vibe).size(12.0).color(JADE));
            if ui.small_button("📋 复制出门小计划").clicked() {
                ui.ctx().copy_text(format!(
                    "今日散步吉方：{}｜{}\n{}",
                    outing.direction, outing.spot_vibe, outing.micro_quest
                ));
                adv.set_ok("🧭 已复制今日奇门出游小计划，出门晃悠找灵感吧！".to_string());
            }
            if ui.small_button("🚶 导出灵感散步卡 (WALK_CARD.html)").clicked() {
                let base = crate::creator::CreatorState::storage_dir();
                match crate::metaphysics::export_quick_walk_card_html(market, &base) {
                    Ok(path) => {
                        crate::cosmos::open_path_in_os(&path.display().to_string());
                        adv.set_ok(format!(
                            "🚶 今日灵感散步卡已生成（可离线下载 PNG）：{}",
                            path.display()
                        ));
                        celebrate = true;
                    }
                    Err(e) => adv.set_err(e),
                }
            }
        });
        ui.label(
            RichText::new(&outing.micro_quest)
                .size(11.8)
                .color(TEXT_PARCHMENT),
        );
    });
    ui.add_space(8.0);

    // Top row: Publish new adventure guide + Peer guide pack exchange
    crate::responsive_two_cols!(ui, 760.0, |ui| {
        theme::xianxia_card(ui, JADE, |ui| {
            ui.label(
                RichText::new("✍️ 发布下山历练 / 游玩攻略")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.add_space(4.0);
            let aw = ui.available_width();
            ui.horizontal_wrapped(|ui| {
                ui.label("标题");
                ui.add(
                    egui::TextEdit::singleline(&mut adv.new_title)
                        .desired_width((aw * 0.72).clamp(180.0, 360.0))
                        .hint_text("例：杭州冷门茶山半日游 / 宝藏糖水铺"),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("分类");
                for c in GuideCategory::all() {
                    ui.selectable_value(&mut adv.new_cat, c, c.label());
                }
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("地点");
                ui.add(
                    egui::TextEdit::singleline(&mut adv.new_location)
                        .desired_width((aw * 0.44).clamp(140.0, 260.0))
                        .hint_text("城市/街区/景点"),
                );
                ui.label("推荐");
                ui.add(
                    egui::DragValue::new(&mut adv.new_rating)
                        .range(1..=5)
                        .suffix(" 星"),
                );
            });
            ui.add(
                egui::TextEdit::multiline(&mut adv.new_highlights)
                    .desired_rows(2)
                    .desired_width(f32::INFINITY)
                    .hint_text("亮点玩法、路线节奏、必点美食或体验心得..."),
            );
            let pit_resp = ui.add(
                egui::TextEdit::singleline(&mut adv.new_pitfalls)
                    .desired_width(f32::INFINITY)
                    .hint_text("避坑贴士（如预约、错峰时间、交通提醒 · Enter 发布）"),
            );
            let enter_pub =
                pit_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
            ui.add_space(5.0);
            if theme::jade_button(ui, "📮 发布到下山茶馆").clicked() || enter_pub {
                let cat = adv.new_cat;
                let rate = adv.new_rating;
                let res = adv.state.publish_post(
                    &adv.new_title,
                    cat,
                    &adv.new_location,
                    &adv.new_highlights,
                    &adv.new_pitfalls,
                    rate,
                    author_name,
                );
                match res {
                    Ok(post) => {
                        adv.new_title.clear();
                        adv.new_location.clear();
                        adv.new_highlights.clear();
                        adv.new_pitfalls.clear();
                        adv.set_ok(format!("已发布历练攻略「{}」！", post.title));
                        celebrate = true;
                    }
                    Err(e) => adv.set_err(e),
                }
            }
        });
    }, |ui| {
        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.label(
                RichText::new("📜 道友攻略玉简互通（离线/熟人圈分享）")
                    .size(14.5)
                    .color(VIOLET)
                    .strong(),
            );
            ui.label(
                RichText::new("把你写的游记、探店和避坑攻略导出为 JSON 玉简发给道友，或粘贴道友的攻略玉简导入茶馆一起讨论。")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if ui.small_button("📤 导出我的攻略玉简").clicked() {
                    match adv.state.export_pack(author_name) {
                        Ok((json, path)) => {
                            adv.exported_preview = json;
                            adv.set_ok(format!("已导出攻略玉简至 {}", path.display()));
                        }
                        Err(e) => adv.set_err(e),
                    }
                }
                if !adv.exported_preview.is_empty() && ui.small_button("📋 复制玉简").clicked() {
                    ui.ctx().copy_text(adv.exported_preview.clone());
                    adv.set_ok("已复制攻略玉简 JSON 到剪贴板".into());
                }
            });
            ui.add_space(4.0);
            ui.add(
                egui::TextEdit::multiline(&mut adv.import_json)
                    .desired_rows(3)
                    .desired_width(f32::INFINITY)
                    .hint_text("粘贴道友分享的攻略玉简 JSON..."),
            );
            let import_ready = !adv.import_json.trim().is_empty();
            if ui
                .add_enabled(
                    import_ready,
                    egui::Button::new(RichText::new("📥 导入道友历练攻略").color(theme::BG_DEEP).strong())
                        .fill(GOLD),
                )
                .clicked()
            {
                match adv.state.import_pack(&adv.import_json) {
                    Ok(n) => {
                        adv.import_json.clear();
                        adv.set_ok(format!("已导入 {} 篇道友历练攻略到茶馆！", n));
                        celebrate = true;
                    }
                    Err(e) => adv.set_err(e),
                }
            }
        });
    });

    ui.add_space(10.0);

    // Filter bar & Feed
    theme::xianxia_card(ui, GOLD, |ui| {
        let mut cat_counts = [0usize; 4];
        let mut total_posts_cnt = 0usize;
        for p in adv
            .state
            .user_posts
            .iter()
            .chain(adv.state.imported_posts.iter())
            .chain(cached_starter_guides().iter())
        {
            total_posts_cnt += 1;
            let idx = match p.category {
                GuideCategory::Travel => 0,
                GuideCategory::Food => 1,
                GuideCategory::Play => 2,
                GuideCategory::Tips => 3,
            };
            cat_counts[idx] += 1;
        }
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new("🗺 下山历练茶馆 · 攻略交流流")
                    .size(15.0)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            if ui
                .selectable_label(adv.filter_cat.is_none(), format!("全部 ({})", total_posts_cnt))
                .clicked()
            {
                adv.filter_cat = None;
            }
            for (idx, c) in GuideCategory::all().into_iter().enumerate() {
                if ui
                    .selectable_label(
                        adv.filter_cat == Some(c),
                        format!("{} ({})", c.label(), cat_counts[idx]),
                    )
                    .clicked()
                {
                    adv.filter_cat = Some(c);
                }
            }
            let sw = (ui.available_width() * 0.28).clamp(160.0, 260.0);
            ui.add(
                egui::TextEdit::singleline(&mut adv.search_query)
                    .desired_width(sw)
                    .hint_text("🔍 搜标题 / 地点 / 亮点 / 避坑..."),
            );
            if !adv.search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                adv.search_query.clear();
            }
        });
        ui.add_space(8.0);

        let mut toggle_like_id: Option<String> = None;
        let mut add_comment_req: Option<(String, String)> = None;
        let mut toast_ok_pending: Option<String> = None;
        let mut toast_err_pending: Option<String> = None;

        const STARS: [&str; 6] = ["", "★", "★★", "★★★", "★★★★", "★★★★★"];
        let filter_cat = adv.filter_cat;
        let search_q = adv.search_query.trim().to_lowercase();
        let all_posts: Vec<&AdventurePost> = adv
            .state
            .user_posts
            .iter()
            .chain(adv.state.imported_posts.iter())
            .chain(cached_starter_guides().iter())
            .filter(|p| filter_cat.map(|c| c == p.category).unwrap_or(true))
            .filter(|p| {
                search_q.is_empty()
                    || theme::contains_ignore_case(&p.title, &search_q)
                    || theme::contains_ignore_case(&p.location, &search_q)
                    || theme::contains_ignore_case(&p.highlights, &search_q)
                    || theme::contains_ignore_case(&p.pitfall_tips, &search_q)
            })
            .collect();

        ui.horizontal_wrapped(|ui| {
            theme::pill(
                ui,
                &format!("命中 {} 篇攻略", all_posts.len()),
                AZURE_SOFT,
                AZURE,
            );
            if !all_posts.is_empty() && ui.small_button("📋 复制攻略清单 (MD)").clicked() {
                use std::fmt::Write as _;
                let mut md = format!("# 下山历练攻略清单（{} 篇）\n\n", all_posts.len());
                for p in &all_posts {
                    let s = STARS[(p.rating as usize).min(5)];
                    let _ = writeln!(
                        md,
                        "## [{}] {}（{} · {}）\n- 亮点：{}\n- 避坑：{}\n",
                        p.category.label(),
                        p.title,
                        p.location,
                        s,
                        p.highlights,
                        p.pitfall_tips
                    );
                }
                ui.ctx().copy_text(md);
                toast_ok_pending = Some(format!("已复制 {} 篇历练攻略清单为 Markdown", all_posts.len()));
            }
        });
        ui.add_space(4.0);

        if all_posts.is_empty() {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("当前筛选条件下暂无历练攻略，可清空关键词或发布你的第一篇真实踩点手札。")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
                if (adv.filter_cat.is_some() || !adv.search_query.is_empty())
                    && ui.small_button("🔄 重置筛选").clicked()
                {
                    adv.filter_cat = None;
                    adv.search_query.clear();
                }
            });
        }

        for post in all_posts {
            let liked = adv.state.is_liked(&post.post_id);
            let like_total = post.base_likes + if liked { 1 } else { 0 };
            let stars = STARS[(post.rating as usize).min(5)];

            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::same(10.0))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, post.category.label(), AZURE_SOFT, AZURE);
                        theme::pill(ui, &post.source_badge, GOLD_SOFT, GOLD);
                        ui.label(
                            RichText::new(&post.title)
                                .size(14.5)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        ui.label(
                            RichText::new(format!("{} · {} · {}", stars, post.location, post.author_name))
                                .size(11.0)
                                .color(TEXT_MUTED),
                        );
                    });
                    ui.add_space(4.0);
                    ui.label(
                        RichText::new(format!("✨ 玩法亮点：{}", post.highlights))
                            .size(12.0)
                            .color(TEXT_MAIN),
                    );
                    ui.label(
                        RichText::new(format!("🧭 避坑贴士：{}", post.pitfall_tips))
                            .size(11.5)
                            .color(TEXT_PARCHMENT),
                    );
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        let like_lbl = if liked {
                            format!("👍 已共鸣 ({like_total})")
                        } else {
                            format!("👍 点赞共鸣 ({like_total})")
                        };
                        if ui.small_button(like_lbl).clicked() {
                            toggle_like_id = Some(post.post_id.clone());
                        }
                        if ui.small_button("🌐 导出攻略网页 (HTML)").clicked() {
                            let base = crate::creator::CreatorState::storage_dir();
                            match export_adventure_guide_html(post, &base) {
                                Ok(path) => {
                                    open_path_in_os(&path.display().to_string());
                                    toast_ok_pending = Some(format!(
                                        "攻略网页已生成并在浏览器打开：{}",
                                        path.display()
                                    ));
                                    celebrate = true;
                                }
                                Err(e) => toast_err_pending = Some(e),
                            }
                        }
                        if ui.small_button("📋 复制小红书探店文案").clicked() {
                            let copy = build_adventure_social_copy(post);
                            ui.ctx().copy_text(copy);
                            toast_ok_pending = Some(format!("已复制「{}」的小红书/朋友圈攻略文案！", post.title));
                            celebrate = true;
                        }
                        if ui.small_button("📥 收藏入藏经阁").clicked() {
                            let summary = format!("{}｜避坑：{}", post.highlights, post.pitfall_tips);
                            match market.add_vault_item(
                                &post.title,
                                AssetCategory::Doc,
                                &summary,
                                &post.location,
                                post.category.label(),
                                &format!("下山茶馆收藏 · {}", post.author_name),
                            ) {
                                Ok(_) => {
                                    toast_ok_pending = Some(format!("已将攻略「{}」收入藏经阁！", post.title));
                                    celebrate = true;
                                }
                                Err(e) => toast_err_pending = Some(e),
                            }
                        }
                    });

                    // Comments section
                    if let Some(comments) = adv.state.comments_by_post.get(&post.post_id) {
                        if !comments.is_empty() {
                            ui.add_space(4.0);
                            for cm in comments.iter().take(4) {
                                ui.label(
                                    RichText::new(format!("  💬 {}：{}", cm.author, cm.body))
                                        .size(11.5)
                                        .color(JADE),
                                );
                            }
                        }
                    }
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        if !adv.comment_drafts.contains_key(&post.post_id) {
                            adv.comment_drafts
                                .insert(post.post_id.clone(), String::new());
                        }
                        let draft = adv.comment_drafts.get_mut(&post.post_id).unwrap();
                        let input_w = (ui.available_width() - 96.0).clamp(180.0, 420.0);
                        let resp = ui.add(
                            egui::TextEdit::singleline(draft)
                                .desired_width(input_w)
                                .hint_text("写一条补充攻略、踩坑提醒或打卡心得（Enter 发送）..."),
                        );
                        let enter =
                            resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                        if ui.small_button("发送跟帖").clicked() || enter {
                            if !draft.trim().is_empty() {
                                let body = std::mem::take(draft);
                                add_comment_req = Some((post.post_id.clone(), body));
                            }
                        }
                    });
                });
            ui.add_space(8.0);
        }

        if let Some(pid) = toggle_like_id {
            adv.state.toggle_like(&pid);
        }
        if let Some((pid, body)) = add_comment_req {
            if adv.state.add_comment(&pid, author_name, &body).is_ok() {
                adv.set_ok("已添加攻略跟帖！".into());
                celebrate = true;
            }
        }
        if let Some(msg) = toast_ok_pending {
            adv.set_ok(msg);
        }
        if let Some(err) = toast_err_pending {
            adv.set_err(err);
        }
    });

    celebrate
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn publish_like_and_comment_work() {
        let mut st = AdventureState::default();
        let post = st
            .publish_post(
                "西湖晨走茶线",
                GuideCategory::Travel,
                "杭州",
                "清晨人少茶香",
                "带把伞",
                5,
                "青云散修",
            )
            .unwrap();
        assert_eq!(st.user_posts.len(), 1);
        assert!(st.toggle_like(&post.post_id));
        assert!(st.is_liked(&post.post_id));
        assert!(st.add_comment(&post.post_id, "道友甲", "很实用！").is_ok());
        assert_eq!(st.comments_by_post.get(&post.post_id).unwrap().len(), 1);
    }

    #[test]
    fn adventure_pack_export_and_import_roundtrips() {
        let mut st = AdventureState::default();
        st.publish_post(
            "巷子糖水铺",
            GuideCategory::Food,
            "广州",
            "陈皮红豆沙绝佳",
            "晚九点前去",
            5,
            "寻味道友",
        )
        .unwrap();
        let (json, _) = st.export_pack("寻味道友").unwrap();
        let mut receiver = AdventureState::default();
        let imported = receiver.import_pack(&json).unwrap();
        assert_eq!(imported, 1);
        assert_eq!(receiver.imported_posts[0].title, "巷子糖水铺");
    }

    #[test]
    fn adventure_html_guide_and_social_copy_export_cleanly() {
        let post = builtin_starter_guides()[0].clone();
        let copy = build_adventure_social_copy(&post);
        assert!(copy.contains(&post.title));
        assert!(copy.contains("#探店攻略"));

        let tmp = std::env::temp_dir().join(format!("muse_adv_html_{}", now_epoch()));
        let path = export_adventure_guide_html(&post, &tmp).expect("html exported");
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains(&post.title));
        assert!(html.contains("copyNote()"));
        let _ = std::fs::remove_dir_all(&tmp);
    }
}

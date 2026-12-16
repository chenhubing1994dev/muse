use crate::market::{AssetCategory, MarketState};
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, RichText, Rounding, Stroke};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SparkNote {
    pub id: String,
    pub text: String,
    pub tag: String,
    pub created_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FusedIdea {
    pub id: String,
    pub title: String,
    pub ingredient_a: String,
    pub ingredient_b: String,
    pub twist_card: String,
    pub spark_summary: String,
    pub value_path: String,
    pub positive_note: String,
    pub created_at_epoch: u64,
}

pub struct TwistCard {
    pub name: &'static str,
    pub angle: &'static str,
    pub value_hint: &'static str,
}

pub const TWIST_CARDS: &[TwistCard] = &[
    TwistCard {
        name: "小而美数字珍藏",
        angle: "整理成开箱即用的清单、模板、源码或电子手札，解决一个具体小痛点。",
        value_hint: "可先上架「下山市集」打磨卖点，再作为轻量数字产品/资料包对外变现。",
    },
    TwistCard {
        name: "60 秒真实故事分享",
        angle: "把踩坑过程或治愈瞬间做成真实图文/短视频，用真诚体验打动同好。",
        value_hint: "沉淀个人口碑与精准同道中人，自然带来咨询、接单或好物推荐收益。",
    },
    TwistCard {
        name: "极简效率小工具",
        angle: "把重复劳动缩成一键脚本或迷你工具，帮同行每天省下 15 分钟。",
        value_hint: "先在藏经阁沉淀原型，再作为付费脚本/定制自动化服务交付给有需要的人。",
    },
    TwistCard {
        name: "反向减法玩法",
        angle: "把这件事里最让人嫌麻烦的一半直接砍掉，只留下最爽、最核心的 10 分钟体验。",
        value_hint: "“省心极简版”往往是最容易被用户主动买单和口碑转发的差异化切口。",
    },
    TwistCard {
        name: "送给道友的暖心礼",
        angle: "假设这是做给一位挚友的贴心礼物，你会怎么让它更有温度和惊喜感？",
        value_hint: "有温度的作品天然带传播力，适合在坊市、社群和熟人圈建立长期信任复利。",
    },
    TwistCard {
        name: "本地 AI 赋能升级",
        angle: "结合你的本地大模型与自动化流程，让原本手工干的活变成半自动共创。",
        value_hint: "大幅拉高单位时间产出，把省下来的精力投入更有创造力的赚钱主线。",
    },
];

pub struct SerendipityCard {
    pub badge: &'static str,
    pub title: &'static str,
    pub prompt: &'static str,
    pub joy_note: &'static str,
}

pub const SERENDIPITY_CARDS: &[SerendipityCard] = &[
    SerendipityCard {
        badge: "味觉奇遇",
        title: "解锁一道陌生烟火味",
        prompt: "今天路过一家没进过的小馆或茶饮店，点菜单上名字最让你好奇的那一道。",
        joy_note: "生活的新鲜感，常常藏在一次小小的味觉冒险里。",
    },
    SerendipityCard {
        badge: "光影奇遇",
        title: "收集三束路过的光",
        prompt: "出门或走到窗边，拍下 3 张你平时天天路过却从没认真看过的云影、树叶或街角灯光。",
        joy_note: "能看见微光的人，走到哪里都不会觉得日子枯燥。",
    },
    SerendipityCard {
        badge: "生财奇遇",
        title: "把旧经验标个价",
        prompt: "挑一件你已经很熟练的小技能（写脚本、挑食材、做PPT、排路线），写下“如果有人花 29 元买它，我能交付哪 3 样东西”。",
        joy_note: "你习以为常的经验，对正在卡壳的人来说可能价值千金。",
    },
    SerendipityCard {
        badge: "人间奇遇",
        title: "发一张无目的的有趣照片",
        prompt: "给一位好久没联系的朋友发一张今天看到的有趣画面，只说一句“刚看到这个突然想起你”。",
        joy_note: "不带功利心的轻问候，最容易收获意想不到的温暖回应。",
    },
    SerendipityCard {
        badge: "藏经奇遇",
        title: "给旧笔记写一句金句",
        prompt: "翻出你以前收藏的一篇文档或代码，用一句外行也能听懂的大白话总结它最值钱的地方。",
        joy_note: "能把复杂事讲简单，本身就是超强的变现与表达能力。",
    },
    SerendipityCard {
        badge: "身心奇遇",
        title: "给自己泡一杯仪式感热饮",
        prompt: "不看消息的 5 分钟，泡一杯陈皮茶、热可可或温柠檬水，慢慢喝完再继续。",
        joy_note: "先把自己照顾舒服了，好点子和好运气才会源源不断。",
    },
];

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct InspirationState {
    pub sparks: Vec<SparkNote>,
    pub fused_ideas: Vec<FusedIdea>,
    pub serendipity_stamps: u32,
    pub current_serendipity_idx: usize,
    pub twist_seed: usize,
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

impl InspirationState {
    pub fn storage_path() -> PathBuf {
        let dir = std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"));
        dir.join("immortal_inspiration_state.json")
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

    pub fn add_spark(&mut self, text: &str, tag: &str) -> Result<SparkNote, String> {
        let clean = text.trim();
        if clean.is_empty() {
            return Err("灵光内容不能为空".into());
        }
        let note = SparkNote {
            id: format!("spark_{}_{}", now_epoch(), self.sparks.len() + 1),
            text: clean.to_string(),
            tag: if tag.trim().is_empty() {
                "随手灵光".into()
            } else {
                tag.trim().to_string()
            },
            created_at_epoch: now_epoch(),
        };
        self.sparks.insert(0, note.clone());
        self.sparks.truncate(60);
        self.save();
        Ok(note)
    }

    /// Fuses two ingredients + a random TwistCard into a concrete, upbeat, value-creating idea.
    pub fn fuse_idea(&mut self, ing_a: &str, ing_b: &str) -> Result<FusedIdea, String> {
        let a = ing_a.trim();
        let b = ing_b.trim();
        if a.is_empty() || b.is_empty() {
            return Err("请先填入或选取两味灵感原料再开炉碰撞".into());
        }
        self.twist_seed = self.twist_seed.wrapping_add(1);
        let twist = &TWIST_CARDS[(self.twist_seed + a.len() + b.len()) % TWIST_CARDS.len()];
        let idea = FusedIdea {
            id: format!("idea_{}_{}", now_epoch(), self.fused_ideas.len() + 1),
            title: format!("【{}】{} × {}", twist.name, a, b),
            ingredient_a: a.to_string(),
            ingredient_b: b.to_string(),
            twist_card: twist.name.to_string(),
            spark_summary: format!(
                "把「{}」与「{}」跨界融合，套用「{}」视角：{}",
                a, b, twist.name, twist.angle
            ),
            value_path: twist.value_hint.to_string(),
            positive_note: "好点子不用一步完美，先做出一个让自己开心的小样，价值和收益会顺着热爱生长。".into(),
            created_at_epoch: now_epoch(),
        };
        self.fused_ideas.insert(0, idea.clone());
        self.fused_ideas.truncate(24);
        self.save();
        Ok(idea)
    }

    /// Picks two distinct sparks or vault items to auto-ferment into a fresh combination.
    pub fn pick_ferment_pair(&mut self, market: &MarketState) -> (String, String) {
        let mut pool: Vec<String> = self.sparks.iter().map(|s| s.text.clone()).collect();
        for v in &market.vault {
            pool.push(v.title.clone());
        }
        if pool.len() < 2 {
            pool.extend([
                "药食同源治愈糖水手札".to_string(),
                "极简本地 AI 效率小工具".to_string(),
                "周末冷门城市漫步路线".to_string(),
                "个人踩坑复盘清单".to_string(),
            ]);
        }
        self.twist_seed = self.twist_seed.wrapping_add(1);
        let i1 = self.twist_seed % pool.len();
        let i2 = (self.twist_seed + 1 + (pool.len() / 2).max(1)) % pool.len();
        let i2 = if i2 == i1 { (i1 + 1) % pool.len() } else { i2 };
        (pool[i1].clone(), pool[i2].clone())
    }

    pub fn next_serendipity(&mut self) -> &'static SerendipityCard {
        self.current_serendipity_idx =
            (self.current_serendipity_idx + 1) % SERENDIPITY_CARDS.len();
        self.save();
        &SERENDIPITY_CARDS[self.current_serendipity_idx]
    }

    pub fn stamp_serendipity(&mut self) -> u32 {
        self.serendipity_stamps += 1;
        self.save();
        self.serendipity_stamps
    }

    /// Exports a browsable HTML Inspiration & Idea Gallery (`creator_shop/INSPIRATION_GALLERY.html`)
    /// so visitors can explore captured sparks & fused ideas directly from `PORTAL.html`.
    pub fn export_inspiration_gallery_html(
        &self,
        base_dir: &std::path::Path,
    ) -> Result<PathBuf, String> {
        let esc = |s: &str| {
            s.replace('&', "&amp;")
                .replace('<', "&lt;")
                .replace('>', "&gt;")
                .replace('"', "&quot;")
                .replace('\'', "&#39;")
        };
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建灵感画廊目录失败: {e}"))?;

        let ideas_html = if self.fused_ideas.is_empty() {
            "<p class=\"empty\">暂无跨界发酵创意，去天机灵感炉碰撞出你的第一个好点子吧！</p>".to_string()
        } else {
            self.fused_ideas
                .iter()
                .map(|idea| {
                    format!(
                        "<article class=\"idea-card\"><h3>{}</h3><p class=\"summary\">{}</p><div class=\"meta\"><span>💡 {}</span></div><p class=\"pos\">{}</p></article>",
                        esc(&idea.title),
                        esc(&idea.spark_summary),
                        esc(&idea.value_path),
                        esc(&idea.positive_note),
                    )
                })
                .collect::<Vec<_>>()
                .join("\n      ")
        };

        let sparks_html = if self.sparks.is_empty() {
            "<p class=\"empty\">灵光匣尚空，随时记下让你眼前一亮的念头。</p>".to_string()
        } else {
            self.sparks
                .iter()
                .rev()
                .take(40)
                .map(|sp| {
                    format!(
                        "<div class=\"spark\"><span class=\"tag\">{}</span><span>{}</span></div>",
                        esc(&sp.tag),
                        esc(&sp.text)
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
<title>万道灵感与创意精选画廊</title>
<style>
  :root {{ --bg:#0c1018; --card:#151c29; --gold:#e8c470; --jade:#5cd1a4; --violet:#b894ff; --text:#eef2f8; --muted:#9aa8be; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:32px 20px 56px; background:radial-gradient(circle at top,#1c2438 0%,var(--bg) 68%);
          color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
  .wrap {{ max-width:920px; margin:0 auto; }}
  header {{ text-align:center; margin-bottom:28px; }}
  .badge {{ display:inline-block; padding:4px 14px; border-radius:999px; font-size:12px;
            background:rgba(184,148,255,0.14); color:var(--violet); border:1px solid rgba(184,148,255,0.35); }}
  h1 {{ margin:12px 0 8px; font-size:30px; color:var(--gold); letter-spacing:1px; }}
  .sub {{ color:var(--muted); font-size:14px; margin:0; }}
  .stats {{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin:24px 0 30px; }}
  .stat {{ background:rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.08); border-radius:14px; padding:16px; text-align:center; }}
  .stat b {{ display:block; font-size:24px; color:var(--gold); }}
  .stat span {{ font-size:12px; color:var(--muted); }}
  h2 {{ font-size:18px; color:var(--jade); margin:24px 0 12px; }}
  .ideas {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:14px; }}
  .idea-card {{ background:var(--card); border:1px solid rgba(232,196,112,0.28); border-radius:14px; padding:18px; }}
  .idea-card h3 {{ margin:0 0 8px; font-size:16px; color:var(--gold); }}
  .summary {{ margin:0 0 10px; font-size:13.5px; line-height:1.65; color:#dce4f0; }}
  .meta {{ font-size:12px; color:var(--jade); margin-bottom:6px; }}
  .pos {{ margin:0; font-size:12px; color:var(--muted); }}
  .sparks {{ display:flex; flex-direction:column; gap:8px; }}
  .spark {{ background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.07); border-radius:10px;
            padding:10px 14px; font-size:13.5px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
  .tag {{ font-size:11.5px; padding:2px 8px; border-radius:999px; background:rgba(92,209,164,0.14); color:var(--jade); }}
  .empty {{ color:var(--muted); font-size:13.5px; }}
  footer {{ margin-top:38px; text-align:center; font-size:12px; color:var(--muted); }}
  a.back {{ color:var(--gold); text-decoration:none; }}
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <span class="badge">⚡ 天机灵感炉 · 真实灵感归档</span>
      <h1>我的灵感与创意精选画廊</h1>
      <p class="sub">零束缚捕捉每一个闪光念头，发酵为真正能创造价值的好作品</p>
    </header>
    <section class="stats">
      <div class="stat"><b>{spark_cnt}</b><span>累计捕获灵光</span></div>
      <div class="stat"><b>{idea_cnt}</b><span>跨界发酵创意</span></div>
      <div class="stat"><b>{stamp_cnt}</b><span>奇遇探索印章</span></div>
    </section>
    <h2>🔮 跨界发酵创意库</h2>
    <section class="ideas">
      {ideas_html}
    </section>
    <h2>✨ 近期灵光碎片</h2>
    <section class="sparks">
      {sparks_html}
    </section>
    <footer>
      <a class="back" href="PORTAL.html">← 返回万道个人数字门户</a> ｜ 万道纪元 · Muse Immortal
    </footer>
  </div>
</body>
</html>"#,
            spark_cnt = self.sparks.len(),
            idea_cnt = self.fused_ideas.len(),
            stamp_cnt = self.serendipity_stamps,
            ideas_html = ideas_html,
            sparks_html = sparks_html,
        );
        let out_path = out_dir.join("INSPIRATION_GALLERY.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入灵感画廊失败: {e}"))?;
        Ok(out_path)
    }

    /// Exports all captured sparks & fused ideas as an Obsidian/Notion-ready Markdown book.
    pub fn export_inspiration_markdown(
        &self,
        base_dir: &std::path::Path,
    ) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建手札目录失败: {e}"))?;
        let mut md = format!(
            "# ⚡ 万道纪元 · 我的灵感与创意手札\n\n> 累计灵光：{} 条 ｜ 跨界发酵创意：{} 个 ｜ 奇遇印章：{} 枚\n\n",
            self.sparks.len(),
            self.fused_ideas.len(),
            self.serendipity_stamps
        );
        md.push_str("## 🔮 跨界发酵创意库\n\n");
        if self.fused_ideas.is_empty() {
            md.push_str("（暂无发酵创意，随时在天机灵感炉碰撞出你的第一个点子！）\n\n");
        } else {
            for (i, idea) in self.fused_ideas.iter().enumerate() {
                md.push_str(&format!(
                    "### {}. {}\n- **灵感概要**：{}\n- **价值与变现切口**：{}\n- **正能量寄语**：{}\n\n",
                    i + 1,
                    idea.title,
                    idea.spark_summary,
                    idea.value_path,
                    idea.positive_note
                ));
            }
        }
        md.push_str("## ⚡ 随手灵光匣\n\n");
        if self.sparks.is_empty() {
            md.push_str("（灵光匣尚空，随时 3 秒记下你的好念头！）\n");
        } else {
            for sp in &self.sparks {
                md.push_str(&format!("- **[{}]** {}\n", sp.tag, sp.text));
            }
        }
        let path = out_dir.join("INSPIRATION_BOOK.md");
        std::fs::write(&path, md).map_err(|e| format!("写入灵感手札失败: {e}"))?;
        Ok(path)
    }
}

pub struct InspirationRuntime {
    pub state: InspirationState,
    pub spark_input: String,
    pub spark_tag: String,
    pub search_query: String,
    pub ing_a_input: String,
    pub ing_b_input: String,
    pub toast_msg: String,
    pub toast_is_err: bool,
    pub wuxing_filter: Option<crate::metaphysics::WuXing>,
    pub puzzle_step: usize,
}

impl InspirationRuntime {
    pub fn new() -> Self {
        Self {
            state: InspirationState::load(),
            spark_input: String::new(),
            spark_tag: "随手灵光".to_string(),
            search_query: String::new(),
            ing_a_input: "本地 AI 自动化小工具".to_string(),
            ing_b_input: "药食同源轻养生食谱".to_string(),
            toast_msg: String::new(),
            toast_is_err: false,
            wuxing_filter: None,
            puzzle_step: 0,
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

pub struct InspirationOutcome {
    pub celebrate: bool,
    pub ask_llm_prompt: Option<String>,
    pub send_to_creator: Option<FusedIdea>,
}

pub fn render_inspiration_tab(
    ui: &mut egui::Ui,
    rt: &mut InspirationRuntime,
    market: &mut MarketState,
    reading: &crate::metaphysics::MetaphysicsReading,
) -> InspirationOutcome {
    let mut out = InspirationOutcome {
        celebrate: false,
        ask_llm_prompt: None,
        send_to_creator: None,
    };

    if !rt.toast_msg.is_empty() {
        let (bg, fg) = if rt.toast_is_err {
            (CRIMSON_SOFT, CRIMSON)
        } else {
            (JADE_SOFT, JADE)
        };
        theme::pill(ui, &rt.toast_msg, bg, fg);
        ui.add_space(6.0);
    }

    // True 2-column responsive masonry: Left = 灵光匣 + 融合点子, Right = 天机灵感炉 + 山海奇遇盲盒
    crate::responsive_two_cols!(
        ui,
        820.0,
        |left| {
            theme::xianxia_card(left, JADE, |ui| {
            ui.label(
                RichText::new("⚡ 灵光匣 · 随手记念头，自动发酵")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.label(
                RichText::new("零束缚、零整理压力：冒出任何好点子、怪念头或赚钱灵感，3 秒丢进来，随时随机捞两条碰撞惊喜。")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut rt.spark_input)
                        .desired_width(240.0)
                        .hint_text("例：把我的踩坑脚本打包成小工具 / 拍探店短片..."),
                );
                if theme::jade_button(ui, "丢入灵光匣").clicked() {
                    let txt = rt.spark_input.clone();
                    let tag = rt.spark_tag.clone();
                    match rt.state.add_spark(&txt, &tag) {
                        Ok(_) => {
                            rt.spark_input.clear();
                            rt.set_ok("已收入灵光匣，静待发酵出惊喜！".into());
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut rt.search_query)
                        .desired_width(180.0)
                        .hint_text("🔍 检索灵光/创意关键词..."),
                );
                if ui.small_button("📖 导出灵感手札 (MD)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match rt.state.export_inspiration_markdown(&base) {
                        Ok(path) => {
                            #[cfg(target_os = "windows")]
                            {
                                let _ = std::process::Command::new("cmd")
                                    .args(["/C", "start", "", &path.display().to_string()])
                                    .spawn();
                            }
                            rt.set_ok(format!("灵感手札已导出至 {}", path.display()));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.small_button("🌐 导出灵感画廊 (HTML)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match rt.state.export_inspiration_gallery_html(&base) {
                        Ok(path) => {
                            crate::cosmos::open_path_in_os(&path.display().to_string());
                            rt.set_ok(format!(
                                "灵感画廊已生成并在浏览器打开（门户将自动收录）：{}",
                                path.display()
                            ));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.small_button("📰 合成五行微刊 (SPARK_DIGEST.md)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    let snap = crate::models::ImmortalSnapshot::default();
                    let market = crate::market::MarketState::load();
                    let fun = crate::gameplay::FunState::load();
                    let zen = crate::zen_fusion::ZenFusionState::load();
                    let profile = crate::metaphysics::MetaphysicsProfile::load();
                    let reading = crate::metaphysics::deduce_personal_reading(
                        &snap, &rt.state, &market, &fun, &zen, &profile,
                    );
                    match crate::metaphysics::export_wuxing_spark_digest_md(
                        &rt.state, &reading, &base,
                    ) {
                        Ok((path, md)) => {
                            ui.ctx().copy_text(md);
                            crate::cosmos::open_path_in_os(&path.display().to_string());
                            rt.set_ok(format!(
                                "📰 五行灵感微刊已生成并复制 Markdown：{}",
                                path.display()
                            ));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                if ui.selectable_label(rt.wuxing_filter.is_none(), "🌌 全部").clicked() {
                    rt.wuxing_filter = None;
                }
                for (wx, lbl) in [
                    (crate::metaphysics::WuXing::Wood, "🌿木·创意"),
                    (crate::metaphysics::WuXing::Fire, "🔥火·表达"),
                    (crate::metaphysics::WuXing::Earth, "⛰土·落地"),
                    (crate::metaphysics::WuXing::Metal, "⚔金·提炼"),
                    (crate::metaphysics::WuXing::Water, "💧水·洞察"),
                ] {
                    if ui
                        .selectable_label(rt.wuxing_filter == Some(wx), lbl)
                        .clicked()
                    {
                        rt.wuxing_filter = Some(wx);
                    }
                }
                if rt.state.sparks.len() >= 2 && ui.small_button("🧩 跨五行拼旧灵光").clicked() {
                    if let Some((a, b, summary)) = crate::metaphysics::deduce_wuxing_spark_puzzle(
                        &rt.state.sparks,
                        reading,
                        rt.puzzle_step,
                    ) {
                        rt.puzzle_step = rt.puzzle_step.wrapping_add(1);
                        rt.ing_a_input = a.clone();
                        rt.ing_b_input = b.clone();
                        let _ = rt.state.fuse_idea(&a, &b);
                        rt.set_ok(format!("🧩 已完成跨五行拼图并入创意库：{}", summary));
                        out.celebrate = true;
                    }
                }
            });
            ui.add_space(4.0);
            let q_lower = rt.search_query.trim().to_lowercase();
            if rt.state.sparks.is_empty() {
                ui.label(
                    RichText::new("匣中尚空。随时在上方或迷你悬浮挂件里丢进一句随想。")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            } else {
                for sp in rt
                    .state
                    .sparks
                    .iter()
                    .filter(|s| {
                        let wx_ok = rt
                            .wuxing_filter
                            .map(|f| crate::metaphysics::classify_spark_wuxing(&s.text, &s.tag) == f)
                            .unwrap_or(true);
                        let q_ok = q_lower.is_empty()
                            || s.text.to_lowercase().contains(&q_lower)
                            || s.tag.to_lowercase().contains(&q_lower);
                        wx_ok && q_ok
                    })
                    .take(5)
                {
                    let sp_wx = crate::metaphysics::classify_spark_wuxing(&sp.text, &sp.tag);
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, sp_wx.name(), GOLD_SOFT, GOLD_BRIGHT);
                        theme::pill(ui, &sp.tag, AZURE_SOFT, AZURE);
                        ui.label(RichText::new(&sp.text).size(12.0).color(TEXT_MAIN));
                        if ui.small_button("填为原料A").clicked() {
                            rt.ing_a_input = sp.text.clone();
                        }
                        if ui.small_button("填为原料B").clicked() {
                            rt.ing_b_input = sp.text.clone();
                        }
                    });
                }
            }
            });

            left.add_space(10.0);
            theme::xianxia_card(left, VIOLET, |ui| {
                ui.label(
                    RichText::new(format!(
                        "💎 炼出的高价值灵感与生财草案（{} 条）",
                        rt.state.fused_ideas.len()
                    ))
                    .size(14.5)
                    .color(VIOLET)
                    .strong(),
                );
                ui.add_space(6.0);
                if rt.state.fused_ideas.is_empty() {
                    ui.label(
                        RichText::new("点击右侧「炼化灵感与生财草图」，碰撞出你的第一个跨界点子吧！")
                            .size(12.0)
                            .color(TEXT_MUTED),
                    );
                } else {
                    let q_lower = rt.search_query.trim().to_lowercase();
                    let ideas: Vec<FusedIdea> = rt
                        .state
                        .fused_ideas
                        .iter()
                        .filter(|i| {
                            q_lower.is_empty()
                                || i.title.to_lowercase().contains(&q_lower)
                                || i.spark_summary.to_lowercase().contains(&q_lower)
                                || i.value_path.to_lowercase().contains(&q_lower)
                        })
                        .take(4)
                        .cloned()
                        .collect();
                    for idea in &ideas {
                        egui::Frame::none()
                            .fill(BG_CARD_ALT)
                            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                            .rounding(Rounding::same(8.0))
                            .inner_margin(egui::Margin::same(10.0))
                            .show(ui, |ui| {
                                ui.label(
                                    RichText::new(&idea.title)
                                        .size(13.5)
                                        .color(GOLD_BRIGHT)
                                        .strong(),
                                );
                                ui.label(
                                    RichText::new(&idea.spark_summary)
                                        .size(11.5)
                                        .color(TEXT_MAIN),
                                );
                                ui.label(
                                    RichText::new(format!("价值与变现切口：{}", idea.value_path))
                                        .size(11.5)
                                        .color(JADE),
                                );
                                ui.label(
                                    RichText::new(format!("正能量寄语：{}", idea.positive_note))
                                        .size(11.0)
                                        .color(TEXT_PARCHMENT),
                                );
                                ui.add_space(5.0);
                                ui.horizontal_wrapped(|ui| {
                                    if ui.small_button("一键送入造物坊打包变现").clicked() {
                                        out.send_to_creator = Some(idea.clone());
                                        out.celebrate = true;
                                    }
                                    if ui.small_button("收入藏经阁").clicked() {
                                        let sum = format!("{}｜变现思路：{}", idea.spark_summary, idea.value_path);
                                        if market
                                            .add_vault_item(
                                                &idea.title,
                                                AssetCategory::Treasure,
                                                &sum,
                                                "inspiration://tiandao_furnace",
                                                &idea.twist_card,
                                                "天机灵感炉原创",
                                            )
                                            .is_ok()
                                        {
                                            rt.set_ok(format!("已将「{}」收入藏经阁，随时可去 Ctrl+3 下山摆摊！", idea.title));
                                            out.celebrate = true;
                                        }
                                    }
                                    if ui.small_button("本地AI展开方案").clicked() {
                                        out.ask_llm_prompt = Some(format!(
                                            "请帮我把这个跨界灵感展开成一个轻松好玩、能在现实中创造真实价值甚至赚到第一笔钱的 3 步小方案（包含最小成品形态、定价/变现建议和一句鼓励的话）：\n{}\n{}\n{}",
                                            idea.title, idea.spark_summary, idea.value_path
                                        ));
                                        rt.set_ok("已唤醒本地大模型为你展开执行与生财方案...".into());
                                    }
                                });
                            });
                        ui.add_space(6.0);
                    }
                }
            });
        },
        |right| {
            theme::xianxia_card(right, GOLD, |ui| {
            ui.label(
                RichText::new("🔮 天机灵感炉 · 跨界炼想法与生财切口")
                    .size(14.5)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            ui.label(
                RichText::new("把两件看似不相关的灵感/藏经阁资产 + 一张天机变数卡丢进炉中，炼出既有意思又能创造真实价值的好点子：")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.label("原料 A");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.ing_a_input).desired_width(240.0),
                );
            });
            ui.horizontal(|ui| {
                ui.label("原料 B");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.ing_b_input).desired_width(240.0),
                );
            });
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                if ui.button("🎲 从灵光匣/藏经阁随机发酵配对").clicked() {
                    let (a, b) = rt.state.pick_ferment_pair(market);
                    rt.ing_a_input = a;
                    rt.ing_b_input = b;
                    rt.set_ok("已为你随机捞出两味跨界原料，点击开炉碰撞！".into());
                }
                if theme::gold_button(ui, "✨ 炼化灵感与生财草图").clicked() {
                    let a = rt.ing_a_input.clone();
                    let b = rt.ing_b_input.clone();
                    match rt.state.fuse_idea(&a, &b) {
                        Ok(idea) => {
                            rt.set_ok(format!("灵感出炉：{}！", idea.title));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
            });

            right.add_space(10.0);
            theme::xianxia_card(right, AZURE, |ui| {
            let card = &SERENDIPITY_CARDS[rt.state.current_serendipity_idx % SERENDIPITY_CARDS.len()];
            let destined = crate::metaphysics::deduce_destined_serendipity(
                reading,
                &rt.state,
                market,
                rt.state.current_serendipity_idx,
            );
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new("☯ 命盘定向撞灵感 · 山海奇遇彩蛋")
                        .size(14.5)
                        .color(AZURE)
                        .strong(),
                );
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    theme::pill(
                        ui,
                        &format!("已点亮 {} 枚奇遇印章", rt.state.serendipity_stamps),
                        GOLD_SOFT,
                        GOLD,
                    );
                });
            });
            ui.label(
                RichText::new("不再纯随机抽签：结合当下时辰奇门吉门与你的真实藏经阁/灵光素材，撞出此刻最顺手的跨界点子！")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.2_f32, JADE))
                .rounding(Rounding::same(10.0))
                .inner_margin(egui::Margin::same(10.0))
                .show(ui, |ui| {
                    theme::pill(ui, &destined.badge, JADE_SOFT, JADE);
                    ui.add_space(3.0);
                    ui.label(
                        RichText::new(&destined.title)
                            .size(14.0)
                            .color(GOLD_BRIGHT)
                            .strong(),
                    );
                    ui.label(
                        RichText::new(&destined.collision_source)
                            .size(11.0)
                            .color(AZURE),
                    );
                    ui.add_space(3.0);
                    ui.label(
                        RichText::new(&destined.prompt)
                            .size(12.2)
                            .color(TEXT_MAIN),
                    );
                    ui.label(
                        RichText::new(&destined.fun_nudge)
                            .size(11.5)
                            .color(TEXT_PARCHMENT),
                    );
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("⚡ 把定向奇遇收入灵光匣").clicked() {
                            let text = format!("{} — {}", destined.title, destined.prompt);
                            let _ = rt.state.add_spark(&text, "命盘奇遇");
                            rt.set_ok("☯ 已将命盘定向撞出的灵光收入灵光匣！".to_string());
                            out.celebrate = true;
                        }
                        if ui.small_button("☯ 换一撞个人奇遇").clicked() {
                            let _ = rt.state.next_serendipity();
                            rt.set_ok("已按时辰吉门与你的真实素材换出新一撞灵光！".to_string());
                        }
                    });
                });
            ui.add_space(8.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.2_f32, GOLD))
                .rounding(Rounding::same(10.0))
                .inner_margin(egui::Margin::same(12.0))
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        theme::pill(ui, card.badge, JADE_SOFT, JADE);
                        ui.label(
                            RichText::new(card.title)
                                .size(15.0)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                    });
                    ui.add_space(6.0);
                    ui.label(
                        RichText::new(card.prompt)
                            .size(13.0)
                            .color(TEXT_MAIN),
                    );
                    ui.add_space(6.0);
                    ui.label(
                        RichText::new(format!("☀ {}", card.joy_note))
                            .size(11.5)
                            .color(TEXT_PARCHMENT),
                    );
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        if ui.button("🔄 换一张奇遇盲盒").clicked() {
                            let next = rt.state.next_serendipity();
                            rt.set_ok(format!("已换到新奇遇：「{}」", next.title));
                        }
                        if theme::jade_button(ui, "✨ 玩得很开心，点亮一枚奇遇印章").clicked() {
                            let total = rt.state.stamp_serendipity();
                            rt.set_ok(format!("太棒啦！已点亮第 {} 枚山海奇遇快乐印章！", total));
                            out.celebrate = true;
                        }
                    });
                });
            });
        },
    );

    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spark_and_idea_fusion_work() {
        let mut st = InspirationState::default();
        st.add_spark("做个治愈系桌宠", "产品").unwrap();
        st.add_spark("广式陈皮红豆沙", "美食").unwrap();
        assert_eq!(st.sparks.len(), 2);

        let idea = st.fuse_idea("做个治愈系桌宠", "广式陈皮红豆沙").unwrap();
        assert!(idea.title.contains("做个治愈系桌宠"));
        assert!(!idea.value_path.is_empty());
        assert_eq!(st.fused_ideas.len(), 1);
    }

    #[test]
    fn serendipity_cycles_and_stamps() {
        let mut st = InspirationState::default();
        let c1 = st.next_serendipity();
        let c2 = st.next_serendipity();
        assert_ne!(c1.title, c2.title);
        assert_eq!(st.stamp_serendipity(), 1);
    }

    #[test]
    fn export_inspiration_markdown_writes_sparks_and_ideas() {
        let mut st = InspirationState::default();
        st.add_spark("周末露营咖啡车", "副业").unwrap();
        st.fuse_idea("露营咖啡", "极简清单").unwrap();
        let tmp = std::env::temp_dir().join("muse_insp_md_test");
        let path = st.export_inspiration_markdown(&tmp).expect("md exported");
        let md = std::fs::read_to_string(&path).unwrap();
        assert!(md.contains("周末露营咖啡车"));
        assert!(md.contains("露营咖啡"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn export_inspiration_gallery_html_writes_ideas_and_sparks() {
        let mut st = InspirationState::default();
        st.add_spark("周末露营咖啡车", "副业").unwrap();
        st.fuse_idea("露营咖啡", "极简清单").unwrap();
        let tmp = std::env::temp_dir().join("muse_insp_gallery_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = st.export_inspiration_gallery_html(&tmp).expect("gallery exported");
        assert!(path.exists());
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("周末露营咖啡车"));
        assert!(html.contains("露营咖啡"));
        assert!(html.contains("PORTAL.html"));
        let _ = std::fs::remove_dir_all(&tmp);
    }
}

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

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct CreatorState {
    pub packs: Vec<DigitalProductPack>,
    pub income_records: Vec<IncomeRecord>,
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
            exported_dir: None,
            created_at_epoch: now_epoch(),
        };
        self.packs.insert(0, pack.clone());
        self.save();
        Ok(pack)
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

        std::fs::write(out_dir.join("DELIVERABLE.md"), deliverable_md)
            .map_err(|e| format!("写入交付正文失败: {e}"))?;
        std::fs::write(out_dir.join("SALES_COPY.md"), sales_copy_md)
            .map_err(|e| format!("写入卖点文案失败: {e}"))?;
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
    // Income logger form
    pub inc_title_input: String,
    pub inc_channel_input: String,
    pub inc_amount_input: f64,
    pub inc_joy_input: String,
    // Toast
    pub toast: String,
    pub toast_err: bool,
}

impl CreatorRuntime {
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
            inc_title_input: String::new(),
            inc_channel_input: "小红书 / 小报童".into(),
            inc_amount_input: 19.9,
            inc_joy_input: String::new(),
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

    fn set_ok(&mut self, msg: String) {
        self.toast = msg;
        self.toast_err = false;
    }

    fn set_err(&mut self, msg: String) {
        self.toast = msg;
        self.toast_err = true;
    }
}

pub fn render_creator_tab(
    ui: &mut egui::Ui,
    rt: &mut CreatorRuntime,
    market: &mut MarketState,
) -> bool {
    let mut celebrate = false;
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
    ui.columns(2, |cols| {
        theme::xianxia_card(&mut cols[0], JADE, |ui| {
            ui.label(
                RichText::new("🛠 打包可售数字作品包（生成可交付文件 + 卖点文案）")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                if !market.vault.is_empty() && ui.small_button("📚 从藏经阁首条载入素材").clicked()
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
                for fmt in ProductFormat::all() {
                    ui.selectable_value(&mut rt.format_input, fmt, fmt.label());
                }
            });
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.label("作品名称：");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.title_input)
                        .hint_text("如：药食同源 7 日舒心茶饮手札 / 本地 AI 剪辑提效脚本包")
                        .desired_width(f32::INFINITY),
                );
            });
            ui.horizontal(|ui| {
                ui.label("适合人群：");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.audience_input)
                        .desired_width(f32::INFINITY),
                );
            });
            ui.horizontal(|ui| {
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
            ui.add_space(6.0);
            if theme::gold_button(ui, "📦 生成作品包并导出交付文件 (MD + 文案)").clicked()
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
                                    "作品包「{}」已生成并导出至 {}",
                                    pack.title,
                                    dir.display()
                                ));
                                celebrate = true;
                            }
                            Err(e) => rt.set_err(e),
                        }
                    }
                    Err(e) => rt.set_err(e),
                }
            }
        });

        theme::xianxia_card(&mut cols[1], VIOLET, |ui| {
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
            ui.horizontal(|ui| {
                ui.label("成交作品：");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_title_input)
                        .hint_text("如：7 日舒心茶饮手札")
                        .desired_width(f32::INFINITY),
                );
            });
            ui.horizontal(|ui| {
                ui.label("渠道：");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_channel_input)
                        .desired_width(140.0),
                );
                ui.label("实收 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.inc_amount_input)
                        .speed(1.0)
                        .range(0.1..=99999.0)
                        .fixed_decimals(2),
                );
            });
            ui.horizontal(|ui| {
                ui.label("买家好评/正能量：");
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_joy_input)
                        .hint_text("如：对方说照着做省了两小时，特别开心！")
                        .desired_width(f32::INFINITY),
                );
            });
            ui.add_space(4.0);
            if ui.button("✨ 记一笔真实收益与好评").clicked() {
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
                        celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            ui.add_space(8.0);
            if rt.state.income_records.is_empty() {
                ui.label(
                    RichText::new("尚未记录现实成交——先打包一个 9.9~29.9 元的小作品发给同好试试看吧！")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            } else {
                for rec in rt.state.income_records.iter().take(5) {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(6.0))
                        .inner_margin(egui::Margin::same(7.0))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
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
                            });
                            ui.label(
                                RichText::new(format!("☀ {}", rec.joy_note))
                                    .size(11.5)
                                    .color(TEXT_PARCHMENT),
                            );
                        });
                    ui.add_space(4.0);
                }
            }
        });
    });

    ui.add_space(10.0);

    // Row 2: My Packaged Digital Products List
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.label(
            RichText::new(format!(
                "📚 我的可售数字作品架（{} 件 · 支持一键重新导出 / 同步上架坊市）",
                rt.state.packs.len()
            ))
            .size(14.5)
            .color(AZURE)
            .strong(),
        );
        ui.add_space(6.0);
        if rt.state.packs.is_empty() {
            ui.label(
                RichText::new("这里还空着——在上方填写或从 Ctrl+2 天机灵感炉一键送入你的第一个作品包吧。")
                    .size(12.0)
                    .color(TEXT_MUTED),
            );
        } else {
            let packs: Vec<DigitalProductPack> = rt.state.packs.clone();
            for pack in &packs {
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
                        ui.horizontal(|ui| {
                            if ui.small_button("📤 重新导出 MD 与卖点文案").clicked() {
                                let base = CreatorState::storage_dir();
                                match rt.state.export_pack_to_dir(&pack.id, &base) {
                                    Ok(dir) => {
                                        rt.set_ok(format!("已导出至 {}", dir.display()));
                                        celebrate = true;
                                    }
                                    Err(e) => rt.set_err(e),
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
                                    rt.set_ok(format!(
                                        "已将「{}」收入藏经阁，可在「藏经阁」或「下山市集」直接上架！",
                                        pack.title
                                    ));
                                    celebrate = true;
                                }
                            }
                        });
                    });
                ui.add_space(6.0);
            }
        }
    });

    celebrate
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
            )
            .expect("pack created");
        let tmp = std::env::temp_dir().join(format!("muse_creator_test_{}", now_epoch()));
        let dir = st
            .export_pack_to_dir(&pack.id, &tmp)
            .expect("pack exported");
        assert!(dir.join("DELIVERABLE.md").exists());
        assert!(dir.join("SALES_COPY.md").exists());
        assert!(dir.join("pack_manifest.json").exists());
        let sales = std::fs::read_to_string(dir.join("SALES_COPY.md")).unwrap();
        assert!(sales.contains("药食同源舒心茶饮手札"));
        assert!(sales.contains("¥19.90"));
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
}

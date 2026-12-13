//! 24 Solar Terms Seasonal Wellness & Creator Trends + Honest 3-Branch Dao Skill Tree.
//! Zero punishment, 100% grounded in real user actions across Inspiration, Creator Studio,
//! Gameplay Culinary/Alchemy, Adventure Tea-House, Fellowship, and Zen Expeditions.

use crate::adventure::AdventureState;
use crate::creator::CreatorState;
use crate::fellowship::FellowshipState;
use crate::gameplay::FunState;
use crate::inspiration::InspirationState;
use crate::theme::{
    self, AZURE, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON_SOFT, GOLD, GOLD_BRIGHT, GOLD_SOFT, JADE,
    JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use crate::zen_fusion::ZenFusionState;
use eframe::egui::{self, RichText, Rounding, Stroke};
use std::time::{SystemTime, UNIX_EPOCH};

pub struct SolarTermInfo {
    pub name: &'static str,
    pub season_vibe: &'static str,
    pub food_tip: &'static str,
    pub creator_trend: &'static str,
    pub joy_prompt: &'static str,
}

const SOLAR_TERMS_12: &[SolarTermInfo] = &[
    SolarTermInfo {
        name: "小寒 · 大寒",
        season_vibe: "岁末藏暖 · 蓄势待发",
        food_tip: "桂圆红枣姜茶、山药排骨温汤，暖胃又解乏。",
        creator_trend: "「年度复盘模板」「新年极简计划表」「冬季居家暖饮手札」正是高需求顺风选题。",
        joy_prompt: "给自己换一只顺手的热水杯，窝在暖光里整理 3 个明年想玩的小点子。",
    },
    SolarTermInfo {
        name: "立春 · 雨水",
        season_vibe: "春气初生 · 轻装启程",
        food_tip: "春笋清炒、陈皮茉莉花茶，清润舒肝不油腻。",
        creator_trend: "「春日踏青小众路线」「开春效率清单」「轻断食/清爽食谱」最易被收藏转发。",
        joy_prompt: "出门找一棵刚冒新芽的树拍张照，顺手记一条春天的灵光。",
    },
    SolarTermInfo {
        name: "惊蛰 · 春分",
        season_vibe: "万物舒展 · 灵感破土",
        food_tip: "冰糖雪梨银耳羹、韭菜鸡蛋春饼，润燥提神。",
        creator_trend: "「AI 提效小工具包」「周末短途漫步攻略」「春游拍照构图卡片」很受同好欢迎。",
        joy_prompt: "趁微风不燥，去一家没逛过的书店或市集散步 20 分钟。",
    },
    SolarTermInfo {
        name: "清明 · 谷雨",
        season_vibe: "烟雨清茶 · 静心沉淀",
        food_tip: "明前绿茶配青团、香椿嫩芽拌豆腐，一口尝鲜。",
        creator_trend: "「雨天治愈歌单与书单」「本地知识库整理模板」「茶饮风味手札」天然自带好感。",
        joy_prompt: "挑一个下雨天，打开「竹林夜雨」声景，安心打磨一件小作品。",
    },
    SolarTermInfo {
        name: "立夏 · 小满",
        season_vibe: "草木葱茏 · 小得盈满",
        food_tip: "绿豆百合糖水、苦瓜煎蛋配酸梅汤，清爽不燥。",
        creator_trend: "「夏日清爽饮品配方」「轻量化副业起步清单」「高颜值静态个人主页模板」正当季。",
        joy_prompt: "庆祝一个你最近做到的小进步，买一份喜欢的水果犒劳自己。",
    },
    SolarTermInfo {
        name: "芒种 · 夏至",
        season_vibe: "盛夏热烈 · 借势生长",
        food_tip: "薄荷柠檬气泡水、冬瓜薏米老鸭汤，生津解暑。",
        creator_trend: "「避暑夜市寻味地图」「年中个人作品集打包」「极速自动化脚本」点击率很高。",
        joy_prompt: "傍晚吹着晚风散步，顺便挑一家路边小摊尝一口烟火气。",
    },
    SolarTermInfo {
        name: "小暑 · 大暑",
        season_vibe: "烈日清欢 · 慢享静夏",
        food_tip: "冰镇杨梅饮、莲子百合绿豆沙，清心降火。",
        creator_trend: "「空调房宅家技能包」「低成本趣味手作/数字手札」「夏日减脂美味食谱」很抢手。",
        joy_prompt: "中午给自己留 15 分钟彻底放空，跟着呼吸灵球做几次慢呼吸。",
    },
    SolarTermInfo {
        name: "立秋 · 处暑",
        season_vibe: "初秋微凉 · 硕果初成",
        food_tip: "秋梨膏温饮、蜂蜜柚子茶配南瓜小米粥，温润养肺。",
        creator_trend: "「秋季城市骑行/徒步攻略」「实用学习笔记合集」「小而美工具包」进入复购旺季。",
        joy_prompt: "傍晚抬头看看初秋的晚霞，把那一刻的心情写成一条灵光。",
    },
    SolarTermInfo {
        name: "白露 · 秋分",
        season_vibe: "天高云淡 · 昼夜均安",
        food_tip: "桂花糯米藕、核桃芝麻糊，香甜滋润好睡眠。",
        creator_trend: "「国庆小众避人旅行手札」「个人知识变现起步指南」「摄影调色预设/攻略」最吃香。",
        joy_prompt: "闻一闻街角的桂花香，和久违的道友约一顿轻松的晚饭或线上茶话会。",
    },
    SolarTermInfo {
        name: "寒露 · 霜降",
        season_vibe: "秋深叶红 · 温暖蓄力",
        food_tip: "红糖烤梨、板栗烧鸡、熟普陈皮茶，暖身安神。",
        creator_trend: "「赏秋银杏红叶路线图」「居家效率桌面搭建清单」「秋日治愈食疗手札」收藏率极高。",
        joy_prompt: "捡一片完整的红叶或银杏叶夹进书里，顺便把旧经验标个价放进造物坊。",
    },
    SolarTermInfo {
        name: "立冬 · 小雪",
        season_vibe: "围炉煮茶 · 静水深流",
        food_tip: "萝卜牛腩煲、热红酒/热可可配烤红薯，幸福感拉满。",
        creator_trend: "「冬季暖身食谱合集」「年末作品集与个人小店搭建」「副业第一单实操清单」热搜常客。",
        joy_prompt: "泡一杯热饮，打开「松风煮茶」声景，享受一段不被打扰的专注时光。",
    },
    SolarTermInfo {
        name: "大雪 · 冬至",
        season_vibe: "一阳来复 · 岁寒生光",
        food_tip: "羊肉萝卜暖汤、酒酿圆子、黑芝麻核桃露，温补不燥。",
        creator_trend: "「年终总结与新年规划模板」「送给朋友的暖心数字礼物包」「个人年度喜报与作品合集」最易变现。",
        joy_prompt: "在一年最长的夜里，给自己点一盏暖灯，盘点今年最让你开心的 3 件小事。",
    },
];

/// Approximates current month (1..=12) from UTC epoch seconds (no external chrono crate needed).
pub fn current_month_from_epoch(epoch_secs: u64) -> usize {
    let days = (epoch_secs / 86_400) as i64;
    // Civil date algorithm (Howard Hinnant)
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (m as usize).clamp(1, 12)
}

pub fn current_solar_term() -> &'static SolarTermInfo {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_765_500_000);
    let month = current_month_from_epoch(secs);
    &SOLAR_TERMS_12[(month - 1) % SOLAR_TERMS_12.len()]
}

#[derive(Debug, Clone)]
pub struct DaoSkillNode {
    pub branch: &'static str,
    pub name: &'static str,
    pub unlocked: bool,
    pub progress_text: String,
    pub mastery_tip: &'static str,
}

/// Computes the 9 honest real-world Dao Skill Tree nodes strictly from verified user activity.
pub fn evaluate_skill_tree(
    insp: &InspirationState,
    creator: &CreatorState,
    fun: &FunState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
) -> Vec<DaoSkillNode> {
    let sparks = insp.sparks.len();
    let fused = insp.fused_ideas.len();
    let packs = creator.packs.len();
    let sales = creator.income_records.len();
    let pills_or_dishes: u32 = fun.refined_pills.iter().map(|p| p.count).sum();
    let med = fun.meditation_sessions_completed;
    let guides = adv.user_posts.len();
    let buddies = fel.companions.len();
    let exps = zen.completed_expeditions;

    vec![
        // Branch 1: 造物生财脉
        DaoSkillNode {
            branch: "💎 造物生财脉",
            name: "灵光捕手",
            unlocked: sparks >= 1,
            progress_text: format!("灵光匣 {}/1 条", sparks),
            mastery_tip: "好点子转瞬即逝，3 秒先记下来就是赢了一半。",
        },
        DaoSkillNode {
            branch: "💎 造物生财脉",
            name: "跨界炼金师",
            unlocked: fused >= 1,
            progress_text: format!("灵感炉碰撞 {}/1 次", fused),
            mastery_tip: "两件熟悉的小事碰撞，往往诞生最容易变现的差异化切口。",
        },
        DaoSkillNode {
            branch: "💎 造物生财脉",
            name: "独立造物主",
            unlocked: packs >= 1,
            progress_text: format!("造物坊作品 {}/1 件", packs),
            mastery_tip: "哪怕是 9.9 元的小清单，只要真正省了别人时间就值得标价。",
        },
        DaoSkillNode {
            branch: "💎 造物生财脉",
            name: "破冰掌柜",
            unlocked: sales >= 1,
            progress_text: format!("现实真实成交 {}/1 笔", sales),
            mastery_tip: "赚到第一笔真实收入后，记得保存买家好评，那是复利的起点。",
        },
        // Branch 2: 药食身心脉
        DaoSkillNode {
            branch: "🌿 药食身心脉",
            name: "药食同源客",
            unlocked: pills_or_dishes >= 1,
            progress_text: format!("烹制灵膳/炼丹 {}/1 次", pills_or_dishes),
            mastery_tip: "把养生变成好吃好喝的日常小享受，身心舒展自然效率翻倍。",
        },
        DaoSkillNode {
            branch: "🌿 药食身心脉",
            name: "静心入定者",
            unlocked: med >= 1,
            progress_text: format!("聚灵打坐 {}/1 次", med),
            mastery_tip: "哪怕只是 5 分钟不看消息的深呼吸，也能让思绪清澈如泉。",
        },
        // Branch 3: 山海探索脉
        DaoSkillNode {
            branch: "🌌 山海探索脉",
            name: "山海采风使",
            unlocked: exps >= 1 || insp.serendipity_stamps >= 1,
            progress_text: format!("历练/奇遇 {}/1 次", exps + insp.serendipity_stamps),
            mastery_tip: "生活的新鲜感来自好奇心，去没走过的巷子看看总有惊喜。",
        },
        DaoSkillNode {
            branch: "🌌 山海探索脉",
            name: "烟火攻略家",
            unlocked: guides >= 1,
            progress_text: format!("发布历练攻略 {}/1 篇", guides),
            mastery_tip: "你踩过的坑、探过的好店，整理出来就是别人愿意珍藏的宝典。",
        },
        DaoSkillNode {
            branch: "🌌 山海探索脉",
            name: "同道寻缘人",
            unlocked: buddies >= 1,
            progress_text: format!("结交道友/同修 {}/1 位", buddies),
            mastery_tip: "独行快、众行暖，和志同道合的人互相点赞最能走得长远。",
        },
    ]
}

pub fn render_cosmos_tab(
    ui: &mut egui::Ui,
    insp: &mut InspirationState,
    creator: &CreatorState,
    fun: &FunState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
    toast_out: &mut String,
) -> bool {
    let mut celebrate = false;
    let term = current_solar_term();
    let nodes = evaluate_skill_tree(insp, creator, fun, adv, fel, zen);
    let unlocked_count = nodes.iter().filter(|n| n.unlocked).count();

    // Row 1: Current 24 Solar Term Seasonal Wellness & Monetization Trend Card
    theme::xianxia_card(ui, GOLD, |ui| {
        ui.horizontal_wrapped(|ui| {
            theme::draw_cinnabar_seal(ui, "气", 34.0);
            ui.vertical(|ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(theme::kai_text(
                        format!("二十四节气洞天 · 当前时令【{}】", term.name),
                        20.0,
                        GOLD_BRIGHT,
                    ));
                    theme::pill(ui, term.season_vibe, GOLD_SOFT, GOLD);
                });
                ui.label(
                    RichText::new("顺时而食、顺势而创：根据真实日期为你提供当季治愈食疗、顺风变现选题与快乐小事。")
                        .size(11.5)
                        .color(TEXT_PARCHMENT),
                );
            });
        });
        ui.add_space(8.0);
        ui.columns(3, |cols| {
            theme::xianxia_card(&mut cols[0], JADE, |ui| {
                ui.label(RichText::new("🍲 时令药食同源").size(13.5).color(JADE).strong());
                ui.add_space(4.0);
                ui.label(RichText::new(term.food_tip).size(12.0).color(TEXT_MAIN));
            });
            theme::xianxia_card(&mut cols[1], GOLD, |ui| {
                ui.label(RichText::new("💰 当季顺风生财选题").size(13.5).color(GOLD_BRIGHT).strong());
                ui.add_space(4.0);
                ui.label(RichText::new(term.creator_trend).size(12.0).color(TEXT_MAIN));
                ui.add_space(6.0);
                if ui.small_button("⚡ 收入灵光匣").clicked() {
                    let _ = insp.add_spark(
                        &format!("【{}顺风选题】{}", term.name, term.creator_trend),
                        "节气生财灵光",
                    );
                    *toast_out = format!("已将「{}」顺风选题收入灵光匣！", term.name);
                    celebrate = true;
                }
            });
            theme::xianxia_card(&mut cols[2], AZURE, |ui| {
                ui.label(RichText::new("☀ 当季快乐小事").size(13.5).color(AZURE).strong());
                ui.add_space(4.0);
                ui.label(RichText::new(term.joy_prompt).size(12.0).color(TEXT_MAIN));
            });
        });
    });

    ui.add_space(10.0);

    // Row 2: Honest 3-Branch Dao Skill Tree (万道现实技能树)
    theme::xianxia_card(ui, VIOLET, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new("🌌 万道现实技能树 · 三脉九境图谱")
                    .size(15.5)
                    .color(VIOLET)
                    .strong(),
            );
            theme::pill(
                ui,
                &format!("已点亮 {}/{} 枚道果节点", unlocked_count, nodes.len()),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
            ui.label(
                RichText::new("（全部由你的真实灵感、作品、成交、食疗与探索自动点亮，绝不虚构）")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
        });
        ui.add_space(8.0);

        for branch_name in ["💎 造物生财脉", "🌿 药食身心脉", "🌌 山海探索脉"] {
            ui.label(
                RichText::new(branch_name)
                    .size(13.5)
                    .color(GOLD)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                for node in nodes.iter().filter(|n| n.branch == branch_name) {
                    let (border, badge_bg, badge_fg) = if node.unlocked {
                        (GOLD, JADE_SOFT, JADE)
                    } else {
                        (BORDER_SUBTLE, CRIMSON_SOFT, TEXT_MUTED)
                    };
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.1_f32, border))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::same(10.0))
                        .show(ui, |ui| {
                            ui.set_max_width(250.0);
                            ui.horizontal(|ui| {
                                ui.label(
                                    RichText::new(if node.unlocked {
                                        format!("✦ {}", node.name)
                                    } else {
                                        format!("○ {}", node.name)
                                    })
                                    .size(13.5)
                                    .color(if node.unlocked { GOLD_BRIGHT } else { TEXT_MUTED })
                                    .strong(),
                                );
                                theme::pill(
                                    ui,
                                    if node.unlocked { "已点亮" } else { "待探索" },
                                    badge_bg,
                                    badge_fg,
                                );
                            });
                            ui.label(
                                RichText::new(&node.progress_text)
                                    .size(11.0)
                                    .color(AZURE),
                            );
                            ui.label(
                                RichText::new(node.mastery_tip)
                                    .size(11.0)
                                    .color(TEXT_PARCHMENT),
                            );
                        });
                }
            });
            ui.add_space(8.0);
        }
    });

    celebrate
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn epoch_month_and_solar_term_resolve_validly() {
        // 2026-12-13 UTC -> December (12)
        assert_eq!(current_month_from_epoch(1_797_158_400), 12);
        // 2026-01-15 UTC -> January (1)
        assert_eq!(current_month_from_epoch(1_768_435_200), 1);
        let term = current_solar_term();
        assert!(!term.name.is_empty());
        assert!(!term.food_tip.is_empty());
        assert!(!term.creator_trend.is_empty());
    }

    #[test]
    fn skill_tree_unlocks_honestly_from_real_activity() {
        let mut insp = InspirationState::default();
        let mut creator = CreatorState::default();
        let fun = FunState::default();
        let adv = AdventureState::default();
        let fel = FellowshipState::default();
        let zen = ZenFusionState::default();

        let before = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
        assert_eq!(before.iter().filter(|n| n.unlocked).count(), 0);

        let _ = insp.add_spark("测试灵光", "测试");
        let _ = creator.record_income("测试小包", "小红书", 19.9, "太棒了");
        let after = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
        assert_eq!(after.iter().filter(|n| n.unlocked).count(), 2);
        assert!(after.iter().any(|n| n.name == "灵光捕手" && n.unlocked));
        assert!(after.iter().any(|n| n.name == "破冰掌柜" && n.unlocked));
    }
}

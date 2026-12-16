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

pub const DAILY_FORTUNE_SPARKS: &[&str] = &[
    "把你最近帮朋友解决过的一个小麻烦，写成 5 步清单就是别人愿意付费的好攻略。",
    "挑 3 个你每天都在用的效率技巧或快捷键，打包成 1 页速查卡就能发小红书试水。",
    "记录一次你周末逛到的宝藏小店与避坑路线，真诚的实拍和体验最容易攒下第一批同好。",
    "把你反复写过的代码片段或 AI 提示词整理成开箱即用包，省下别人 1 小时就值一杯奶茶钱。",
    "今天先做一件 10 分钟就能完成的小小成品，完成感本身就是最强的正能量发动机。",
    "分享一款你常泡的温和茶饮或快手减压菜谱，照顾好身心也是最高级的长期复利。",
    "翻翻你的灵光匣，把两条看似无关的想法拼在一起，往往藏着最有趣的差异化作品。",
    "把买家或朋友夸过你的一句话放进个人小店回音墙，真实口碑胜过一万句硬广。",
];

pub fn daily_spark_prompt(seed: usize) -> &'static str {
    DAILY_FORTUNE_SPARKS[seed % DAILY_FORTUNE_SPARKS.len()]
}

#[derive(Debug, Clone)]
pub struct ValueLoopStep {
    pub step_no: u8,
    pub label: &'static str,
    pub done: bool,
    pub detail: String,
}

pub fn evaluate_value_loop(
    insp: &InspirationState,
    creator: &CreatorState,
    shop_deployed_exists: bool,
) -> Vec<ValueLoopStep> {
    vec![
        ValueLoopStep {
            step_no: 1,
            label: "⚡ 捕灵光",
            done: !insp.sparks.is_empty(),
            detail: format!("{} 条", insp.sparks.len()),
        },
        ValueLoopStep {
            step_no: 2,
            label: "🔮 酿创意",
            done: !insp.fused_ideas.is_empty(),
            detail: format!("{} 个", insp.fused_ideas.len()),
        },
        ValueLoopStep {
            step_no: 3,
            label: "📦 造作品",
            done: !creator.packs.is_empty(),
            detail: format!("{} 件", creator.packs.len()),
        },
        ValueLoopStep {
            step_no: 4,
            label: "🏮 开小店",
            done: shop_deployed_exists,
            detail: if shop_deployed_exists {
                "已生成".into()
            } else {
                "待导出".into()
            },
        },
        ValueLoopStep {
            step_no: 5,
            label: "💰 见真金",
            done: creator.total_rmb() > 0.0,
            detail: format!("¥{:.0}", creator.total_rmb()),
        },
    ]
}

pub struct CosmosOutcome {
    pub celebrate: bool,
    pub ask_llm_prompt: Option<String>,
}

#[derive(Debug, Clone)]
pub struct WeeklyRitualPlan {
    pub headline: String,
    pub positive_highlights: Vec<String>,
    pub next_project_title: String,
    pub next_project_steps: [String; 3],
    pub joy_affirmation: String,
}

fn html_escape(raw: &str) -> String {
    raw.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}

pub fn open_path_in_os(path: &str) {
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

pub fn build_weekly_ritual(
    insp: &InspirationState,
    creator: &CreatorState,
    fun: &FunState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
    term: &SolarTermInfo,
) -> WeeklyRitualPlan {
    let mut highlights = Vec::new();
    if !insp.sparks.is_empty() {
        highlights.push(format!(
            "⚡ 累计捕获 {} 条真实灵光，发酵 {} 个跨界好点子",
            insp.sparks.len(),
            insp.fused_ideas.len()
        ));
    }
    if !creator.packs.is_empty() {
        highlights.push(format!(
            "📦 造物坊已打包 {} 件可售数字作品包",
            creator.packs.len()
        ));
    }
    let total_rmb = creator.total_rmb();
    if total_rmb > 0.0 {
        highlights.push(format!(
            "💰 已记录 {} 笔真实成交，累计实收 ¥{:.2}",
            creator.income_records.len(),
            total_rmb
        ));
    }
    if !fun.refined_pills.is_empty() || fun.meditation_sessions_completed > 0 {
        highlights.push(format!(
            "🍵 认真照顾身心：炼丹 {} 炉 · 静心调息 {} 次",
            fun.refined_pills.len(),
            fun.meditation_sessions_completed
        ));
    }
    if zen.flow_sprints_completed > 0 {
        highlights.push(format!(
            "⏱ 心流创作冲刺：完成 {} 次，累计深度专注 {} 分钟",
            zen.flow_sprints_completed, zen.total_flow_minutes
        ));
    }
    if !adv.user_posts.is_empty() || !fel.companions.is_empty() || zen.completed_expeditions > 0 {
        highlights.push(format!(
            "🗺 山海探索：攻略 {} 篇 · 道友 {} 位 · 云游 {} 次",
            adv.user_posts.len(),
            fel.companions.len(),
            zen.completed_expeditions
        ));
    }
    let meta_profile = crate::metaphysics::MetaphysicsProfile::load();
    if let Some(insight) = crate::metaphysics::analyze_oracle_patterns(&meta_profile.history) {
        highlights.push(format!(
            "☯ 本周命盘共振（{} 盘 · {} 盘应验）：高频吉门「{}」· 高频卦象「{}」· 黄金时辰「{}」",
            insight.total_entries,
            insight.resonated_count,
            insight.top_gate,
            insight.top_hexagram,
            insight.top_shichen
        ));
    }
    if highlights.is_empty() {
        highlights.push("🌱 一切刚刚好：零压力起步，先记下今天最让你开心的一条小灵感。".into());
    }

    let (headline, next_project_title, next_project_steps) =
        if let Some(idea) = insp.fused_ideas.first() {
        if creator.packs.is_empty() {
            (
                "灵光已发酵 · 顺手做成第一件可售作品".to_string(),
                format!("把「{}」打包成 19.9 元轻量作品包", idea.title),
                [
                    "15 分钟：把你最拿手的 3 个实操步骤写进「造物坊」正文".to_string(),
                    "5 分钟：填好收款链接或二维码，一键导出 LANDING_PAGE + 个人小店".to_string(),
                    "5 分钟：把小店部署上线并分享给 1 个同好群或小红书笔记".to_string(),
                ],
            )
        } else if total_rmb <= 0.0 {
            let p_title = creator
                .packs
                .first()
                .map(|p| p.title.as_str())
                .unwrap_or("你的数字作品包");
            (
                "作品已就位 · 轻松完成破冰第一单".to_string(),
                format!("为「{}」发布 1 篇真诚体验贴并挂出小店链接", p_title),
                [
                    "10 分钟：用「灵器工坊」生成 3 条不油腻的钩子标题，挑最顺眼的一条".to_string(),
                    "5 分钟：把 creator_shop 文件夹拖进 Netlify Drop / Cloudflare Pages 免费上线".to_string(),
                    "5 分钟：配一张真实使用截图发帖，讲清它帮你省了什么麻烦".to_string(),
                ],
            )
        } else {
            (
                "正循环已开启 · 顺势放大复利收益".to_string(),
                format!("结合【{}】时令风口，推出轻量续作或组合包", term.name),
                [
                    format!("15 分钟：围绕「{}」整理一份 1 页速查清单", term.creator_trend),
                    "10 分钟：把过往买家好评同步到个人小店回音墙，提升信任感".to_string(),
                    "5 分钟：导出新版个人小店并更新免费托管网址".to_string(),
                ],
            )
        }
    } else if let Some(spark) = insp.sparks.first() {
        let short = spark
            .text
            .char_indices()
            .nth(24)
            .map(|(i, _)| &spark.text[..i])
            .unwrap_or(spark.text.as_str());
        (
            "灵光初现 · 一键跨界发酵成产品雏形".to_string(),
            format!("以「{}」为核心，在天机灵感炉完成第一次跨界融合", short),
            [
                "5 分钟：在「天机灵感炉」选 2 条灵感点击跨界发酵".to_string(),
                "10 分钟：把发酵结果一键送入「造物坊」，补全 3 条交付亮点".to_string(),
                "5 分钟：导出落地页预览，先自己欣赏这份创造的成就感".to_string(),
            ],
        )
    } else {
        (
            format!("顺时而创 · 借【{}】节气东风轻盈起步", term.name),
            format!("【{}】微型变现尝试：{}", term.name, term.creator_trend),
            [
                "3 分钟：点击上方「⚡ 收入灵光匣」把当季顺风选题存下来".to_string(),
                "10 分钟：按自己的真实经验写 5 条实用小贴士".to_string(),
                "5 分钟：在「造物坊」一键打包成 9.9~19.9 元轻量作品试试水".to_string(),
            ],
        )
    };

    let joy_affirmation = if let Some(rec) = creator.income_records.first() {
        format!("回味一句真实正能量：「{}」（来自《{}》）", rec.joy_note, rec.product_title)
    } else {
        format!("本周快乐小事：{}", term.joy_prompt)
    };

    WeeklyRitualPlan {
        headline,
        positive_highlights: highlights,
        next_project_title,
        next_project_steps,
        joy_affirmation,
    }
}

pub fn export_weekly_dao_scroll_html(
    plan: &WeeklyRitualPlan,
    term: &SolarTermInfo,
    unlocked_count: usize,
    total_nodes: usize,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建周报目录失败: {e}"))?;
    let highlights_html: String = plan
        .positive_highlights
        .iter()
        .map(|h| {
            // 公开静态周报严禁暴露私有实收金额，仅保留公开可分享的成交笔数里程碑
            let public_h = if let Some((prefix, _)) = h.split_once("，累计实收 ¥") {
                format!("{prefix}，持续沉淀真实创作价值")
            } else {
                h.clone()
            };
            format!("<li>{}</li>", html_escape(&public_h))
        })
        .collect::<Vec<_>>()
        .join("\n        ");
    let steps_html: String = plan
        .next_project_steps
        .iter()
        .map(|s| format!("<li>{}</li>", html_escape(s)))
        .collect::<Vec<_>>()
        .join("\n        ");

    let scroll_meta = social_meta_head_tags(
        &format!("天机周报 · {}", plan.headline),
        &format!("时令 {} · 下周推荐小项目：{}", term.name, plan.next_project_title),
    );
    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>天机周报 · 万道纪元每周正能量与生财复盘</title>
{scroll_meta}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; padding:24px; line-height:1.7; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .scroll {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 18px 44px rgba(74,56,22,0.12); }}
  body.paper h1, body.paper .sec h2 {{ color:#8c5e14; }}
  body.paper .sub, body.paper .sec.next h2 {{ color:#157a55; }}
  body.paper .sec {{ background:rgba(140,94,20,0.05); border-color:rgba(140,94,20,0.2); }}
  body.paper .joy {{ background:rgba(21,101,192,0.08); color:#1565c0; }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .scroll {{ max-width:680px; margin:16px auto; background:radial-gradient(circle at top right,#262018,#141822 68%); border:1.5px solid rgba(226,184,87,0.55); border-radius:20px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.55); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12.5px; border:1px solid rgba(226,184,87,0.4); margin-right:6px; }}
  h1 {{ margin:14px 0 6px; font-size:26px; color:#f7df9c; }}
  .sub {{ margin:0 0 14px; font-size:14px; color:#9adbc2; }}
  .actions {{ display:flex; gap:10px; flex-wrap:wrap; margin-bottom:14px; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:5px 13px; border-radius:999px; font-size:12px; font-weight:600; }}
  .sec {{ margin-top:18px; padding:16px; border-radius:12px; background:rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.08); }}
  .sec h2 {{ margin:0 0 8px; font-size:16px; color:#f2cf7e; }}
  .sec.next {{ background:rgba(110,231,183,0.07); border-color:rgba(110,231,183,0.32); }}
  .sec.next h2 {{ color:#6ee7b7; }}
  ul {{ margin:6px 0 0; padding-left:20px; }}
  li {{ margin:6px 0; }}
  .joy {{ margin-top:16px; padding:12px 16px; border-radius:10px; background:rgba(56,189,248,0.09); border:1px solid rgba(56,189,248,0.3); color:#bae6fd; font-size:13.5px; }}
  .foot {{ margin-top:20px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="scroll">
    <div>
      <span class="badge">📜 万道纪元 · 天机周报</span>
      <span class="badge">时令：{term_name}</span>
      <span class="badge">道果节点：{unlocked}/{total}</span>
    </div>
    <h1>{headline}</h1>
    <p class="sub">零限制、不内耗：只看真实进步，挑一件最顺手的小事继续生财与开心</p>
    <div class="actions">
      <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
      <button class="btn" onclick="toggleScrollTheme()">🌓 墨夜 / 宣纸护眼模式</button>
    </div>
    <div class="sec">
      <h2>✨ 本周真实积累与高光</h2>
      <ul>
        {highlights_html}
      </ul>
    </div>
    <div class="sec next">
      <h2>🎯 下周最顺手的一个生财小项目：{next_title}</h2>
      <ul>
        {steps_html}
      </ul>
    </div>
    <div class="joy">☀ {joy_affirmation}</div>
    <div class="foot">由万道纪元 · 节气洞天生成 · 愿你下周轻盈、富足、有光</div>
  </div>
<script>
function toggleScrollTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        scroll_meta = scroll_meta,
        term_name = html_escape(term.name),
        unlocked = unlocked_count,
        total = total_nodes,
        headline = html_escape(&plan.headline),
        highlights_html = highlights_html,
        next_title = html_escape(&plan.next_project_title),
        steps_html = steps_html,
        joy_affirmation = html_escape(&plan.joy_affirmation),
    );

    let out_path = out_dir.join("WEEKLY_DAO_SCROLL.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入天机周报卷轴失败: {e}"))?;
    Ok(out_path)
}

/// Exports a unified Personal Creator & Explorer Link-in-Bio Portal (`PORTAL.html`)
/// linking all exported HTML pages in `creator_shop/` without leaking private RMB revenue totals.
pub(crate) fn social_meta_head_tags(title: &str, description: &str) -> String {
    let t = html_escape(title);
    let d = html_escape(description);
    format!(
        "<meta name=\"description\" content=\"{d}\" />\n\
<meta property=\"og:type\" content=\"website\" />\n\
<meta property=\"og:title\" content=\"{t}\" />\n\
<meta property=\"og:description\" content=\"{d}\" />\n\
<meta name=\"twitter:card\" content=\"summary\" />\n\
<meta name=\"twitter:title\" content=\"{t}\" />\n\
<meta name=\"twitter:description\" content=\"{d}\" />\n\
<link rel=\"icon\" type=\"image/svg+xml\" href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%23141822'/%3E%3Crect x='4' y='4' width='56' height='56' rx='11' fill='none' stroke='%23e2b857' stroke-width='3'/%3E%3Ctext x='32' y='43' text-anchor='middle' font-size='30' fill='%23f7df9c' font-family='serif'%3E%E9%81%93%3C/text%3E%3C/svg%3E\" />"
    )
}

/// Export a public-safe Creator Story & "Now" Page (`ABOUT.html`) with honest non-financial
/// milestones, unlocked skill badges, seasonal rhythm, OpenGraph metadata, and theme sync.
#[allow(clippy::too_many_arguments)]
pub fn export_about_page_html(
    creator: &CreatorState,
    insp: &InspirationState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
    nodes: &[DaoSkillNode],
    term: &SolarTermInfo,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建关于页目录失败: {e}"))?;
    let shop_name = if creator.shop_name.trim().is_empty() {
        "我的万道创作者主页"
    } else {
        creator.shop_name.trim()
    };
    let shop_bio = if creator.shop_bio.trim().is_empty() {
        "分享真诚实用的攻略、效率工具、治愈手札与山海灵感。"
    } else {
        creator.shop_bio.trim()
    };
    let shop_contact = if creator.shop_contact.trim().is_empty() {
        "欢迎通过作品小店或寻缘名片联系我"
    } else {
        creator.shop_contact.trim()
    };
    let unlocked_nodes: Vec<&DaoSkillNode> = nodes.iter().filter(|n| n.unlocked).collect();
    let unlocked_badges = if unlocked_nodes.is_empty() {
        "<span class=\"chip muted\">修行刚启程 · 正在点亮第一枚道果</span>".to_string()
    } else {
        unlocked_nodes
            .iter()
            .map(|n| format!("<span class=\"chip\">✦ {}</span>", html_escape(n.name)))
            .collect::<Vec<_>>()
            .join("\n        ")
    };

    let page_title = format!("{shop_name} · 关于我与近况");
    let meta_tags = social_meta_head_tags(&page_title, shop_bio);

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{page_title}</title>
{meta_tags}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; padding:24px; line-height:1.7; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .card {{ background:#fffdf7; border-color:rgba(140,94,20,0.24); box-shadow:0 12px 30px rgba(74,56,22,0.08); }}
  body.paper h1, body.paper h2 {{ color:#8c5e14; }}
  body.paper .sub, body.paper .k-label, body.paper .foot {{ color:#574d3d; }}
  body.paper .kpi {{ background:#faf4e6; border-color:rgba(140,94,20,0.2); }}
  body.paper .k-val {{ color:#8c5e14; }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .wrap {{ max-width:780px; margin:16px auto; display:flex; flex-direction:column; gap:16px; }}
  .card {{ padding:26px 24px; border-radius:18px; background:#141822; border:1px solid rgba(226,184,87,0.34); box-shadow:0 18px 44px rgba(0,0,0,0.42); }}
  .hero {{ text-align:center; background:radial-gradient(circle at top right,#262018,#141822 72%); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12px; border:1px solid rgba(226,184,87,0.38); margin:3px; }}
  h1 {{ margin:12px 0 8px; font-size:28px; color:#f7df9c; }}
  h2 {{ margin:0 0 12px; font-size:17px; color:#f7df9c; }}
  .sub {{ max-width:600px; margin:0 auto 14px; color:#d7e0ea; font-size:14.5px; }}
  .contact {{ display:inline-block; padding:7px 16px; border-radius:999px; background:rgba(110,231,183,0.12); border:1px solid rgba(110,231,183,0.38); color:#6ee7b7; font-size:13px; }}
  .actions {{ display:flex; justify-content:center; gap:8px; flex-wrap:wrap; margin-top:14px; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .tip {{ display:block; margin-top:6px; font-size:12px; color:#6ee7b7; min-height:16px; }}
  #about-copy-src {{ display:none; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(145px,1fr)); gap:10px; }}
  .kpi {{ padding:14px 12px; border-radius:12px; background:#191f2c; border:1px solid rgba(255,255,255,0.08); text-align:center; }}
  .k-val {{ font-size:22px; font-weight:700; color:#f7df9c; }}
  .k-label {{ font-size:12px; color:#b8c4d4; margin-top:2px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .chip {{ padding:5px 12px; border-radius:999px; background:rgba(110,231,183,0.12); border:1px solid rgba(110,231,183,0.35); color:#6ee7b7; font-size:12.5px; font-weight:600; }}
  .chip.muted {{ background:rgba(255,255,255,0.06); border-color:rgba(255,255,255,0.14); color:#9aa6b5; }}
  .foot {{ text-align:center; font-size:12px; color:#8b95a5; margin-top:6px; }}
</style>
</head>
<body>
  <div class="wrap">
    <header class="card hero">
      <div>
        <span class="badge">🪪 关于我 · Now Page</span>
        <span class="badge">🌿 当季时令：{term_name}</span>
        <span class="badge">✦ 道果 {unlocked}/{total}</span>
      </div>
      <h1>{shop_name}</h1>
      <p class="sub">{shop_bio}</p>
      <div class="contact">🤝 {shop_contact}</div>
      <div class="actions">
        <a class="btn" href="PORTAL.html">← 返回个人门户</a>
        <a class="btn" href="index.html">🏮 作品小店</a>
        <a class="btn" href="SERVICES_CARD.html">🤝 合作价目单</a>
        <button class="btn" onclick="copyAboutIntro()">📋 复制自我介绍</button>
        <button class="btn" onclick="toggleAboutTheme()">🌓 墨夜 / 宣纸</button>
      </div>
      <span class="tip" id="about-copy-tip"></span>
      <pre id="about-copy-src">你好，我是 {shop_name}：{shop_bio}
目前已沉淀 {packs} 件数字作品、{sparks} 条灵光笔记与 {guides} 篇实地攻略，欢迎联系：{shop_contact}</pre>
    </header>

    <section class="card">
      <h2>📊 真实创作足迹（公开安全 · 不含私密金额）</h2>
      <div class="kpis">
        <div class="kpi"><div class="k-val">{sparks}</div><div class="k-label">⚡ 捕获灵光</div></div>
        <div class="kpi"><div class="k-val">{fused}</div><div class="k-label">🔮 发酵创意</div></div>
        <div class="kpi"><div class="k-val">{packs}</div><div class="k-label">📦 公开作品</div></div>
        <div class="kpi"><div class="k-val">{guides}</div><div class="k-label">🗺 实地攻略</div></div>
        <div class="kpi"><div class="k-val">{sprints}</div><div class="k-label">⏱ 心流冲刺</div></div>
        <div class="kpi"><div class="k-val">{companions}</div><div class="k-label">🤝 同修道友</div></div>
      </div>
    </section>

    <section class="card">
      <h2>🌿 此刻与当季节奏（{term_name} · {season_vibe}）</h2>
      <p style="margin:0 0 8px;"><strong>当下小事：</strong>{joy_prompt}</p>
      <p style="margin:0;"><strong>创作方向：</strong>{creator_trend}</p>
    </section>

    <section class="card">
      <h2>🌳 已点亮的万道技能道果</h2>
      <div class="chips">
        {unlocked_badges}
      </div>
    </section>

    <footer class="foot">由万道纪元真实轨迹自动生成 · 零外链纯静态页面</footer>
  </div>
<script>
function copyAboutIntro() {{
  const text = document.getElementById('about-copy-src').textContent;
  const tip = document.getElementById('about-copy-tip');
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => {{ tip.textContent = '已复制创作者自我介绍，可直接用于合作沟通或主页简介！'; }});
  }} else {{
    tip.textContent = '请手动复制上方介绍文案';
  }}
}}
function toggleAboutTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        page_title = html_escape(&page_title),
        meta_tags = meta_tags,
        term_name = html_escape(term.name),
        unlocked = unlocked_nodes.len(),
        total = nodes.len(),
        shop_name = html_escape(shop_name),
        shop_bio = html_escape(shop_bio),
        shop_contact = html_escape(shop_contact),
        sparks = insp.sparks.len(),
        fused = insp.fused_ideas.len(),
        packs = creator.packs.len(),
        guides = adv.user_posts.len(),
        sprints = zen.flow_sprints_completed,
        companions = fel.companions.len(),
        season_vibe = html_escape(term.season_vibe),
        joy_prompt = html_escape(term.joy_prompt),
        creator_trend = html_escape(term.creator_trend),
        unlocked_badges = unlocked_badges,
    );

    let out_path = out_dir.join("ABOUT.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入关于我页面失败: {e}"))?;
    Ok(out_path)
}

/// Export a public-safe, zero-CDN GuoFeng HTML showcase of the 3-branch, 9-node Dao Skill Tree
/// (`SKILL_TREE.html`) synced with `PORTAL.html`'s dark/paper theme preference.
pub fn export_skill_tree_html(
    creator: &CreatorState,
    nodes: &[DaoSkillNode],
    term: &SolarTermInfo,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建技能树导出目录失败: {e}"))?;
    let shop_name = if creator.shop_name.trim().is_empty() {
        "我的万道创作者主页"
    } else {
        creator.shop_name.trim()
    };
    let unlocked = nodes.iter().filter(|n| n.unlocked).count();
    let total = nodes.len().max(1);
    let pct = (unlocked * 100) / total;

    let mut sections_html = String::new();
    for branch_name in ["💎 造物生财脉", "🌿 药食身心脉", "🌌 山海探索脉"] {
        let mut cards = String::new();
        for node in nodes.iter().filter(|n| n.branch == branch_name) {
            let state_cls = if node.unlocked { "unlocked" } else { "locked" };
            let icon = if node.unlocked { "✦" } else { "○" };
            let badge = if node.unlocked { "已点亮" } else { "待探索" };
            cards.push_str(&format!(
                "<article class=\"node {cls}\"><div class=\"node-head\"><h3>{icon} {name}</h3><span class=\"state\">{badge}</span></div><div class=\"prog\">{prog}</div><p>{tip}</p></article>\n",
                cls = state_cls,
                icon = icon,
                name = html_escape(node.name),
                badge = badge,
                prog = html_escape(&node.progress_text),
                tip = html_escape(node.mastery_tip),
            ));
        }
        sections_html.push_str(&format!(
            "<section class=\"branch\"><h2>{b}</h2><div class=\"nodes\">{c}</div></section>\n",
            b = html_escape(branch_name),
            c = cards
        ));
    }

    let skill_title = format!("{shop_name} · 万道现实技能树");
    let skill_desc = format!(
        "{shop_name} 的三脉九境真实成长图谱（已点亮 {unlocked}/{} 枚道果 · 时令 {}）。",
        nodes.len(),
        term.name
    );
    let skill_meta = social_meta_head_tags(&skill_title, &skill_desc);

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{shop_name} · 万道现实技能树</title>
{skill_meta}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; padding:24px; line-height:1.65; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .hero {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 16px 40px rgba(74,56,22,0.12); }}
  body.paper h1, body.paper h2, body.paper .node h3 {{ color:#8c5e14; }}
  body.paper .node {{ background:#fffdf7; border-color:rgba(140,94,20,0.22); }}
  body.paper .node.unlocked {{ border-color:rgba(168,125,44,0.62); }}
  body.paper .node p, body.paper .sub, body.paper .foot {{ color:#574d3d; }}
  body.paper .prog {{ color:#1565c0; }}
  body.paper .bar-track {{ background:rgba(140,94,20,0.12); }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .wrap {{ max-width:840px; margin:16px auto; }}
  .hero {{ text-align:center; padding:28px 22px; border-radius:20px; background:radial-gradient(circle at top right,#241f30,#141822 72%); border:1.5px solid rgba(226,184,87,0.48); box-shadow:0 20px 50px rgba(0,0,0,0.45); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12px; border:1px solid rgba(226,184,87,0.38); margin:3px; }}
  h1 {{ margin:12px 0 6px; font-size:28px; color:#f7df9c; }}
  .sub {{ max-width:580px; margin:0 auto 14px; color:#c8d3e0; font-size:13.5px; }}
  .bar-track {{ max-width:420px; height:10px; margin:10px auto 14px; border-radius:999px; background:rgba(255,255,255,0.08); overflow:hidden; }}
  .bar-fill {{ height:100%; width:{pct}%; background:linear-gradient(90deg,#e2b857,#6ee7b7); border-radius:999px; }}
  .actions {{ display:flex; justify-content:center; gap:10px; flex-wrap:wrap; margin-top:8px; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .branch {{ margin-top:24px; }}
  .branch h2 {{ margin:0 0 12px; font-size:17px; color:#f7df9c; }}
  .nodes {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(245px,1fr)); gap:12px; }}
  .node {{ padding:16px; border-radius:14px; background:#151a24; border:1px solid rgba(255,255,255,0.09); }}
  .node.unlocked {{ border-color:rgba(226,184,87,0.58); }}
  .node-head {{ display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px; }}
  .node h3 {{ margin:0; font-size:15.5px; color:#f7df9c; }}
  .node.locked h3 {{ color:#8b95a5; }}
  .state {{ font-size:11.5px; padding:2px 9px; border-radius:999px; background:rgba(110,231,183,0.14); color:#6ee7b7; font-weight:700; }}
  .node.locked .state {{ background:rgba(255,255,255,0.06); color:#9aa6b5; }}
  .prog {{ font-size:12px; color:#7dd3fc; margin-bottom:6px; }}
  .node p {{ margin:0; font-size:12.5px; color:#b8c4d4; }}
  .foot {{ margin-top:26px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div>
        <span class="badge">🌳 万道现实技能树 · 三脉九境图谱</span>
        <span class="badge">🌿 时令：{term_name}</span>
        <span class="badge">✦ 已点亮 {unlocked}/{total}（{pct}%）</span>
      </div>
      <h1>{shop_name}</h1>
      <p class="sub">所有道果节点均由真实灵感、作品打包、成交次数、药食调养与山海探索自动点亮，不虚构数据、不泄露任何私密金额。</p>
      <div class="bar-track"><div class="bar-fill"></div></div>
      <div class="actions">
        <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
        <button class="btn" onclick="toggleSkillTheme()">🌓 墨夜 / 宣纸护眼模式</button>
      </div>
    </header>
    {sections_html}
    <footer class="foot">由万道纪元真实成长轨迹生成 · 零外链纯静态页面</footer>
  </div>
<script>
function toggleSkillTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        shop_name = html_escape(shop_name),
        skill_meta = skill_meta,
        term_name = html_escape(term.name),
        unlocked = unlocked,
        total = nodes.len(),
        pct = pct,
        sections_html = sections_html,
    );

    let out_path = out_dir.join("SKILL_TREE.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入技能树图鉴失败: {e}"))?;
    Ok(out_path)
}

/// Exports a zero-CDN, public-safe Sect Recruitment & Charter page (`creator_shop/SECT_CARD.html`).
/// Never leaks private RMB revenue totals or internal profile/sect IDs.
pub fn export_sect_card_html(
    snap: &crate::models::ImmortalSnapshot,
    creator: &CreatorState,
    term: &SolarTermInfo,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建宗门招生页目录失败: {e}"))?;

    let host_name = if creator.shop_name.trim().is_empty() {
        "万道宗门招贤榜"
    } else {
        creator.shop_name.trim()
    };
    let host_contact = if creator.shop_contact.trim().is_empty() {
        "欢迎通过个人门户或拜师令结缘同修"
    } else {
        creator.shop_contact.trim()
    };

    let (sects_html, pitch_summary) = if !snap.custom_sects.is_empty() {
        let mut cards = String::new();
        let mut pitch_lines = Vec::new();
        for sect in &snap.custom_sects {
            let creed = if sect.creed.trim().is_empty() {
                "以真实日常行动证道，重实践、轻焦虑、守本心。"
            } else {
                sect.creed.trim()
            };
            let challenge = if sect.challenge_title.trim().is_empty() {
                "7 日轻量同行微步挑战（自愿参与，随时可调）"
            } else {
                sect.challenge_title.trim()
            };
            let disciples_html = if sect.disciples.is_empty() {
                "<span class=\"chip muted\">虚位以待 · 欢迎首位同修道友</span>".to_string()
            } else {
                sect.disciples
                    .iter()
                    .map(|d| {
                        let kind_tag = match d.disciple_kind.as_str() {
                            "ai_avatar" => "护法分身",
                            "invited_peer" => "受邀道友",
                            _ => "亲传同修",
                        };
                        format!(
                            "<span class=\"chip\">✦ {name} · {role}（{kind}）</span>",
                            name = html_escape(&d.disciple_name),
                            role = html_escape(if d.role_title.trim().is_empty() {
                                "记名弟子"
                            } else {
                                d.role_title.trim()
                            }),
                            kind = kind_tag,
                        )
                    })
                    .collect::<Vec<_>>()
                    .join("\n        ")
            };
            let invite_escaped = html_escape(&sect.invite_code);
            cards.push_str(&format!(
                r#"<article class="sect-card">
      <div class="sect-head">
        <h2>🏯 {name}</h2>
        <span class="pill">门下弟子 {d_cnt} 人</span>
      </div>
      <p class="creed">「{creed}」</p>
      <div class="meta-row">
        <span>🌿 所属大道：{dao}</span>
        <span>🎯 入门试炼：{challenge}</span>
      </div>
      <div class="invite-box">
        <span>🔑 线下拜师令：<strong>{invite}</strong></span>
        <button class="btn-sm" onclick="copyInvite('{invite_js}')">📋 复制拜师令</button>
      </div>
      <div class="roster">
        <div class="roster-title">门墙名录</div>
        <div class="chips">{disciples}</div>
      </div>
    </article>
"#,
                name = html_escape(&sect.name),
                d_cnt = sect.disciples.len(),
                creed = html_escape(creed),
                dao = html_escape(&sect.dao_path),
                challenge = html_escape(challenge),
                invite = invite_escaped,
                invite_js = sect.invite_code.replace('\\', "\\\\").replace('\'', "\\'"),
                disciples = disciples_html,
            ));
            pitch_lines.push(format!(
                "🏯 {}｜「{}」｜拜师令：{}",
                sect.name, creed, sect.invite_code
            ));
        }
        (cards, pitch_lines.join("\n"))
    } else {
        let progress_line = if let Some(st) = &snap.sect_founding_status {
            if st.eligible {
                format!(
                    "已达「{}」开宗境界（弟子上限 {} 人），宗门筹建中，敬请期待开山大典！",
                    st.current_realm, st.max_disciples
                )
            } else {
                format!(
                    "当前境界「{}」，距离「{}」开宗立派还差 {} 点真实道果，正在踏实修持中。",
                    st.current_realm, st.required_realm, st.points_needed
                )
            }
        } else {
            "个人宗门正在筹备中：达到「筑基凝元」境界即可自创宗门并签发线下拜师令。".to_string()
        };
        let catalog_chips = if snap.sect_catalog.is_empty() {
            "<span class=\"chip\">药王丹宗</span><span class=\"chip\">器道宗</span><span class=\"chip\">光影宗</span><span class=\"chip\">行健宗</span><span class=\"chip\">丹青宗</span><span class=\"chip\">百工宗</span><span class=\"chip\">游方宗</span><span class=\"chip\">琴韵宗</span><span class=\"chip\">清心宗</span><span class=\"chip\">弈道宗</span><span class=\"chip\">剑道宗</span><span class=\"chip\">天机阁</span>".to_string()
        } else {
            snap.sect_catalog
                .iter()
                .map(|s| format!("<span class=\"chip\">{}</span>", html_escape(&s.name)))
                .collect::<Vec<_>>()
                .join("\n        ")
        };
        let card = format!(
            r#"<article class="sect-card">
      <div class="sect-head">
        <h2>🏯 宗门筹备中 · 万道问道录</h2>
        <span class="pill">蓄力开宗</span>
      </div>
      <p class="creed">{progress}</p>
      <div class="roster">
        <div class="roster-title">十二大道兴趣宗门图谱</div>
        <div class="chips">{chips}</div>
      </div>
    </article>"#,
            progress = html_escape(&progress_line),
            chips = catalog_chips,
        );
        (card, format!("🏯 {}｜{}", host_name, progress_line))
    };

    let sect_title = format!("{host_name} · 万道宗门公开招生帖");
    let sect_desc = format!(
        "{host_name} 的自创宗门信条、7 日入门挑战与线下拜师令（时令 {}）。",
        term.name
    );
    let sect_meta = social_meta_head_tags(&sect_title, &sect_desc);
    let copy_pitch = format!(
        "✨ {host_name} · 万道宗门招贤榜\n{pitch_summary}\n🌿 时令：{term_name} · 🤝 {host_contact}",
        host_name = host_name,
        pitch_summary = pitch_summary,
        term_name = term.name,
        host_contact = host_contact,
    );

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{host_name} · 万道宗门公开招生帖</title>
{sect_meta}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; padding:24px; line-height:1.65; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .hero {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 16px 40px rgba(74,56,22,0.12); }}
  body.paper h1, body.paper h2 {{ color:#8c5e14; }}
  body.paper .sect-card {{ background:#fffdf7; border-color:rgba(140,94,20,0.28); }}
  body.paper .creed, body.paper .sub, body.paper .meta-row, body.paper .foot {{ color:#574d3d; }}
  body.paper .invite-box {{ background:rgba(226,184,87,0.12); border-color:rgba(140,94,20,0.35); color:#2b261d; }}
  body.paper .btn, body.paper .btn-sm {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  body.paper .chip {{ background:rgba(140,94,20,0.08); color:#5c3d0c; border-color:rgba(140,94,20,0.25); }}
  .wrap {{ max-width:820px; margin:16px auto; }}
  .hero {{ text-align:center; padding:28px 22px; border-radius:20px; background:radial-gradient(circle at top right,#292018,#141822 72%); border:1.5px solid rgba(226,184,87,0.52); box-shadow:0 20px 50px rgba(0,0,0,0.45); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12px; border:1px solid rgba(226,184,87,0.38); margin:3px; }}
  h1 {{ margin:12px 0 6px; font-size:28px; color:#f7df9c; }}
  .sub {{ max-width:580px; margin:0 auto 14px; color:#c8d3e0; font-size:13.5px; }}
  .actions {{ display:flex; justify-content:center; gap:10px; flex-wrap:wrap; margin-top:10px; }}
  .btn, .btn-sm {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .btn-sm {{ padding:4px 11px; font-size:12px; }}
  .tip {{ display:block; margin-top:8px; font-size:12px; color:#6ee7b7; min-height:16px; }}
  .sect-card {{ margin-top:18px; padding:22px; border-radius:16px; background:#151a24; border:1px solid rgba(226,184,87,0.35); }}
  .sect-head {{ display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; }}
  .sect-head h2 {{ margin:0; font-size:20px; color:#f7df9c; }}
  .pill {{ font-size:12px; padding:3px 10px; border-radius:999px; background:rgba(110,231,183,0.14); color:#6ee7b7; font-weight:700; }}
  .creed {{ margin:10px 0 12px; font-size:14.5px; color:#e6edf7; }}
  .meta-row {{ display:flex; gap:16px; flex-wrap:wrap; font-size:12.5px; color:#b8c4d4; margin-bottom:12px; }}
  .invite-box {{ display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; padding:10px 14px; border-radius:12px; background:rgba(226,184,87,0.08); border:1px dashed rgba(226,184,87,0.42); margin-bottom:14px; font-size:13px; }}
  .roster-title {{ font-size:12px; color:#9aa6b5; margin-bottom:8px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .chip {{ padding:4px 11px; border-radius:999px; font-size:12px; background:rgba(255,255,255,0.06); color:#f3ede0; border:1px solid rgba(255,255,255,0.12); }}
  .chip.muted {{ color:#9aa6b5; }}
  #sect-pitch-src {{ display:none; }}
  .foot {{ margin-top:26px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div>
        <span class="badge">🏯 万道宗门 · 公开招贤榜</span>
        <span class="badge">🌿 时令：{term_name}</span>
      </div>
      <h1>{host_name}</h1>
      <p class="sub">诚实本地修持、无虚构排行榜、无焦虑惩罚——志同道合即可结缘同行。</p>
      <div class="actions">
        <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
        <button class="btn" onclick="copySectPitch()">📋 一键复制招生帖文案</button>
        <button class="btn" onclick="toggleSectTheme()">🌓 墨夜 / 宣纸护眼模式</button>
      </div>
      <span class="tip" id="sect-tip"></span>
      <pre id="sect-pitch-src">{copy_pitch}</pre>
    </header>
    {sects_html}
    <footer class="foot">🤝 {host_contact} · 由万道纪元生成 · 零外链纯静态页面</footer>
  </div>
<script>
function setTip(msg) {{ document.getElementById('sect-tip').textContent = msg; }}
function copyText(txt, okMsg) {{
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(txt).then(() => setTip(okMsg));
  }} else {{
    setTip('请手动复制：' + txt);
  }}
}}
function copySectPitch() {{
  copyText(document.getElementById('sect-pitch-src').textContent, '已复制宗门招生帖文案，可直接发给同修好友！');
}}
function copyInvite(code) {{
  copyText(code, '已复制拜师令：' + code);
}}
function toggleSectTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        host_name = html_escape(host_name),
        sect_meta = sect_meta,
        term_name = html_escape(term.name),
        copy_pitch = html_escape(&copy_pitch),
        sects_html = sects_html,
        host_contact = html_escape(host_contact),
    );

    let out_path = out_dir.join("SECT_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入宗门公开招生页失败: {e}"))?;
    Ok(out_path)
}

/// Exports a zero-CDN, public-safe cross-page search index (`creator_shop/SEARCH_INDEX.json`)
/// covering Creator Packs, Scripture Vault, Inspiration Ideas/Sparks, Adventure Guides,
/// Skill Tree nodes, and Custom Sects. Never includes private RMB revenue totals or local paths.
#[allow(clippy::too_many_arguments)]
pub fn export_search_index_json(
    snap: &crate::models::ImmortalSnapshot,
    insp: &InspirationState,
    creator: &CreatorState,
    adv: &AdventureState,
    market: &crate::market::MarketState,
    nodes: &[DaoSkillNode],
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建搜索索引目录失败: {e}"))?;

    let mut entries: Vec<serde_json::Value> = Vec::new();
    for pack in &creator.packs {
        entries.push(serde_json::json!({
            "kind": "💎 作品包",
            "title": pack.title,
            "summary": format!("{} · {}", pack.format.label(), pack.audience),
            "href": "index.html",
        }));
    }
    for v in &market.vault {
        entries.push(serde_json::json!({
            "kind": format!("📚 藏经阁 · {}", v.category.label()),
            "title": v.title,
            "summary": v.summary,
            "href": "VAULT_INDEX.html",
        }));
    }
    for idea in insp.fused_ideas.iter().take(20) {
        entries.push(serde_json::json!({
            "kind": "⚡ 跨界构想",
            "title": idea.title,
            "summary": format!("{} × {}（{}）", idea.ingredient_a, idea.ingredient_b, idea.twist_card),
            "href": "INSPIRATION_GALLERY.html",
        }));
    }
    for spark in insp.sparks.iter().take(20) {
        entries.push(serde_json::json!({
            "kind": "✨ 灵感火花",
            "title": spark.text,
            "summary": spark.tag,
            "href": "INSPIRATION_GALLERY.html",
        }));
    }
    for post in adv.user_posts.iter().take(12) {
        entries.push(serde_json::json!({
            "kind": "🗺 历练攻略",
            "title": post.title,
            "summary": format!("{} · {}", post.location, post.highlights),
            "href": "PORTAL.html",
        }));
    }
    for node in nodes {
        entries.push(serde_json::json!({
            "kind": if node.unlocked { "🌳 技能树 · 已点亮" } else { "🌳 技能树 · 待探索" },
            "title": node.name,
            "summary": format!("{}（{}）", node.mastery_tip, node.progress_text),
            "href": "SKILL_TREE.html",
        }));
    }
    for sect in &snap.custom_sects {
        entries.push(serde_json::json!({
            "kind": "🏯 自创宗门",
            "title": sect.name,
            "summary": format!("{} · 拜师令 {}", sect.creed, sect.invite_code),
            "href": "SECT_CARD.html",
        }));
    }

    let out_path = out_dir.join("SEARCH_INDEX.json");
    let json_text = serde_json::to_string_pretty(&entries).unwrap_or_else(|_| "[]".into());
    std::fs::write(&out_path, json_text).map_err(|e| format!("写入全站搜索索引失败: {e}"))?;
    Ok(out_path)
}

pub fn export_universe_portal_html(
    creator: &CreatorState,
    term: &SolarTermInfo,
    unlocked_count: usize,
    total_nodes: usize,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建门户目录失败: {e}"))?;
    let shop_name = if creator.shop_name.trim().is_empty() {
        "我的万道创作者主页"
    } else {
        creator.shop_name.trim()
    };
    let shop_bio = if creator.shop_bio.trim().is_empty() {
        "分享真诚实用的攻略、效率工具、治愈手札与山海灵感。"
    } else {
        creator.shop_bio.trim()
    };
    let shop_contact = if creator.shop_contact.trim().is_empty() {
        "欢迎通过作品小店或寻缘名片联系我"
    } else {
        creator.shop_contact.trim()
    };

    // (title, description, href, category: "creator" | "knowledge" | "life")
    let mut links: Vec<(String, String, String, &'static str)> = Vec::new();
    if out_dir.join("index.html").is_file() {
        links.push((
            "🏮 创作者数字作品小店".into(),
            "浏览全部原创攻略、模板、效率脚本与真实买家回音墙".into(),
            "index.html".into(),
            "creator",
        ));
    }
    if out_dir.join("FELLOWSHIP_CARD.html").is_file() {
        links.push((
            "🤝 我的万道寻缘名片".into(),
            "查看同修节奏、宣言并一键复制结缘玉简测契合度".into(),
            "FELLOWSHIP_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("WEEKLY_DAO_SCROLL.html").is_file() {
        links.push((
            "📜 最新天机周报卷轴".into(),
            "本周真实积累、正能量高光与下周微型项目计划".into(),
            "WEEKLY_DAO_SCROLL.html".into(),
            "knowledge",
        ));
    }
    if out_dir.join("JOY_REPORT.html").is_file() {
        links.push((
            "🎉 快乐与生财里程碑喜报卡".into(),
            "点亮灵光、作品打包与正能量成长记录".into(),
            "JOY_REPORT.html".into(),
            "creator",
        ));
    }
    if out_dir.join("RECIPE_CARD.html").is_file() {
        links.push((
            "🍵 药食同源食疗茶饮卡".into(),
            "温和滋养的仙厨食疗与茶饮配方海报，好好吃饭也是修行".into(),
            "RECIPE_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("PET_CARD.html").is_file() {
        links.push((
            "🐾 我的伴生灵宠图鉴名片".into(),
            "查看灵宠形态、羁绊成长与一键复制正能量早晚安签".into(),
            "PET_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("INSPIRATION_GALLERY.html").is_file() {
        links.push((
            "⚡ 灵感与创意精选画廊".into(),
            "浏览跨界发酵创意与近期捕获的真实灵感碎片".into(),
            "INSPIRATION_GALLERY.html".into(),
            "knowledge",
        ));
    }
    if out_dir.join("TESTIMONIAL_WALL.html").is_file() {
        links.push((
            "🌟 真实买家回音墙".into(),
            "查看零刷单、隐藏私密金额的真实口碑与好评见证".into(),
            "TESTIMONIAL_WALL.html".into(),
            "creator",
        ));
    }
    if out_dir.join("VAULT_INDEX.html").is_file() {
        links.push((
            "📚 我的藏经阁数字书架".into(),
            "浏览公开沉淀的笔记、模板、脚本与知识资产目录".into(),
            "VAULT_INDEX.html".into(),
            "knowledge",
        ));
    }
    if out_dir.join("SERVICES_CARD.html").is_file() {
        links.push((
            "🤝 创作者合作与服务价目单".into(),
            "查看现成作品自取、1v1 真诚答疑与轻量定制合作方式".into(),
            "SERVICES_CARD.html".into(),
            "creator",
        ));
    }
    if out_dir.join("SKILL_TREE.html").is_file() {
        links.push((
            "🌳 万道现实技能树图谱".into(),
            "查看三脉九境真实成长轨迹与已点亮的道果节点".into(),
            "SKILL_TREE.html".into(),
            "knowledge",
        ));
    }
    if out_dir.join("ABOUT.html").is_file() {
        links.push((
            "🪪 关于我 · 创作者自述与近况".into(),
            "了解创作者简介、当季节奏、真实足迹与一键复制自我介绍".into(),
            "ABOUT.html".into(),
            "life",
        ));
    }
    if out_dir.join("SECT_CARD.html").is_file() {
        links.push((
            "🏯 万道宗门公开招生帖".into(),
            "查看自创宗门信条、入门挑战、门墙名录与一键复制拜师令".into(),
            "SECT_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("ORACLE_CARD.html").is_file() {
        links.push((
            "☯ 万象玄学灵感签".into(),
            "五行生克、周易卦象、奇门八门与紫微塔罗合参推演出的专属灵感签卡".into(),
            "ORACLE_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("ORACLE_JOURNAL.html").is_file() {
        links.push((
            "📓 万道玄学历谱手账".into(),
            "沉淀近期每日卦象、应验星标与个人黄金创作时辰的灵感手账".into(),
            "ORACLE_JOURNAL.html".into(),
            "life",
        ));
    }
    if out_dir.join("SYNASTRY_CARD.html").is_file() {
        links.push((
            "💌 跨界双盘联名海报".into(),
            "五行合盘与合卦推演出的跨界灵感化学反应与道友共创邀请帖".into(),
            "SYNASTRY_CARD.html".into(),
            "knowledge",
        ));
    }
    if out_dir.join("SEASON_REVIEW.html").is_file() {
        links.push((
            "🌸 本季山海灵感回顾".into(),
            "温柔复盘本季命盘应验规律、灵光热词、节气茶饮与心流羁绊".into(),
            "SEASON_REVIEW.html".into(),
            "life",
        ));
    }
    if out_dir.join("PALETTE_CARD.html").is_file() {
        links.push((
            "🎨 今日东方色卡海报".into(),
            "结合补缺五行与节气推演的 3 色东方配色卡与离线 PNG 下载".into(),
            "PALETTE_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("WALK_CARD.html").is_file() {
        links.push((
            "🚶 今日灵感散步卡".into(),
            "结合奇门吉方、20 分钟漫步微任务与微补饮推荐的离线散步海报".into(),
            "WALK_CARD.html".into(),
            "life",
        ));
    }
    if out_dir.join("DESK_CARD.html").is_file() {
        links.push((
            "🖥️ 16:9 桌搭壁纸签".into(),
            "含大号卦象、干支节气与东方色带的 1920×1080 离线壁纸卡片".into(),
            "DESK_CARD.html".into(),
            "life",
        ));
    }
    if let Ok(entries) = std::fs::read_dir(&out_dir) {
        let mut adv_files: Vec<String> = entries
            .flatten()
            .filter_map(|e| e.file_name().to_str().map(String::from))
            .filter(|n| n.starts_with("ADVENTURE_") && n.ends_with(".html"))
            .collect();
        adv_files.sort();
        for fname in adv_files.into_iter().take(6) {
            links.push((
                format!("🗺 历练攻略图鉴 · {}", fname.trim_end_matches(".html")),
                "亲测城市漫步、寻味探店与避坑路线手札".into(),
                fname,
                "life",
            ));
        }
    }

    let cards_html = if links.is_empty() {
        "<p class=\"empty\">先在造物坊或寻缘阁导出一份小店或名片，再刷新门户即可自动串联成你的个人网站！</p>".to_string()
    } else {
        links
            .iter()
            .map(|(t, d, href, cat)| {
                format!(
                    "<a class=\"nav-card\" data-cat=\"{}\" href=\"{}\"><h3>{}</h3><p>{}</p><span>进入浏览 →</span></a>",
                    cat,
                    html_escape(href),
                    html_escape(t),
                    html_escape(d)
                )
            })
            .collect::<Vec<_>>()
            .join("\n      ")
    };

    let rss_badge = if out_dir.join("feed.xml").is_file() {
        "<a class=\"copy-btn\" style=\"text-decoration:none;\" href=\"feed.xml\">📡 RSS 订阅</a>"
    } else {
        ""
    };
    let deep_index_json = std::fs::read_to_string(out_dir.join("SEARCH_INDEX.json"))
        .unwrap_or_else(|_| "[]".into())
        .replace("</", "<\\/");

    let portal_title = format!("{shop_name} · 万道个人数字门户");
    let portal_meta = social_meta_head_tags(&portal_title, shop_bio);

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{shop_name} · 万道个人数字门户</title>
{portal_meta}
<link rel="alternate" type="application/rss+xml" title="{shop_name} · 万道更新订阅" href="feed.xml" />
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e14; color:#f3ede0; padding:24px; line-height:1.65; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .hero {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 16px 40px rgba(74,56,22,0.12); }}
  body.paper h1, body.paper .nav-card h3 {{ color:#8c5e14; }}
  body.paper .bio, body.paper .nav-card p, body.paper .count-pill, body.paper .foot {{ color:#574d3d; }}
  body.paper .nav-card {{ background:#fffdf7; border-color:rgba(140,94,20,0.22); }}
  body.paper .nav-card span {{ color:#157a55; }}
  body.paper .search-input {{ background:#fffdf7; color:#2b261d; border-color:rgba(140,94,20,0.28); }}
  body.paper .copy-btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  body.paper .cat-btn {{ background:#fffdf7; color:#574d3d; border-color:rgba(140,94,20,0.28); }}
  body.paper .cat-btn.active {{ background:#8c5e14; color:#fffaf0; border-color:#8c5e14; }}
  .wrap {{ max-width:780px; margin:18px auto; }}
  .hero {{ text-align:center; padding:32px 24px; border-radius:20px; background:radial-gradient(circle at top right,#262018,#141822 70%); border:1.5px solid rgba(226,184,87,0.52); box-shadow:0 22px 54px rgba(0,0,0,0.5); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12px; border:1px solid rgba(226,184,87,0.4); margin:3px; }}
  h1 {{ margin:14px 0 8px; font-size:30px; color:#f7df9c; }}
  .bio {{ max-width:600px; margin:0 auto 14px; color:#d7e0ea; font-size:14.5px; }}
  .contact {{ display:inline-block; padding:7px 16px; border-radius:999px; background:rgba(110,231,183,0.12); border:1px solid rgba(110,231,183,0.38); color:#6ee7b7; font-size:13px; }}
  .copy-btn {{ margin-top:12px; margin-left:4px; margin-right:4px; display:inline-block; cursor:pointer; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .copy-btn:hover {{ background:rgba(226,184,87,0.22); }}
  .copy-tip {{ display:block; margin-top:6px; font-size:12px; color:#6ee7b7; min-height:16px; }}
  #portal-copy-src {{ display:none; }}
  .search-wrap {{ margin-top:20px; display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
  .search-input {{ flex:1; min-width:220px; padding:10px 14px; border-radius:12px; border:1px solid rgba(255,255,255,0.14); background:#131823; color:#f3ede0; font-size:13.5px; outline:none; }}
  .search-input:focus {{ border-color:rgba(226,184,87,0.65); }}
  .count-pill {{ font-size:12px; color:#b8c4d4; padding:6px 12px; border-radius:999px; background:rgba(255,255,255,0.05); }}
  .cat-bar {{ margin-top:10px; display:flex; gap:8px; flex-wrap:wrap; }}
  .cat-btn {{ cursor:pointer; padding:5px 13px; border-radius:999px; border:1px solid rgba(255,255,255,0.14); background:#131823; color:#b8c4d4; font-size:12.5px; font-weight:600; }}
  .cat-btn.active {{ background:rgba(226,184,87,0.22); color:#f7df9c; border-color:rgba(226,184,87,0.62); }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:14px; margin-top:14px; }}
  .nav-card {{ display:block; text-decoration:none; padding:18px; border-radius:14px; background:#151a24; border:1px solid rgba(255,255,255,0.09); color:inherit; transition:transform 0.15s, border-color 0.15s; }}
  .nav-card:hover {{ transform:translateY(-2px); border-color:rgba(226,184,87,0.6); }}
  .nav-card h3 {{ margin:0 0 6px; color:#f7df9c; font-size:16.5px; }}
  .nav-card p {{ margin:0 0 10px; color:#b8c4d4; font-size:13px; }}
  .nav-card span {{ color:#6ee7b7; font-size:12.5px; font-weight:700; }}
  .deep-box {{ display:none; margin-top:12px; padding:14px 16px; border-radius:14px; background:#141a26; border:1px solid rgba(110,231,183,0.35); }}
  body.paper .deep-box {{ background:#fffdf7; border-color:rgba(21,122,85,0.35); }}
  .deep-title {{ font-size:12.5px; color:#6ee7b7; font-weight:700; margin-bottom:8px; }}
  body.paper .deep-title {{ color:#157a55; }}
  .deep-list {{ display:flex; flex-direction:column; gap:6px; }}
  .deep-hit {{ display:block; text-decoration:none; padding:8px 10px; border-radius:9px; background:rgba(255,255,255,0.03); color:inherit; border:1px solid rgba(255,255,255,0.06); }}
  .deep-hit:hover {{ border-color:rgba(226,184,87,0.55); }}
  .deep-hit b {{ color:#f7df9c; font-size:13.5px; }}
  body.paper .deep-hit b {{ color:#8c5e14; }}
  .deep-hit small {{ display:block; color:#9aa6b5; font-size:12px; margin-top:2px; }}
  body.paper .deep-hit small {{ color:#574d3d; }}
  .empty {{ text-align:center; color:#9aa6b5; grid-column:1/-1; }}
  .foot {{ margin-top:26px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div>
        <span class="badge">🌌 万道纪元 · 个人数字门户</span>
        <span class="badge">🌿 时令：{term_name}</span>
        <span class="badge">✦ 万道技能树 {unlocked}/{total}</span>
      </div>
      <h1>{shop_name}</h1>
      <p class="bio">{shop_bio}</p>
      <div class="contact">🤝 {shop_contact}</div>
      <div>
        <button class="copy-btn" onclick="copyPortalBio()">📋 一键复制个人主页简介文案</button>
        <button class="copy-btn" onclick="togglePortalTheme()">🌓 墨夜 / 宣纸护眼模式</button>
        <button class="copy-btn" onclick="strollRandomPage()">🎲 随便逛一页</button>
        {rss_badge}
        <span class="copy-tip" id="portal-copy-tip"></span>
      </div>
      <pre id="portal-copy-src">✨ {shop_name}｜{shop_bio}
🌿 时令：{term_name} · 🤝 {shop_contact}</pre>
    </header>
    <div class="search-wrap">
      <input id="portal-search" class="search-input" type="search" placeholder="🔍 输入关键词筛选页面（如：小店 / 攻略 / 技能树 / 食疗 / 回音 / 灵宠）..." oninput="filterPortalCards()" />
      <span id="portal-count" class="count-pill">共 {page_count} 个公开页面</span>
    </div>
    <div class="cat-bar" role="tablist" aria-label="页面分类筛选">
      <button class="cat-btn active" data-filter="all" onclick="setPortalCategory('all', this)">🌌 全部</button>
      <button class="cat-btn" data-filter="creator" onclick="setPortalCategory('creator', this)">💎 作品与变现</button>
      <button class="cat-btn" data-filter="knowledge" onclick="setPortalCategory('knowledge', this)">📚 灵感与知识</button>
      <button class="cat-btn" data-filter="life" onclick="setPortalCategory('life', this)">🌿 生活与陪伴</button>
    </div>
    <section id="portal-deep-box" class="deep-box" aria-live="polite">
      <div id="portal-deep-title" class="deep-title"></div>
      <div id="portal-deep-list" class="deep-list"></div>
    </section>
    <main class="grid" id="portal-grid">
      {cards_html}
    </main>
    <footer class="foot">由万道纪元一键串联生成 · 拖入 Cloudflare Pages / Netlify Drop 即可拥有专属个人网站</footer>
  </div>
<script id="portal-deep-index" type="application/json">{deep_index_json}</script>
<script>
let activePortalCat = 'all';
let portalDeepEntries = [];
try {{ portalDeepEntries = JSON.parse(document.getElementById('portal-deep-index').textContent || '[]'); }} catch (e) {{ portalDeepEntries = []; }}
function escHtml(s) {{ return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }}
function copyPortalBio() {{
  const text = document.getElementById('portal-copy-src').textContent;
  const tip = document.getElementById('portal-copy-tip');
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => {{ tip.textContent = '已复制个人主页简介，可直接粘贴到小红书/微信/GitHub！'; }});
  }} else {{
    tip.textContent = '请手动复制上方简介文案';
  }}
}}
function setPortalCategory(cat, btn) {{
  activePortalCat = cat || 'all';
  document.querySelectorAll('.cat-btn').forEach(b => b.classList.toggle('active', b === btn));
  filterPortalCards();
}}
function filterPortalCards() {{
  const q = (document.getElementById('portal-search').value || '').trim().toLowerCase();
  const cards = document.querySelectorAll('#portal-grid .nav-card');
  let shown = 0;
  cards.forEach(c => {{
    const catOk = activePortalCat === 'all' || c.getAttribute('data-cat') === activePortalCat;
    const textOk = !q || c.textContent.toLowerCase().includes(q);
    const hit = catOk && textOk;
    c.style.display = hit ? '' : 'none';
    if (hit) shown++;
  }});
  document.getElementById('portal-count').textContent = (q || activePortalCat !== 'all') ? ('匹配 ' + shown + ' / ' + cards.length + ' 个页面') : ('共 ' + cards.length + ' 个公开页面');
  const deepBox = document.getElementById('portal-deep-box');
  const deepList = document.getElementById('portal-deep-list');
  const deepTitle = document.getElementById('portal-deep-title');
  if (q && portalDeepEntries.length > 0) {{
    const hits = portalDeepEntries.filter(it => ((it.title || '') + ' ' + (it.summary || '') + ' ' + (it.kind || '')).toLowerCase().includes(q)).slice(0, 8);
    if (hits.length > 0) {{
      deepTitle.textContent = '🔍 跨页深度内容命中（' + hits.length + ' 条）';
      deepList.innerHTML = hits.map(it => '<a class="deep-hit" href="' + escHtml(it.href) + '"><b>' + escHtml(it.kind) + ' · ' + escHtml(it.title) + '</b><small>' + escHtml(it.summary) + '</small></a>').join('');
      deepBox.style.display = 'block';
    }} else {{
      deepBox.style.display = 'none';
    }}
  }} else {{
    deepBox.style.display = 'none';
  }}
}}
function togglePortalTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
function strollRandomPage() {{
  const cards = Array.from(document.querySelectorAll('#portal-grid .nav-card')).filter(c => c.getAttribute('href'));
  if (cards.length === 0) return;
  const pick = cards[Math.floor(Math.random() * cards.length)];
  window.location.href = pick.getAttribute('href');
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        shop_name = html_escape(shop_name),
        portal_meta = portal_meta,
        term_name = html_escape(term.name),
        unlocked = unlocked_count,
        total = total_nodes,
        shop_bio = html_escape(shop_bio),
        shop_contact = html_escape(shop_contact),
        rss_badge = rss_badge,
        page_count = links.len(),
        cards_html = cards_html,
        deep_index_json = deep_index_json,
    );

    let out_path = out_dir.join("PORTAL.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入个人门户主页失败: {e}"))?;
    Ok(out_path)
}

#[derive(Debug, Clone, Default)]
pub struct SiteAuditReport {
    pub html_pages_checked: usize,
    pub broken_links: Vec<String>,
    pub privacy_clean: bool,
    pub leaked_files: Vec<String>,
}

/// Scans all exported public HTML/XML/JSON files in `creator_shop/` to verify
/// zero broken relative links and zero leaked private markers (RMB totals / local paths).
pub fn audit_published_universe(
    base_dir: &std::path::Path,
    private_markers: &[String],
) -> SiteAuditReport {
    let out_dir = base_dir.join("creator_shop");
    let mut rep = SiteAuditReport {
        html_pages_checked: 0,
        broken_links: Vec::new(),
        privacy_clean: true,
        leaked_files: Vec::new(),
    };
    let Ok(entries) = std::fs::read_dir(&out_dir) else {
        return rep;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if !path.is_file() {
            continue;
        }
        let Some(fname) = path.file_name().and_then(|n| n.to_str()) else {
            continue;
        };
        let is_html = fname.ends_with(".html");
        let is_public_text = is_html || fname.ends_with(".xml") || fname.ends_with(".json");
        if !is_public_text {
            continue;
        }
        let Ok(content) = std::fs::read_to_string(&path) else {
            continue;
        };
        if is_html {
            rep.html_pages_checked += 1;
            let mut rest = content.as_str();
            while let Some(pos) = rest.find("href=\"") {
                rest = &rest[pos + 6..];
                if let Some(end) = rest.find('"') {
                    let href = &rest[..end];
                    if (href.ends_with(".html") || href.ends_with(".xml"))
                        && !href.starts_with("http://")
                        && !href.starts_with("https://")
                        && !href.starts_with("data:")
                        && !href.starts_with('#')
                    {
                        let clean = href.trim_start_matches("./");
                        if !out_dir.join(clean).is_file() {
                            rep.broken_links.push(format!("{fname} -> {href}"));
                        }
                    }
                    rest = &rest[end + 1..];
                } else {
                    break;
                }
            }
        }
        for marker in private_markers {
            if !marker.is_empty() && content.contains(marker.as_str()) {
                rep.privacy_clean = false;
                rep.leaked_files.push(format!("{fname} (matched {marker})"));
                break;
            }
        }
    }
    rep
}

#[derive(Debug, Clone)]
pub struct UniversePublishReport {
    pub portal_path: std::path::PathBuf,
    pub generated_files: Vec<String>,
    pub audit: SiteAuditReport,
}

/// One-click full-site generator: exports Storefront, Joy Poster, Weekly Dao Scroll,
/// Fellowship Card, Inspiration Markdown Book, Income CSV Ledger, user Adventure HTML guides,
/// and the interlinked `PORTAL.html` Personal Creator Website in a single pass.
#[allow(clippy::too_many_arguments)]
pub fn publish_full_universe_suite(
    snap: &crate::models::ImmortalSnapshot,
    insp: &InspirationState,
    creator: &CreatorState,
    fun: &FunState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
    pet: &crate::pet::PetState,
    market: &crate::market::MarketState,
    base_dir: &std::path::Path,
) -> Result<UniversePublishReport, String> {
    let mut generated = Vec::new();

    let _ = creator.export_shop_home_html(base_dir)?;
    generated.push("index.html + SHOP_HOME.html + DEPLOY_GUIDE.txt".into());

    let _ = creator.export_joy_report_html(
        base_dir,
        insp.sparks.len(),
        insp.fused_ideas.len(),
        insp.serendipity_stamps,
    )?;
    generated.push("JOY_REPORT.html".into());

    let _ = creator.export_income_csv(base_dir)?;
    generated.push("CREATOR_INCOME_LEDGER.csv".into());

    let _ = creator.export_testimonial_wall_html(base_dir)?;
    generated.push("TESTIMONIAL_WALL.html".into());

    let _ = creator.export_services_card_html(base_dir)?;
    generated.push("SERVICES_CARD.html".into());

    let _ = insp.export_inspiration_markdown(base_dir)?;
    generated.push("INSPIRATION_BOOK.md".into());

    let _ = insp.export_inspiration_gallery_html(base_dir)?;
    generated.push("INSPIRATION_GALLERY.html".into());

    for pack in creator.packs.iter().take(3) {
        if let Ok(p) = crate::creator::export_launch_kit_md(
            pack,
            &creator.shop_contact,
            &creator.shop_pay_url,
            base_dir,
        ) {
            if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                generated.push(name.to_string());
            }
        }
    }

    let _ = crate::fellowship::FellowshipRuntime::export_fellowship_card_html(fel, snap, base_dir)?;
    generated.push("FELLOWSHIP_CARD.html".into());

    for post in adv.user_posts.iter().take(3) {
        if let Ok(p) = crate::adventure::export_adventure_guide_html(post, base_dir) {
            if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                generated.push(name.to_string());
            }
        }
    }

    let term = current_solar_term();
    let nodes = evaluate_skill_tree(insp, creator, fun, adv, fel, zen);
    let unlocked = nodes.iter().filter(|n| n.unlocked).count();
    let weekly = build_weekly_ritual(insp, creator, fun, adv, fel, zen, term);
    let _ = export_weekly_dao_scroll_html(&weekly, term, unlocked, nodes.len(), base_dir)?;
    generated.push("WEEKLY_DAO_SCROLL.html".into());

    if let Some(last_pill) = fun.refined_pills.last() {
        if crate::gameplay::export_recipe_card_html(
            &last_pill.name,
            &last_pill.grade,
            &last_pill.effect_note,
            &["当季六维灵材".to_string()],
            base_dir,
        )
        .is_ok()
        {
            generated.push("RECIPE_CARD.html".into());
        }
    }

    let _ = pet.export_pet_card_html(snap, base_dir)?;
    generated.push("PET_CARD.html".into());

    let _ = market.export_vault_index_html(base_dir)?;
    generated.push("VAULT_INDEX.html".into());

    let _ = export_skill_tree_html(creator, &nodes, term, base_dir)?;
    generated.push("SKILL_TREE.html".into());

    let _ = export_about_page_html(creator, insp, adv, fel, zen, &nodes, term, base_dir)?;
    generated.push("ABOUT.html".into());

    let _ = export_sect_card_html(snap, creator, term, base_dir)?;
    generated.push("SECT_CARD.html".into());

    let oracle_profile = crate::metaphysics::MetaphysicsProfile::load();
    let oracle_reading =
        crate::metaphysics::deduce_personal_reading(snap, insp, market, fun, zen, &oracle_profile);
    let _ = crate::metaphysics::export_oracle_card_html(&oracle_reading, base_dir)?;
    generated.push("ORACLE_CARD.html".into());
    let _ =
        crate::metaphysics::export_oracle_journal_html(&oracle_profile, &oracle_reading, base_dir)?;
    generated.push("ORACLE_JOURNAL.html".into());
    let _ = crate::metaphysics::export_season_review_html(
        snap,
        insp,
        fun,
        pet,
        zen,
        &oracle_profile,
        &oracle_reading,
        base_dir,
    )?;
    generated.push("SEASON_REVIEW.html".into());

    let _ = crate::metaphysics::export_oracle_feed_json(&oracle_reading, base_dir)?;
    generated.push("oracle_feed.json".into());
    let _ = crate::metaphysics::export_oracle_palette_card_html(&oracle_reading, base_dir)?;
    generated.push("PALETTE_CARD.html".into());
    let _ = crate::metaphysics::export_walk_card_html(&oracle_reading, base_dir)?;
    generated.push("WALK_CARD.html".into());
    let _ = crate::metaphysics::export_desk_card_html(&oracle_reading, base_dir)?;
    generated.push("DESK_CARD.html".into());
    let _ = crate::metaphysics::export_wuxing_spark_digest_md(insp, &oracle_reading, base_dir)?;
    generated.push("SPARK_DIGEST.md".into());
    let _ = crate::metaphysics::export_monthly_highlight_md(
        &oracle_profile,
        &oracle_reading,
        insp,
        market,
        zen,
        base_dir,
    )?;
    generated.push("MONTHLY_HIGHLIGHT.md".into());

    let _ = export_search_index_json(snap, insp, creator, adv, market, &nodes, base_dir)?;
    generated.push("SEARCH_INDEX.json".into());

    let out_dir = base_dir.join("creator_shop");
    let feed_title = if creator.shop_name.trim().is_empty() {
        "我的万道创作者主页"
    } else {
        creator.shop_name.trim()
    };
    let feed_desc = if creator.shop_bio.trim().is_empty() {
        "分享真诚实用的攻略、效率工具、治愈手札与山海灵感。"
    } else {
        creator.shop_bio.trim()
    };

    let mut rss_pages: Vec<String> = vec!["PORTAL.html".into(), "index.html".into()];
    for f in &generated {
        if f.ends_with(".html") && f != "404.html" && !rss_pages.iter().any(|p| p == f) {
            rss_pages.push(f.clone());
        }
    }
    let mut feed_xml = format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<rss version=\"2.0\">\n<channel>\n  <title>{}</title>\n  <link>./PORTAL.html</link>\n  <description>{}</description>\n  <language>zh-CN</language>\n",
        html_escape(feed_title),
        html_escape(feed_desc),
    );
    for page in &rss_pages {
        let item_title = page.trim_end_matches(".html");
        feed_xml.push_str(&format!(
            "  <item>\n    <title>{t}</title>\n    <link>./{href}</link>\n    <guid isPermaLink=\"false\">{href}</guid>\n    <description>{shop} · 时令 {term} 公开页面（{href}）</description>\n  </item>\n",
            t = html_escape(item_title),
            href = html_escape(page),
            shop = html_escape(feed_title),
            term = html_escape(term.name),
        ));
    }
    feed_xml.push_str("</channel>\n</rss>\n");
    std::fs::write(out_dir.join("feed.xml"), feed_xml)
        .map_err(|e| format!("写入 RSS 订阅源失败: {e}"))?;
    generated.push("feed.xml".into());

    let portal_path = export_universe_portal_html(creator, term, unlocked, nodes.len(), base_dir)?;
    generated.push("PORTAL.html".into());
    let manifest_pages: Vec<serde_json::Value> = generated
        .iter()
        .filter(|f| f.ends_with(".html") || f.ends_with(".md"))
        .map(|f| serde_json::json!({ "file": f }))
        .collect();
    let manifest = serde_json::json!({
        "portal_name": if creator.shop_name.trim().is_empty() { "我的万道创作者主页" } else { creator.shop_name.trim() },
        "solar_term": term.name,
        "skill_tree_unlocked": unlocked,
        "skill_tree_total": nodes.len(),
        "public_pages": manifest_pages,
    });
    let manifest_path = out_dir.join("SITE_MANIFEST.json");
    std::fs::write(
        &manifest_path,
        serde_json::to_string_pretty(&manifest).unwrap_or_else(|_| "{}".into()),
    )
    .map_err(|e| format!("写入站点清单失败: {e}"))?;
    generated.push("SITE_MANIFEST.json".into());

    let mut readme = format!(
        "# 🌌 {} · 万道个人数字门户发布说明\n\n\
> 时令：{} ｜ 万道技能树：{}/{} ｜ 本目录不含任何私密总收入金额，可放心免费托管上线！\n\n\
## 🚀 60 秒免费上线步骤\n\
1. 打开 **Cloudflare Pages** 或 **Netlify Drop**（或推到 GitHub Pages 仓库）；\n\
2. 直接把整个 `creator_shop/` 文件夹拖进去上传；\n\
3. 访问 `/PORTAL.html` 作为统一个人主页（Link-in-Bio），或直接用 `/index.html` 作为数字作品小店。\n\n\
## 📦 本次已自动生成的站点文件\n",
        if creator.shop_name.trim().is_empty() {
            "我的万道创作者主页"
        } else {
            creator.shop_name.trim()
        },
        term.name,
        unlocked,
        nodes.len()
    );
    for f in &generated {
        readme.push_str(&format!("- `{f}`\n"));
    }
    let readme_path = out_dir.join("PORTAL_README.md");
    std::fs::write(&readme_path, readme).map_err(|e| format!("写入门户说明失败: {e}"))?;
    generated.push("PORTAL_README.md".into());

    let shop_title = if creator.shop_name.trim().is_empty() {
        "我的万道创作者主页"
    } else {
        creator.shop_name.trim()
    };
    let not_found_html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>云雾迷途 · {title}</title>
<style>
  body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:24px;
          background:radial-gradient(circle at top,#1c2438 0%,#0b0e14 70%); color:#f3ede0;
          font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; text-align:center; }}
  .box {{ max-width:460px; background:#151a24; border:1px solid rgba(226,184,87,0.38); border-radius:20px; padding:36px 28px; }}
  h1 {{ margin:0 0 10px; font-size:44px; color:#f7df9c; }}
  p {{ color:#b8c4d4; line-height:1.7; font-size:14.5px; margin:0 0 22px; }}
  a {{ display:inline-block; padding:10px 20px; border-radius:999px; background:#e2b857; color:#11151d;
       text-decoration:none; font-weight:700; font-size:14px; margin:4px; }}
  a.alt {{ background:rgba(110,231,183,0.14); color:#6ee7b7; border:1px solid rgba(110,231,183,0.38); }}
</style>
</head>
<body>
  <div class="box">
    <h1>404</h1>
    <p>误入山间云雾啦，这一页似乎已迁往别处。<br>不妨回到门户或作品小店继续逛逛～</p>
    <a href="PORTAL.html">🌌 返回个人门户</a>
    <a class="alt" href="index.html">🏮 前往作品小店</a>
  </div>
</body>
</html>"#,
        title = html_escape(shop_title)
    );
    std::fs::write(out_dir.join("404.html"), not_found_html)
        .map_err(|e| format!("写入 404 页面失败: {e}"))?;
    generated.push("404.html".into());

    std::fs::write(
        out_dir.join("robots.txt"),
        "User-agent: *\nAllow: /\nSitemap: ./sitemap.xml\n",
    )
    .map_err(|e| format!("写入 robots.txt 失败: {e}"))?;
    generated.push("robots.txt".into());

    let mut sitemap = String::from(
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n",
    );
    let mut html_pages: Vec<String> = vec!["index.html".into(), "PORTAL.html".into()];
    for f in &generated {
        if f.ends_with(".html") && f != "404.html" && !html_pages.iter().any(|p| p == f) {
            html_pages.push(f.clone());
        }
    }
    for page in &html_pages {
        sitemap.push_str(&format!("  <url><loc>./{}</loc></url>\n", html_escape(page)));
    }
    sitemap.push_str("</urlset>\n");
    std::fs::write(out_dir.join("sitemap.xml"), sitemap)
        .map_err(|e| format!("写入 sitemap.xml 失败: {e}"))?;
    generated.push("sitemap.xml".into());

    let mut private_markers: Vec<String> = Vec::new();
    for env_key in ["USERPROFILE", "HOME", "MUSE_WORKSPACE_ROOT"] {
        if let Ok(val) = std::env::var(env_key) {
            if !val.trim().is_empty() {
                private_markers.push(val);
            }
        }
    }
    let total_rmb = creator.total_rmb();
    if total_rmb > 0.0 {
        private_markers.push(format!("{total_rmb:.2}"));
    }
    let audit = audit_published_universe(base_dir, &private_markers);

    Ok(UniversePublishReport {
        portal_path,
        generated_files: generated,
        audit,
    })
}

struct CachedCosmosView {
    fingerprint: u64,
    nodes: std::sync::Arc<Vec<DaoSkillNode>>,
    unlocked_count: usize,
    weekly: std::sync::Arc<WeeklyRitualPlan>,
}

fn cosmos_view_fingerprint(
    insp: &InspirationState,
    creator: &CreatorState,
    fun: &FunState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
    term_name: &str,
) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    term_name.hash(&mut h);
    insp.sparks.len().hash(&mut h);
    insp.fused_ideas.len().hash(&mut h);
    insp.serendipity_stamps.hash(&mut h);
    creator.packs.len().hash(&mut h);
    creator.income_records.len().hash(&mut h);
    fun.meditation_sessions_completed.hash(&mut h);
    fun.refined_pills.len().hash(&mut h);
    fun.fortune_draws_count.hash(&mut h);
    adv.user_posts.len().hash(&mut h);
    fel.companions.len().hash(&mut h);
    zen.completed_expeditions.hash(&mut h);
    zen.flow_sprints_completed.hash(&mut h);
    zen.total_flow_minutes.hash(&mut h);
    h.finish()
}

fn cached_cosmos_view(
    insp: &InspirationState,
    creator: &CreatorState,
    fun: &FunState,
    adv: &AdventureState,
    fel: &FellowshipState,
    zen: &ZenFusionState,
    term: &'static SolarTermInfo,
) -> (std::sync::Arc<Vec<DaoSkillNode>>, usize, std::sync::Arc<WeeklyRitualPlan>) {
    use std::cell::RefCell;
    use std::sync::Arc;
    thread_local! {
        static CACHE: RefCell<Option<CachedCosmosView>> = const { RefCell::new(None) };
    }
    let fp = cosmos_view_fingerprint(insp, creator, fun, adv, fel, zen, term.name);
    CACHE.with(|cell| {
        let mut slot = cell.borrow_mut();
        if let Some(ref c) = *slot {
            if c.fingerprint == fp {
                return (Arc::clone(&c.nodes), c.unlocked_count, Arc::clone(&c.weekly));
            }
        }
        let nodes = Arc::new(evaluate_skill_tree(insp, creator, fun, adv, fel, zen));
        let unlocked_count = nodes.iter().filter(|n| n.unlocked).count();
        let weekly = Arc::new(build_weekly_ritual(insp, creator, fun, adv, fel, zen, term));
        *slot = Some(CachedCosmosView {
            fingerprint: fp,
            nodes: Arc::clone(&nodes),
            unlocked_count,
            weekly: Arc::clone(&weekly),
        });
        (nodes, unlocked_count, weekly)
    })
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
) -> CosmosOutcome {
    let mut out = CosmosOutcome {
        celebrate: false,
        ask_llm_prompt: None,
    };
    let term = current_solar_term();
    let (nodes, unlocked_count, weekly) =
        cached_cosmos_view(insp, creator, fun, adv, fel, zen, term);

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
                    if ui.small_button("📋 复制节气指南 (MD)").clicked() {
                        let md = format!(
                            "# 二十四节气洞天 · 【{}】\n\n- 时令气韵：{}\n- 🍲 时令药食同源：{}\n- 💰 当季顺风生财选题：{}\n- ☀ 当季快乐小事：{}\n",
                            term.name,
                            term.season_vibe,
                            term.food_tip,
                            term.creator_trend,
                            term.joy_prompt
                        );
                        ui.ctx().copy_text(md);
                        *toast_out = format!("已复制「{}」节气指南 (Markdown)！", term.name);
                    }
                });
                ui.label(
                    RichText::new("顺时而食、顺势而创：根据真实日期为你提供当季治愈食疗、顺风变现选题与快乐小事。")
                        .size(11.5)
                        .color(TEXT_PARCHMENT),
                );
            });
        });
        ui.add_space(8.0);
        crate::responsive_three_cols!(ui, 820.0, |ui| {
            theme::xianxia_card(ui, JADE, |ui| {
                ui.label(RichText::new("🍲 时令药食同源").size(13.5).color(JADE).strong());
                ui.add_space(4.0);
                ui.label(RichText::new(term.food_tip).size(12.0).color(TEXT_MAIN));
                ui.add_space(6.0);
                if ui.small_button("⚡ 收入灵光匣").clicked() {
                    match insp.add_spark(
                        &format!("【{}药食同源】{}", term.name, term.food_tip),
                        "节气养生灵光",
                    ) {
                        Ok(_) => {
                            *toast_out = format!("已将「{}」时令药食灵感收入灵光匣！", term.name);
                            out.celebrate = true;
                        }
                        Err(e) => *toast_out = e,
                    }
                }
            });
        }, |ui| {
            theme::xianxia_card(ui, GOLD, |ui| {
                ui.label(RichText::new("💰 当季顺风生财选题").size(13.5).color(GOLD_BRIGHT).strong());
                ui.add_space(4.0);
                ui.label(RichText::new(term.creator_trend).size(12.0).color(TEXT_MAIN));
                ui.add_space(6.0);
                if ui.small_button("⚡ 收入灵光匣").clicked() {
                    match insp.add_spark(
                        &format!("【{}顺风选题】{}", term.name, term.creator_trend),
                        "节气生财灵光",
                    ) {
                        Ok(_) => {
                            *toast_out = format!("已将「{}」顺风选题收入灵光匣！", term.name);
                            out.celebrate = true;
                        }
                        Err(e) => *toast_out = e,
                    }
                }
            });
        }, |ui| {
            theme::xianxia_card(ui, AZURE, |ui| {
                ui.label(RichText::new("☀ 当季快乐小事").size(13.5).color(AZURE).strong());
                ui.add_space(4.0);
                ui.label(RichText::new(term.joy_prompt).size(12.0).color(TEXT_MAIN));
                ui.add_space(6.0);
                if ui.small_button("⚡ 收入灵光匣").clicked() {
                    match insp.add_spark(
                        &format!("【{}快乐小事】{}", term.name, term.joy_prompt),
                        "节气快乐灵光",
                    ) {
                        Ok(_) => {
                            *toast_out = format!("已将「{}」快乐小事收入灵光匣！", term.name);
                            out.celebrate = true;
                        }
                        Err(e) => *toast_out = e,
                    }
                }
            });
        });
    });

    ui.add_space(10.0);

    // Row 1.5: Weekly Positive Energy & Next-Week Money-Making Micro-Project Ritual (天机周报)
    theme::xianxia_card(ui, JADE, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new("📜 天机周报 · 每周正能量复盘与下周最顺手生财小项目")
                    .size(15.5)
                    .color(JADE)
                    .strong(),
            );
            theme::pill(ui, &weekly.headline, JADE_SOFT, JADE);
        });
        ui.add_space(6.0);
        crate::responsive_two_cols!(ui, 760.0, |ui| {
            theme::xianxia_card(ui, GOLD, |ui| {
                ui.label(
                    RichText::new("✨ 你的真实积累与正能量高光")
                        .size(13.0)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                ui.add_space(4.0);
                for h in &weekly.positive_highlights {
                    ui.label(RichText::new(h).size(12.0).color(TEXT_MAIN));
                }
                ui.add_space(6.0);
                ui.label(
                    RichText::new(&weekly.joy_affirmation)
                        .size(11.5)
                        .color(AZURE),
                );
            });
        }, |ui| {
            theme::xianxia_card(ui, JADE, |ui| {
                ui.label(
                    RichText::new(format!("🎯 下周最顺手小项目：{}", weekly.next_project_title))
                        .size(13.0)
                        .color(JADE)
                        .strong(),
                );
                ui.add_space(4.0);
                for step in &weekly.next_project_steps {
                    ui.label(RichText::new(step).size(11.8).color(TEXT_PARCHMENT));
                }
            });
        });
        ui.add_space(8.0);
        ui.horizontal_wrapped(|ui| {
            if ui.button("📋 复制天机周报 (MD)").clicked() {
                let mut md = format!("# 天机周报 · {}\n\n## 本周高光\n", weekly.headline);
                for h in &weekly.positive_highlights {
                    md.push_str(&format!("- {}\n", h));
                }
                md.push_str(&format!(
                    "\n> {}\n\n## 下周最顺手小项目：{}\n",
                    weekly.joy_affirmation, weekly.next_project_title
                ));
                for step in &weekly.next_project_steps {
                    md.push_str(&format!("- {}\n", step));
                }
                ui.ctx().copy_text(md);
                *toast_out = "已复制天机周报为 Markdown".into();
            }
            if ui.button("⚡ 把下周小项目收入灵光匣").clicked() {
                let _ = insp.add_spark(
                    &format!("【天机周报】{}", weekly.next_project_title),
                    "下周生财小项目",
                );
                *toast_out = format!("已将「{}」收入灵光匣！", weekly.next_project_title);
                out.celebrate = true;
            }
            if ui
                .button("📜 导出并预览天机周报卷轴 (WEEKLY_DAO_SCROLL.html)")
                .clicked()
            {
                let base = CreatorState::storage_dir();
                match export_weekly_dao_scroll_html(
                    &weekly,
                    term,
                    unlocked_count,
                    nodes.len(),
                    &base,
                ) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        *toast_out = format!("天机周报卷轴已生成并在浏览器打开：{}", path.display());
                        out.celebrate = true;
                    }
                    Err(e) => *toast_out = e,
                }
            }
            if ui
                .button("🌌 一键生成万道个人门户全站 (PORTAL.html)")
                .clicked()
            {
                let base = CreatorState::storage_dir();
                match export_universe_portal_html(creator, term, unlocked_count, nodes.len(), &base)
                {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        *toast_out =
                            format!("万道个人数字门户已串联生成并打开：{}", path.display());
                        out.celebrate = true;
                    }
                    Err(e) => *toast_out = e,
                }
            }
            if ui.button("📂 打开部署目录 (creator_shop)").clicked() {
                let shop_dir = CreatorState::storage_dir().join("creator_shop");
                let _ = std::fs::create_dir_all(&shop_dir);
                open_path_in_os(&shop_dir.display().to_string());
                *toast_out = format!("📂 已打开静态站部署目录：{}", shop_dir.display());
            }
            if ui
                .button("📋 复制拖拽部署路径 (Cloudflare/Netlify)")
                .clicked()
            {
                let shop_dir = CreatorState::storage_dir().join("creator_shop");
                ui.ctx().copy_text(shop_dir.display().to_string());
                *toast_out = format!(
                    "📋 已复制部署路径「{}」，拖进 Cloudflare Pages / Netlify Drop 10 秒上线！",
                    shop_dir.display()
                );
            }
            if ui.button("🔮 复制今日一签嵌入代码 (博客/Notion)").clicked() {
                let snap = crate::models::ImmortalSnapshot::default();
                let market = crate::market::MarketState::load();
                let profile = crate::metaphysics::MetaphysicsProfile::load();
                let reading = crate::metaphysics::deduce_personal_reading(
                    &snap, insp, &market, fun, zen, &profile,
                );
                let snippet = crate::metaphysics::build_oracle_embed_snippet(&reading);
                ui.ctx().copy_text(snippet);
                *toast_out =
                    "🔮 已复制「今日一签」嵌入代码（全站发布时亦同步生成 oracle_feed.json）！"
                        .into();
                out.celebrate = true;
            }
            if ui.button("🧠 唤本地AI定制下周变现细化方案").clicked() {
                out.ask_llm_prompt = Some(format!(
                    "请以温和、务实、零说教的风格，结合我的真实进展，帮我细化下周最顺手的一个轻量化赚钱小项目（给出具体定位、建议定价、30分钟启动清单与一条不油腻的发布文案）：\n当前节气：{}\n真实积累：{}\n推荐小项目：{}",
                    term.name,
                    weekly.positive_highlights.join("；"),
                    weekly.next_project_title
                ));
                *toast_out = "已唤醒本地大模型为你定制下周变现细化方案...".into();
            }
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
            if ui.small_button("📋 复制技能树进度 (MD)").clicked() {
                use std::fmt::Write as _;
                let mut md = format!(
                    "# 万道现实技能树进度（已点亮 {}/{}）\n\n",
                    unlocked_count,
                    nodes.len()
                );
                for branch in ["💎 造物生财脉", "🌿 药食身心脉", "🌌 山海探索脉"] {
                    let _ = writeln!(md, "## {}", branch);
                    for n in nodes.iter().filter(|n| n.branch == branch) {
                        let mark = if n.unlocked { "x" } else { " " };
                        let _ = writeln!(
                            md,
                            "- [{}] **{}**（{}）— {}",
                            mark, n.name, n.progress_text, n.mastery_tip
                        );
                    }
                    md.push('\n');
                }
                ui.ctx().copy_text(md);
                *toast_out = format!(
                    "📋 已复制万道技能树进度（{}/{} 已点亮）为 Markdown！",
                    unlocked_count,
                    nodes.len()
                );
                out.celebrate = true;
            }
            if ui
                .small_button("🌳 导出技能树图鉴 (SKILL_TREE.html)")
                .clicked()
            {
                let base = crate::creator::CreatorState::storage_dir();
                match export_skill_tree_html(creator, &nodes, term, &base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        *toast_out = format!("🌳 万道现实技能树图鉴已生成：{}", path.display());
                        out.celebrate = true;
                    }
                    Err(e) => {
                        *toast_out = format!("导出技能树图鉴失败：{e}");
                    }
                }
            }
        });
        ui.add(
            egui::ProgressBar::new(unlocked_count as f32 / nodes.len().max(1) as f32)
                .desired_height(6.0)
                .fill(VIOLET),
        );
        ui.add_space(8.0);

        let node_card_max_w = (ui.available_width() * 0.31).clamp(210.0, 290.0);
        for branch_name in ["💎 造物生财脉", "🌿 药食身心脉", "🌌 山海探索脉"] {
            let mut branch_total = 0usize;
            let mut branch_unlocked = 0usize;
            for n in nodes.iter().filter(|n| n.branch == branch_name) {
                branch_total += 1;
                if n.unlocked {
                    branch_unlocked += 1;
                }
            }
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(branch_name)
                        .size(13.5)
                        .color(GOLD)
                        .strong(),
                );
                let (b_bg, b_fg) = if branch_total > 0 && branch_unlocked == branch_total {
                    (JADE_SOFT, JADE)
                } else {
                    (GOLD_SOFT, GOLD_BRIGHT)
                };
                theme::pill(
                    ui,
                    &format!("已点亮 {}/{}", branch_unlocked, branch_total),
                    b_bg,
                    b_fg,
                );
            });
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
                            ui.set_max_width(node_card_max_w);
                            ui.horizontal_wrapped(|ui| {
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

    out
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

    #[test]
    fn weekly_ritual_adapts_honestly_and_exports_scroll_html() {
        let mut insp = InspirationState::default();
        let creator = CreatorState::default();
        let fun = FunState::default();
        let adv = AdventureState::default();
        let fel = FellowshipState::default();
        let zen = ZenFusionState::default();
        let term = current_solar_term();

        // Fresh user falls back to current solar term monetization trend
        let fresh_plan = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &zen, term);
        assert!(fresh_plan.next_project_title.contains(term.name));

        // User with a fused idea gets a concrete packaging recommendation
        let _ = insp.add_spark("周末手冲咖啡路线", "生活");
        let _ = insp.add_spark("极简手账排版", "效率");
        let _ = insp.fuse_idea("周末手冲咖啡路线", "极简手账排版");
        let active_plan = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &zen, term);
        assert!(active_plan.next_project_title.contains("打包成 19.9 元轻量作品包"));

        let tmp = std::env::temp_dir().join("muse_weekly_scroll_test");
        let scroll = export_weekly_dao_scroll_html(&active_plan, term, 2, 9, &tmp)
            .expect("scroll exported");
        let html = std::fs::read_to_string(&scroll).unwrap();
        assert!(html.contains("天机周报"));
        assert!(html.contains(&active_plan.next_project_title));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn value_loop_and_daily_spark_prompts_work() {
        assert!(!daily_spark_prompt(0).is_empty());
        assert_ne!(daily_spark_prompt(0), daily_spark_prompt(1));

        let mut insp = InspirationState::default();
        let mut creator = CreatorState::default();
        let s0 = evaluate_value_loop(&insp, &creator, false);
        assert_eq!(s0.len(), 5);
        assert_eq!(s0.iter().filter(|s| s.done).count(), 0);

        let _ = insp.add_spark("记一条", "灵感");
        let _ = insp.fuse_idea("灵感A", "灵感B");
        let _ = creator.record_income("小作品", "私域", 19.9, "开心");
        let s1 = evaluate_value_loop(&insp, &creator, true);
        assert_eq!(s1.iter().filter(|s| s.done).count(), 4);
    }

    #[test]
    fn universe_portal_links_existing_pages_and_hides_private_rmb() {
        let mut creator = CreatorState::default();
        creator.shop_name = "青云山海门户".into();
        creator.record_income("私密收益测试", "私域", 888.88, "棒").unwrap();
        let tmp = std::env::temp_dir().join("muse_portal_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let shop_dir = tmp.join("creator_shop");
        std::fs::create_dir_all(&shop_dir).unwrap();
        std::fs::write(shop_dir.join("index.html"), "<html>shop</html>").unwrap();
        std::fs::write(shop_dir.join("FELLOWSHIP_CARD.html"), "<html>fellow</html>").unwrap();
        std::fs::write(shop_dir.join("ADVENTURE_demo.html"), "<html>adv</html>").unwrap();
        std::fs::write(shop_dir.join("RECIPE_CARD.html"), "<html>recipe</html>").unwrap();
        std::fs::write(shop_dir.join("PET_CARD.html"), "<html>pet</html>").unwrap();
        std::fs::write(shop_dir.join("INSPIRATION_GALLERY.html"), "<html>gallery</html>").unwrap();

        let term = current_solar_term();
        let portal = export_universe_portal_html(&creator, term, 5, 9, &tmp)
            .expect("portal exported");
        let html = std::fs::read_to_string(&portal).unwrap();
        assert!(html.contains("青云山海门户"));
        assert!(html.contains("index.html"));
        assert!(html.contains("FELLOWSHIP_CARD.html"));
        assert!(html.contains("ADVENTURE_demo.html"));
        assert!(html.contains("RECIPE_CARD.html"));
        assert!(html.contains("药食同源食疗茶饮卡"));
        assert!(html.contains("PET_CARD.html"));
        assert!(html.contains("我的伴生灵宠图鉴名片"));
        assert!(html.contains("INSPIRATION_GALLERY.html"));
        assert!(html.contains("灵感与创意精选画廊"));
        assert!(!html.contains("888.88"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn weekly_ritual_includes_real_flow_sprints() {
        let insp = InspirationState::default();
        let creator = CreatorState::default();
        let fun = FunState::default();
        let adv = AdventureState::default();
        let fel = FellowshipState::default();
        let term = current_solar_term();

        let empty_zen = ZenFusionState::default();
        let plan0 = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &empty_zen, term);
        assert!(!plan0.positive_highlights.iter().any(|h| h.contains("心流创作冲刺")));

        let mut active_zen = ZenFusionState::default();
        active_zen.record_flow_sprint(20);
        let plan1 = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &active_zen, term);
        assert!(plan1
            .positive_highlights
            .iter()
            .any(|h| h.contains("心流创作冲刺") && h.contains("20 分钟")));
    }

    #[test]
    fn publish_full_universe_suite_generates_complete_interlinked_site() {
        let snap = crate::models::ImmortalSnapshot::default();
        let mut insp = InspirationState::default();
        insp.add_spark("做个治愈小工具", "产品").unwrap();
        let mut creator = CreatorState::default();
        creator.shop_name = "万道星辰铺".into();
        creator.record_income("测试作品", "小红书", 39.9, "太好用了！").unwrap();
        let mut fun = FunState::default();
        fun.record_pill("桂花莲子清心羹", "玄品 · 养神甜汤", "晚间温热一小碗，甜润舒缓。");
        let mut adv = AdventureState::default();
        adv.publish_post(
            "西湖慢走",
            crate::adventure::GuideCategory::Travel,
            "杭州",
            "清晨很美",
            "早起",
            5,
            "青云",
        )
        .unwrap();
        let fel = FellowshipState::default();
        let zen = ZenFusionState::default();
        let pet = crate::pet::PetState::default();
        let mut market = crate::market::MarketState::default();
        market
            .add_vault_item(
                "《万道效率手札》",
                crate::market::AssetCategory::Code,
                "公开笔记归档",
                "https://example.com/notes",
                "效率",
                "自创",
            )
            .unwrap();

        let tmp = std::env::temp_dir().join("muse_full_suite_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let rep = publish_full_universe_suite(
            &snap, &insp, &creator, &fun, &adv, &fel, &zen, &pet, &market, &tmp,
        )
            .expect("full suite published");

        let shop_dir = tmp.join("creator_shop");
        assert!(rep.portal_path.exists());
        assert!(shop_dir.join("index.html").exists());
        assert!(shop_dir.join("SHOP_HOME.html").exists());
        assert!(shop_dir.join("DEPLOY_GUIDE.txt").exists());
        assert!(shop_dir.join("JOY_REPORT.html").exists());
        assert!(shop_dir.join("WEEKLY_DAO_SCROLL.html").exists());
        assert!(shop_dir.join("FELLOWSHIP_CARD.html").exists());
        assert!(shop_dir.join("INSPIRATION_BOOK.md").exists());
        assert!(shop_dir.join("INSPIRATION_GALLERY.html").exists());
        assert!(shop_dir.join("CREATOR_INCOME_LEDGER.csv").exists());
        assert!(shop_dir.join("RECIPE_CARD.html").exists());
        assert!(shop_dir.join("PET_CARD.html").exists());
        assert!(shop_dir.join("VAULT_INDEX.html").exists());
        assert!(shop_dir.join("TESTIMONIAL_WALL.html").exists());
        assert!(shop_dir.join("SERVICES_CARD.html").exists());
        assert!(shop_dir.join("SKILL_TREE.html").exists());
        assert!(shop_dir.join("ABOUT.html").exists());
        assert!(shop_dir.join("SECT_CARD.html").exists());
        assert!(shop_dir.join("SEARCH_INDEX.json").exists());
        assert!(shop_dir.join("feed.xml").exists());
        assert!(shop_dir.join("SITE_MANIFEST.json").exists());
        assert!(shop_dir.join("PORTAL_README.md").exists());
        assert!(shop_dir.join("404.html").exists());
        assert!(shop_dir.join("robots.txt").exists());
        assert!(shop_dir.join("sitemap.xml").exists());
        assert!(rep.generated_files.len() >= 24);

        let search_idx_raw = std::fs::read_to_string(shop_dir.join("SEARCH_INDEX.json")).unwrap();
        assert!(search_idx_raw.contains("做个治愈小工具"));
        assert!(search_idx_raw.contains("《万道效率手札》"));
        assert!(search_idx_raw.contains("VAULT_INDEX.html"));
        assert!(!search_idx_raw.contains("39.90"));

        let sitemap_raw = std::fs::read_to_string(shop_dir.join("sitemap.xml")).unwrap();
        assert!(sitemap_raw.contains("PORTAL.html"));
        assert!(sitemap_raw.contains("index.html"));
        assert!(sitemap_raw.contains("ORACLE_CARD.html"));
        assert!(sitemap_raw.contains("ORACLE_JOURNAL.html"));
        assert!(sitemap_raw.contains("SEASON_REVIEW.html"));
        assert!(sitemap_raw.contains("VAULT_INDEX.html"));
        assert!(sitemap_raw.contains("SERVICES_CARD.html"));
        assert!(sitemap_raw.contains("SKILL_TREE.html"));
        assert!(sitemap_raw.contains("ABOUT.html"));
        assert!(sitemap_raw.contains("SECT_CARD.html"));
        assert!(!sitemap_raw.contains("404.html"));
        let robots_raw = std::fs::read_to_string(shop_dir.join("robots.txt")).unwrap();
        assert!(robots_raw.contains("Sitemap: ./sitemap.xml"));

        let feed_raw = std::fs::read_to_string(shop_dir.join("feed.xml")).unwrap();
        assert!(feed_raw.contains("<rss version=\"2.0\">"));
        assert!(feed_raw.contains("PORTAL.html"));
        assert!(feed_raw.contains("SKILL_TREE.html"));
        assert!(feed_raw.contains("ABOUT.html"));
        assert!(feed_raw.contains("SECT_CARD.html"));
        assert!(feed_raw.contains("SERVICES_CARD.html"));
        assert!(!feed_raw.contains("404.html"));
        assert!(!feed_raw.contains("39.90"));

        let skill_html = std::fs::read_to_string(shop_dir.join("SKILL_TREE.html")).unwrap();
        assert!(skill_html.contains("万道现实技能树"));
        assert!(skill_html.contains("灵光捕手"));
        assert!(skill_html.contains("独立造物主"));
        assert!(skill_html.contains("toggleSkillTheme"));
        assert!(skill_html.contains("og:title"));
        assert!(!skill_html.contains("39.90"));

        let about_html = std::fs::read_to_string(shop_dir.join("ABOUT.html")).unwrap();
        assert!(about_html.contains("关于我"));
        assert!(about_html.contains("og:title"));
        assert!(about_html.contains("twitter:card"));
        assert!(about_html.contains("data:image/svg+xml"));
        assert!(about_html.contains("copyAboutIntro"));
        assert!(!about_html.contains("39.90"));

        let portal_search_check = std::fs::read_to_string(&rep.portal_path).unwrap();
        assert!(portal_search_check.contains("portal-search"));
        assert!(portal_search_check.contains("filterPortalCards"));
        assert!(portal_search_check.contains("setPortalCategory"));
        assert!(portal_search_check.contains("data-cat=\"creator\""));
        assert!(portal_search_check.contains("togglePortalTheme"));
        assert!(portal_search_check.contains("strollRandomPage"));
        assert!(portal_search_check.contains("og:title"));
        assert!(portal_search_check.contains("data:image/svg+xml"));
        assert!(portal_search_check.contains("VAULT_INDEX.html"));
        assert!(portal_search_check.contains("SKILL_TREE.html"));
        assert!(portal_search_check.contains("ABOUT.html"));
        assert!(portal_search_check.contains("SECT_CARD.html"));
        assert!(portal_search_check.contains("ORACLE_CARD.html"));
        assert!(portal_search_check.contains("ORACLE_JOURNAL.html"));
        assert!(portal_search_check.contains("SEASON_REVIEW.html"));
        assert!(portal_search_check.contains("portal-deep-index"));
        assert!(portal_search_check.contains("《万道效率手札》"));
        assert!(portal_search_check.contains("feed.xml"));

        let wall_raw = std::fs::read_to_string(shop_dir.join("TESTIMONIAL_WALL.html")).unwrap();
        assert!(wall_raw.contains("太好用了！"));
        assert!(!wall_raw.contains("39.90"));

        let manifest_raw = std::fs::read_to_string(shop_dir.join("SITE_MANIFEST.json")).unwrap();
        assert!(manifest_raw.contains("万道星辰铺"));
        assert!(!manifest_raw.contains("39.90"));

        let readme_raw = std::fs::read_to_string(shop_dir.join("PORTAL_README.md")).unwrap();
        assert!(readme_raw.contains("Cloudflare Pages"));
        assert!(readme_raw.contains("PORTAL.html"));

        let portal_html = std::fs::read_to_string(&rep.portal_path).unwrap();
        assert!(portal_html.contains("万道星辰铺"));
        assert!(portal_html.contains("index.html"));
        assert!(portal_html.contains("WEEKLY_DAO_SCROLL.html"));
        assert!(portal_html.contains("FELLOWSHIP_CARD.html"));
        assert!(portal_html.contains("RECIPE_CARD.html"));
        assert!(portal_html.contains("PET_CARD.html"));
        assert!(portal_html.contains("INSPIRATION_GALLERY.html"));
        assert!(!portal_html.contains("39.90"));
        assert!(rep.audit.html_pages_checked >= 12);
        assert!(rep.audit.broken_links.is_empty(), "broken: {:?}", rep.audit.broken_links);
        assert!(rep.audit.privacy_clean, "leaked: {:?}", rep.audit.leaked_files);
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn export_skill_tree_html_writes_branches_progress_and_hides_rmb() {
        let mut insp = InspirationState::default();
        insp.add_spark("把经验沉淀为静态个人站", "造物").unwrap();
        let mut creator = CreatorState {
            shop_name: "星辰万道馆".into(),
            ..Default::default()
        };
        creator
            .record_income("测试包", "小红书", 88.88, "很实用")
            .unwrap();
        let fun = FunState::default();
        let adv = AdventureState::default();
        let fel = FellowshipState::default();
        let zen = ZenFusionState::default();

        let nodes = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
        let term = current_solar_term();
        let tmp = std::env::temp_dir().join("muse_skill_tree_html_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = export_skill_tree_html(&creator, &nodes, term, &tmp).unwrap();
        let raw = std::fs::read_to_string(&path).unwrap();
        assert!(raw.contains("星辰万道馆"));
        assert!(raw.contains("💎 造物生财脉"));
        assert!(raw.contains("🌿 药食身心脉"));
        assert!(raw.contains("🌌 山海探索脉"));
        assert!(raw.contains("已点亮"));
        assert!(raw.contains("PORTAL.html"));
        assert!(!raw.contains("88.88"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn export_about_page_html_writes_now_stats_og_meta_and_hides_rmb() {
        let mut insp = InspirationState::default();
        insp.add_spark("记录一段真诚的成长手札", "生活").unwrap();
        let mut creator = CreatorState {
            shop_name: "青云山房".into(),
            shop_bio: "专注效率工具与治愈手札的独立创作者".into(),
            shop_contact: "微信号 qingyun_dao".into(),
            ..Default::default()
        };
        creator
            .record_income("手札", "小红书", 123.45, "非常棒")
            .unwrap();
        let fun = FunState::default();
        let adv = AdventureState::default();
        let fel = FellowshipState::default();
        let zen = ZenFusionState::default();
        let nodes = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
        let term = current_solar_term();

        let tmp = std::env::temp_dir().join("muse_about_page_html_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = export_about_page_html(&creator, &insp, &adv, &fel, &zen, &nodes, term, &tmp)
            .unwrap();
        let raw = std::fs::read_to_string(&path).unwrap();
        assert!(raw.contains("青云山房"));
        assert!(raw.contains("专注效率工具与治愈手札的独立创作者"));
        assert!(raw.contains("og:title"));
        assert!(raw.contains("twitter:card"));
        assert!(raw.contains("data:image/svg+xml"));
        assert!(raw.contains("灵光捕手"));
        assert!(raw.contains("PORTAL.html"));
        assert!(!raw.contains("123.45"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn export_sect_card_html_renders_custom_sects_invite_copy_and_hides_rmb() {
        let mut snap = crate::models::ImmortalSnapshot::default();
        snap.custom_sects.push(crate::models::CustomSect {
            sect_id: "sect_secret_id".into(),
            name: "青云炼丹阁".into(),
            dao_path: "yangsheng_dao".into(),
            dimension: "yangqi".into(),
            creed: "采本草精华，稳守作息与心神。".into(),
            challenge_title: "7 日温润早睡挑战".into(),
            invite_code: "QY-DAN-2026".into(),
            created_at: "2026-12-13".into(),
            disciples: vec![crate::models::SectDisciple {
                disciple_id: "d1".into(),
                sect_id: "sect_secret_id".into(),
                disciple_name: "青囊护法".into(),
                disciple_kind: "ai_avatar".into(),
                role_title: "护法长老".into(),
                bound_agent_id: "".into(),
                note: "".into(),
                joined_at: "2026-12-13".into(),
            }],
        });
        let mut creator = CreatorState {
            shop_name: "青云山房".into(),
            shop_contact: "微信号 qingyun_dao".into(),
            ..Default::default()
        };
        creator
            .record_income("秘传笔记", "私域", 666.66, "超赞")
            .unwrap();
        let term = current_solar_term();
        let tmp = std::env::temp_dir().join("muse_sect_card_html_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = export_sect_card_html(&snap, &creator, term, &tmp).unwrap();
        let raw = std::fs::read_to_string(&path).unwrap();
        assert!(raw.contains("青云炼丹阁"));
        assert!(raw.contains("QY-DAN-2026"));
        assert!(raw.contains("青囊护法"));
        assert!(raw.contains("护法长老"));
        assert!(raw.contains("copySectPitch"));
        assert!(raw.contains("og:title"));
        assert!(raw.contains("PORTAL.html"));
        assert!(!raw.contains("666.66"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn cached_cosmos_view_reuses_arc_when_unchanged() {
        let mut insp = InspirationState::default();
        let creator = CreatorState::default();
        let fun = FunState::default();
        let adv = AdventureState::default();
        let fel = FellowshipState::default();
        let zen = ZenFusionState::default();
        let term = current_solar_term();

        let (n1, _, w1) = cached_cosmos_view(&insp, &creator, &fun, &adv, &fel, &zen, term);
        let (n2, _, w2) = cached_cosmos_view(&insp, &creator, &fun, &adv, &fel, &zen, term);
        assert!(std::sync::Arc::ptr_eq(&n1, &n2));
        assert!(std::sync::Arc::ptr_eq(&w1, &w2));

        let _ = insp.add_spark("测试缓存失效灵光", "缓存验证");
        let (n3, _, w3) = cached_cosmos_view(&insp, &creator, &fun, &adv, &fel, &zen, term);
        assert!(!std::sync::Arc::ptr_eq(&n1, &n3));
        assert!(!std::sync::Arc::ptr_eq(&w1, &w3));
    }
}

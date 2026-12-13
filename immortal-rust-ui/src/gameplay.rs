use crate::models::ImmortalSnapshot;
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON, GOLD, GOLD_BRIGHT, GOLD_SOFT,
    JADE, JADE_SOFT, TEXT_MAIN, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, Color32, FontId, Pos2, Rect, Rounding, Stroke, Vec2};
use serde::{Deserialize, Serialize};
use std::f32::consts::{PI, TAU};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RefinedPill {
    pub name: String,
    pub grade: String,
    pub effect_note: String,
    pub count: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct FunState {
    pub equipped_title: String,
    pub meditation_sessions_completed: u32,
    pub fortune_draws_count: u32,
    pub last_fortune_idx: Option<usize>,
    pub refined_pills: Vec<RefinedPill>,
}

impl FunState {
    pub fn storage_path() -> PathBuf {
        let dir = std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"));
        dir.join("immortal_fun_state.json")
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

    pub fn record_pill(&mut self, name: &str, grade: &str, effect_note: &str) {
        if let Some(existing) = self.refined_pills.iter_mut().find(|p| p.name == name) {
            existing.count += 1;
        } else {
            self.refined_pills.push(RefinedPill {
                name: name.to_string(),
                grade: grade.to_string(),
                effect_note: effect_note.to_string(),
                count: 1,
            });
        }
        self.save();
    }

    pub fn consume_pill(&mut self, name: &str) -> bool {
        if let Some(existing) = self.refined_pills.iter_mut().find(|p| p.name == name && p.count > 0) {
            existing.count -= 1;
            self.save();
            true
        } else {
            false
        }
    }
}

pub struct FortuneSlip {
    pub rank: &'static str,
    pub title: &'static str,
    pub poem: &'static str,
    pub lucky_dao: &'static str,
    pub dimension: &'static str,
    pub quest_title: &'static str,
    pub quest_step: &'static str,
}

pub const FORTUNE_SLIPS: &[FortuneSlip] = &[
    FortuneSlip {
        rank: "上上签",
        title: "紫气东来 · 灵感破晓",
        poem: "云开雾散见昆仑，一念清明万象新。",
        lucky_dao: "创作道 / 灵感道",
        dimension: "linggan",
        quest_title: "奇遇微步：记录 3 条今日灵感火花",
        quest_step: "花 5 分钟写下脑海中浮现的 3 个创意或想做的小作品点子。",
    },
    FortuneSlip {
        rank: "上吉签",
        title: "青囊采露 · 元气归春",
        poem: "深山幽谷本草香，调息养气寿绵长。",
        lucky_dao: "养生道 / 体魄道",
        dimension: "yangqi",
        quest_title: "奇遇微步：本草温水与舒展调息",
        quest_step: "起身倒一杯温水或热茶，远眺窗外并轻度拉伸肩颈 5 分钟。",
    },
    FortuneSlip {
        rank: "中上签",
        title: "剑鸣霜刃 · 技艺精进",
        poem: "十年磨剑非虚度，今日一锋破寒烟。",
        lucky_dao: "技艺道 / 智慧道",
        dimension: "lingli",
        quest_title: "奇遇微步：攻克 1 个具体小难题",
        quest_step: "挑选当下最想推进的 1 个小技术点或阅读片段，专注推进 10 分钟。",
    },
    FortuneSlip {
        rank: "上吉签",
        title: "静水垂纶 · 道心澄明",
        poem: "风定波平照孤月，不急不躁自生慧。",
        lucky_dao: "心境道 / 悟道",
        dimension: "xinjing",
        quest_title: "奇遇微步：静心复盘今日最重要的一件事",
        quest_step: "写下今天最值得做成的一件小事，其余琐事安心暂缓。",
    },
    FortuneSlip {
        rank: "中吉签",
        title: "玄铁铸器 · 实干生金",
        poem: "空谈误道难成器，落地一砖胜千言。",
        lucky_dao: "财富道 / 自律道",
        dimension: "liliang",
        quest_title: "奇遇微步：整理 1 份可交付成果",
        quest_step: "把近期做完的一小段成果整理干净并存档或提交一次 Git。",
    },
    FortuneSlip {
        rank: "安泰签",
        title: "松下听泉 · 无咎休整",
        poem: "张弛有度天行健，留白方能纳百川。",
        lucky_dao: "体魄道 / 心境道",
        dimension: "tipo",
        quest_title: "奇遇微步：散步回血或早睡约定",
        quest_step: "离开屏幕走动 5 分钟，或为今晚定下温柔的放下手机时间。",
    },
    FortuneSlip {
        rank: "上上签",
        title: "墨宝成市 · 造物生辉",
        poem: "尺素微光能照远，真诚一卷值千金。",
        lucky_dao: "造物道 / 财富道",
        dimension: "linggan",
        quest_title: "奇遇微步：打磨 1 份轻量作品简介",
        quest_step: "挑一个你已经做过的小笔记或工具，用 3 句话写清它能帮谁解决什么痛点。",
    },
    FortuneSlip {
        rank: "上吉签",
        title: "藏经温故 · 旧玉生新",
        poem: "温故方知新意藏，书架尘封亦有光。",
        lucky_dao: "智慧道 / 悟道",
        dimension: "lingli",
        quest_title: "奇遇微步：藏经阁随机抽典温故 1 次",
        quest_step: "前往藏经阁点一次「随机抽典温故」，把旧藏里最有启发的一句记到今天。",
    },
    FortuneSlip {
        rank: "上吉签",
        title: "山门结缘 · 同频相逢",
        poem: "莫愁前路无知己，一纸拜帖引凤来。",
        lucky_dao: "社交道 / 宗门道",
        dimension: "yangqi",
        quest_title: "奇遇微步：向 1 位同好分享真诚收获",
        quest_step: "给朋友或同修发一条不推销、纯分享的小心得或一句温暖问候。",
    },
    FortuneSlip {
        rank: "中上签",
        title: "灵宠衔芝 · 轻盈同行",
        poem: "青囊灵兽伴书案，莫把忙忙碌作愁。",
        lucky_dao: "心境道 / 养生道",
        dimension: "xinjing",
        quest_title: "奇遇微步：摸摸灵宠并做 3 次慢呼吸",
        quest_step: "去灵宠殿摸摸头或投喂 1 枚灵膳，再深吸 4 秒、慢呼 4 秒放松双肩。",
    },
];

pub struct HerbInfo {
    pub dim_key: &'static str,
    pub herb_name: &'static str,
    pub food_name: &'static str,
    pub flavor: &'static str,
    pub count: u32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FurnaceMode {
    CulinaryCuisine,
    AlchemyPill,
}

pub fn derive_herbs_from_snapshot(snap: &ImmortalSnapshot) -> Vec<HerbInfo> {
    let mapping = [
        ("lingli", "宁神星莲", "陈皮灵芽", "由「灵力」修为凝聚"),
        ("yangqi", "晨露灵芝", "金桂莲子", "由「阳气」作息凝聚"),
        ("liliang", "玄铁赤参", "虫草鲜菇", "由「力量」实干凝聚"),
        ("tipo", "青龙活骨草", "雪梨百合", "由「体魄」运动凝聚"),
        ("linggan", "碧落流光花", "青梅紫苏", "由「灵感」创作凝聚"),
        ("xinjing", "太和清心竹", "太和银耳", "由「心境」静修凝聚"),
    ];
    let dims = snap
        .growth_summary
        .as_ref()
        .map(|g| g.dimensions.as_slice())
        .unwrap_or(&[]);

    mapping
        .iter()
        .map(|(k, herb, food, flavor)| {
            let score = dims
                .iter()
                .find(|d| d.key == *k)
                .map(|d| d.score.max(0) as u32)
                .unwrap_or(0);
            // Every 10 real points yields 1 spirit herb (+1 starter herb so users can try alchemy immediately)
            let count = 1 + score / 10;
            HerbInfo {
                dim_key: k,
                herb_name: herb,
                food_name: food,
                flavor,
                count,
            }
        })
        .collect()
}

pub fn match_alchemy_recipe(selected_dims: &[String]) -> (&'static str, &'static str, &'static str) {
    let has = |k: &str| selected_dims.iter().any(|s| s == k);
    if selected_dims.len() >= 3 {
        ("万道合元丹", "天品 · 融通", "三脉灵草同炉相济，象征多维成长和谐共振。")
    } else if has("yangqi") && has("xinjing") {
        ("太和清心丹", "玄品 · 养神", "调和作息与心神，烦躁退散、稳守道心。")
    } else if has("lingli") && has("linggan") {
        ("天机破境丹", "地品 · 启智", "灵感与深度思考交融，最宜攻克创作与研发瓶颈。")
    } else if has("liliang") && has("tipo") {
        ("龙虎精元丹", "玄品 · 锻体", "强健执行力与体魄续航，步履沉稳不内耗。")
    } else if has("yangqi") || has("tipo") {
        ("青囊回春散", "灵品 · 温养", "药王丹宗基础本草方，提醒今日劳逸结合。")
    } else {
        ("聚气凝露丸", "灵品 · 启灵", "初阶凝神丹药，纪念一次踏实的现实修炼。")
    }
}

pub fn match_culinary_recipe(selected_dims: &[String]) -> (&'static str, &'static str, &'static str) {
    let has = |k: &str| selected_dims.iter().any(|s| s == k);
    if selected_dims.len() >= 3 {
        (
            "八宝灵韵佛跳墙",
            "天品 · 满汉灵膳",
            "三脉鲜材同锅慢煨：周末犒劳自己一顿丰盛均衡的热菜，好好吃饭也是修行。",
        )
    } else if has("yangqi") && has("xinjing") {
        (
            "桂花莲子清心羹",
            "玄品 · 养神甜汤",
            "银耳莲子佐少许干桂花：晚间温热一小碗，甜润舒缓一天的紧绷心神。",
        )
    } else if has("lingli") && has("linggan") {
        (
            "陈皮山药醒神茶",
            "地品 · 启智茶饮",
            "温润陈皮配红枣山药粥：午后替代过浓咖啡，清清爽爽延续创作思路。",
        )
    } else if has("liliang") && has("tipo") {
        (
            "菌菇虫草花老火暖汤",
            "玄品 · 元气膳汤",
            "运动或忙碌后喝一碗热腾腾的菌菇鲜汤，暖胃又踏实。",
        )
    } else if has("yangqi") || has("tipo") {
        (
            "百合雪梨润露饮",
            "灵品 · 润燥糖水",
            "久坐空调房或用嗓多时，来一杯温热雪梨百合甜汤，温润自在。",
        )
    } else {
        (
            "青梅紫苏解郁饮",
            "灵品 · 爽口灵茶",
            "午后犯困或心烦时，来一杯酸甜清爽的青梅茶饮，轻快重启状态。",
        )
    }
}

pub struct SeasonalSecretRecipe {
    pub season_label: &'static str,
    pub required_dims: [&'static str; 3],
    pub pill_name: &'static str,
    pub pill_grade: &'static str,
    pub pill_note: &'static str,
    pub dish_name: &'static str,
    pub dish_grade: &'static str,
    pub dish_note: &'static str,
}

const SEASONAL_SECRETS: &[SeasonalSecretRecipe] = &[
    SeasonalSecretRecipe {
        season_label: "春季限定（立春 ~ 谷雨）",
        required_dims: ["yangqi", "linggan", "xinjing"],
        pill_name: "青帝生春丹",
        pill_grade: "仙品 · 春季限定",
        pill_note: "立春至谷雨时令秘方：生发灵感与元气，助你轻装开启新局。",
        dish_name: "明前春茶青团露",
        dish_grade: "仙品 · 春季御膳",
        dish_note: "明前绿茶配清香艾草青团：春困一扫而空，满口山野清气。",
    },
    SeasonalSecretRecipe {
        season_label: "夏季限定（立夏 ~ 大暑）",
        required_dims: ["yangqi", "tipo", "xinjing"],
        pill_name: "碧落清暑丹",
        pill_grade: "仙品 · 夏季限定",
        pill_note: "立夏至大暑时令秘方：清心降火、稳住盛夏专注与体魄续航。",
        dish_name: "薄荷杨梅冰玉盏",
        dish_grade: "仙品 · 夏季御膳",
        dish_note: "冰镇杨梅佐青梅薄荷：午后一杯透心舒爽，远离燥热内耗。",
    },
    SeasonalSecretRecipe {
        season_label: "秋季限定（立秋 ~ 霜降）",
        required_dims: ["lingli", "linggan", "xinjing"],
        pill_name: "金桂凝神丹",
        pill_grade: "仙品 · 秋季限定",
        pill_note: "立秋至霜降时令秘方：澄澈秋思、沉淀硕果，最宜著书立说。",
        dish_name: "金桂秋梨玉露羹",
        dish_grade: "仙品 · 秋季御膳",
        dish_note: "温润秋梨慢炖银耳佐干桂花：秋燥退散，夜读创作更从容。",
    },
    SeasonalSecretRecipe {
        season_label: "冬季限定（立冬 ~ 大寒）",
        required_dims: ["yangqi", "liliang", "tipo"],
        pill_name: "玄冬温阳丹",
        pill_grade: "仙品 · 冬季限定",
        pill_note: "立冬至大寒时令秘方：藏暖蓄力、固本培元，岁寒亦有生光。",
        dish_name: "围炉陈皮姜枣暖煲",
        dish_grade: "仙品 · 冬季御膳",
        dish_note: "老姜红枣陈皮慢煨温补暖汤：冬夜围炉一碗，手脚回暖心更安。",
    },
];

pub fn seasonal_secret_for_month(month: usize) -> &'static SeasonalSecretRecipe {
    match month {
        2..=4 => &SEASONAL_SECRETS[0],
        5..=7 => &SEASONAL_SECRETS[1],
        8..=10 => &SEASONAL_SECRETS[2],
        _ => &SEASONAL_SECRETS[3],
    }
}

pub fn current_seasonal_secret() -> &'static SeasonalSecretRecipe {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_797_158_400);
    let month = crate::cosmos::current_month_from_epoch(secs);
    seasonal_secret_for_month(month)
}

fn has_exact_trio(selected_dims: &[String], trio: [&str; 3]) -> bool {
    selected_dims.len() == 3 && trio.iter().all(|req| selected_dims.iter().any(|s| s == req))
}

/// Resolves alchemy recipe with seasonal limited secret recipes and all-season rare secret recipes.
/// Returns `(name, grade, note, is_secret)`.
pub fn match_alchemy_recipe_with_month(
    selected_dims: &[String],
    month: usize,
) -> (&'static str, &'static str, &'static str, bool) {
    let seasonal = seasonal_secret_for_month(month);
    if has_exact_trio(selected_dims, seasonal.required_dims) {
        return (seasonal.pill_name, seasonal.pill_grade, seasonal.pill_note, true);
    }
    if has_exact_trio(selected_dims, ["lingli", "liliang", "linggan"]) {
        return (
            "九霄剑心造物丹",
            "绝品 · 稀有秘方",
            "灵力、实干与灵感三绝合一：破除拖延心魔，一剑铸成代表作。",
            true,
        );
    }
    if has_exact_trio(selected_dims, ["lingli", "yangqi", "tipo"]) {
        return (
            "太虚长生玉液丹",
            "绝品 · 稀有秘方",
            "智、气、体三脉同源：长久精进而不透支，细水长流见真章。",
            true,
        );
    }
    let (n, g, e) = match_alchemy_recipe(selected_dims);
    (n, g, e, false)
}

/// Resolves culinary recipe with seasonal limited royal dishes and all-season rare dishes.
/// Returns `(name, grade, note, is_secret)`.
pub fn match_culinary_recipe_with_month(
    selected_dims: &[String],
    month: usize,
) -> (&'static str, &'static str, &'static str, bool) {
    let seasonal = seasonal_secret_for_month(month);
    if has_exact_trio(selected_dims, seasonal.required_dims) {
        return (seasonal.dish_name, seasonal.dish_grade, seasonal.dish_note, true);
    }
    if has_exact_trio(selected_dims, ["lingli", "liliang", "linggan"]) {
        return (
            "星河松风提神宴",
            "绝品 · 稀有灵膳",
            "手冲陈皮热饮配坚果山药糕：深度创作冲刺的温和能量补给。",
            true,
        );
    }
    if has_exact_trio(selected_dims, ["lingli", "yangqi", "tipo"]) {
        return (
            "五福灵芝菌菇养生锅",
            "绝品 · 稀有灵膳",
            "菌菇虫草配时蔬慢煮清汤：一周辛劳后的温和回血仪式。",
            true,
        );
    }
    let (n, g, e) = match_culinary_recipe(selected_dims);
    (n, g, e, false)
}

pub fn current_month_now() -> usize {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_797_158_400);
    crate::cosmos::current_month_from_epoch(secs)
}

pub struct TitleBadge {
    pub title: &'static str,
    pub desc: &'static str,
    pub unlocked: bool,
}

pub fn compute_titles(snap: &ImmortalSnapshot, fun: &FunState) -> Vec<TitleBadge> {
    let score = snap.growth_summary.as_ref().map(|g| g.total_score).unwrap_or(0);
    let official_cnt = snap
        .growth_summary
        .as_ref()
        .map(|g| g.counts.official_events)
        .unwrap_or(0);
    let has_sect = !snap.custom_sects.is_empty();
    let total_disciples: usize = snap.custom_sects.iter().map(|s| s.disciples.len()).sum();

    vec![
        TitleBadge {
            title: "初踏仙途",
            desc: "完成灵根启灵建档",
            unlocked: snap.profile.is_some(),
        },
        TitleBadge {
            title: "勤修道友",
            desc: "累计完成 ≥ 3 条正式现实修炼记录",
            unlocked: official_cnt >= 3,
        },
        TitleBadge {
            title: "筑基真人",
            desc: "道果积分达到 120（筑基凝元）",
            unlocked: score >= 120,
        },
        TitleBadge {
            title: "一宗之主",
            desc: "成功自创个人宗门",
            unlocked: has_sect,
        },
        TitleBadge {
            title: "桃李满门",
            desc: "自创宗门招收 ≥ 1 名弟子",
            unlocked: total_disciples >= 1,
        },
        TitleBadge {
            title: "百草丹师",
            desc: "在药王丹房成功炼成 ≥ 1 炉灵丹",
            unlocked: !fun.refined_pills.is_empty(),
        },
        TitleBadge {
            title: "丹道秘宗",
            desc: "触发并炼成 ≥ 1 炉仙品节气限定或绝品稀有秘方",
            unlocked: fun
                .refined_pills
                .iter()
                .any(|p| p.grade.contains("仙品") || p.grade.contains("绝品")),
        },
        TitleBadge {
            title: "周天行者",
            desc: "完成 ≥ 1 次沉浸式聚灵打坐",
            unlocked: fun.meditation_sessions_completed >= 1,
        },
        TitleBadge {
            title: "问天机客",
            desc: "摇签问天机 ≥ 1 次",
            unlocked: fun.fortune_draws_count >= 1,
        },
    ]
}

pub fn pick_fortune_index(seed_bump: u32) -> usize {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(42);
    ((secs as usize) ^ ((seed_bump as usize) * 131)) % FORTUNE_SLIPS.len()
}

pub struct GameplayRuntime {
    pub fun: FunState,
    // Meditation timer
    pub med_target_secs: f64,
    pub med_elapsed_secs: f64,
    pub med_running: bool,
    pub med_last_frame_time: Option<f64>,
    pub med_completed_banner: bool,
    // Alchemy & Culinary dual furnace
    pub furnace_mode: FurnaceMode,
    pub selected_herbs: Vec<String>,
    pub alchemy_brewing_secs: f32, // > 0 means currently brewing (counts down from 2.0s)
    pub last_refined_toast: String,
    // Celebration burst timer (seconds remaining)
    pub celebration_secs: f32,
}

impl GameplayRuntime {
    pub fn new() -> Self {
        Self {
            fun: FunState::load(),
            med_target_secs: 300.0, // default 5 min
            med_elapsed_secs: 0.0,
            med_running: false,
            med_last_frame_time: None,
            med_completed_banner: false,
            furnace_mode: FurnaceMode::CulinaryCuisine,
            selected_herbs: vec!["yangqi".to_string(), "xinjing".to_string()],
            alchemy_brewing_secs: 0.0,
            last_refined_toast: String::new(),
            celebration_secs: 0.0,
        }
    }

    pub fn trigger_celebration(&mut self) {
        self.celebration_secs = 2.4;
    }

    pub fn tick(&mut self, now_time: f64, dt: f32) {
        if self.celebration_secs > 0.0 {
            self.celebration_secs = (self.celebration_secs - dt).max(0.0);
        }

        if self.med_running {
            if let Some(prev) = self.med_last_frame_time {
                let delta = (now_time - prev).clamp(0.0, 2.0);
                self.med_elapsed_secs += delta;
                if self.med_elapsed_secs >= self.med_target_secs {
                    self.med_elapsed_secs = self.med_target_secs;
                    self.med_running = false;
                    self.med_completed_banner = true;
                    self.fun.meditation_sessions_completed += 1;
                    self.fun.save();
                    self.trigger_celebration();
                }
            }
            self.med_last_frame_time = Some(now_time);
        } else {
            self.med_last_frame_time = None;
        }

        if self.alchemy_brewing_secs > 0.0 {
            self.alchemy_brewing_secs -= dt;
            if self.alchemy_brewing_secs <= 0.0 {
                self.alchemy_brewing_secs = 0.0;
                let month = current_month_now();
                let (name, grade, note, is_secret) = match self.furnace_mode {
                    FurnaceMode::CulinaryCuisine => {
                        match_culinary_recipe_with_month(&self.selected_herbs, month)
                    }
                    FurnaceMode::AlchemyPill => {
                        match_alchemy_recipe_with_month(&self.selected_herbs, month)
                    }
                };
                self.fun.record_pill(name, grade, note);
                self.last_refined_toast = match (self.furnace_mode, is_secret) {
                    (FurnaceMode::CulinaryCuisine, true) => {
                        format!("✨ 触发隐藏秘方！灵膳出锅【{name}】（{grade}）— {note}")
                    }
                    (FurnaceMode::AlchemyPill, true) => {
                        format!("✨ 触发隐藏秘方！丹成出炉【{name}】（{grade}）— {note}")
                    }
                    (FurnaceMode::CulinaryCuisine, false) => {
                        format!("灵膳出锅！【{name}】（{grade}）— {note}")
                    }
                    (FurnaceMode::AlchemyPill, false) => {
                        format!("丹成出炉！【{name}】（{grade}）— {note}")
                    }
                };
                self.trigger_celebration();
            }
        }
    }
}

pub fn draw_celebration_burst(ui: &egui::Ui, rect: Rect, remaining_secs: f32, reduce_motion: bool) {
    if remaining_secs <= 0.0 || reduce_motion {
        return;
    }
    let painter = ui.painter_at(rect);
    let progress = 1.0 - (remaining_secs / 2.4).clamp(0.0, 1.0);
    let alpha = ((1.0 - progress) * 210.0) as u8;
    let center = rect.center();

    // Expanding golden-jade breakthrough wave
    let ring_r = 40.0 + progress * 340.0;
    painter.circle_stroke(
        center,
        ring_r,
        Stroke::new(3.0_f32, Color32::from_rgba_unmultiplied(255, 226, 138, alpha / 2)),
    );
    for i in 0..24 {
        let fi = i as f32;
        let a = (fi / 24.0) * TAU + progress * 1.4;
        let dist = 30.0 + progress * (180.0 + (i % 5) as f32 * 45.0);
        let pos = Pos2::new(center.x + dist * a.cos(), center.y + dist * a.sin());
        let col = if i % 2 == 0 {
            Color32::from_rgba_unmultiplied(255, 224, 128, alpha)
        } else {
            Color32::from_rgba_unmultiplied(56, 224, 198, alpha)
        };
        painter.circle_filled(pos, 3.5_f32 * (1.0 - progress * 0.5), col);
    }
}

pub fn draw_meditation_vortex(
    ui: &mut egui::Ui,
    progress: f32,
    remaining_secs: f64,
    running: bool,
    reduce_motion: bool,
) {
    let size = Vec2::new(190.0, 190.0);
    let (rect, _) = ui.allocate_exact_size(size, egui::Sense::hover());
    let p = ui.painter_at(rect);
    let c = rect.center();
    let t = if reduce_motion {
        0.0_f32
    } else {
        ui.input(|i| i.time) as f32
    };

    // 4-second inhale / 4-second exhale breathing cycle
    let breath = if running && !reduce_motion {
        0.5 + 0.5 * (t * PI / 4.0).sin()
    } else {
        0.4
    };
    let outer_r = 66.0 + breath * 14.0;
    p.circle_filled(
        c,
        outer_r,
        Color32::from_rgba_unmultiplied(56, 224, 198, (28.0 + breath * 32.0) as u8),
    );
    p.circle_filled(c, 58.0_f32, Color32::from_rgba_unmultiplied(10, 18, 30, 240));
    p.circle_stroke(c, 58.0_f32, Stroke::new(4.0_f32, BORDER_SUBTLE));

    // Progress arc
    let frac = progress.clamp(0.0, 1.0);
    if frac > 0.005 {
        let segs = ((frac * 60.0).round() as usize).max(1);
        let mut pts = Vec::with_capacity(segs + 1);
        for i in 0..=segs {
            let a = -PI / 2.0 + (i as f32 / segs as f32) * frac * TAU;
            pts.push(Pos2::new(c.x + 58.0 * a.cos(), c.y + 58.0 * a.sin()));
        }
        p.add(egui::Shape::line(pts, Stroke::new(5.0_f32, JADE)));
    }

    let mins = (remaining_secs.ceil() as u64) / 60;
    let secs = (remaining_secs.ceil() as u64) % 60;
    let phase_txt = if !running {
        "静候入定"
    } else if (t * PI / 4.0).cos() >= 0.0 {
        "吸气 · 纳灵"
    } else {
        "呼气 · 归元"
    };
    p.text(
        Pos2::new(c.x, c.y - 16.0),
        egui::Align2::CENTER_CENTER,
        phase_txt,
        theme::kai_font(14.5),
        GOLD_BRIGHT,
    );
    p.text(
        Pos2::new(c.x, c.y + 12.0),
        egui::Align2::CENTER_CENTER,
        format!("{mins:02}:{secs:02}"),
        FontId::monospace(22.0),
        TEXT_MAIN,
    );
}

pub fn draw_alchemy_furnace(
    ui: &mut egui::Ui,
    brewing_secs: f32,
    herbs_count: usize,
    reduce_motion: bool,
) {
    let size = Vec2::new(150.0, 140.0);
    let (rect, _) = ui.allocate_exact_size(size, egui::Sense::hover());
    let p = ui.painter_at(rect);
    let c = rect.center();
    let t = if reduce_motion {
        0.0_f32
    } else {
        ui.input(|i| i.time) as f32
    };
    let active = brewing_secs > 0.0;

    // Furnace flame glow beneath cauldron
    let glow_alpha = if active {
        (110.0 + 70.0 * (t * 10.0).sin().abs()) as u8
    } else {
        42
    };
    p.circle_filled(
        Pos2::new(c.x, c.y + 30.0),
        if active { 42.0_f32 } else { 28.0_f32 },
        Color32::from_rgba_unmultiplied(242, 165, 52, glow_alpha),
    );
    // Cauldron body (bronze-gold Xianxia tripod)
    p.circle_filled(Pos2::new(c.x, c.y + 6.0), 34.0_f32, Color32::from_rgb(44, 36, 24));
    p.circle_stroke(Pos2::new(c.x, c.y + 6.0), 34.0_f32, Stroke::new(2.2_f32, GOLD));
    // Rim & lid
    p.rect_filled(
        Rect::from_center_size(Pos2::new(c.x, c.y - 24.0), Vec2::new(56.0, 10.0)),
        Rounding::same(4.0_f32),
        GOLD,
    );
    // Spirit rune in center of cauldron
    p.text(
        Pos2::new(c.x, c.y + 6.0),
        egui::Align2::CENTER_CENTER,
        if active { "炼" } else { "丹" },
        theme::kai_font(26.0),
        if active { GOLD_BRIGHT } else { JADE },
    );
    let status = if active {
        format!("文火凝丹 {:.1}s", brewing_secs)
    } else {
        format!("已投灵草 {} 味", herbs_count)
    };
    p.text(
        Pos2::new(c.x, c.y + 54.0),
        egui::Align2::CENTER_CENTER,
        status,
        FontId::proportional(11.5),
        TEXT_PARCHMENT,
    );
}

fn html_escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}

/// Exports a standalone, shareable warm-gold & jade culinary/alchemy recipe poster
/// (`creator_shop/RECIPE_CARD.html`) with 1-click recipe copy.
pub fn export_recipe_card_html(
    dish_name: &str,
    grade: &str,
    effect: &str,
    ingredients: &[String],
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建食谱海报目录失败: {e}"))?;
    let ing_list = if ingredients.is_empty() {
        vec!["当季温润本草".to_string()]
    } else {
        ingredients.to_vec()
    };
    let chips_html = ing_list
        .iter()
        .map(|i| format!("<span class=\"chip\">🌿 {}</span>", html_escape(i)))
        .collect::<Vec<_>>()
        .join("\n        ");
    let copy_plain = format!(
        "【万道灵厨 · {}】\n品阶：{}\n配伍：{}\n灵感：{}",
        dish_name,
        grade,
        ing_list.join(" + "),
        effect
    );
    let recipe_meta = crate::cosmos::social_meta_head_tags(
        &format!("{dish_name} · 万道灵厨食疗卡"),
        &format!("{grade} — {effect}"),
    );
    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · 万道灵厨食疗卡</title>
{recipe_meta}
<style>
  :root {{ --bg:#0d1118; --card:#151c27; --gold:#e7c26f; --jade:#5cd1a4; --text:#eef2f7; --muted:#9aa8bc; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:24px;
          background:radial-gradient(circle at top,#1c2638 0%,var(--bg) 70%); color:var(--text);
          font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .card {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 18px 44px rgba(74,56,22,0.12); }}
  body.paper h1 {{ color:#8c5e14; }}
  body.paper .sub, body.paper .foot {{ color:#574d3d; }}
  body.paper .chip {{ background:rgba(140,94,20,0.08); color:#5c3d0c; border-color:rgba(140,94,20,0.25); }}
  body.paper .note {{ background:rgba(21,122,85,0.08); color:#2b261d; }}
  body.paper .btn-ghost {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .card {{ max-width:580px; width:100%; background:linear-gradient(160deg,#182130,#111722);
           border:1px solid rgba(231,194,111,0.38); border-radius:20px; padding:32px;
           box-shadow:0 24px 60px rgba(0,0,0,0.45); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; font-size:12px;
            background:rgba(92,209,164,0.14); color:var(--jade); border:1px solid rgba(92,209,164,0.35); }}
  h1 {{ margin:14px 0 8px; font-size:28px; color:var(--gold); letter-spacing:1px; }}
  .sub {{ color:var(--muted); font-size:13px; margin:0 0 20px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:16px 0 20px; }}
  .chip {{ padding:6px 12px; border-radius:10px; font-size:13px; background:rgba(231,194,111,0.12);
           color:#f6df9f; border:1px solid rgba(231,194,111,0.28); }}
  .note {{ background:rgba(255,255,255,0.03); border-left:3px solid var(--jade); padding:14px 16px;
           border-radius:10px; line-height:1.75; font-size:15px; color:#e6edf7; }}
  .actions {{ margin-top:22px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
  button, .btn-ghost {{ cursor:pointer; border:none; border-radius:10px; padding:9px 15px; font-weight:700;
            background:linear-gradient(135deg,#e7c26f,#cfa042); color:#141923; font-size:13px; text-decoration:none; }}
  .btn-ghost {{ background:rgba(231,194,111,0.12); color:var(--gold); border:1px solid rgba(231,194,111,0.42); }}
  button:hover, .btn-ghost:hover {{ filter:brightness(1.06); }}
  .tip {{ font-size:12px; color:var(--jade); width:100%; }}
  .foot {{ margin-top:24px; padding-top:14px; border-top:1px solid rgba(255,255,255,0.08);
           font-size:12px; color:var(--muted); display:flex; justify-content:space-between; }}
  #copy-src {{ display:none; }}
</style>
</head>
<body>
  <article class="card">
    <span class="badge">🍵 {grade}</span>
    <h1>{title}</h1>
    <p class="sub">药食同源 · 零压力治愈食疗与茶饮配方卡</p>
    <div class="chips">
        {chips}
    </div>
    <div class="note">{effect}</div>
    <pre id="copy-src">{copy_plain}</pre>
    <div class="actions">
      <button onclick="copyRecipe()">📋 一键复制食谱文案</button>
      <button class="btn-ghost" onclick="toggleRecipeTheme()">🌓 墨夜 / 宣纸</button>
      <a class="btn-ghost" href="PORTAL.html">← 返回门户</a>
      <span class="tip" id="copy-tip"></span>
    </div>
    <div class="foot">
      <span>好好吃饭也是修行 · 愿你身心轻盈</span>
      <span>万道纪元 · Muse Immortal</span>
    </div>
  </article>
<script>
function copyRecipe() {{
  const text = document.getElementById('copy-src').textContent;
  const tip = document.getElementById('copy-tip');
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => {{ tip.textContent = '已复制到剪贴板，可直接分享给朋友或发笔记！'; }});
  }} else {{
    tip.textContent = '请手动选中上方文案复制';
  }}
}}
function toggleRecipeTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>"#,
        title = html_escape(dish_name),
        recipe_meta = recipe_meta,
        grade = html_escape(grade),
        chips = chips_html,
        effect = html_escape(effect),
        copy_plain = html_escape(&copy_plain),
    );
    let out_path = out_dir.join("RECIPE_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入食谱海报失败: {e}"))?;
    Ok(out_path)
}

#[allow(dead_code)]
pub fn _palette_ref() -> (Color32, Color32, Color32, Color32, Color32, Color32, Color32) {
    (AZURE, AZURE_SOFT, BG_CARD_ALT, CRIMSON, GOLD_SOFT, JADE_SOFT, VIOLET)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::{GrowthDimension, GrowthSummary};

    #[test]
    fn alchemy_recipes_match_selected_herbs() {
        let (name, _, _) = match_alchemy_recipe(&["yangqi".into(), "xinjing".into()]);
        assert_eq!(name, "太和清心丹");
        let (name3, _, _) = match_alchemy_recipe(&["lingli".into(), "tipo".into(), "liliang".into()]);
        assert_eq!(name3, "万道合元丹");
    }

    #[test]
    fn culinary_recipes_match_selected_ingredients() {
        let (dish, _, _) = match_culinary_recipe(&["yangqi".into(), "xinjing".into()]);
        assert_eq!(dish, "桂花莲子清心羹");
        let (feast, _, _) = match_culinary_recipe(&["lingli".into(), "tipo".into(), "liliang".into()]);
        assert_eq!(feast, "八宝灵韵佛跳墙");
    }

    #[test]
    fn herbs_derive_from_real_growth_dimensions() {
        let mut snap = ImmortalSnapshot::default();
        snap.growth_summary = Some(GrowthSummary {
            dimensions: vec![GrowthDimension {
                key: "lingli".into(),
                score: 35,
                ..Default::default()
            }],
            ..Default::default()
        });
        let herbs = derive_herbs_from_snapshot(&snap);
        let lingli = herbs.iter().find(|h| h.dim_key == "lingli").unwrap();
        assert_eq!(lingli.count, 4); // 1 starter + 35/10
    }

    #[test]
    fn seasonal_and_rare_secret_recipes_trigger_accurately() {
        // Winter seasonal secret (Dec): yangqi + liliang + tipo
        let (winter_pill, w_grade, _, w_secret) =
            match_alchemy_recipe_with_month(&["yangqi".into(), "liliang".into(), "tipo".into()], 12);
        assert!(w_secret);
        assert_eq!(winter_pill, "玄冬温阳丹");
        assert!(w_grade.contains("仙品"));

        let (spring_dish, s_grade, _, s_secret) =
            match_culinary_recipe_with_month(&["yangqi".into(), "linggan".into(), "xinjing".into()], 3);
        assert!(s_secret);
        assert_eq!(spring_dish, "明前春茶青团露");
        assert!(s_grade.contains("仙品"));

        // All-season rare secret: lingli + liliang + linggan
        let (rare_pill, r_grade, _, r_secret) =
            match_alchemy_recipe_with_month(&["lingli".into(), "liliang".into(), "linggan".into()], 6);
        assert!(r_secret);
        assert_eq!(rare_pill, "九霄剑心造物丹");
        assert!(r_grade.contains("绝品"));

        // Non-secret fallback keeps standard recipe
        let (std_pill, _, _, is_sec) =
            match_alchemy_recipe_with_month(&["yangqi".into(), "xinjing".into()], 12);
        assert!(!is_sec);
        assert_eq!(std_pill, "太和清心丹");

        // Secret pill unlocks 丹道秘宗 title
        let mut fun = FunState::default();
        fun.refined_pills.push(RefinedPill {
            name: winter_pill.into(),
            grade: w_grade.into(),
            effect_note: "test".into(),
            count: 1,
        });
        let titles = compute_titles(&ImmortalSnapshot::default(), &fun);
        assert!(titles.iter().any(|t| t.title == "丹道秘宗" && t.unlocked));
        assert_eq!(FORTUNE_SLIPS.len(), 10);
    }

    #[test]
    fn export_recipe_card_html_writes_clean_card() {
        let tmp = std::env::temp_dir().join("muse_recipe_card_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = export_recipe_card_html(
            "桂花莲子清心羹",
            "玄品 · 养神甜汤",
            "银耳莲子佐少许干桂花，晚间温热一小碗。",
            &["银耳莲子".into(), "干桂花".into()],
            &tmp,
        )
        .expect("recipe card exported");
        assert!(path.exists());
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("桂花莲子清心羹"));
        assert!(html.contains("玄品 · 养神甜汤"));
        assert!(html.contains("银耳莲子"));
        assert!(html.contains("干桂花"));
        let _ = std::fs::remove_dir_all(&tmp);
    }
}

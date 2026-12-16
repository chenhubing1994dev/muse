use crate::cosmos;
use crate::fellowship::FellowshipState;
use crate::gameplay::FunState;
use crate::inspiration::InspirationState;
use crate::market::MarketState;
use crate::models::ImmortalSnapshot;
use crate::pet::PetSpecies;
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use crate::zen_fusion::ZenFusionState;
use eframe::egui::{self, Color32, RichText, Rounding, Stroke, Vec2};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleHistoryEntry {
    pub id: u64,
    pub day_ganzhi: String,
    pub shichen_short: String,
    pub hexagram_name: String,
    pub gate_name: String,
    pub lacking_element: String,
    pub anchor: String,
    pub resonated: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct MetaphysicsProfile {
    /// 可选个人生辰/星座/偏好印记（例如 "1995-08-12 卯时" 或 "双子座·夜猫子"）
    pub birth_signature: String,
    /// 可选当下想琢磨的主题或念头
    pub focus_question: String,
    /// 累计起盘推演次数
    pub readings_count: u32,
    /// 天机历谱：历史起盘与应验记录（用于反推个人灵感规律）
    pub history: Vec<OracleHistoryEntry>,
    /// UI 临时状态：今日十二时辰选中查看项
    #[serde(skip)]
    pub selected_shichen: Option<usize>,
    /// UI 临时状态：跨界双盘合参主体 A / B
    #[serde(skip)]
    pub synastry_a: String,
    #[serde(skip)]
    pub synastry_b: String,
    /// UI 临时状态：随手吐槽变卦转灵感输入
    #[serde(skip)]
    pub vent_input: String,
}

impl MetaphysicsProfile {
    pub fn record_reading(&mut self, reading: &MetaphysicsReading) {
        let now_id = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or((self.history.len() as u64) + 1);
        let shichen_short = reading
            .ganzhi
            .shichen_name
            .split(' ')
            .next()
            .unwrap_or("此时")
            .to_string();
        let hex_short = reading
            .iching
            .name
            .split('·')
            .next()
            .unwrap_or(reading.iching.name)
            .trim()
            .to_string();
        let gate_short = reading
            .qimen
            .gate_name
            .split('·')
            .next()
            .unwrap_or(reading.qimen.gate_name)
            .trim()
            .to_string();
        self.history.insert(
            0,
            OracleHistoryEntry {
                id: now_id,
                day_ganzhi: reading.ganzhi.day_ganzhi.clone(),
                shichen_short,
                hexagram_name: hex_short,
                gate_name: gate_short,
                lacking_element: reading.five_elements.lacking.name().to_string(),
                anchor: reading.personal_anchor.clone(),
                resonated: false,
            },
        );
        self.history.truncate(40);
        self.save();
    }

    pub fn toggle_resonated(&mut self, id: u64) -> bool {
        if let Some(entry) = self.history.iter_mut().find(|e| e.id == id) {
            entry.resonated = !entry.resonated;
            let val = entry.resonated;
            self.save();
            return val;
        }
        false
    }
    pub fn storage_path() -> PathBuf {
        let dir = std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"));
        dir.join("immortal_metaphysics_profile.json")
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
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum WuXing {
    Wood,  // 木：创意生发、学习探索
    Fire,  // 火：表达显化、心流输出
    Earth, // 土：藏经沉淀、体系化积累
    Metal, // 金：造物打磨、作品变现
    Water, // 水：静心洞察、复盘蓄力
}

impl WuXing {
    pub const ALL: [WuXing; 5] = [
        WuXing::Wood,
        WuXing::Fire,
        WuXing::Earth,
        WuXing::Metal,
        WuXing::Water,
    ];

    pub fn index(self) -> usize {
        match self {
            Self::Wood => 0,
            Self::Fire => 1,
            Self::Earth => 2,
            Self::Metal => 3,
            Self::Water => 4,
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Self::Wood => "木",
            Self::Fire => "火",
            Self::Earth => "土",
            Self::Metal => "金",
            Self::Water => "水",
        }
    }

    pub fn domain_label(self) -> &'static str {
        match self {
            Self::Wood => "木 · 创意生发",
            Self::Fire => "火 · 表达显化",
            Self::Earth => "土 · 藏经沉淀",
            Self::Metal => "金 · 造物成器",
            Self::Water => "水 · 静心洞察",
        }
    }

    pub fn color(self) -> Color32 {
        match self {
            Self::Wood => JADE,
            Self::Fire => Color32::from_rgb(235, 118, 92),
            Self::Earth => GOLD,
            Self::Metal => Color32::from_rgb(228, 224, 210),
            Self::Water => AZURE,
        }
    }

    /// 五行相生：生我者（滋养源头）
    pub fn generated_by(self) -> WuXing {
        match self {
            Self::Wood => Self::Water,
            Self::Fire => Self::Wood,
            Self::Earth => Self::Fire,
            Self::Metal => Self::Earth,
            Self::Water => Self::Metal,
        }
    }
}

#[derive(Debug, Clone)]
pub struct FiveElementsChart {
    pub scores: [u32; 5],
    pub dominant: WuXing,
    pub lacking: WuXing,
    pub bridge: WuXing,
    pub diagnosis: String,
}

#[derive(Debug, Clone)]
pub struct GanZhiTime {
    pub day_ganzhi: String,
    pub shichen_name: &'static str,
    pub shichen_vibe: &'static str,
    pub shichen_index: usize,
    pub day_index: usize,
    pub solar_term_name: &'static str,
}

#[derive(Debug, Clone)]
pub struct IChingReading {
    pub symbol: &'static str,
    pub name: &'static str,
    pub upper_trigram: &'static str,
    pub lower_trigram: &'static str,
    pub changing_line: usize,
    pub verdict: &'static str,
    pub creative_angle: &'static str,
    pub transformed_hint: &'static str,
}

#[derive(Debug, Clone)]
pub struct QiMenReading {
    pub gate_name: &'static str,
    pub palace_direction: &'static str,
    pub best_for: &'static str,
    pub playful_tip: &'static str,
}

#[derive(Debug, Clone)]
pub struct EastWestSynthesis {
    pub ziwei_star: &'static str,
    pub ziwei_trait: &'static str,
    pub tarot_arcana: &'static str,
    pub tarot_mirror: &'static str,
    pub synthesis_line: String,
}

#[derive(Debug, Clone)]
pub struct MetaphysicsReading {
    pub personal_anchor: String,
    pub anchor_source: String,
    pub five_elements: FiveElementsChart,
    pub ganzhi: GanZhiTime,
    pub iching: IChingReading,
    pub qimen: QiMenReading,
    pub east_west: EastWestSynthesis,
    pub deduced_inspiration_title: String,
    pub deduced_inspiration_body: String,
    pub fun_micro_ritual: String,
    pub mentor_deep_prompt: String,
}

#[derive(Debug, Clone)]
pub struct DeducedAlchemyPill {
    pub name: String,
    pub grade: String,
    pub effect_note: String,
    pub inspiration_hook: String,
    pub target_element: WuXing,
}

#[derive(Debug, Clone)]
pub struct PetOracleNote {
    pub title: String,
    pub tag: String,
    pub body: String,
    pub spark_text: String,
}

const HEAVENLY_STEMS: [&str; 10] = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"];
const EARTHLY_BRANCHES: [&str; 12] = [
    "子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥",
];

const SHICHEN_TABLE: [(&str, &str); 12] = [
    ("子时 (23:00-01:00)", "水旺藏神 · 深夜直觉最敏锐，适合记下一闪而过的奇思"),
    ("丑时 (01:00-03:00)", "土水交融 · 万物静默归根，轻放执念最养灵台"),
    ("寅时 (03:00-05:00)", "木气初萌 · 破晓前的一线青光，新念头最易发芽"),
    ("卯时 (05:00-07:00)", "纯木生发 · 晨光清透，适合开新题或勾勒框架"),
    ("辰时 (07:00-09:00)", "湿土育木 · 思路舒展，适合把零散想法串成线"),
    ("巳时 (09:00-11:00)", "初火渐明 · 表达欲升温，最适合动手写一段痛快的话"),
    ("午时 (11:00-13:00)", "阳火极盛 · 适合展示成果、晒出卡片或聊个热乎话题"),
    ("未时 (13:00-15:00)", "燥土纳火 · 慢火烘焙灵感，最适合打磨细节与小憩"),
    ("申时 (15:00-17:00)", "金气清肃 · 逻辑与剪裁力上线，适合提炼金句与成品"),
    ("酉时 (17:00-19:00)", "纯金收敛 · 一日收获入库，适合归档藏经阁与收尾"),
    ("戌时 (19:00-21:00)", "暖土护火 · 烟火与人情最浓，适合轻松讲故事或会道友"),
    ("亥时 (21:00-23:00)", "纯水归元 · 褪去白日喧嚣，适合复盘、玩梗与温柔收心"),
];

const TRIGRAMS: [&str; 8] = [
    "乾·天", "兑·泽", "离·火", "震·雷", "巽·风", "坎·水", "艮·山", "坤·地",
];

struct HexagramSpec {
    symbol: &'static str,
    name: &'static str,
    verdict: &'static str,
    creative_angle: &'static str,
    transformed_hint: &'static str,
}

const HEXAGRAMS: [HexagramSpec; 16] = [
    HexagramSpec {
        symbol: "䷀",
        name: "乾为天 · 龙潜初跃",
        verdict: "天行健而势未竭，你的内在驱动力正足，不必等万事俱备，先亮出第一笔锋芒。",
        creative_angle: "把你最顺手的一个观点写成「三条反常识宣言」，痛快利落不拖泥带水。",
        transformed_hint: "动爻化巽风：刚劲里添一分轻盈幽默，传播力立刻翻倍。",
    },
    HexagramSpec {
        symbol: "䷊",
        name: "地天泰 · 阴阳交畅",
        verdict: "天地交而万物通，当下输入与输出正处最舒服的平衡点，顺手就能做出好东西。",
        creative_angle: "把两件看似无关的日常小事拼在一起，讲出一个「原来它们是同一回事」的妙趣洞察。",
        transformed_hint: "动爻化升：把今天的小点子顺手存成可复用模板，越积越省力。",
    },
    HexagramSpec {
        symbol: "䷎",
        name: "地山谦 · 藏锋含玉",
        verdict: "山藏于地而不显其高，越是举重若轻、用大白话讲真东西，越能打动同频的人。",
        creative_angle: "挑一个你本来觉得很普通的经验，用「给朋友发微信」的口吻写 5 句话，真诚最杀。",
        transformed_hint: "动爻化明夷：避开宏大叙事，专挑一个小切口讲透反而光芒四射。",
    },
    HexagramSpec {
        symbol: "䷏",
        name: "雷地豫 · 顺心起乐",
        verdict: "雷出地奋，豫者乐也。此刻最忌硬逼自己严肃，顺着「好玩」走反而灵感泉涌。",
        creative_angle: "把当前主题改成一个带点俏皮吐槽的小剧场或清单，先把自己逗乐再说。",
        transformed_hint: "动爻化晋：玩着玩着就能长出一个值得展示的小成品。",
    },
    HexagramSpec {
        symbol: "䷢",
        name: "火地晋 · 旭日初升",
        verdict: "明出地上，渐进显耀。你之前的积累已经够厚，现在只需要给它换一件亮眼的包装。",
        creative_angle: "从旧灵光或藏经阁里翻出一条半成品，起一个吸睛的新标题，瞬间焕然一新。",
        transformed_hint: "动爻化旅：换个新场景或新媒介（图卡/语音/短文）讲同一个故事。",
    },
    HexagramSpec {
        symbol: "䷤",
        name: "风火家人 · 烟火暖心",
        verdict: "风自火出，近处生辉。最动人的灵感不在远方，就在你此刻的桌面、茶杯与生活细节里。",
        creative_angle: "围绕今天让你舒坦的一个生活小习惯，写一段「为什么它能救命」的实用安利。",
        transformed_hint: "动爻化益：分享自己的真实小确幸，最容易引来同好共鸣。",
    },
    HexagramSpec {
        symbol: "䷩",
        name: "风雷益 · 顺风加力",
        verdict: "风雷相助，损上益下。此刻做「帮别人省 10 分钟」的小工具或小笔记，反馈最快。",
        creative_angle: "把你最近踩过的一个小坑，浓缩成一张「三步避坑速查卡」。",
        transformed_hint: "动爻化中孚：真诚交付一个小便利，信任和灵感会一起回来。",
    },
    HexagramSpec {
        symbol: "䷱",
        name: "火风鼎 · 烹旧出新",
        verdict: "木上有火，鼎器烹新。你的素材锅里已经有料了，现在缺的只是把两味旧料炖出一锅新香。",
        creative_angle: "从你的灵光匣与藏经阁各取一味，做一个「跨界混炖」新标题与 3 条提纲。",
        transformed_hint: "动爻化大有：旧素材重组后的新作品，往往比从零苦想更惊艳。",
    },
    HexagramSpec {
        symbol: "䷰",
        name: "泽火革 · 破壳焕新",
        verdict: "水火相息，去故取新。如果你对旧套路有点腻了，卦象正鼓励你理直气壮地换个玩法。",
        creative_angle: "把原本正经的表达反转过来——试试用「反着说 / 唱反调」切入同一个话题。",
        transformed_hint: "动爻化随：不必一次推翻全部，改掉最无聊的那 20% 就够爽了。",
    },
    HexagramSpec {
        symbol: "䷲",
        name: "震为雷 · 一念惊蛰",
        verdict: "洊雷震而笑言哑哑。一个突然冒出来的古怪念头不是走神，而是灵台在给你敲醒钟。",
        creative_angle: "立刻抓住脑海里最跳脱的那个词，用 2 分钟连写 3 个「如果……会怎样」的假设。",
        transformed_hint: "动爻化丰：奇思落地一小步，就是别人想不到的独特视角。",
    },
    HexagramSpec {
        symbol: "䷴",
        name: "风山渐 · 鸿渐于磐",
        verdict: "山上有木，渐进不躁。今天不求爆发，顺着呼吸慢慢往前推一寸，稳稳当当最舒服。",
        creative_angle: "把大目标拆成一个「只需 5 分钟、绝无压力」的微型草稿，写完就算赢。",
        transformed_hint: "动爻化观：退后半步看全局，会发现自己其实已经走得很远。",
    },
    HexagramSpec {
        symbol: "䷶",
        name: "雷火丰 · 光华正盛",
        verdict: "明以动，故丰。你眼下灵感与行动力双双在线，适合趁热打铁把一个创意变成看得见的样貌。",
        creative_angle: "趁兴致正好，把当前最想聊的点做成一页静态卡片或一份轻量作品包草稿。",
        transformed_hint: "动爻化离：把最亮的那 1 个亮点放大到极致，其余留白。",
    },
    HexagramSpec {
        symbol: "䷾",
        name: "水火既济 · 恰到好处",
        verdict: "水在火上，调和济事。你的感性直觉与理性结构刚好对齐，此刻产出的内容既有趣又靠谱。",
        creative_angle: "用「一个好玩的比喻 + 三个硬核步骤」的结构，把你懂的事讲给外行听。",
        transformed_hint: "动爻化家人：趁状态顺滑，把这套表达结构记成你的拿手好戏。",
    },
    HexagramSpec {
        symbol: "䷿",
        name: "火水未济 · 留白待续",
        verdict: "物不可穷，未济即无限可能。事情还没定型不是缺点，恰恰说明你还有最大自由度去玩。",
        creative_angle: "别急着给结论，把你正在琢磨的困惑写成「3 个开放式好玩问题」抛出来。",
        transformed_hint: "动爻化蒙：保持初学者般的好奇心，答案会自己浮出水面。",
    },
    HexagramSpec {
        symbol: "䷺",
        name: "风水涣 · 乘风破郁",
        verdict: "风行水上，涣然冰释。如果最近有一点点卡壳或沉闷，换个角度、吹吹风，疙瘩立刻就散。",
        creative_angle: "把严肃问题丢进「童话 / 武侠 / 科幻」任意一种滤镜里重新讲一遍，卡点立马松动。",
        transformed_hint: "动爻化观：轻松跳出局外看一眼，灵感就藏在笑声里。",
    },
    HexagramSpec {
        symbol: "䷁",
        name: "坤为地 · 厚载生花",
        verdict: "至哉坤元，万物资生。今天最适合温柔承接自己，收集让你眼前一亮的小碎片，静待发芽。",
        creative_angle: "打开藏经阁或笔记，挑 3 句曾打动过你的话，写一句「现在的我怎么看」。",
        transformed_hint: "动爻化复：安静积蓄之后，下一波灵感会来得格外自然。",
    },
];

struct QiMenSpec {
    gate_name: &'static str,
    palace_direction: &'static str,
    best_for: &'static str,
    playful_tip: &'static str,
}

const QIMEN_GATES: [QiMenSpec; 8] = [
    QiMenSpec {
        gate_name: "开门 · 豁然通达",
        palace_direction: "西北 · 乾宫",
        best_for: "公开展示、发布卡片、发出一条真诚分享",
        playful_tip: "把藏在草稿箱里那个 80 分的小东西直接亮出来，比闷头改到 100 分开心多了。",
    },
    QiMenSpec {
        gate_name: "休门 · 悠然蓄能",
        palace_direction: "正北 · 坎宫",
        best_for: "泡杯热茶、听会声景、随手翻旧灵光",
        playful_tip: "允许自己理直气壮地放空 10 分钟，最好的点子往往在你不刻意想它时溜进来。",
    },
    QiMenSpec {
        gate_name: "生门 · 造物生财",
        palace_direction: "东北 · 艮宫",
        best_for: "把一条灵光打包成小工具/小指南/新作品",
        playful_tip: "挑一个你本来就会的小本事，把它做成别人拿来就能用的「懒人锦囊」。",
    },
    QiMenSpec {
        gate_name: "伤门 · 锐意破局",
        palace_direction: "正东 · 震宫",
        best_for: "犀利吐槽、打破陈规、写一条反常识观点",
        playful_tip: "找一个你早就想吐槽的行业怪现象，用幽默不伤人的口吻拆穿它，极易共鸣。",
    },
    QiMenSpec {
        gate_name: "杜门 · 闭关藏锋",
        palace_direction: "东南 · 巽宫",
        best_for: "不被打扰地深挖一个好玩的小兴趣",
        playful_tip: "关掉多余弹窗，钻进一个只为了取悦自己的小坑里研究 15 分钟。",
    },
    QiMenSpec {
        gate_name: "景门 · 文采飞扬",
        palace_direction: "正南 · 离宫",
        best_for: "讲故事、起神仙标题、做视觉排版与海报",
        playful_tip: "景门主光影与表达——给你的想法配一个画面感极强的比喻，瞬间高级起来。",
    },
    QiMenSpec {
        gate_name: "断舍离门 · 轻装化吉",
        palace_direction: "西南 · 坤宫",
        best_for: "删掉没兴致的旧待办、给思绪腾出清爽空位",
        playful_tip: "古称死门，在零压力修仙里化为「断舍离吉门」：划掉一件不想干的杂事，爽感拉满。",
    },
    QiMenSpec {
        gate_name: "破圈门 · 惊喜破冰",
        palace_direction: "正西 · 兑宫",
        best_for: "跨界整活、聊天碰撞、尝试从未试过的体裁",
        playful_tip: "古称惊门，化为「惊喜破圈门」：做一件稍微出乎自己意料的小尝试，乐趣翻倍。",
    },
];

struct ZiWeiSpec {
    star: &'static str,
    trait_desc: &'static str,
}

const ZIWEI_STARS: [ZiWeiSpec; 12] = [
    ZiWeiSpec { star: "紫微星 · 居中掌舵", trait_desc: "自带全局观与体面感，适合把零散素材收拢成一套拿得出手的代表作。" },
    ZiWeiSpec { star: "天机星 · 灵动多谋", trait_desc: "脑洞转得飞快，善把两个毫不相干的领域架起妙趣桥梁。" },
    ZiWeiSpec { star: "太阳星 · 温暖照人", trait_desc: "越分享越有能量，你随口点亮别人的一句话，反过来最滋养自己。" },
    ZiWeiSpec { star: "武曲星 · 干脆成器", trait_desc: "不爱空谈爱实物，把想法变成具体可点、可用的小成品最有成就感。" },
    ZiWeiSpec { star: "天同星 · 享乐知趣", trait_desc: "福德之星，最懂松弛生慧——玩得开心时，你的创造力才真正全开。" },
    ZiWeiSpec { star: "廉贞星 · 独特审美", trait_desc: "骨子里有自己的酷劲与格调，别迎合大众，做你自己觉得帅的东西。" },
    ZiWeiSpec { star: "天府星 · 丰盈宝库", trait_desc: "天生聚宝盆，翻翻自己已有的藏经阁与旧笔记，遍地都是现成金矿。" },
    ZiWeiSpec { star: "太阴星 · 细腻入微", trait_desc: "对氛围、情绪和微小细节有超强感知，写温柔走心的文字无人能替。" },
    ZiWeiSpec { star: "贪狼星 · 跨界玩家", trait_desc: "好奇心拉满的多面手，把游戏感、趣味感揉进正经事里是你的绝活。" },
    ZiWeiSpec { star: "巨门星 · 洞见发声", trait_desc: "一眼看穿表象背后的门道，最适合写「拆解真相 / 说透本质」的好内容。" },
    ZiWeiSpec { star: "天相星 · 优雅平衡", trait_desc: "审美与分寸感极佳，擅长把复杂凌乱的信息整理成赏心悦目的卡片。" },
    ZiWeiSpec { star: "天梁星 · 温厚点拨", trait_desc: "自带老友般的安心感，分享你的踩坑经验与温暖建议最圈粉。" },
];

struct TarotSpec {
    arcana: &'static str,
    mirror: &'static str,
}

const TAROT_ARCANAS: [TarotSpec; 12] = [
    TarotSpec { arcana: "0 · 愚者 (The Fool)", mirror: "轻装出发、不怕试错——把接下来要做的事当成一场纯粹好玩的新鲜实验。" },
    TarotSpec { arcana: "I · 魔术师 (The Magician)", mirror: "你桌面上已有的工具与经验已经够用，现在缺的只是潇洒挥出第一下。" },
    TarotSpec { arcana: "II · 女祭司 (High Priestess)", mirror: "先信你的第一直觉，那个让你心里微微一动的念头藏着真正的宝藏。" },
    TarotSpec { arcana: "III · 女皇 (The Empress)", mirror: "丰饶与美感正在滋长，给自己一点舒适氛围，灵感会像花一样自己开。" },
    TarotSpec { arcana: "IV · 皇帝 (The Emperor)", mirror: "给飘在空中的点子搭一个极简的三步骨架，它立刻就能稳稳站住。" },
    TarotSpec { arcana: "VII · 战车 (The Chariot)", mirror: "收拢注意力对准一个小目标冲 15 分钟，你会爱上那种风驰电掣的爽感。" },
    TarotSpec { arcana: "IX · 隐者 (The Hermit)", mirror: "安静独处一会儿，提着自己的小灯笼向内照，能捡到别人抄不走的原创见解。" },
    TarotSpec { arcana: "X · 命运之轮 (Wheel of Fortune)", mirror: "节奏正在悄悄转弯，顺着当下冒出来的新契机转个身，会有意外之喜。" },
    TarotSpec { arcana: "XVII · 星星 (The Star)", mirror: "清澈、希望与长久的光芒——不必急着讨好今天，做一件未来的你会感谢的事。" },
    TarotSpec { arcana: "XVIII · 月亮 (The Moon)", mirror: "朦胧与想象力最迷人，把梦境、直觉或说不清的感觉写成故事最动人。" },
    TarotSpec { arcana: "XIX · 太阳 (The Sun)", mirror: "坦荡、明朗、纯粹的快乐——选一件让你嘴角上扬的小事直接开始。" },
    TarotSpec { arcana: "XXI · 世界 (The World)", mirror: "一个阶段正在优雅闭环，顺手总结几句收获，就是下一程最棒的起点。" },
];

/// Deterministic FNV-1a hash so every reading is 100% grounded in personal info & time (zero RNG).
fn stable_hash(input: &str) -> u64 {
    let mut h: u64 = 0xcbf29ce484222325;
    for b in input.as_bytes() {
        h ^= *b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h
}

fn dim_score(snap: &ImmortalSnapshot, key: &str) -> u32 {
    snap.growth_summary
        .as_ref()
        .and_then(|g| g.dimensions.iter().find(|d| d.key == key))
        .map(|d| d.score.max(0) as u32)
        .unwrap_or(0)
}

fn compute_ganzhi_time(epoch_secs: u64) -> GanZhiTime {
    // Convert UTC epoch to China Standard Time (UTC+8) for authentic 干支时辰
    let cst_secs = epoch_secs.saturating_add(8 * 3600);
    let days_since_epoch = (cst_secs / 86_400) as usize;
    let hour = ((cst_secs % 86_400) / 3600) as usize;
    // 1970-01-01 was 辛巳日 (index 17 in 60-jiazi cycle)
    let day_index = (days_since_epoch + 17) % 60;
    let stem = HEAVENLY_STEMS[day_index % 10];
    let branch = EARTHLY_BRANCHES[day_index % 12];
    let shichen_index = ((hour + 1) % 24) / 2;
    let (shichen_name, shichen_vibe) = SHICHEN_TABLE[shichen_index];
    let solar_term = cosmos::current_solar_term();

    GanZhiTime {
        day_ganzhi: format!("{stem}{branch}日"),
        shichen_name,
        shichen_vibe,
        shichen_index,
        day_index,
        solar_term_name: solar_term.name,
    }
}

fn root_element_bonus(root_label: &str) -> [u32; 5] {
    let mut b = [0u32; 5];
    if root_label.contains("木") || root_label.contains("风") || root_label.contains("青") {
        b[0] += 18;
    }
    if root_label.contains("火") || root_label.contains("雷") || root_label.contains("炎") {
        b[1] += 18;
    }
    if root_label.contains("土") || root_label.contains("山") || root_label.contains("岳") {
        b[2] += 18;
    }
    if root_label.contains("金") || root_label.contains("剑") || root_label.contains("庚") {
        b[3] += 18;
    }
    if root_label.contains("水") || root_label.contains("冰") || root_label.contains("墨") {
        b[4] += 18;
    }
    b
}

fn extract_personal_anchor(
    snap: &ImmortalSnapshot,
    insp: &InspirationState,
    market: &MarketState,
    profile: &MetaphysicsProfile,
) -> (String, String) {
    if !profile.focus_question.trim().is_empty() {
        return (
            profile.focus_question.trim().to_string(),
            "你此刻写下的念头".to_string(),
        );
    }
    if let Some(spark) = insp.sparks.first() {
        let preview: String = spark.text.chars().take(28).collect();
        return (preview, "灵光匣最新捕获".to_string());
    }
    if let Some(item) = market.vault.iter().find(|v| v.pinned).or_else(|| market.vault.first()) {
        return (item.title.clone(), "藏经阁置顶/收藏".to_string());
    }
    if let Some(goal) = snap.goals.first() {
        return (goal.title.clone(), "当前仙途目标".to_string());
    }
    if let Some(p) = &snap.profile {
        if !p.dao_heart.vision.trim().is_empty() {
            let preview: String = p.dao_heart.vision.chars().take(28).collect();
            return (preview, "个人道心愿景".to_string());
        }
    }
    (
        "把日常里最让你开心的一件小事变成好玩的作品".to_string(),
        "当下时令初阶起盘".to_string(),
    )
}

/// Core deterministic metaphysical deduction engine (zero randomness).
pub fn deduce_personal_reading_at(
    snap: &ImmortalSnapshot,
    insp: &InspirationState,
    market: &MarketState,
    fun: &FunState,
    zen: &ZenFusionState,
    meta_profile: &MetaphysicsProfile,
    epoch_secs: u64,
) -> MetaphysicsReading {
    let ganzhi = compute_ganzhi_time(epoch_secs);
    let (personal_anchor, anchor_source) = extract_personal_anchor(snap, insp, market, meta_profile);

    let root_text = snap
        .profile
        .as_ref()
        .map(|p| format!("{} {} {}", p.spirit_root.primary, p.spirit_root.secondary, p.spirit_root.label))
        .unwrap_or_default();
    let root_bonus = root_element_bonus(&root_text);

    // Optional birth signature subtly shifts personal natal element weight deterministically
    let mut natal_bonus = [0u32; 5];
    if !meta_profile.birth_signature.trim().is_empty() {
        let bh = stable_hash(meta_profile.birth_signature.trim());
        natal_bonus[(bh % 5) as usize] += 15;
        natal_bonus[((bh / 7) % 5) as usize] += 8;
    }

    let interests_len = snap
        .profile
        .as_ref()
        .map(|p| p.dao_heart.interests.len() as u32)
        .unwrap_or(0);
    let paths_len = snap
        .profile
        .as_ref()
        .map(|p| p.selected_paths.len() as u32)
        .unwrap_or(0);

    // 1. Five Elements Chart from real user data
    let wood = 12
        + dim_score(snap, "linggan")
        + (insp.sparks.len() as u32) * 8
        + interests_len * 6
        + root_bonus[0]
        + natal_bonus[0];
    let fire = 12
        + dim_score(snap, "lingli")
        + (insp.fused_ideas.len() as u32) * 12
        + (zen.flow_sprints_completed as u32) * 10
        + root_bonus[1]
        + natal_bonus[1];
    let earth = 12
        + dim_score(snap, "tipo")
        + (market.vault.len() as u32) * 10
        + paths_len * 6
        + root_bonus[2]
        + natal_bonus[2];
    let metal = 12
        + dim_score(snap, "liliang")
        + (snap.goals.len() as u32) * 8
        + (fun.refined_pills.len() as u32) * 6
        + root_bonus[3]
        + natal_bonus[3];
    let water = 12
        + dim_score(snap, "yangqi")
        + dim_score(snap, "xinjing")
        + fun.meditation_sessions_completed * 10
        + root_bonus[4]
        + natal_bonus[4];

    let scores = [wood, fire, earth, metal, water];
    let mut dom_idx = 0usize;
    let mut lack_idx = 0usize;
    for i in 1..5 {
        if scores[i] > scores[dom_idx] {
            dom_idx = i;
        }
        if scores[i] < scores[lack_idx] {
            lack_idx = i;
        }
    }
    if dom_idx == lack_idx {
        // When completely balanced, use current shichen element to pick a gentle growth direction
        lack_idx = (ganzhi.shichen_index + 2) % 5;
    }
    let dominant = WuXing::ALL[dom_idx];
    let lacking = WuXing::ALL[lack_idx];
    let bridge = lacking.generated_by();

    let diagnosis = format!(
        "你当前命盘「{}」最旺（{}分），「{}」最宜温柔滋养（{}分）。按五行相生，最顺手的通关之法不是硬补，而是借「{}」生「{}」——顺着兴致自然引流，灵感最轻松。",
        dominant.domain_label(),
        scores[dom_idx],
        lacking.domain_label(),
        scores[lack_idx],
        bridge.name(),
        lacking.name()
    );

    let five_elements = FiveElementsChart {
        scores,
        dominant,
        lacking,
        bridge,
        diagnosis,
    };

    // 2. I-Ching Hexagram deduced from personal context + dominant/lacking + time
    let nick = snap
        .profile
        .as_ref()
        .map(|p| p.nickname.as_str())
        .unwrap_or("道友");
    let upper_seed = stable_hash(&format!("{nick}|{root_text}|{}|{}", dominant.name(), meta_profile.birth_signature));
    let lower_seed = stable_hash(&format!("{personal_anchor}|{}|{}", lacking.name(), ganzhi.solar_term_name));
    let upper_idx = (upper_seed as usize) % 8;
    let lower_idx = (lower_seed as usize) % 8;
    let hex_idx = (upper_idx * 3 + lower_idx * 5 + ganzhi.shichen_index) % HEXAGRAMS.len();
    let total_score = snap
        .growth_summary
        .as_ref()
        .map(|g| g.total_score.max(0) as usize)
        .unwrap_or(0);
    let changing_line = ((ganzhi.day_index + ganzhi.shichen_index + total_score) % 6) + 1;
    let hex = &HEXAGRAMS[hex_idx];

    let iching = IChingReading {
        symbol: hex.symbol,
        name: hex.name,
        upper_trigram: TRIGRAMS[upper_idx],
        lower_trigram: TRIGRAMS[lower_idx],
        changing_line,
        verdict: hex.verdict,
        creative_angle: hex.creative_angle,
        transformed_hint: hex.transformed_hint,
    };

    // 3. QiMen 8 Gates deduced from shichen + lacking element + personal anchor
    let qimen_idx = (ganzhi.shichen_index + lacking.index() * 2 + (lower_seed as usize % 8)) % QIMEN_GATES.len();
    let qm = &QIMEN_GATES[qimen_idx];
    let qimen = QiMenReading {
        gate_name: qm.gate_name,
        palace_direction: qm.palace_direction,
        best_for: qm.best_for,
        playful_tip: qm.playful_tip,
    };

    // 4. ZiWei Main Star × Tarot Major Arcana (East-West synthesis)
    let ziwei_idx = ((upper_seed as usize) + dom_idx * 3 + ganzhi.day_index) % ZIWEI_STARS.len();
    let tarot_idx = ((lower_seed as usize) + lack_idx * 5 + ganzhi.shichen_index) % TAROT_ARCANAS.len();
    let zw = &ZIWEI_STARS[ziwei_idx];
    let tr = &TAROT_ARCANAS[tarot_idx];
    let synthesis_line = format!(
        "东方「{}」照见你的底色，西方「{}」点亮此刻心境——两者合参：趁着{}的{}气场，用轻松玩味的方式切入「{}」，既不费劲又有神来之笔。",
        zw.star,
        tr.arcana,
        ganzhi.solar_term_name,
        qm.gate_name,
        personal_anchor
    );
    let east_west = EastWestSynthesis {
        ziwei_star: zw.star,
        ziwei_trait: zw.trait_desc,
        tarot_arcana: tr.arcana,
        tarot_mirror: tr.mirror,
        synthesis_line,
    };

    // 5. Synthesized personalized inspiration (non-random, actionable, fun)
    let deduced_inspiration_title = format!(
        "【{} × {}】围绕「{}」的专属灵感切口",
        hex.name.split('·').next().unwrap_or(hex.name).trim(),
        qm.gate_name.split('·').next().unwrap_or(qm.gate_name).trim(),
        personal_anchor
    );
    let deduced_inspiration_body = format!(
        "推演依据：{anchor_source}「{personal_anchor}」＋ 五行{}旺{}待润 ＋ {}{}。\n灵感落点：{}\n趣味加持：{}",
        dominant.name(),
        lacking.name(),
        ganzhi.day_ganzhi,
        ganzhi.shichen_name,
        hex.creative_angle,
        qm.playful_tip
    );
    let fun_micro_ritual = format!(
        "3 分钟轻松起手式：面向{}，先按「{}」的思路，把「{}」随手写成 3 句带点趣味的话（不求完美，好玩就赢）。",
        qm.palace_direction,
        tr.arcana,
        personal_anchor
    );
    let mentor_deep_prompt = format!(
        "请师尊结合我刚刚起出的个人万象玄学盘，给我 3 个既好玩又能立刻上手的创作/生活灵感（不要说教、不要压力）：\n\
         - 我的真实锚点（{}）：{}\n\
         - 个人生辰/印记：{}\n\
         - 五行盘：{}最旺，{}最需滋养，通关之行：{}\n\
         - 周易卦象：{}（上{}下{}，第{}爻动）\n\
         - 奇门与时辰：{} · {} · {}（{}）\n\
         - 东西合参：{} × {}",
        anchor_source,
        personal_anchor,
        if meta_profile.birth_signature.trim().is_empty() {
            "未填（按当下实况起盘）"
        } else {
            meta_profile.birth_signature.trim()
        },
        dominant.domain_label(),
        lacking.domain_label(),
        bridge.domain_label(),
        hex.name,
        iching.upper_trigram,
        iching.lower_trigram,
        changing_line,
        qm.gate_name,
        qm.palace_direction,
        ganzhi.day_ganzhi,
        ganzhi.shichen_name,
        zw.star,
        tr.arcana,
    );

    MetaphysicsReading {
        personal_anchor,
        anchor_source,
        five_elements,
        ganzhi,
        iching,
        qimen,
        east_west,
        deduced_inspiration_title,
        deduced_inspiration_body,
        fun_micro_ritual,
        mentor_deep_prompt,
    }
}

pub fn deduce_personal_reading(
    snap: &ImmortalSnapshot,
    insp: &InspirationState,
    market: &MarketState,
    fun: &FunState,
    zen: &ZenFusionState,
    meta_profile: &MetaphysicsProfile,
) -> MetaphysicsReading {
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_797_158_400);
    deduce_personal_reading_at(snap, insp, market, fun, zen, meta_profile, now)
}

/// 辨证炼丹：根据用户此刻的五行缺口、卦象与奇门落宫，推演一枚专属对症奇丹（零失败、趣味 + 灵感双收）
pub fn deduce_alchemy_pill(
    reading: &MetaphysicsReading,
    selected_herbs: &[String],
) -> DeducedAlchemyPill {
    let target = reading.five_elements.lacking;
    let bridge = reading.five_elements.bridge;
    let herbs_note = if selected_herbs.is_empty() {
        "以当下心境入炉".to_string()
    } else {
        format!("合入 {} 味灵材", selected_herbs.len())
    };
    let (pill_name, humor_note) = match target {
        WuXing::Wood => (
            "破土灵光芽丹".to_string(),
            "专治脑子发闷、灵感卡壳：借水生木，一口下去满脑子都是古灵精怪的新切口。",
        ),
        WuXing::Fire => (
            "乘风显化笑言丹".to_string(),
            "专治想得多发得少：借木生火，把藏在心里的好点子痛快说出来，自带松弛感。",
        ),
        WuXing::Earth => (
            "山海藏珍定心丹".to_string(),
            "专治思绪飘散：借火生土，把漫天飞舞的灵感稳稳收进你的藏经阁宝库。",
        ),
        WuXing::Metal => (
            "点石成器轻盈丹".to_string(),
            "专治完美主义拖延：借土生金，三下五除二把半成品裁成亮晶晶的小成品。",
        ),
        WuXing::Water => (
            "清泉润台忘忧丹".to_string(),
            "专治用力过猛与内耗：借金生水，喝口凉茶歇一歇，松弛下来反而灵光自来。",
        ),
    };

    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();

    let effect_note = format!(
        "【{}辨证 · 补{}通{}】{}，逢「{} × {}」成丹：{}",
        reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时"),
        target.name(),
        bridge.name(),
        herbs_note,
        hex_short,
        gate_short,
        humor_note
    );

    let inspiration_hook = format!(
        "【辨证丹评 · {}】针对「{}」：{}（{}）",
        pill_name, reading.personal_anchor, reading.iching.creative_angle, reading.qimen.playful_tip
    );

    DeducedAlchemyPill {
        name: pill_name,
        grade: format!("玄学辨证 · 补{}奇丹", target.name()),
        effect_note,
        inspiration_hook,
        target_element: target,
    }
}

/// 灵宠观象衔笺：灵宠读取你此刻的万象玄学盘，用自己的俏皮口吻递来一张专属天机纸条
pub fn deduce_pet_oracle_note(
    species: PetSpecies,
    pet_name: &str,
    reading: &MetaphysicsReading,
) -> PetOracleNote {
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let star_short = reading
        .east_west
        .ziwei_star
        .split('·')
        .next()
        .unwrap_or(reading.east_west.ziwei_star)
        .trim();

    let voice_opener = match species {
        PetSpecies::InkFox => format!("{}摇着沾墨的大尾巴凑过来，把一张带松烟香的小纸条拍在你手背上：", pet_name),
        PetSpecies::AzureCrane => format!("{}收拢青羽轻点案头，从云间衔回一页清风竹笺：", pet_name),
        PetSpecies::JadeTortoise => format!("{}慢悠悠探出脑袋，壳上隐约浮出一行古朴卜辞：", pet_name),
        PetSpecies::BaiZe => format!("{}金眸一亮，笑眯眯把刚推演好的万象天机纸条推给你：", pet_name),
    };

    let title = format!("{}衔来「{} × {}」天机笺", pet_name, hex_short, gate_short);
    let tag = format!(
        "补{} · {} · {}",
        reading.five_elements.lacking.name(),
        star_short,
        reading.east_west.tarot_arcana
    );
    let body = format!(
        "{}\n「主人！我刚替你看了眼盘，今天{}最旺、{}正好适合借{}滋养。关于『{}』，{}\n顺手玩个小彩蛋：{}」",
        voice_opener,
        reading.five_elements.dominant.name(),
        reading.five_elements.lacking.name(),
        reading.five_elements.bridge.name(),
        reading.personal_anchor,
        reading.iching.creative_angle,
        reading.qimen.playful_tip
    );
    let spark_text = format!(
        "【{}观象笺 · {}×{}】关于「{}」：{}",
        pet_name, hex_short, gate_short, reading.personal_anchor, reading.iching.creative_angle
    );

    PetOracleNote {
        title,
        tag,
        body,
        spark_text,
    }
}

fn html_escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}

/// Exports a zero-CDN, public-safe Personal Metaphysics Oracle Card (`creator_shop/ORACLE_CARD.html`).
/// Never leaks private RMB totals, raw birth signatures, or local filesystem paths.
pub fn export_oracle_card_html(
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<std::path::PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建签卡目录失败: {e}"))?;

    let max_score = reading
        .five_elements
        .scores
        .iter()
        .copied()
        .max()
        .unwrap_or(1)
        .max(1) as f32;

    let mut wuxing_bars = String::new();
    let bar_colors = ["#34d399", "#f97316", "#eab308", "#e2e8f0", "#38bdf8"];
    for (i, elem) in WuXing::ALL.iter().enumerate() {
        let sc = reading.five_elements.scores[i];
        let pct = ((sc as f32 / max_score) * 100.0).clamp(10.0, 100.0) as u32;
        wuxing_bars.push_str(&format!(
            "<div class=\"wx-row\"><div class=\"wx-head\"><span>{}</span><span>{}</span></div><div class=\"wx-track\"><div class=\"wx-fill\" style=\"width:{}%;background:{}\"></div></div></div>\n",
            html_escape(elem.domain_label()),
            sc,
            pct,
            bar_colors[i]
        ));
    }

    let meta_tags = cosmos::social_meta_head_tags(
        &format!("万象玄学灵感签 · {}", reading.iching.name),
        &format!(
            "{} · {} · {} — {}",
            reading.ganzhi.solar_term_name,
            reading.qimen.gate_name,
            reading.east_west.ziwei_star,
            reading.deduced_inspiration_title
        ),
    );

    let share_copy = format!(
        "【万象玄学灵感签】{} {}（{}）\\n卦象：{}（上{}下{}·第{}爻动）\\n奇门：{}（{}）\\n东西合参：{} × {}\\n专属灵感：{} — {}\\n3分钟起手式：{}",
        reading.ganzhi.solar_term_name,
        reading.ganzhi.day_ganzhi,
        reading.ganzhi.shichen_name,
        reading.iching.name,
        reading.iching.upper_trigram,
        reading.iching.lower_trigram,
        reading.iching.changing_line,
        reading.qimen.gate_name,
        reading.qimen.palace_direction,
        reading.east_west.ziwei_star,
        reading.east_west.tarot_arcana,
        reading.deduced_inspiration_title,
        reading.iching.creative_angle,
        reading.fun_micro_ritual
    );
    let social_copies = build_oracle_social_copies(reading);
    let esc_js = |s: &str| {
        s.replace('\\', "\\\\")
            .replace('"', "\\\"")
            .replace('\n', "\\n")
    };

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>万象玄学灵感签 · {hex_name}</title>
{meta_tags}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e16; color:#f3ede0; padding:24px; line-height:1.7; transition:background 0.2s,color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .card {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 18px 44px rgba(74,56,22,0.12); }}
  body.paper h1, body.paper h2 {{ color:#8c5e14; }}
  body.paper .sec {{ background:rgba(140,94,20,0.05); border-color:rgba(140,94,20,0.2); }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  body.paper .wx-track {{ background:rgba(140,94,20,0.14); }}
  body.paper .ritual {{ background:rgba(21,122,85,0.09); color:#157a55; }}
  .card {{ max-width:740px; margin:16px auto; background:radial-gradient(circle at top right,#231c2e,#121622 68%); border:1.5px solid rgba(226,184,87,0.55); border-radius:22px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.58); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(226,184,87,0.16); color:#f7df9c; font-size:12px; border:1px solid rgba(226,184,87,0.4); margin:0 6px 6px 0; }}
  .hex-hero {{ display:flex; align-items:center; gap:16px; margin:12px 0; }}
  .hex-sym {{ font-size:52px; line-height:1; color:#f7df9c; }}
  h1 {{ margin:0; font-size:25px; color:#f7df9c; }}
  .sub {{ margin:4px 0 0; font-size:13.5px; color:#9adbc2; }}
  .actions {{ display:flex; gap:10px; flex-wrap:wrap; margin:14px 0; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:14px; margin-top:14px; }}
  .sec {{ padding:16px; border-radius:14px; background:rgba(255,255,255,0.038); border:1px solid rgba(255,255,255,0.09); }}
  .sec h2 {{ margin:0 0 8px; font-size:15.5px; color:#f2cf7e; }}
  .wx-row {{ margin:7px 0; }}
  .wx-head {{ display:flex; justify-content:space-between; font-size:12px; margin-bottom:3px; }}
  .wx-track {{ height:8px; border-radius:999px; background:rgba(255,255,255,0.1); overflow:hidden; }}
  .wx-fill {{ height:100%; border-radius:999px; }}
  .ritual {{ margin-top:14px; padding:14px 16px; border-radius:12px; background:rgba(52,211,153,0.1); border:1px solid rgba(52,211,153,0.32); color:#a7f3d0; font-size:13.5px; }}
  .foot {{ margin-top:20px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="card">
    <div>
      <span class="badge">☯ 万道纪元 · 万象玄学灵感签</span>
      <span class="badge">{solar_term} · {day_ganzhi} · {shichen}</span>
      <span class="badge">{palace} · {gate_name}</span>
    </div>
    <div class="hex-hero">
      <div class="hex-sym">{hex_sym}</div>
      <div>
        <h1>{hex_name}</h1>
        <p class="sub">上{upper} · 下{lower} · 第 {line} 爻动 · 锚点：{anchor}</p>
      </div>
    </div>
    <div class="actions">
      <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
      <button class="btn" onclick="copyOracleText()">📋 复制完整签文</button>
      <button class="btn" onclick="downloadOraclePng()">🖼 保存高清分享图 (.png)</button>
      <button class="btn" onclick="copyPlatformText('wechat')">💬 朋友圈一句话</button>
      <button class="btn" onclick="copyPlatformText('xhs')">📕 小红书文案</button>
      <button class="btn" onclick="copyPlatformText('jike')">⚡ 即刻短动态</button>
      <button class="btn" onclick="toggleOracleTheme()">🌓 墨夜 / 宣纸护眼模式</button>
    </div>
    <div class="sec">
      <h2>① 五行生克能量盘（借{bridge}生{lacking}）</h2>
      {wuxing_bars}
      <p style="margin:8px 0 0;font-size:13px;">{wx_diag}</p>
    </div>
    <div class="grid">
      <div class="sec">
        <h2>② 周易断语与破局切口</h2>
        <p style="margin:0 0 8px;font-size:13px;">{verdict}</p>
        <p style="margin:0 0 6px;font-size:13px;"><strong>✨ 灵感切口：</strong>{angle}</p>
        <p style="margin:0;font-size:12.5px;opacity:0.85;">🌀 {transformed}</p>
      </div>
      <div class="sec">
        <h2>③ 奇门落宫 × 东西合参</h2>
        <p style="margin:0 0 6px;font-size:13px;"><strong>🎯 此刻顺手：</strong>{best_for}</p>
        <p style="margin:0 0 6px;font-size:13px;"><strong>🎈 趣味锦囊：</strong>{playful}</p>
        <p style="margin:0 0 6px;font-size:12.5px;">🌟 {ziwei} · 🃏 {tarot}</p>
        <p style="margin:0;font-size:12.5px;opacity:0.9;">{synth}</p>
      </div>
    </div>
    <div class="ritual">
      <div><strong>{insp_title}</strong></div>
      <div style="margin-top:6px;">{micro_ritual}</div>
    </div>
    <div class="foot">零压力、重灵感与趣味 · 由万道纪元万象玄学推演盘生成</div>
  </div>
<script>
const SHARE_TEXT = "{share_js}";
const PLATFORM_COPY = {{
  wechat: "{wechat_js}",
  xhs: "{xhs_js}",
  jike: "{jike_js}"
}};
function copyOracleText() {{
  if (navigator.clipboard) {{
    navigator.clipboard.writeText(SHARE_TEXT).then(() => alert('玄学灵感签文已复制，去分享给同好吧！'));
  }}
}}
function copyPlatformText(key) {{
  const txt = PLATFORM_COPY[key] || SHARE_TEXT;
  if (navigator.clipboard) {{
    navigator.clipboard.writeText(txt).then(() => alert('轻文案已复制，顺手发出去乐一乐吧！'));
  }}
}}
function drawWrapped(ctx, text, x, y, maxW, lh) {{
  let line = '', cy = y;
  for (const ch of String(text || '')) {{
    if (ctx.measureText(line + ch).width > maxW && line) {{
      ctx.fillText(line, x, cy); line = ch; cy += lh;
    }} else {{ line += ch; }}
  }}
  if (line) {{ ctx.fillText(line, x, cy); cy += lh; }}
  return cy;
}}
function downloadOraclePng() {{
  const c = document.createElement('canvas'); c.width = 1080; c.height = 1350;
  const ctx = c.getContext('2d'); const paper = document.body.classList.contains('paper');
  ctx.fillStyle = paper ? '#f6f1e4' : '#0f1320'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.strokeStyle = paper ? '#a87d2c' : '#e2b857'; ctx.lineWidth = 6; ctx.strokeRect(36, 36, 1008, 1278);
  ctx.fillStyle = paper ? '#8c5e14' : '#f7df9c'; ctx.font = 'bold 34px "Microsoft YaHei",sans-serif';
  ctx.fillText('☯ 万道纪元 · 万象玄学灵感签', 84, 118);
  ctx.font = 'bold 72px "Microsoft YaHei",sans-serif';
  ctx.fillText("{hex_sym} {hex_name}", 84, 232);
  ctx.fillStyle = paper ? '#157a55' : '#9adbc2'; ctx.font = '28px "Microsoft YaHei",sans-serif';
  ctx.fillText("{solar_term} · {day_ganzhi} · {shichen} · {gate_name}", 84, 294);
  ctx.fillStyle = paper ? '#2b261d' : '#f3ede0'; ctx.font = '30px "Microsoft YaHei",sans-serif';
  let y = drawWrapped(ctx, '✨ 灵感切口：' + "{angle}", 84, 410, 910, 48);
  y = drawWrapped(ctx, '🎈 趣味锦囊：' + "{playful}", 84, y + 36, 910, 48);
  y = drawWrapped(ctx, '🌟 东西合参：' + "{ziwei} × {tarot}", 84, y + 36, 910, 48);
  drawWrapped(ctx, '🌿 3分钟起手式：' + "{micro_ritual}", 84, y + 44, 910, 48);
  ctx.fillStyle = paper ? '#8c5e14' : '#8b95a5'; ctx.font = '24px "Microsoft YaHei",sans-serif';
  ctx.fillText('零压力 · 重灵感与趣味 · 万道纪元离线生成', 84, 1255);
  const a = document.createElement('a'); a.download = 'ORACLE_CARD.png'; a.href = c.toDataURL('image/png'); a.click();
}}
function toggleOracleTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        hex_name = html_escape(reading.iching.name),
        meta_tags = meta_tags,
        solar_term = html_escape(reading.ganzhi.solar_term_name),
        day_ganzhi = html_escape(&reading.ganzhi.day_ganzhi),
        shichen = html_escape(reading.ganzhi.shichen_name),
        palace = html_escape(reading.qimen.palace_direction),
        gate_name = html_escape(reading.qimen.gate_name),
        hex_sym = html_escape(reading.iching.symbol),
        upper = html_escape(reading.iching.upper_trigram),
        lower = html_escape(reading.iching.lower_trigram),
        line = reading.iching.changing_line,
        anchor = html_escape(&reading.personal_anchor),
        bridge = html_escape(reading.five_elements.bridge.name()),
        lacking = html_escape(reading.five_elements.lacking.name()),
        wuxing_bars = wuxing_bars,
        wx_diag = html_escape(&reading.five_elements.diagnosis),
        verdict = html_escape(reading.iching.verdict),
        angle = html_escape(reading.iching.creative_angle),
        transformed = html_escape(reading.iching.transformed_hint),
        best_for = html_escape(reading.qimen.best_for),
        playful = html_escape(reading.qimen.playful_tip),
        ziwei = html_escape(reading.east_west.ziwei_star),
        tarot = html_escape(reading.east_west.tarot_arcana),
        synth = html_escape(&reading.east_west.synthesis_line),
        insp_title = html_escape(&reading.deduced_inspiration_title),
        micro_ritual = html_escape(&reading.fun_micro_ritual),
        share_js = share_copy.replace('\\', "\\\\").replace('"', "\\\""),
        wechat_js = esc_js(&social_copies.wechat),
        xhs_js = esc_js(&social_copies.xiaohongshu),
        jike_js = esc_js(&social_copies.jike),
    );

    let out_path = out_dir.join("ORACLE_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入玄学灵感签卡失败: {e}"))?;
    Ok(out_path)
}

#[derive(Debug, Clone)]
pub struct ShichenSlot {
    pub index: usize,
    pub short_name: &'static str,
    pub label: &'static str,
    pub element: WuXing,
    pub gate_name: &'static str,
    pub synergy: u8,
    pub best_for: &'static str,
    pub mini_prompt: String,
    pub is_current: bool,
}

/// Classical Earthly Branch -> WuXing mapping for the 12 Shichen (子..亥).
fn shichen_element(shichen_index: usize) -> WuXing {
    match shichen_index % 12 {
        0 | 11 => WuXing::Water,      // 子、亥属水
        2 | 3 => WuXing::Wood,        // 寅、卯属木
        5 | 6 => WuXing::Fire,        // 巳、午属火
        8 | 9 => WuXing::Metal,       // 申、酉属金
        _ => WuXing::Earth,           // 丑、辰、未、戌属土
    }
}

/// Builds today's 12-Shichen personalized inspiration rhythm timeline (zero randomness).
pub fn build_daily_shichen_rhythm(reading: &MetaphysicsReading) -> Vec<ShichenSlot> {
    let lacking = reading.five_elements.lacking;
    let bridge = reading.five_elements.bridge;
    let dominant = reading.five_elements.dominant;
    let anchor_seed = (stable_hash(&reading.personal_anchor) as usize) % 8;

    (0..12)
        .map(|idx| {
            let (full_label, vibe) = SHICHEN_TABLE[idx];
            let short_name = full_label.split(' ').next().unwrap_or("此时");
            let elem = shichen_element(idx);
            let qm = &QIMEN_GATES[(idx + lacking.index() * 2 + anchor_seed) % QIMEN_GATES.len()];
            let synergy: u8 = if elem == lacking {
                5 // 直接补足命盘最需滋养之行：黄金灵感窗
            } else if elem == bridge {
                4 // 五行相生通关：顺势流畅窗
            } else if elem == dominant {
                3 // 顺势放大强项：高频输出窗
            } else {
                2 // 舒缓蓄力窗：适合发呆与轻整理
            };
            let mini_prompt = format!(
                "{}（{}气 · {}）：{} —— 围绕「{}」，{}",
                short_name,
                elem.name(),
                qm.gate_name.split('·').next().unwrap_or(qm.gate_name).trim(),
                vibe,
                reading.personal_anchor,
                qm.playful_tip
            );
            ShichenSlot {
                index: idx,
                short_name,
                label: full_label,
                element: elem,
                gate_name: qm.gate_name,
                synergy,
                best_for: qm.best_for,
                mini_prompt,
                is_current: idx == reading.ganzhi.shichen_index,
            }
        })
        .collect()
}

#[derive(Debug, Clone)]
pub struct OraclePatternInsight {
    pub total_entries: usize,
    pub resonated_count: usize,
    pub top_gate: String,
    pub top_hexagram: String,
    pub top_shichen: String,
    pub summary: String,
}

fn top_key(counts: &std::collections::HashMap<String, usize>) -> String {
    counts
        .iter()
        .max_by(|a, b| a.1.cmp(b.1).then_with(|| b.0.cmp(a.0)))
        .map(|(k, _)| k.clone())
        .unwrap_or_else(|| "待积累".to_string())
}

/// Analyzes the user's Oracle History to reverse-deduce their personal metaphysical inspiration patterns.
pub fn analyze_oracle_patterns(history: &[OracleHistoryEntry]) -> Option<OraclePatternInsight> {
    if history.is_empty() {
        return None;
    }
    let resonated: Vec<&OracleHistoryEntry> = history.iter().filter(|e| e.resonated).collect();
    let sample: Vec<&OracleHistoryEntry> = if resonated.is_empty() {
        history.iter().collect()
    } else {
        resonated.clone()
    };

    let mut gate_counts = std::collections::HashMap::new();
    let mut hex_counts = std::collections::HashMap::new();
    let mut shi_counts = std::collections::HashMap::new();
    for e in &sample {
        *gate_counts.entry(e.gate_name.clone()).or_insert(0) += 1;
        *hex_counts.entry(e.hexagram_name.clone()).or_insert(0) += 1;
        *shi_counts.entry(e.shichen_short.clone()).or_insert(0) += 1;
    }
    let top_gate = top_key(&gate_counts);
    let top_hexagram = top_key(&hex_counts);
    let top_shichen = top_key(&shi_counts);

    let summary = if resonated.is_empty() {
        format!(
            "历谱已收录 {} 次推演，目前高频落点在「{} × {}（{}）」。给带感的记录点亮「✨ 真有启发」，系统会越反推越准！",
            history.len(),
            top_gate,
            top_hexagram,
            top_shichen
        )
    } else {
        format!(
            "根据你点亮的 {} 条应验启发：你在【{}】与【{}】最容易冒出神来之笔，高频共振卦象是【{}】——下次逢此时空直接开写最顺手！",
            resonated.len(),
            top_gate,
            top_shichen,
            top_hexagram
        )
    };

    Some(OraclePatternInsight {
        total_entries: history.len(),
        resonated_count: resonated.len(),
        top_gate,
        top_hexagram,
        top_shichen,
        summary,
    })
}

#[derive(Debug, Clone)]
pub struct SynastryResult {
    pub elem_a: WuXing,
    pub elem_b: WuXing,
    pub relation_label: &'static str,
    pub hexagram_name: &'static str,
    pub spark_title: String,
    pub chemistry_reading: String,
    pub collab_idea: String,
}

fn infer_subject_element(text: &str, fallback: WuXing) -> WuXing {
    let t = text.trim();
    if t.is_empty() {
        return fallback;
    }
    if t.contains("木") || t.contains("画") || t.contains("诗") || t.contains("创意") || t.contains("风") {
        return WuXing::Wood;
    }
    if t.contains("火") || t.contains("视频") || t.contains("播客") || t.contains("表达") || t.contains("故事") {
        return WuXing::Fire;
    }
    if t.contains("土") || t.contains("书") || t.contains("笔记") || t.contains("整理") || t.contains("食") {
        return WuXing::Earth;
    }
    if t.contains("金") || t.contains("代码") || t.contains("工具") || t.contains("产品") || t.contains("钱") {
        return WuXing::Metal;
    }
    if t.contains("水") || t.contains("静") || t.contains("茶") || t.contains("玄学") || t.contains("梦") {
        return WuXing::Water;
    }
    WuXing::ALL[(stable_hash(t) as usize) % 5]
}

/// Cross-domain Synastry / 合盘推演: combines two materials or a companion with the user's personal chart.
pub fn deduce_synastry_fusion(
    raw_a: &str,
    raw_b: &str,
    reading: &MetaphysicsReading,
) -> SynastryResult {
    let subject_a = if raw_a.trim().is_empty() {
        reading.personal_anchor.clone()
    } else {
        raw_a.trim().to_string()
    };
    let subject_b = if raw_b.trim().is_empty() {
        format!("{}时令奇遇", reading.ganzhi.solar_term_name)
    } else {
        raw_b.trim().to_string()
    };

    let elem_a = infer_subject_element(&subject_a, reading.five_elements.dominant);
    let elem_b = infer_subject_element(&subject_b, reading.five_elements.lacking);

    let (relation_label, chemistry_template, angle_template) = if elem_a == elem_b {
        (
            "比和共振 · 双倍放大",
            "同属一气、磁场高度叠加，合在一起能把原本轻飘飘的想法瞬间聚焦成极有辨识度的招牌风格。",
            "把两者的共同亮点提炼成「3 条核心金句 + 1 张对比图卡」，一眼就让人记住。",
        )
    } else if elem_b.generated_by() == elem_a || elem_a.generated_by() == elem_b {
        (
            "五行相生 · 顺水推舟",
            "一者生发、一者承接，天然形成「素材 → 成品」的零摩擦流水线，做起来特别丝滑。",
            "用前者做开头故事/情绪钩子，用后者做落地锦囊/实操收尾，轻松合出一篇高完成度小作品。",
        )
    } else {
        (
            "相克碰撞 · 反差出奇",
            "看似风马牛不相及，但正是这股反差张力最容易炸出别人想不到的跨界神脑洞！",
            "直接用「当 A 撞上 B 会发生什么」的趣味反差结构做一期轻科普、段子或互动小工具。",
        )
    };

    let combined_hash = stable_hash(&format!("{}|{}|{}", subject_a, subject_b, reading.ganzhi.day_ganzhi));
    let hex = &HEXAGRAMS[(combined_hash as usize) % HEXAGRAMS.len()];
    let hex_short = hex.name.split('·').next().unwrap_or(hex.name).trim();

    let spark_title = format!(
        "【合盘 · {} × {}】「{}」×「{}」",
        relation_label.split('·').next().unwrap_or(relation_label).trim(),
        hex_short,
        subject_a.chars().take(16).collect::<String>(),
        subject_b.chars().take(16).collect::<String>()
    );
    let chemistry_reading = format!(
        "「{}」（{}）×「{}」（{}）→ {} · 合卦「{}」：{}",
        subject_a,
        elem_a.name(),
        subject_b,
        elem_b.name(),
        relation_label,
        hex.name,
        chemistry_template
    );
    let collab_idea = format!(
        "跨界整活起手式：{}（顺手借今日「{}」的顺风气场，10 分钟就能玩出初稿）",
        angle_template,
        reading.qimen.gate_name.split('·').next().unwrap_or(reading.qimen.gate_name).trim()
    );

    SynastryResult {
        elem_a,
        elem_b,
        relation_label,
        hexagram_name: hex.name,
        spark_title,
        chemistry_reading,
        collab_idea,
    }
}

pub fn recommended_ambient(element: WuXing) -> crate::audio::AmbientScene {
    match element {
        WuXing::Wood => crate::audio::AmbientScene::NightBreeze,
        WuXing::Fire => crate::audio::AmbientScene::BambooRain,
        WuXing::Earth => crate::audio::AmbientScene::Silent,
        WuXing::Metal => crate::audio::AmbientScene::TempleDrone,
        WuXing::Water => crate::audio::AmbientScene::MountainStream,
    }
}

#[derive(Debug, Clone)]
pub struct VentFlipResult {
    pub hexagram_flip: String,
    pub playful_reframe: String,
    pub turned_spark: String,
}

/// 零压力「吐槽变卦转灵感」：按用户真实本卦动爻 + 奇门吉门，把当下卡点/吐槽确定性反转为俏皮灵感
pub fn deduce_vent_flip(vent_text: &str, reading: &MetaphysicsReading) -> VentFlipResult {
    let clean = vent_text.trim();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let h = stable_hash(&format!(
        "{clean}|{hex_short}|{}|{gate_short}",
        reading.iching.changing_line
    )) as usize;

    let frames = [
        "反向借力局：吐槽越真实，越说明这里藏着大家都在忍的共鸣痛点！",
        "化煞为权局：别硬扛，把这段槽点直接写成「反面教材小剧场」，观众最爱看。",
        "动爻转机局：卡壳不是你不行，是旧套路该换玩法了——反着来试 3 分钟。",
        "轻舟过山局：把烦心事缩小成 1 个俏皮比喻，笑出声的那一刻局就破了。",
        "奇门借风局：此刻正好借这股不爽劲儿，做个「专治这种烦心事」的极简小点子。",
    ];
    let sparks = [
        format!(
            "【吐槽变卦灵感】把「{clean}」改写成 3 句自嘲段子 + 1 个懒人解法（借{gate_short}轻巧破局）"
        ),
        format!(
            "【反套路小作品】针对「{clean}」列一份「绝对别这么干」避坑清单，顺手发给同好乐一乐"
        ),
        format!(
            "【3分钟玩梗卡片】把「{clean}」画成/写成一张「当代修仙渡劫实录」对比图，配一句潇洒金句"
        ),
        format!(
            "【轻松微实验】围绕「{clean}」只做最省力的一步（5 分钟封顶），完事立刻奖励自己歇会儿"
        ),
    ];

    VentFlipResult {
        hexagram_flip: format!(
            "{}（第 {} 爻动 · {}转机）",
            hex_short, reading.iching.changing_line, gate_short
        ),
        playful_reframe: frames[h % frames.len()].to_string(),
        turned_spark: sparks[(h / 7) % sparks.len()].clone(),
    }
}

#[derive(Debug, Clone)]
pub struct DestinedSerendipity {
    pub badge: String,
    pub title: String,
    pub collision_source: String,
    pub prompt: String,
    pub fun_nudge: String,
}

/// 命盘定向撞灵感：结合当下时辰奇门 + 五行补缺 + 用户真实的藏经阁/灵光匣素材，确定性碰撞专属跨界点子
pub fn deduce_destined_serendipity(
    reading: &MetaphysicsReading,
    insp: &InspirationState,
    market: &MarketState,
    step: usize,
) -> DestinedSerendipity {
    let mut pool: Vec<(String, &'static str)> = Vec::new();
    for item in &market.vault {
        if !item.title.trim().is_empty() {
            pool.push((item.title.trim().to_string(), "藏经阁私藏"));
        }
    }
    for sp in &insp.sparks {
        if !sp.text.trim().is_empty() {
            pool.push((sp.text.trim().to_string(), "灵光匣笔记"));
        }
    }
    if pool.is_empty() {
        pool.push((reading.personal_anchor.clone(), "当下真实锚点"));
    }

    let idx = (step + reading.ganzhi.shichen_index + reading.iching.changing_line) % pool.len();
    let (picked_asset, source_kind) = &pool[idx];
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let shichen_short = reading
        .ganzhi
        .shichen_name
        .split(' ')
        .next()
        .unwrap_or(reading.ganzhi.shichen_name);

    let angles = [
        format!("把「{picked_asset}」拆成一张 3 格趣味对比图，趁{shichen_short}·{gate_short}的轻快气场随手发个短帖"),
        format!("用「{hex_short}」的节奏给「{picked_asset}」加一个反差感标题，写成 5 分钟能看完的小手札"),
        format!("围绕「{picked_asset}」补足你此刻待润的「{}行」能量：挑 1 个最让你发笑的小细节展开聊聊", reading.five_elements.lacking.name()),
        format!("把「{picked_asset}」打包成一个零门槛微体验（清单/模板/故事），顺手送给同好测试反馈"),
    ];
    let h = stable_hash(&format!("{picked_asset}|{gate_short}|{hex_short}|{step}")) as usize;

    DestinedSerendipity {
        badge: format!("☯ {shichen_short} · {gate_short} × {source_kind}"),
        title: format!("【命盘定向撞灵感】{picked_asset} × {hex_short}"),
        collision_source: format!(
            "来源：{source_kind}「{picked_asset}」＋ 补{}行（{}）",
            reading.five_elements.lacking.name(),
            reading.qimen.palace_direction
        ),
        prompt: angles[h % angles.len()].clone(),
        fun_nudge: format!(
            "🎈 趣味加料：{}（不求完美，好玩就赢！）",
            reading.qimen.playful_tip
        ),
    }
}

#[derive(Debug, Clone)]
pub struct EnergyStarterOption {
    pub tier_badge: &'static str,
    pub title: String,
    pub subtitle: String,
    pub btn_label: &'static str,
}

/// 今日三选一 · 按精力档位（1分钟 / 5分钟 / 15分钟）生成的零压力心流开局卡
pub fn build_three_tier_starters(reading: &MetaphysicsReading) -> [EnergyStarterOption; 3] {
    let shichen_short = reading
        .ganzhi
        .shichen_name
        .split(' ')
        .next()
        .unwrap_or("此时");
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let rec_sound = recommended_ambient(reading.five_elements.lacking).label();

    [
        EnergyStarterOption {
            tier_badge: "🎈 1 分钟 · 低精力玩梗",
            title: format!("借「{}」第 {} 爻把烦心事变成段子", hex_short, reading.iching.changing_line),
            subtitle: format!("随手吐个槽就能变出俏皮灵感，顺手切「{}」护脑", rec_sound),
            btn_label: "🌀 去吐槽变卦",
        },
        EnergyStarterOption {
            tier_badge: "⚡ 5 分钟 · 中精力撞灵光",
            title: format!("趁{}·{}撞一条个人专属跨界点子", shichen_short, gate_short),
            subtitle: format!("结合你藏经阁/灵光匣真实素材，补润「{}行」能量", reading.five_elements.lacking.name()),
            btn_label: "☯ 去命盘撞灵光",
        },
        EnergyStarterOption {
            tier_badge: "💎 15 分钟 · 高精力轻成器",
            title: format!("把「{}」做成轻巧成品草稿", reading.personal_anchor),
            subtitle: format!("一键带入今日推演脉络进造物坊，顺手开「{}」进入心流", rec_sound),
            btn_label: "🚀 去造物坊开写",
        },
    ]
}

#[derive(Debug, Clone)]
pub struct OracleSocialCopies {
    pub wechat: String,
    pub xiaohongshu: String,
    pub jike: String,
}

/// 生成零油腻、带点趣味的三平台轻文案（朋友圈 / 小红书 / 即刻）
pub fn build_oracle_social_copies(reading: &MetaphysicsReading) -> OracleSocialCopies {
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let shichen_short = reading
        .ganzhi
        .shichen_name
        .split(' ')
        .next()
        .unwrap_or("此时");

    let wechat = format!(
        "{}{}得「{}·{}」，今天不内耗，顺手把「{}」玩出点新意思～",
        reading.ganzhi.solar_term_name,
        shichen_short,
        hex_short,
        gate_short,
        reading.personal_anchor
    );
    let xiaohongshu = format!(
        "【{}灵感签】{} × {}，今天居然被一句话点醒了✨\n\n刚按自己的近况起了个小盘，今日主卦「{}」配「{}」，给「{}」的切口超轻松：\n👉 {}\n🎈 3分钟小仪式：{}\n\n#万道灵感签 #东方美学 #轻松创作 #今日小确幸",
        reading.ganzhi.solar_term_name,
        hex_short,
        gate_short,
        reading.iching.name,
        reading.east_west.tarot_arcana,
        reading.personal_anchor,
        reading.iching.creative_angle,
        reading.fun_micro_ritual
    );
    let jike = format!(
        "今日{} {}｜卦象「{}」× 奇门「{}」，补{}行小建议：{}。准备花 5 分钟顺手把「{}」做个好玩的小尝试。",
        reading.ganzhi.day_ganzhi,
        shichen_short,
        hex_short,
        gate_short,
        reading.five_elements.lacking.name(),
        reading.qimen.playful_tip,
        reading.personal_anchor
    );

    OracleSocialCopies {
        wechat,
        xiaohongshu,
        jike,
    }
}

#[derive(Debug, Clone)]
pub struct PetOracleNudge {
    pub whisper: String,
    pub micro_posts: [String; 3],
}

/// 灵宠伴游 × 今日命盘趣味互动：按待补五行与奇门吉门，生成灵宠俏皮建议 + 3 句微文案
pub fn deduce_pet_oracle_nudge(
    species: PetSpecies,
    pet_name: &str,
    reading: &MetaphysicsReading,
) -> PetOracleNudge {
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let (action_scene, element_tip) = match reading.five_elements.lacking {
        WuXing::Wood => ("叼来一片带露水的嫩竹叶", "伸个懒腰，把卡住的想法往更轻松的方向发散"),
        WuXing::Fire => ("点亮一盏暖橘色小灯笼", "别憋大招啦，先发一条最让你发笑的小点子热热身"),
        WuXing::Earth => ("拍了拍温热的小茶杯", "慢半拍更稳当，把「1 件小事」安安稳稳落地就够棒"),
        WuXing::Metal => ("摇响一枚清脆玉铃铛", "删掉多余纠结，只保留最锋利好玩的那 1 句话"),
        WuXing::Water => ("推来一杯清润甘露茶", "换个角度听听风声，顺着好奇心流动最出灵感"),
    };
    let whisper = format!(
        "{}（{}）{}凑到你手边：「今天{}气场很顺，补点{}行——{}！」",
        pet_name,
        species.name(),
        action_scene,
        gate_short,
        reading.five_elements.lacking.name(),
        element_tip
    );
    let micro_posts = [
        format!(
            "被我家{}点醒了：{}，今天围绕「{}」主打一个轻松好玩！",
            pet_name, element_tip, reading.personal_anchor
        ),
        format!(
            "{}·{}小记：{}偷偷给今天补了点{}行能量，顺手写条小灵光纪念一下✨",
            reading.ganzhi.solar_term_name,
            gate_short,
            pet_name,
            reading.five_elements.lacking.name()
        ),
        format!(
            "不卷效率卷开心：听{}的，趁{}把「{}」先玩出 1 个可爱小雏形～",
            pet_name, reading.ganzhi.shichen_name, reading.personal_anchor
        ),
    ];
    PetOracleNudge {
        whisper,
        micro_posts,
    }
}

#[derive(Debug, Clone)]
pub struct SeasonalTeaDrink {
    pub name: String,
    pub grade: String,
    pub ingredients: Vec<String>,
    pub story_note: String,
}

/// 药王灵厨 × 二十四节气五行食单：按当下节气 + 个人待补五行推演药食同源茶饮与配茶小故事
pub fn deduce_seasonal_wuxing_tea(reading: &MetaphysicsReading) -> SeasonalTeaDrink {
    let term = reading.ganzhi.solar_term_name;
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let (base_name, ings, vibe) = match reading.five_elements.lacking {
        WuXing::Wood => (
            "陈皮佛手清疏饮",
            vec!["新会陈皮".into(), "干佛手片".into(), "清香绿茶".into()],
            "微甘疏气，最配灵思舒展时慢啜两口",
        ),
        WuXing::Fire => (
            "桂圆红枣暖心茶",
            vec!["去核红枣".into(), "桂圆肉".into(), "少许干桂花".into()],
            "温润生暖，喝完像给灵感炉添了一把柔和炭火",
        ),
        WuXing::Earth => (
            "山药茯苓甘润露",
            vec!["怀山药".into(), "白茯苓".into(), "黄小米".into()],
            "绵密安神，适合把飘忽的念头稳稳落成作品",
        ),
        WuXing::Metal => (
            "雪梨百合润肺汤",
            vec!["雪梨".into(), "干百合".into(), "少许冰糖".into()],
            "清甜爽利，帮脑袋做一次清爽断舍离",
        ),
        WuXing::Water => (
            "桑葚黑豆清润饮",
            vec!["黑桑葚".into(), "炒黑豆".into(), "枸杞子".into()],
            "滋润养智，越喝越觉得思绪像溪水一样顺滑",
        ),
    };
    SeasonalTeaDrink {
        name: format!("{} · {}", term, base_name),
        grade: format!("节气五行食单 · 补{}调候", reading.five_elements.lacking.name()),
        ingredients: ings,
        story_note: format!(
            "{}。配茶小故事：{}逢「{}」，一边端起这杯{}，一边把「{}」当成茶余趣谈随手记两行，灵感自然浮上杯面。",
            vibe, term, hex_short, base_name, reading.personal_anchor
        ),
    }
}

/// 导出零 CDN、双主题的「玄学历谱手账卡」(`creator_shop/ORACLE_JOURNAL.html`)，100% 公开安全（隐藏私密生辰与收入）
pub fn export_oracle_journal_html(
    profile: &MetaphysicsProfile,
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建历谱手账目录失败: {e}"))?;

    let meta_tags = cosmos::social_meta_head_tags(
        &format!("万道玄学历谱手账 · {}", reading.ganzhi.solar_term_name),
        "按个人五行、周易卦象与奇门时辰沉淀的专属灵感历谱手账",
    );

    let insight_html = if let Some(ins) = analyze_oracle_patterns(&profile.history) {
        format!(
            "<div class=\"insight\"><strong>✨ 个人灵感规律反推（共 {} 盘 · {} 盘应验）</strong><p>{}</p><div class=\"pills\"><span class=\"pill\">高频吉门：{}</span><span class=\"pill\">高频卦象：{}</span><span class=\"pill\">黄金时辰：{}</span></div></div>",
            ins.total_entries,
            ins.resonated_count,
            html_escape(&ins.summary),
            html_escape(&ins.top_gate),
            html_escape(&ins.top_hexagram),
            html_escape(&ins.top_shichen),
        )
    } else {
        format!(
            "<div class=\"insight\"><strong>🌱 历谱初启 · 今日第一页</strong><p>今日{} · {} · {}，正适合轻松记下第一条让你会心一笑的灵光。</p></div>",
            html_escape(reading.ganzhi.solar_term_name),
            html_escape(&reading.ganzhi.day_ganzhi),
            html_escape(reading.iching.name),
        )
    };

    let mut rows_html = String::new();
    if profile.history.is_empty() {
        rows_html.push_str(&format!(
            "<div class=\"entry\"><div class=\"e-head\"><span class=\"e-date\">{} · {}</span><span class=\"e-tag\">今日实盘</span></div><div class=\"e-title\">{} × {}（补{}行）</div><div class=\"e-anchor\">锚点：{}</div></div>",
            html_escape(&reading.ganzhi.day_ganzhi),
            html_escape(reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时")),
            html_escape(reading.iching.name),
            html_escape(reading.qimen.gate_name),
            html_escape(reading.five_elements.lacking.name()),
            html_escape(&reading.personal_anchor),
        ));
    } else {
        for entry in profile.history.iter().take(30) {
            let star = if entry.resonated {
                "<span class=\"e-star\">✨ 已应验</span>"
            } else {
                "<span class=\"e-tag\">已收录</span>"
            };
            rows_html.push_str(&format!(
                "<div class=\"entry\"><div class=\"e-head\"><span class=\"e-date\">{} · {}</span>{}</div><div class=\"e-title\">{} × {}（补{}行）</div><div class=\"e-anchor\">锚点：{}</div></div>",
                html_escape(&entry.day_ganzhi),
                html_escape(&entry.shichen_short),
                star,
                html_escape(&entry.hexagram_name),
                html_escape(&entry.gate_name),
                html_escape(&entry.lacking_element),
                html_escape(&entry.anchor),
            ));
        }
    }

    let copy_summary = format!(
        "【万道玄学历谱手账】{} · 共记录 {} 盘（今日：{} × {}）",
        reading.ganzhi.solar_term_name,
        profile.history.len().max(1),
        reading.iching.name,
        reading.qimen.gate_name
    );

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>万道玄学历谱手账 · {term}</title>
{meta_tags}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e16; color:#f3ede0; padding:24px; line-height:1.7; transition:background 0.2s,color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .wrap {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); }}
  body.paper h1 {{ color:#8c5e14; }}
  body.paper .entry, body.paper .insight {{ background:rgba(140,94,20,0.06); border-color:rgba(140,94,20,0.22); }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .wrap {{ max-width:780px; margin:16px auto; background:radial-gradient(circle at top right,#211b2d,#121622 68%); border:1.5px solid rgba(226,184,87,0.5); border-radius:22px; padding:28px; box-shadow:0 24px 60px rgba(0,0,0,0.55); }}
  h1 {{ margin:6px 0 4px; font-size:26px; color:#f7df9c; }}
  .sub {{ margin:0 0 14px; font-size:13px; color:#9adbc2; }}
  .actions {{ display:flex; gap:10px; flex-wrap:wrap; margin-bottom:16px; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .insight {{ padding:14px 16px; border-radius:14px; background:rgba(52,211,153,0.09); border:1px solid rgba(52,211,153,0.3); margin-bottom:16px; font-size:13.5px; }}
  .insight p {{ margin:6px 0; }}
  .pills {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:6px; }}
  .pill {{ padding:3px 10px; border-radius:999px; background:rgba(226,184,87,0.16); border:1px solid rgba(226,184,87,0.35); font-size:12px; }}
  .timeline {{ display:grid; gap:10px; }}
  .entry {{ padding:12px 14px; border-radius:12px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.09); }}
  .e-head {{ display:flex; justify-content:space-between; align-items:center; font-size:12px; opacity:0.85; }}
  .e-title {{ font-size:15px; font-weight:700; color:#f2cf7e; margin:4px 0 2px; }}
  body.paper .e-title {{ color:#8c5e14; }}
  .e-anchor {{ font-size:12.5px; opacity:0.9; }}
  .e-star {{ color:#34d399; font-weight:700; }}
  .e-tag {{ opacity:0.75; }}
  .foot {{ margin-top:20px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="wrap">
    <h1>📓 万道玄学历谱手账</h1>
    <p class="sub">时令：{term} · {day_gz} · 个人灵感与应验规律沉淀（不含私密生辰与财务数据）</p>
    <div class="actions">
      <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
      <a class="btn" href="ORACLE_CARD.html">☯ 查看今日万象签</a>
      <button class="btn" onclick="copyJournalSummary()">📋 复制手账摘要</button>
      <button class="btn" onclick="toggleJournalTheme()">🌓 墨夜 / 宣纸护眼模式</button>
    </div>
    {insight_html}
    <div class="timeline">
      {rows_html}
    </div>
    <div class="foot">零压力、重灵感与趣味 · 由万道纪元天机历谱自动生成</div>
  </div>
<script>
const JOURNAL_COPY = "{copy_js}";
function copyJournalSummary() {{
  if (navigator.clipboard) {{
    navigator.clipboard.writeText(JOURNAL_COPY).then(() => alert('历谱手账摘要已复制！'));
  }}
}}
function toggleJournalTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        term = html_escape(reading.ganzhi.solar_term_name),
        meta_tags = meta_tags,
        day_gz = html_escape(&reading.ganzhi.day_ganzhi),
        insight_html = insight_html,
        rows_html = rows_html,
        copy_js = copy_summary.replace('\\', "\\\\").replace('"', "\\\""),
    );

    let out_path = out_dir.join("ORACLE_JOURNAL.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入玄学历谱手账失败: {e}"))?;
    Ok(out_path)
}

/// 导出「跨界双盘合参联名海报」(`creator_shop/SYNASTRY_CARD.html`)，方便直接发给道友约一次共创
pub fn export_synastry_card_html(
    syn: &SynastryResult,
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建联名海报目录失败: {e}"))?;

    let meta_tags = cosmos::social_meta_head_tags(
        &syn.spark_title,
        &format!("{}｜{}", syn.relation_label, syn.collab_idea),
    );
    let invite_copy = format!(
        "【万道双盘合参共创帖】{}（{}）\\n五行碰撞：{}行 × {}行 · 合卦：{}\\n化学反应：{}\\n一起玩个轻巧起手式：{}",
        syn.spark_title,
        syn.relation_label,
        syn.elem_a.name(),
        syn.elem_b.name(),
        syn.hexagram_name,
        syn.chemistry_reading,
        syn.collab_idea
    );

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title}</title>
{meta_tags}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e16; color:#f3ede0; padding:24px; line-height:1.7; transition:background 0.2s,color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .poster {{ background:linear-gradient(155deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); }}
  body.paper h1 {{ color:#8c5e14; }}
  body.paper .box {{ background:rgba(140,94,20,0.06); border-color:rgba(140,94,20,0.22); }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .poster {{ max-width:700px; margin:18px auto; background:radial-gradient(circle at top left,#281c3a,#121622 68%); border:1.5px solid rgba(196,155,255,0.52); border-radius:24px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.58); }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(196,155,255,0.16); color:#e2c6ff; border:1px solid rgba(196,155,255,0.4); font-size:12px; margin:0 6px 8px 0; }}
  body.paper .badge {{ color:#6d3fa0; background:rgba(139,92,246,0.12); }}
  h1 {{ margin:6px 0 10px; font-size:24px; color:#f7df9c; }}
  .actions {{ display:flex; gap:10px; flex-wrap:wrap; margin:14px 0; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .box {{ padding:16px; border-radius:14px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.1); margin-top:12px; font-size:14px; }}
  .collab {{ margin-top:14px; padding:16px; border-radius:14px; background:rgba(52,211,153,0.1); border:1px solid rgba(52,211,153,0.34); color:#a7f3d0; font-size:14px; }}
  body.paper .collab {{ color:#157a55; background:rgba(21,122,85,0.08); }}
  .foot {{ margin-top:20px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="poster">
    <div>
      <span class="badge">💌 万道双盘合参 · 联名灵感海报</span>
      <span class="badge">{term} · {day_gz}</span>
      <span class="badge">{relation}</span>
    </div>
    <h1>{title}</h1>
    <div class="actions">
      <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
      <button class="btn" onclick="copySynastryInvite()">📋 复制约共创邀请文案</button>
      <button class="btn" onclick="downloadSynastryPng()">🖼 保存联名分享图 (.png)</button>
      <button class="btn" onclick="toggleSynastryTheme()">🌓 墨夜 / 宣纸护眼模式</button>
    </div>
    <div class="box">
      <div><strong>☯ 五行合盘：</strong>{elem_a}行 × {elem_b}行 ｜ <strong>合卦：</strong>{hex_name}</div>
      <p style="margin:8px 0 0;">{chemistry}</p>
    </div>
    <div class="collab">
      <strong>✨ 零压力共创起手式</strong>
      <p style="margin:6px 0 0;">{collab}</p>
    </div>
    <div class="foot">由万道纪元跨界双盘合参推演生成 · 转发给同好一起玩出新花样</div>
  </div>
<script>
const SYNASTRY_COPY = "{invite_js}";
function copySynastryInvite() {{
  if (navigator.clipboard) {{
    navigator.clipboard.writeText(SYNASTRY_COPY).then(() => alert('双盘共创邀请文案已复制，快发给道友吧！'));
  }}
}}
function downloadSynastryPng() {{
  const c = document.createElement('canvas'); c.width = 1080; c.height = 1080;
  const ctx = c.getContext('2d'); const paper = document.body.classList.contains('paper');
  ctx.fillStyle = paper ? '#f6f1e4' : '#141122'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.strokeStyle = paper ? '#a87d2c' : '#c49bff'; ctx.lineWidth = 6; ctx.strokeRect(36, 36, 1008, 1008);
  ctx.fillStyle = paper ? '#6d3fa0' : '#e2c6ff'; ctx.font = 'bold 34px "Microsoft YaHei",sans-serif';
  ctx.fillText('💌 万道双盘合参 · 联名灵感海报', 84, 120);
  ctx.fillStyle = paper ? '#8c5e14' : '#f7df9c'; ctx.font = 'bold 46px "Microsoft YaHei",sans-serif';
  const wrap = (txt, y, lh) => {{ let l='', cy=y; for (const ch of String(txt||'')) {{ if (ctx.measureText(l+ch).width>900 && l) {{ ctx.fillText(l,84,cy); l=ch; cy+=lh; }} else l+=ch; }} if (l) {{ ctx.fillText(l,84,cy); cy+=lh; }} return cy; }};
  let y = wrap("{title}", 210, 62);
  ctx.fillStyle = paper ? '#157a55' : '#9adbc2'; ctx.font = '28px "Microsoft YaHei",sans-serif';
  y = wrap("{relation} ｜ {elem_a}行 × {elem_b}行 ｜ 合卦：{hex_name}", y + 20, 44);
  ctx.fillStyle = paper ? '#2b261d' : '#f3ede0'; ctx.font = '30px "Microsoft YaHei",sans-serif';
  y = wrap('化学反应：' + "{chemistry}", y + 36, 48);
  wrap('✨ 零压力共创起手式：' + "{collab}", y + 40, 48);
  ctx.fillStyle = paper ? '#8c5e14' : '#8b95a5'; ctx.font = '24px "Microsoft YaHei",sans-serif';
  ctx.fillText('由万道纪元离线直出 · 转发给同好约一次共创', 84, 986);
  const a = document.createElement('a'); a.download = 'SYNASTRY_CARD.png'; a.href = c.toDataURL('image/png'); a.click();
}}
function toggleSynastryTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        title = html_escape(&syn.spark_title),
        meta_tags = meta_tags,
        term = html_escape(reading.ganzhi.solar_term_name),
        day_gz = html_escape(&reading.ganzhi.day_ganzhi),
        relation = html_escape(&syn.relation_label),
        elem_a = html_escape(syn.elem_a.name()),
        elem_b = html_escape(syn.elem_b.name()),
        hex_name = html_escape(syn.hexagram_name),
        chemistry = html_escape(&syn.chemistry_reading),
        collab = html_escape(&syn.collab_idea),
        invite_js = invite_copy.replace('\\', "\\\\").replace('"', "\\\""),
    );

    let out_path = out_dir.join("SYNASTRY_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入双盘联名海报失败: {e}"))?;
    Ok(out_path)
}

/// 导出「本季山海灵感回顾页」(`creator_shop/SEASON_REVIEW.html`)，100% 公开安全（隐藏私密生辰与收入）
#[allow(clippy::too_many_arguments)]
pub fn export_season_review_html(
    snap: &ImmortalSnapshot,
    insp: &InspirationState,
    fun: &FunState,
    pet: &crate::pet::PetState,
    zen: &ZenFusionState,
    profile: &MetaphysicsProfile,
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建本季回顾目录失败: {e}"))?;

    let species = crate::pet::PetState::derive_species(snap);
    let pet_nudge = deduce_pet_oracle_nudge(species, &pet.pet_name, reading);
    let tea = deduce_seasonal_wuxing_tea(reading);

    let pattern_block = if let Some(ins) = analyze_oracle_patterns(&profile.history) {
        format!(
            "累计起盘 {} 次（{} 次应验）· 高频吉门「{}」· 高频卦象「{}」· 黄金时辰「{}」",
            ins.total_entries, ins.resonated_count, ins.top_gate, ins.top_hexagram, ins.top_shichen
        )
    } else {
        format!(
            "本季初启 · 今日实盘「{} × {}」，正适合把最顺手的小灵感慢慢养大",
            reading.iching.name, reading.qimen.gate_name
        )
    };

    let sparks_html = if insp.sparks.is_empty() {
        "<li>🌱 灵光匣虚位以待，随时随手记下让你开心的小念头。</li>".to_string()
    } else {
        insp.sparks
            .iter()
            .take(6)
            .map(|s| {
                format!(
                    "<li><strong>[{}]</strong> {}</li>",
                    html_escape(&s.tag),
                    html_escape(&s.text)
                )
            })
            .collect::<Vec<_>>()
            .join("\n        ")
    };

    let latest_tea_name = fun
        .refined_pills
        .last()
        .map(|p| p.name.as_str())
        .unwrap_or(tea.name.as_str());

    let meta_tags = cosmos::social_meta_head_tags(
        &format!("本季山海灵感回顾 · {}", reading.ganzhi.solar_term_name),
        &pattern_block,
    );
    let copy_text = format!(
        "【本季山海灵感回顾 · {}】累计收录 {} 条灵光、{} 分钟深度心流、{} 次茶饮养身，灵宠「{}」羁绊 {} 点！{}",
        reading.ganzhi.solar_term_name,
        insp.sparks.len(),
        zen.total_flow_minutes,
        fun.refined_pills.len(),
        pet.pet_name,
        pet.bond_xp,
        pattern_block
    );

    let html = format!(
        r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>本季山海灵感回顾 · {term}</title>
{meta_tags}
<style>
  body {{ margin:0; font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#0b0e16; color:#f3ede0; padding:24px; line-height:1.75; transition:background 0.2s,color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .wrap {{ background:linear-gradient(160deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); }}
  body.paper h1, body.paper h2 {{ color:#8c5e14; }}
  body.paper .card, body.paper .kpi {{ background:rgba(140,94,20,0.06); border-color:rgba(140,94,20,0.22); }}
  body.paper .btn {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .wrap {{ max-width:820px; margin:16px auto; background:radial-gradient(circle at top right,#231d33,#121622 68%); border:1.5px solid rgba(226,184,87,0.52); border-radius:24px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.55); }}
  h1 {{ margin:6px 0 6px; font-size:28px; color:#f7df9c; }}
  .sub {{ margin:0 0 14px; font-size:13.5px; color:#9adbc2; }}
  .actions {{ display:flex; gap:10px; flex-wrap:wrap; margin-bottom:18px; }}
  .btn {{ cursor:pointer; text-decoration:none; border:1px solid rgba(226,184,87,0.45); background:rgba(226,184,87,0.12); color:#f7df9c; padding:6px 14px; border-radius:999px; font-size:12.5px; font-weight:600; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:16px; }}
  .kpi {{ padding:14px; border-radius:14px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.1); text-align:center; }}
  .kpi b {{ display:block; font-size:24px; color:#f2cf7e; }}
  body.paper .kpi b {{ color:#8c5e14; }}
  .card {{ padding:16px 18px; border-radius:14px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.09); margin-top:14px; }}
  .card h2 {{ margin:0 0 8px; font-size:16px; color:#f2cf7e; }}
  ul {{ margin:0; padding-left:20px; }}
  li {{ margin:4px 0; font-size:13.5px; }}
  .foot {{ margin-top:20px; text-align:center; font-size:12px; color:#8b95a5; }}
</style>
</head>
<body>
  <div class="wrap">
    <h1>🌸 本季山海灵感回顾</h1>
    <p class="sub">时令：{term} · {day_gz} · 温柔复盘你的灵感、茶饮、心流与陪伴（不含私密生辰与收入）</p>
    <div class="actions">
      <a class="btn" href="PORTAL.html">← 返回个人数字门户</a>
      <a class="btn" href="ORACLE_JOURNAL.html">📓 查看玄学历谱手账</a>
      <button class="btn" onclick="copySeasonReview()">📋 复制本季回顾文案</button>
      <button class="btn" onclick="toggleSeasonTheme()">🌓 墨夜 / 宣纸护眼模式</button>
    </div>
    <div class="kpis">
      <div class="kpi"><b>{spark_cnt}</b><span>⚡ 收录灵光</span></div>
      <div class="kpi"><b>{flow_mins} 分</b><span>⏱ 深度心流</span></div>
      <div class="kpi"><b>{tea_cnt} 炉</b><span>🍵 药食养身</span></div>
      <div class="kpi"><b>{bond_xp}</b><span>🐾 {pet_name} 羁绊</span></div>
    </div>
    <div class="card">
      <h2>☯ 命盘与应验共振</h2>
      <p style="margin:0;font-size:13.5px;">{pattern_block}</p>
    </div>
    <div class="card">
      <h2>⚡ 本季精选灵光</h2>
      <ul>
        {sparks_html}
      </ul>
    </div>
    <div class="card">
      <h2>🍵 时令茶饮 × 🐾 灵宠悄悄话</h2>
      <p style="margin:0 0 6px;font-size:13.5px;"><strong>本季推荐茶饮：</strong>{latest_tea}</p>
      <p style="margin:0;font-size:13.5px;">{pet_whisper}</p>
    </div>
    <div class="foot">零压力、重灵感与趣味 · 由万道纪元本季灵感回顾自动生成</div>
  </div>
<script>
const SEASON_COPY = "{copy_js}";
function copySeasonReview() {{
  if (navigator.clipboard) {{
    navigator.clipboard.writeText(SEASON_COPY).then(() => alert('本季灵感回顾文案已复制！'));
  }}
}}
function toggleSeasonTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>
"#,
        term = html_escape(reading.ganzhi.solar_term_name),
        meta_tags = meta_tags,
        day_gz = html_escape(&reading.ganzhi.day_ganzhi),
        spark_cnt = insp.sparks.len(),
        flow_mins = zen.total_flow_minutes,
        tea_cnt = fun.refined_pills.len(),
        bond_xp = pet.bond_xp,
        pet_name = html_escape(&pet.pet_name),
        pattern_block = html_escape(&pattern_block),
        sparks_html = sparks_html,
        latest_tea = html_escape(latest_tea_name),
        pet_whisper = html_escape(&pet_nudge.whisper),
        copy_js = copy_text.replace('\\', "\\\\").replace('"', "\\\""),
    );

    let out_path = out_dir.join("SEASON_REVIEW.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入本季灵感回顾页失败: {e}"))?;
    Ok(out_path)
}

/// 按五行主题对灵光条目自动归类（木·创意 / 火·表达 / 土·落地 / 金·提炼 / 水·洞察）
pub fn classify_spark_wuxing(text: &str, tag: &str) -> WuXing {
    let combined = format!("{text} {tag}");
    if combined.contains("创意")
        || combined.contains("点子")
        || combined.contains("脑洞")
        || combined.contains("设计")
        || combined.contains("新")
        || combined.contains("玩法")
    {
        return WuXing::Wood;
    }
    if combined.contains("文案")
        || combined.contains("表达")
        || combined.contains("故事")
        || combined.contains("视频")
        || combined.contains("小红书")
        || combined.contains("吐槽")
        || combined.contains("段子")
        || combined.contains("分享")
    {
        return WuXing::Fire;
    }
    if combined.contains("落地")
        || combined.contains("成品")
        || combined.contains("作品")
        || combined.contains("小店")
        || combined.contains("变现")
        || combined.contains("生财")
        || combined.contains("清单")
        || combined.contains("食")
        || combined.contains("丹")
    {
        return WuXing::Earth;
    }
    if combined.contains("工具")
        || combined.contains("代码")
        || combined.contains("Rust")
        || combined.contains("框架")
        || combined.contains("模板")
        || combined.contains("结构")
        || combined.contains("效率")
    {
        return WuXing::Metal;
    }
    if combined.contains("茶")
        || combined.contains("散步")
        || combined.contains("旅")
        || combined.contains("玄学")
        || combined.contains("卦")
        || combined.contains("观")
        || combined.contains("心流")
    {
        return WuXing::Water;
    }
    match (stable_hash(&combined) as usize) % 5 {
        0 => WuXing::Wood,
        1 => WuXing::Fire,
        2 => WuXing::Earth,
        3 => WuXing::Metal,
        _ => WuXing::Water,
    }
}

/// 跨五行拼旧灵光：优先挑选两条不同五行的真实旧灵光进行双盘碰撞
pub fn deduce_wuxing_spark_puzzle(
    sparks: &[crate::inspiration::SparkNote],
    reading: &MetaphysicsReading,
    step: usize,
) -> Option<(String, String, String)> {
    if sparks.len() < 2 {
        return None;
    }
    let idx_a = (step + reading.ganzhi.shichen_index) % sparks.len();
    let elem_a = classify_spark_wuxing(&sparks[idx_a].text, &sparks[idx_a].tag);
    let idx_b = (1..sparks.len())
        .map(|off| (idx_a + off) % sparks.len())
        .find(|&j| classify_spark_wuxing(&sparks[j].text, &sparks[j].tag) != elem_a)
        .unwrap_or((idx_a + 1) % sparks.len());
    let a_text = sparks[idx_a].text.trim().to_string();
    let b_text = sparks[idx_b].text.trim().to_string();
    let syn = deduce_synastry_fusion(&a_text, &b_text, reading);
    let summary = format!(
        "【跨五行拼图 · {}×{}】{} — {}",
        elem_a.name(),
        classify_spark_wuxing(&b_text, &sparks[idx_b].tag).name(),
        syn.relation_label,
        syn.collab_idea
    );
    Some((a_text, b_text, summary))
}

#[derive(Debug, Clone)]
pub struct OutingOracleHint {
    pub direction: String,
    pub spot_vibe: String,
    pub micro_quest: String,
}

/// 山海历练茶馆 · 今日出游散步吉方推演（奇门落宫 × 待补五行）
pub fn deduce_outing_oracle(reading: &MetaphysicsReading) -> OutingOracleHint {
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let (spot_vibe, quest) = match reading.five_elements.lacking {
        WuXing::Wood => (
            "绿意公园 / 独立书店 / 植物花市",
            "顺着路边随便拍 1 张让你眼前一亮的树影或书页，回来就是绝佳配图",
        ),
        WuXing::Fire => (
            "烟火气小巷 / 精品咖啡馆 / 夕阳天台",
            "挑一家没去过的小店点一杯热饮，听一句邻桌趣事记进灵光匣",
        ),
        WuXing::Earth => (
            "老街市集 / 烘焙面包房 / 社区安静角落",
            "买一样温热踏实的小点心慢慢走回家，把脑海里飘着的念头定下 1 个标题",
        ),
        WuXing::Metal => (
            "美术馆 / 极简文具杂货铺 / 临街高楼观景处",
            "观察 1 个让你觉得“设计真巧妙”的小物件，借它的结构灵感优化你的作品",
        ),
        WuXing::Water => (
            "河畔湖边 / 安静茶馆 / 雨后小路",
            "沿着水边慢走 10 分钟不刷手机，让一个卡住的问题自己浮出答案",
        ),
    };
    OutingOracleHint {
        direction: format!("{}（{}）", reading.qimen.palace_direction, gate_short),
        spot_vibe: format!("补{}行推荐去处：{}", reading.five_elements.lacking.name(), spot_vibe),
        micro_quest: format!("🎈 轻松微任务：{}", quest),
    }
}

/// 供历练攻略茶馆快速调用的实时出游吉方推演
pub fn deduce_quick_outing_oracle(market: &MarketState) -> OutingOracleHint {
    let snap = ImmortalSnapshot::default();
    let insp = InspirationState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(&snap, &insp, market, &fun, &zen, &profile);
    deduce_outing_oracle(&reading)
}

#[derive(Debug, Clone)]
pub struct LaunchWindowHint {
    pub window_label: String,
    pub gate_badge: String,
    pub hook_opener: String,
}

/// 造物坊 · 今日十二时辰黄金发布窗口推演（精选 2 个高契合吉时 + 对应开篇钩子句）
pub fn deduce_launch_windows(reading: &MetaphysicsReading) -> [LaunchWindowHint; 2] {
    let slots = build_daily_shichen_rhythm(reading);
    let mut ranked: Vec<usize> = (0..slots.len()).collect();
    ranked.sort_by(|&a, &b| {
        let sa = slots[a].gate_name.contains("开门") as u8 * 3
            + slots[a].gate_name.contains("景门") as u8 * 3
            + slots[a].gate_name.contains("生门") as u8 * 2
            + slots[a].is_current as u8;
        let sb = slots[b].gate_name.contains("开门") as u8 * 3
            + slots[b].gate_name.contains("景门") as u8 * 3
            + slots[b].gate_name.contains("生门") as u8 * 2
            + slots[b].is_current as u8;
        sb.cmp(&sa).then_with(|| a.cmp(&b))
    });
    let pick = |idx: usize| -> LaunchWindowHint {
        let s = &slots[idx];
        let gate_short = s.gate_name.split('·').next().unwrap_or(s.gate_name).trim();
        LaunchWindowHint {
            window_label: s.label.to_string(),
            gate_badge: gate_short.to_string(),
            hook_opener: format!(
                "刚在{}·{}把「{}」打磨出了一个特别顺手的小版本，分享 3 个最省心的实操细节：",
                s.short_name, gate_short, reading.personal_anchor
            ),
        }
    };
    [pick(ranked[0]), pick(ranked[1])]
}

pub fn deduce_quick_launch_windows(market: &MarketState) -> [LaunchWindowHint; 2] {
    let snap = ImmortalSnapshot::default();
    let insp = InspirationState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(&snap, &insp, market, &fun, &zen, &profile);
    deduce_launch_windows(&reading)
}

/// 寻缘阁 · 道友卡片今日五行合参速配一句
pub fn deduce_companion_match_snippet(
    comp_name: &str,
    comp_root: &str,
    snap: &ImmortalSnapshot,
) -> (String, String) {
    let insp = InspirationState::load();
    let market = MarketState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(snap, &insp, &market, &fun, &zen, &profile);
    let subject_b = format!("{}（{}）", comp_name.trim(), comp_root.trim());
    let syn = deduce_synastry_fusion(&reading.personal_anchor, &subject_b, &reading);
    (
        format!(
            "☯ {}×{} · {}",
            syn.elem_a.name(),
            syn.elem_b.name(),
            syn.relation_label
        ),
        syn.collab_idea,
    )
}

/// 藏经阁 · 今日应卦旧藏唤醒
#[derive(Debug, Clone)]
pub struct VaultOraclePick {
    pub item_title: String,
    pub element_badge: String,
    pub why_today: String,
    pub rewrite_spark: String,
}

pub fn deduce_vault_oracle_pick(
    reading: &MetaphysicsReading,
    market: &MarketState,
) -> Option<VaultOraclePick> {
    if market.vault.is_empty() {
        return None;
    }
    let lacking = reading.five_elements.lacking;
    let kw: &[&str] = match lacking {
        WuXing::Wood => &["灵感", "创意", "书", "笔记", "学习", "教程", "Book"],
        WuXing::Fire => &["文案", "视频", "表达", "小红书", "分享", "脚本", "写作"],
        WuXing::Earth => &["复盘", "模板", "清单", "体系", "归档", "手册", "Doc"],
        WuXing::Metal => &["代码", "工具", "产品", "效率", "变现", "脚本", "Code"],
        WuXing::Water => &["治愈", "思考", "冥想", "旅行", "音乐", "慢", "Treasure"],
    };
    let day_seed = reading.ganzhi.day_ganzhi.bytes().map(|b| b as usize).sum::<usize>();
    let best = market
        .vault
        .iter()
        .enumerate()
        .max_by_key(|(idx, item)| {
            let blob = format!(
                "{} {} {} {}",
                item.title,
                item.summary,
                item.tags,
                item.category.label()
            );
            let hit = kw.iter().filter(|k| blob.contains(**k)).count() * 10;
            let anchor_hit = if !reading.personal_anchor.is_empty()
                && blob.contains(reading.personal_anchor.as_str())
            {
                8
            } else {
                0
            };
            let tie = (idx + day_seed) % 7;
            hit + anchor_hit + tie
        })
        .map(|(_, item)| item)?;
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let angle = match lacking {
        WuXing::Wood => "挑其中 1 个好点子，花 5 分钟改写成一条轻快的新灵感",
        WuXing::Fire => "提炼 3 条最实用的干货，顺手发成一条不费力的图文微分享",
        WuXing::Earth => "给它补上 3 行实操步骤清单，沉淀成随时能复用的小模板",
        WuXing::Metal => "把里面最核心的方法封装成一个 9.9 元轻量清单或小工具",
        WuXing::Water => "泡杯茶翻看 3 分钟，写下 1 句你现在看它时的新感悟",
    };
    Some(VaultOraclePick {
        item_title: best.title.clone(),
        element_badge: format!("{} · 补{}", hex_short, lacking.name()),
        why_today: format!(
            "今日【{}】宜补「{}」，重翻旧藏《{}》最易借旧生新：{}。",
            hex_short,
            lacking.name(),
            best.title,
            angle
        ),
        rewrite_spark: format!(
            "【应卦旧藏·{}】重翻《{}》，结合今日「{}」：{}。",
            hex_short, best.title, reading.personal_anchor, angle
        ),
    })
}

pub fn deduce_quick_vault_oracle_pick(market: &MarketState) -> Option<VaultOraclePick> {
    if market.vault.is_empty() {
        return None;
    }
    let snap = ImmortalSnapshot::default();
    let insp = InspirationState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(&snap, &insp, market, &fun, &zen, &profile);
    deduce_vault_oracle_pick(&reading, market)
}

/// 闭关专注 · 五行吐纳开场与收功灵感签
#[derive(Debug, Clone)]
pub struct BreathRitualHint {
    pub element_idx: usize,
    pub note_label: &'static str,
    pub ambient_scene: crate::audio::AmbientScene,
    pub breath_cue: String,
    pub closing_stamp: String,
    pub spark_draft: String,
}

pub fn deduce_breath_ritual(reading: &MetaphysicsReading, minutes: u32) -> BreathRitualHint {
    let lacking = reading.five_elements.lacking;
    let element_idx = match lacking {
        WuXing::Wood => 0,
        WuXing::Fire => 1,
        WuXing::Earth => 2,
        WuXing::Metal => 3,
        WuXing::Water => 4,
    };
    let note_label = crate::audio::wuxing_note_label(element_idx);
    let ambient_scene = recommended_ambient(lacking);
    let cue = match lacking {
        WuXing::Wood => "吸气 4 秒舒展肩背 · 呼气 4 秒放空杂念（3 轮即刻生发木气灵感）",
        WuXing::Fire => "轻吸 3 秒提振心神 · 舒缓呼气 5 秒（3 轮点燃表达欲，落笔不卡壳）",
        WuXing::Earth => "腹式慢吸 4 秒 · 沉稳呼气 6 秒（3 轮稳住节奏，最适合收尾整理）",
        WuXing::Metal => "鼻吸 4 秒聚焦一点 · 干脆呼气 4 秒（3 轮切掉干扰，利落出活）",
        WuXing::Water => "深吸 4 秒 · 绵长细呼 6 秒（3 轮静水生慧，越放松点子越顺）",
    };
    let shichen_short = reading
        .ganzhi
        .shichen_name
        .split(' ')
        .next()
        .unwrap_or("此时");
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let mins = minutes.max(1);
    BreathRitualHint {
        element_idx,
        note_label,
        ambient_scene,
        breath_cue: format!("补{} · {}：{}", lacking.name(), note_label, cue),
        closing_stamp: format!(
            "🎴 {}·{}·{} ｜ 刚完成 {} 分钟零压力心流，趁余温把「{}」记成 1 条小灵感吧！",
            shichen_short, gate_short, hex_short, mins, reading.personal_anchor
        ),
        spark_draft: format!(
            "【收功灵感签·{}·{}】{}分钟心流余温：围绕「{}」记下一个刚才冒出来的顺手细节。",
            shichen_short, gate_short, mins, reading.personal_anchor
        ),
    }
}

/// 个人宇宙 · 导出今日天机轻量 JSON 灵气源（严格不含隐私金额与本地路径）
pub fn export_oracle_feed_json(
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建发布目录失败: {e}"))?;
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let term = cosmos::current_solar_term();
    let payload = serde_json::json!({
        "schema": "muse-oracle-feed-v1",
        "day_ganzhi": reading.ganzhi.day_ganzhi,
        "shichen": reading.ganzhi.shichen_name,
        "solar_term": term.name,
        "hexagram": hex_short,
        "qimen_gate": gate_short,
        "lacking_element": reading.five_elements.lacking.name(),
        "personal_anchor": reading.personal_anchor,
        "inspiration_title": reading.deduced_inspiration_title,
        "micro_ritual": reading.fun_micro_ritual,
    });
    let out_path = out_dir.join("oracle_feed.json");
    let text = serde_json::to_string_pretty(&payload)
        .map_err(|e| format!("序列化 oracle_feed.json 失败: {e}"))?;
    std::fs::write(&out_path, text).map_err(|e| format!("写入 oracle_feed.json 失败: {e}"))?;
    Ok(out_path)
}

/// 一键生成可粘贴到个人博客 / Notion / Obsidian 的「今日一签」嵌入片段
pub fn build_oracle_embed_snippet(reading: &MetaphysicsReading) -> String {
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let term = cosmos::current_solar_term();
    format!(
        "<!-- Muse 今日一签 · 可直接粘贴至个人博客 / Notion Embed / Obsidian -->\n<div style=\"padding:14px 18px;border-radius:12px;background:#161922;border:1px solid #d4af37;color:#f5ebd6;font-family:system-ui,sans-serif;max-width:460px;\">\n  <div style=\"font-size:12px;color:#d4af37;\">☯ {gz} · {term} · {hex} · {gate}（补{elem}）</div>\n  <div style=\"margin-top:6px;font-size:14px;line-height:1.6;\">✨ {spark}</div>\n</div>",
        gz = reading.ganzhi.day_ganzhi,
        term = term.name,
        hex = hex_short,
        gate = gate_short,
        elem = reading.five_elements.lacking.name(),
        spark = reading.deduced_inspiration_title.replace('<', "&lt;").replace('>', "&gt;"),
    )
}

/// 灵光匣 · 五行主题微刊草稿一键合成（SPARK_DIGEST.md）
pub fn build_wuxing_spark_digest_md(
    insp: &InspirationState,
    reading: &MetaphysicsReading,
) -> String {
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let mut md = format!(
        "# ✨ 五行灵感微刊 · {} × {}\n\n> ☯ **{} · {}**｜本卦【{}】｜今日锚点：{}｜补「{}」\n>\n> {}\n\n",
        term.name,
        hex_short,
        reading.ganzhi.day_ganzhi,
        reading.ganzhi.shichen_name,
        reading.iching.name,
        reading.personal_anchor,
        reading.five_elements.lacking.name(),
        reading.deduced_inspiration_title
    );

    let buckets = [
        (WuXing::Wood, "🌿 木 · 创意生发与新点子"),
        (WuXing::Fire, "🔥 火 · 表达分享与作品显化"),
        (WuXing::Earth, "⛰ 土 · 体系沉淀与实操清单"),
        (WuXing::Metal, "⚔ 金 · 工具提炼与打磨变现"),
        (WuXing::Water, "💧 水 · 洞察思考与治愈松弛"),
    ];
    let mut total_listed = 0usize;
    for (wx, heading) in buckets {
        let items: Vec<_> = insp
            .sparks
            .iter()
            .filter(|s| classify_spark_wuxing(&s.text, &s.tag) == wx)
            .take(6)
            .collect();
        if !items.is_empty() {
            md.push_str(&format!("## {}\n\n", heading));
            for s in items {
                md.push_str(&format!("- **[{}]** {}\n", s.tag, s.text));
                total_listed += 1;
            }
            md.push('\n');
        }
    }
    if total_listed == 0 {
        md.push_str("## 🌱 本期灵光起手式\n\n- 灵光匣刚开篇，先把今天冒出来的第一个念头记下来吧！\n\n");
    }
    if !insp.fused_ideas.is_empty() {
        md.push_str("## 🔮 近期融合创意精选\n\n");
        for idea in insp.fused_ideas.iter().take(4) {
            md.push_str(&format!(
                "- **{}**：{} × {}（{}）\n",
                idea.title, idea.ingredient_a, idea.ingredient_b, idea.twist_card
            ));
        }
        md.push('\n');
    }
    md.push_str(&format!(
        "## 💬 留给读者的一个小问题\n\n如果这周你也围绕「{}」做一个 5 分钟就能开动的小尝试，你最想先从哪一步开始？欢迎在评论区聊聊。\n",
        reading.personal_anchor
    ));
    md
}

pub fn export_wuxing_spark_digest_md(
    insp: &InspirationState,
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<(PathBuf, String), String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建微刊目录失败: {e}"))?;
    let md = build_wuxing_spark_digest_md(insp, reading);
    let path = out_dir.join("SPARK_DIGEST.md");
    std::fs::write(&path, &md).map_err(|e| format!("写入 SPARK_DIGEST.md 失败: {e}"))?;
    Ok((path, md))
}

/// 万象玄学盘 · 今日命盘东方色卡与排版灵感
#[derive(Debug, Clone)]
pub struct OracleColorPalette {
    pub theme_name: &'static str,
    pub colors: [(&'static str, &'static str, [u8; 3]); 3],
    pub typography_hint: &'static str,
    pub css_vars: String,
}

pub fn deduce_oracle_color_palette(reading: &MetaphysicsReading) -> OracleColorPalette {
    let (theme_name, colors, typography_hint) = match reading.five_elements.lacking {
        WuXing::Wood => (
            "青岚竹韵（补木生发）",
            [
                ("竹青", "#3D8B6D", [61, 139, 109]),
                ("素宣", "#F4EFE6", [244, 239, 230]),
                ("松烟", "#1E2A26", [30, 42, 38]),
            ],
            "大标题用宋体/楷体留白 35%+，正文配轻盈无衬线，清爽通透。",
        ),
        WuXing::Fire => (
            "朱砂暖阳（补火显化）",
            [
                ("朱磦", "#D95D39", [217, 93, 57]),
                ("琥珀", "#E8B04B", [232, 176, 75]),
                ("黛墨", "#1C181C", [28, 24, 28]),
            ],
            "封面强对比大字报风格，关键词用琥珀金高亮，一眼抓人。",
        ),
        WuXing::Earth => (
            "赭石温瓷（补土沉稳）",
            [
                ("赭陶", "#B67E52", [182, 126, 82]),
                ("米缣", "#F6EFE2", [246, 239, 226]),
                ("栗壳", "#35281F", [53, 40, 31]),
            ],
            "卡片式网格 + 清晰编号清单，温润耐看、极适合教程与复盘长文。",
        ),
        WuXing::Metal => (
            "月白鎏金（补金利落）",
            [
                ("鎏金", "#D4AF37", [212, 175, 55]),
                ("月白", "#DCE6F2", [220, 230, 242]),
                ("玄铁", "#141820", [20, 24, 32]),
            ],
            "极简细线边框 + 等宽数字标号，高级克制，适合工具与产品发布页。",
        ),
        WuXing::Water => (
            "沧浪靛蓝（补水静慧）",
            [
                ("天青", "#4A90B8", [74, 144, 184]),
                ("霜白", "#EDF3F7", [237, 243, 247]),
                ("深靛", "#131C2B", [19, 28, 43]),
            ],
            "宽行距（1.75x）+ 轻柔呼吸留白，适合深度随笔与治愈系长图文。",
        ),
    };
    let css_vars = format!(
        "/* Muse 今日命盘色卡：{} */\n:root {{\n  --muse-primary: {}; /* {} */\n  --muse-surface: {}; /* {} */\n  --muse-ink: {}; /* {} */\n}}",
        theme_name,
        colors[0].1,
        colors[0].0,
        colors[1].1,
        colors[1].0,
        colors[2].1,
        colors[2].0,
    );
    OracleColorPalette {
        theme_name,
        colors,
        typography_hint,
        css_vars,
    }
}

/// 首页总览 · 今日三件不费力小事（1-5分钟，零惩罚纯正向）
pub fn deduce_daily_three_easy_wins(
    reading: &MetaphysicsReading,
    vault_count: usize,
    spark_count: usize,
) -> [String; 3] {
    let elem = reading.five_elements.lacking.name();
    let w1 = format!(
        "1分钟补{}：伸个懒腰深呼吸 3 次，顺手喝口温水",
        elem
    );
    let w2 = if vault_count > 0 {
        format!("3分钟温故：去藏经阁翻看今日应卦旧藏，记 1 句新感悟")
    } else {
        format!("3分钟开篇：把「{}」拆成 1 句最想先试的小点子", reading.personal_anchor)
    };
    let w3 = if spark_count > 0 {
        "5分钟微产出：把灵光匣里最顺眼的一条火花发出去或合成微刊".to_string()
    } else {
        format!("5分钟留痕：在灵光匣记下今天最有趣的一瞬（{}）", reading.ganzhi.day_ganzhi)
    };
    [w1, w2, w3]
}

/// 灵宠伴侣 · 今日命盘小剧场（性格化趣味小故事 + 轻松反问）
#[derive(Debug, Clone)]
pub struct PetMiniTheater {
    pub scene_line: String,
    pub question_prompt: String,
    pub spark_text: String,
}

pub fn deduce_pet_mini_theater(
    species: PetSpecies,
    pet_name: &str,
    reading: &MetaphysicsReading,
) -> PetMiniTheater {
    let name = if pet_name.trim().is_empty() {
        match species {
            PetSpecies::InkFox => "墨狐",
            PetSpecies::AzureCrane => "青鹤",
            PetSpecies::JadeTortoise => "玄龟",
            PetSpecies::BaiZe => "白泽",
        }
    } else {
        pet_name.trim()
    };
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let elem = reading.five_elements.lacking.name();
    let (scene_line, question_prompt) = match species {
        PetSpecies::InkFox => (
            format!(
                "🦊 {} 踩着墨迹跳上案头，用尾巴卷起一张「{}」签纸，歪头把「{}」推到你手边。",
                name, hex_short, reading.personal_anchor
            ),
            format!("「如果把『{}』写成一条 30 秒就能看懂的反转小故事，开头第一句你会怎么逗笑读者？」", reading.personal_anchor),
        ),
        PetSpecies::AzureCrane => (
            format!(
                "🦢 {} 衔来一枝带露青松，轻拍羽翼替你拂去杂念，正应今日补「{}」之清气。",
                name, elem
            ),
            format!("「今天只做一件最轻盈的事：围绕『{}』，哪一个小步骤让你一想到就觉得很舒展？」", reading.personal_anchor),
        ),
        PetSpecies::JadeTortoise => (
            format!(
                "🐢 {} 慢悠悠趴在暖茶盏旁，龟甲隐隐映出「{}」卦纹，稳稳替你守住节奏。",
                name, hex_short
            ),
            format!("「不用追求完美，给『{}』先搭一个 3 行最简骨架，哪 3 行最关键？」", reading.personal_anchor),
        ),
        PetSpecies::BaiZe => (
            format!(
                "🦌 {} 眸光流转，翻开云端古卷，为你点亮今日「{} · 补{}」的隐藏切口。",
                name, hex_short, elem
            ),
            format!("「把『{}』和一个你最近喜欢的日常爱好跨界混搭，会撞出什么好玩的新点子？」", reading.personal_anchor),
        ),
    };
    let spark_text = format!(
        "【灵宠小剧场·{}】{} {}",
        name, scene_line, question_prompt
    );
    PetMiniTheater {
        scene_line,
        question_prompt,
        spark_text,
    }
}

/// 万象玄学盘 · 导出可离线下载 PNG 的东方色卡灵感海报 (PALETTE_CARD.html)
pub fn export_oracle_palette_card_html(
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建海报目录失败: {e}"))?;
    let palette = deduce_oracle_color_palette(reading);
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let c0 = palette.colors[0];
    let c1 = palette.colors[1];
    let c2 = palette.colors[2];
    let meta = cosmos::social_meta_head_tags(
        &format!("今日东方色卡 · {}", palette.theme_name),
        &format!(
            "{} · {} · {}｜{}",
            reading.ganzhi.day_ganzhi, term.name, hex_short, palette.typography_hint
        ),
    );
    let html = format!(
        r#"<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>🎨 今日东方色卡 · {theme}</title>
{meta}
<style>
  :root {{ --c0:{h0}; --c1:{h1}; --c2:{h2}; }}
  body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; background:#0f1218; color:#f5ebd6; font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; padding:24px; }}
  .card {{ max-width:580px; width:100%; background:#171c26; border:1px solid var(--c0); border-radius:20px; padding:28px; box-shadow:0 20px 50px rgba(0,0,0,.45); }}
  .badge {{ display:inline-block; font-size:12px; padding:4px 10px; border-radius:99px; background:rgba(212,175,55,.15); color:#e8c56b; border:1px solid rgba(212,175,55,.35); }}
  h1 {{ margin:14px 0 6px; font-size:24px; letter-spacing:.5px; }}
  .sub {{ color:#a9b4c7; font-size:13px; margin:0 0 20px; line-height:1.6; }}
  .swatches {{ display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin-bottom:20px; }}
  .sw {{ border-radius:14px; overflow:hidden; background:#10141c; border:1px solid rgba(255,255,255,.08); }}
  .sw-box {{ height:108px; }}
  .sw-meta {{ padding:10px 12px; font-size:13px; display:flex; justify-content:space-between; }}
  .tip {{ background:#11151e; border-left:3px solid var(--c0); padding:12px 14px; border-radius:8px; font-size:13px; color:#d8dfeb; line-height:1.65; margin-bottom:18px; }}
  .actions {{ display:flex; flex-wrap:wrap; gap:10px; }}
  button, a.btn {{ cursor:pointer; border:none; border-radius:10px; padding:10px 16px; font-size:13px; font-weight:600; text-decoration:none; }}
  .primary {{ background:var(--c0); color:#111; }}
  .ghost {{ background:#232a38; color:#f5ebd6; }}
</style>
</head>
<body>
<div class="card">
  <span class="badge">☯ {gz} · {term} · {hex} · 补{elem}</span>
  <h1>🎨 {theme}</h1>
  <p class="sub">个人锚点：{anchor} ｜ 本卡由你的真实状态与五行节气确定性推演生成</p>
  <div class="swatches">
    <div class="sw"><div class="sw-box" style="background:{h0};"></div><div class="sw-meta"><strong>{n0}</strong><span>{h0}</span></div></div>
    <div class="sw"><div class="sw-box" style="background:{h1};"></div><div class="sw-meta"><strong>{n1}</strong><span>{h1}</span></div></div>
    <div class="sw"><div class="sw-box" style="background:{h2};"></div><div class="sw-meta"><strong>{n2}</strong><span>{h2}</span></div></div>
  </div>
  <div class="tip"><strong>排版与封面建议：</strong>{tip}</div>
  <div class="actions">
    <button class="primary" onclick="downloadPalettePng()">📥 下载高清色卡海报 (PNG)</button>
    <button class="ghost" onclick="copyCss()">📋 复制 CSS 变量</button>
    <a class="btn ghost" href="./PORTAL.html">🌌 返回个人门户</a>
  </div>
</div>
<script>
const CSS_VARS = {css_json};
function copyCss() {{
  navigator.clipboard && navigator.clipboard.writeText(CSS_VARS);
  alert('已复制今日东方色卡 CSS 变量！');
}}
function downloadPalettePng() {{
  const c = document.createElement('canvas'); c.width = 1080; c.height = 1350;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#12161f'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.strokeStyle = '{h0}'; ctx.lineWidth = 6; ctx.strokeRect(44, 44, c.width - 88, c.height - 88);
  ctx.fillStyle = '#e8c56b'; ctx.font = 'bold 30px sans-serif';
  ctx.fillText('☯ {gz} · {term} · {hex}', 90, 140);
  ctx.fillStyle = '#f5ebd6'; ctx.font = 'bold 54px sans-serif';
  ctx.fillText('{theme}', 90, 225);
  const sw = [['{n0}','{h0}'],['{n1}','{h1}'],['{n2}','{h2}']];
  sw.forEach((s, i) => {{
    const x = 90 + i * 310;
    ctx.fillStyle = s[1]; ctx.fillRect(x, 300, 275, 420);
    ctx.fillStyle = '#f5ebd6'; ctx.font = 'bold 32px sans-serif'; ctx.fillText(s[0], x, 775);
    ctx.fillStyle = '#a9b4c7'; ctx.font = '26px monospace'; ctx.fillText(s[1], x, 820);
  }});
  ctx.fillStyle = '#d8dfeb'; ctx.font = '28px sans-serif';
  ctx.fillText('锚点：{anchor_js}', 90, 940);
  ctx.fillStyle = '#a9b4c7'; ctx.font = '24px sans-serif';
  ctx.fillText('{tip_js}', 90, 1010, 900);
  const a = document.createElement('a'); a.download = 'MUSE_PALETTE_CARD.png'; a.href = c.toDataURL('image/png'); a.click();
}}
</script>
</body>
</html>"#,
        theme = palette.theme_name,
        meta = meta,
        gz = reading.ganzhi.day_ganzhi,
        term = term.name,
        hex = hex_short,
        elem = reading.five_elements.lacking.name(),
        anchor = reading
            .personal_anchor
            .replace('&', "&amp;")
            .replace('<', "&lt;")
            .replace('>', "&gt;"),
        anchor_js = reading.personal_anchor.replace('\'', ""),
        n0 = c0.0,
        h0 = c0.1,
        n1 = c1.0,
        h1 = c1.1,
        n2 = c2.0,
        h2 = c2.1,
        tip = palette.typography_hint,
        tip_js = palette.typography_hint.replace('\'', ""),
        css_json = serde_json::to_string(&palette.css_vars).unwrap_or_else(|_| "\"\"".into()),
    );
    let out_path = out_dir.join("PALETTE_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入 PALETTE_CARD.html 失败: {e}"))?;
    Ok(out_path)
}

/// 师尊传道 · 基于今日命盘与近期灵光的 3 枚零脑耗一键追问
pub fn deduce_mentor_oracle_prompts(
    reading: &MetaphysicsReading,
    insp: &InspirationState,
) -> [(&'static str, String); 3] {
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let recent: Vec<&str> = insp
        .sparks
        .iter()
        .take(3)
        .map(|s| s.text.as_str())
        .collect();
    let recent_blob = if recent.is_empty() {
        reading.personal_anchor.clone()
    } else {
        recent.join("；")
    };
    [
        (
            "✨ 拆 3 个轻爆款选题",
            format!(
                "请结合我今日命盘锚点「{}」与本卦「{}」，帮我拆出 3 个明天花 15 分钟就能发的小红书/即刻轻量选题，每个给 1 句吸睛开头。",
                reading.personal_anchor, hex_short
            ),
        ),
        (
            "☯ 今日卦象温柔破局",
            format!(
                "我今天本卦是「{}」、奇门「{}」、五行宜补「{}」，当下锚点是「{}」。请用温和、零说教的口吻给我一个 5 分钟就能动起来的破局小视角。",
                reading.iching.name,
                reading.qimen.gate_name,
                reading.five_elements.lacking.name(),
                reading.personal_anchor
            ),
        ),
        (
            "📝 最近火花串成短文大纲",
            format!(
                "把我最近的灵感碎片「{}」串联成一篇 300 字以内的轻松短文大纲（含标题、3 个小段要点和 1 句自然收尾）。",
                recent_blob
            ),
        ),
    ]
}

/// 药王灵厨 · 今日五行 3 分钟随手微补饮
#[derive(Debug, Clone)]
pub struct ThreeMinDrinkHint {
    pub drink_name: &'static str,
    pub prep_line: &'static str,
    pub mood_tip: String,
}

pub fn deduce_three_min_wuxing_drink(reading: &MetaphysicsReading) -> ThreeMinDrinkHint {
    let term = cosmos::current_solar_term();
    let (drink_name, prep_line) = match reading.five_elements.lacking {
        WuXing::Wood => ("青柠薄荷气泡水", "温水或气泡水 + 2 片青柠 + 几片薄荷叶，1 分钟提神舒肝"),
        WuXing::Fire => ("桂圆红枣暖心茶", "3 颗去核红枣 + 5 粒桂圆干热水冲泡 3 分钟，暖手又提气"),
        WuXing::Earth => ("陈皮蜂蜜温润饮", "1 小瓣陈皮热水焖 2 分钟，微温后加半勺蜂蜜，舒脾稳心"),
        WuXing::Metal => ("雪梨百合润喉露", "温水冲泡冻干雪梨/百合片，清润舒爽、写字思考更顺"),
        WuXing::Water => ("黑芝麻核桃温奶", "热牛奶或燕麦奶 + 1 勺现磨黑芝麻核桃粉，3 分钟沉静安神"),
    };
    ThreeMinDrinkHint {
        drink_name,
        prep_line,
        mood_tip: format!(
            "{}时令补「{}」：趁泡这杯「{}」的 3 分钟顺手放空一下，回来写「{}」会特别顺。",
            term.name,
            reading.five_elements.lacking.name(),
            drink_name,
            reading.personal_anchor
        ),
    }
}

/// 寻缘阁 · 今日同修群聊破冰签（1 句轻松话题 + 1 个 5 分钟微共创挑战）
#[derive(Debug, Clone)]
pub struct FellowshipIcebreaker {
    pub headline: String,
    pub copy_card: String,
}

pub fn deduce_fellowship_icebreaker(reading: &MetaphysicsReading) -> FellowshipIcebreaker {
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let elem = reading.five_elements.lacking.name();
    let (topic, dare) = match reading.five_elements.lacking {
        WuXing::Wood => (
            "最近哪一个意外的小点子，让你忍不住想立刻动手试试？",
            "5 分钟共创挑战：每人丢 1 个关键词，下一个人帮它配一句好玩的项目标题！",
        ),
        WuXing::Fire => (
            "如果今天只发一条不求完美的朋友圈/动态，你最想分享哪件小事？",
            "5 分钟共创挑战：互评彼此最近一条作品或文案，只夸 1 个最打动人的细节！",
        ),
        WuXing::Earth => (
            "你最近沉淀下来最顺手的一条小清单或工作流是什么？",
            "5 分钟共创挑战：每人晒 1 张桌面/笔记角落，交换一个最省心的小工具！",
        ),
        WuXing::Metal => (
            "最近有没有砍掉一件耗精力的小事，整个人瞬间清爽了？",
            "5 分钟共创挑战：把各自今天最想推进的一件事缩成 1 句话发在群里互相见证！",
        ),
        WuXing::Water => (
            "最近让你瞬间松弛下来的一首歌、一杯饮品或一段散步是什么？",
            "5 分钟共创挑战：各自分享 1 首今天循环的背景音，拼一张同修白噪音歌单！",
        ),
    };
    let headline = format!(
        "☯ {} · {} · {}（补{}）｜{}",
        reading.ganzhi.day_ganzhi, term.name, hex_short, elem, topic
    );
    let copy_card = format!(
        "🏯【同修今日破冰签 · {} · {}】\n☯ 今日卦象：{}（宜补{}）\n💬 今日轻松话题：{}\n✨ {}\n—— 来接龙吧，零压力随手聊一句就行～",
        reading.ganzhi.day_ganzhi, term.name, hex_short, elem, topic, dare
    );
    FellowshipIcebreaker {
        headline,
        copy_card,
    }
}

pub fn deduce_quick_fellowship_icebreaker(snap: &ImmortalSnapshot) -> FellowshipIcebreaker {
    let insp = InspirationState::load();
    let market = MarketState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(snap, &insp, &market, &fun, &zen, &profile);
    deduce_fellowship_icebreaker(&reading)
}

/// 万象玄学盘 · 月度高光一页纸 (MONTHLY_HIGHLIGHT.md)
pub fn build_monthly_highlight_md(
    profile: &MetaphysicsProfile,
    reading: &MetaphysicsReading,
    insp: &InspirationState,
    market: &MarketState,
    zen: &ZenFusionState,
) -> String {
    let term = cosmos::current_solar_term();
    let pattern_line = analyze_oracle_patterns(&profile.history)
        .map(|p| {
            format!(
                "- **玄学历谱应验**：已记录 {} 次起盘，应验星标 {} 次｜{}\n",
                p.total_entries, p.resonated_count, p.summary
            )
        })
        .unwrap_or_else(|| {
            "- **玄学历谱应验**：本月刚开启记录，继续顺手点亮应验星标，系统会自动总结你的黄金创作时辰。\n"
                .to_string()
        });
    let mut md = format!(
        "# 📅 月度山海高光一页纸 · {}\n\n> ☯ 结卷天时：**{} · {}**｜当前锚点：{}\n\n## 🌟 本月真实积累\n\n{}- **灵光匣**：累计沉淀 {} 条火花、{} 个融合创意\n- **零压力心流**：完成 {} 次心流冲刺，累计 {} 分钟\n- **藏经阁**：归档 {} 件个人资料/典籍\n\n",
        term.name,
        reading.ganzhi.day_ganzhi,
        reading.iching.name,
        reading.personal_anchor,
        pattern_line,
        insp.sparks.len(),
        insp.fused_ideas.len(),
        zen.flow_sprints_completed,
        zen.total_flow_minutes,
        market.vault.len(),
    );
    if !insp.sparks.is_empty() {
        md.push_str("## ✨ 近期高光灵光摘录\n\n");
        for s in insp.sparks.iter().take(5) {
            md.push_str(&format!("- **[{}]** {}\n", s.tag, s.text));
        }
        md.push('\n');
    }
    md.push_str(&format!(
        "## 🌱 下个月的一句轻期许\n\n不内耗、不赶路，继续围绕「{}」顺手做让自己开心又有启发的小事。\n",
        reading.personal_anchor
    ));
    md
}

pub fn export_monthly_highlight_md(
    profile: &MetaphysicsProfile,
    reading: &MetaphysicsReading,
    insp: &InspirationState,
    market: &MarketState,
    zen: &ZenFusionState,
    base_dir: &std::path::Path,
) -> Result<(PathBuf, String), String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建月度高光目录失败: {e}"))?;
    let md = build_monthly_highlight_md(profile, reading, insp, market, zen);
    let path = out_dir.join("MONTHLY_HIGHLIGHT.md");
    std::fs::write(&path, &md).map_err(|e| format!("写入 MONTHLY_HIGHLIGHT.md 失败: {e}"))?;
    Ok((path, md))
}

/// 历练攻略茶馆 · 导出可离线下载 PNG 的「今日灵感散步卡 (WALK_CARD.html)」
pub fn export_walk_card_html(
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建散步卡目录失败: {e}"))?;
    let outing = deduce_outing_oracle(reading);
    let drink = deduce_three_min_wuxing_drink(reading);
    let pal = deduce_oracle_color_palette(reading);
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let accent = pal.colors[0].1;
    let meta = cosmos::social_meta_head_tags(
        &format!("今日灵感散步卡 · {}", outing.direction),
        &format!("{} · {}｜{}", term.name, hex_short, outing.spot_vibe),
    );
    let html = format!(
        r#"<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>🚶 今日灵感散步卡 · {dir}</title>
{meta}
<style>
  body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; background:#0f131a; color:#f5ebd6; font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; padding:24px; }}
  .card {{ max-width:560px; width:100%; background:#171c26; border:1px solid {accent}; border-radius:20px; padding:26px; box-shadow:0 20px 50px rgba(0,0,0,.45); }}
  .badge {{ display:inline-block; font-size:12px; padding:4px 10px; border-radius:99px; background:rgba(212,175,55,.15); color:#e8c56b; border:1px solid rgba(212,175,55,.35); }}
  h1 {{ margin:14px 0 6px; font-size:23px; }}
  .sub {{ color:#a9b4c7; font-size:13px; margin:0 0 16px; line-height:1.6; }}
  .box {{ background:#11151e; border-left:3px solid {accent}; padding:12px 14px; border-radius:8px; margin-bottom:12px; font-size:13.5px; line-height:1.65; }}
  .actions {{ display:flex; flex-wrap:wrap; gap:10px; margin-top:16px; }}
  button, a.btn {{ cursor:pointer; border:none; border-radius:10px; padding:10px 16px; font-size:13px; font-weight:600; text-decoration:none; }}
  .primary {{ background:{accent}; color:#111; }}
  .ghost {{ background:#232a38; color:#f5ebd6; }}
</style>
</head>
<body>
<div class="card">
  <span class="badge">🧭 {gz} · {term} · {hex} · 补{elem}</span>
  <h1>🚶 今日灵感散步卡 · {dir}</h1>
  <p class="sub">{vibe}</p>
  <div class="box"><strong>① 20 分钟漫步微任务：</strong><br/>{quest}</div>
  <div class="box"><strong>② 顺路随手拍与记录：</strong><br/>拍下 1 处最接近「{cname} {accent}」的光影或街角细节，回来写进灵光匣。</div>
  <div class="box"><strong>③ 顺路微补饮推荐：</strong><br/>🥤 {drink_name} — {drink_prep}</div>
  <div class="actions">
    <button class="primary" onclick="downloadWalkPng()">📥 下载散步卡 (PNG)</button>
    <a class="btn ghost" href="./PORTAL.html">🌌 返回个人门户</a>
  </div>
</div>
<script>
function downloadWalkPng() {{
  const c = document.createElement('canvas'); c.width = 1080; c.height = 1350;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#11151e'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.strokeStyle = '{accent}'; ctx.lineWidth = 6; ctx.strokeRect(44, 44, c.width - 88, c.height - 88);
  ctx.fillStyle = '#e8c56b'; ctx.font = 'bold 30px sans-serif';
  ctx.fillText('🧭 {gz} · {term} · {hex}', 90, 140);
  ctx.fillStyle = '#f5ebd6'; ctx.font = 'bold 52px sans-serif';
  ctx.fillText('今日灵感散步卡 · {dir_js}', 90, 225);
  ctx.fillStyle = '#a9b4c7'; ctx.font = '28px sans-serif';
  ctx.fillText('{vibe_js}', 90, 300, 900);
  ctx.fillStyle = '#f5ebd6'; ctx.font = 'bold 32px sans-serif';
  ctx.fillText('① 漫步微任务', 90, 420);
  ctx.fillStyle = '#d8dfeb'; ctx.font = '26px sans-serif';
  ctx.fillText('{quest_js}', 90, 475, 900);
  ctx.fillStyle = '#f5ebd6'; ctx.font = 'bold 32px sans-serif';
  ctx.fillText('② 今日微补饮：🥤 {drink_js}', 90, 620);
  ctx.fillStyle = '#a9b4c7'; ctx.font = '25px sans-serif';
  ctx.fillText('{prep_js}', 90, 675, 900);
  const a = document.createElement('a'); a.download = 'MUSE_WALK_CARD.png'; a.href = c.toDataURL('image/png'); a.click();
}}
</script>
</body>
</html>"#,
        dir = outing.direction,
        dir_js = outing.direction.replace('\'', ""),
        meta = meta,
        accent = accent,
        gz = reading.ganzhi.day_ganzhi,
        term = term.name,
        hex = hex_short,
        elem = reading.five_elements.lacking.name(),
        vibe = outing.spot_vibe,
        vibe_js = outing.spot_vibe.replace('\'', ""),
        quest = outing.micro_quest,
        quest_js = outing.micro_quest.replace('\'', ""),
        cname = pal.colors[0].0,
        drink_name = drink.drink_name,
        drink_js = drink.drink_name.replace('\'', ""),
        drink_prep = drink.prep_line,
        prep_js = drink.prep_line.replace('\'', ""),
    );
    let out_path = out_dir.join("WALK_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入 WALK_CARD.html 失败: {e}"))?;
    Ok(out_path)
}

pub fn export_quick_walk_card_html(
    market: &MarketState,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let snap = ImmortalSnapshot::default();
    let insp = InspirationState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(&snap, &insp, market, &fun, &zen, &profile);
    export_walk_card_html(&reading, base_dir)
}

/// 造物坊 · 今日命盘赠品彩蛋与暖心定价建议
#[derive(Debug, Clone)]
pub struct CreatorBonusHint {
    pub price_nudge: &'static str,
    pub bonus_title: &'static str,
    pub buyer_note: String,
}

pub fn deduce_creator_bonus_hint(reading: &MetaphysicsReading) -> CreatorBonusHint {
    let (price_nudge, bonus_title, bonus_desc) = match reading.five_elements.lacking {
        WuXing::Wood => (
            "轻尝鲜尾数 ¥9.9 / ¥19.9",
            "附赠「3 分钟上手灵感清单」",
            "附 1 页零门槛起步清单，让买家打开 3 分钟就能用出第一份成就感",
        ),
        WuXing::Fire => (
            "暖心分享价 ¥19.9 / ¥39.9",
            "附赠「3 套可直接照抄的发布标题卡」",
            "加送 3 句顺手开篇钩子，买家拿回去立刻能发朋友圈/小红书",
        ),
        WuXing::Earth => (
            "稳妥合集价 ¥29.9 / ¥49.9",
            "附赠「避坑复盘速查表」",
            "附 1 份最容易踩坑的 5 条提醒，帮同路人直接省下试错时间",
        ),
        WuXing::Metal => (
            "利落效率价 ¥19.9 / ¥29.9",
            "附赠「今日东方色卡 CSS 小样」",
            "顺手附送一组高级耐看的配色参数，提升作品第一眼质感",
        ),
        WuXing::Water => (
            "治愈随喜价 ¥9.9 / ¥18.8",
            "附赠「创作者手写暖心尾记」",
            "在文末留一段真诚不油腻的创作幕后小故事，最容易收获回头客",
        ),
    };
    CreatorBonusHint {
        price_nudge,
        bonus_title,
        buyer_note: format!(
            "🎁 彩蛋福利：{bonus_title} — 围绕「{}」，{bonus_desc}。（参考{}）",
            reading.personal_anchor, price_nudge
        ),
    }
}

pub fn deduce_quick_creator_bonus_hint(market: &MarketState) -> CreatorBonusHint {
    let snap = ImmortalSnapshot::default();
    let insp = InspirationState::load();
    let fun = FunState::load();
    let zen = ZenFusionState::load();
    let profile = MetaphysicsProfile::load();
    let reading = deduce_personal_reading(&snap, &insp, market, &fun, &zen, &profile);
    deduce_creator_bonus_hint(&reading)
}

/// 万象玄学盘 · 今日个人主页/微信/GitHub 签名（3 种气质）
pub fn deduce_bio_signatures(reading: &MetaphysicsReading) -> [(&'static str, String); 3] {
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let elem = reading.five_elements.lacking.name();
    let pal = deduce_oracle_color_palette(reading);
    [
        (
            "国风雅致",
            format!(
                "{}·{}｜以{}色养{}气，慢火细琢「{}」。",
                term.name, hex_short, pal.colors[0].0, elem, reading.personal_anchor
            ),
        ),
        (
            "松弛极简",
            format!(
                "零内耗日更中 · 今日关键词：{}（{} · 补{}）",
                reading.personal_anchor, hex_short, elem
            ),
        ),
        (
            "创作者名片",
            format!(
                "正在打磨「{}」｜{} · 用东方节气与小工具记录真实灵感 ✨",
                reading.personal_anchor, term.name
            ),
        ),
    ]
}

/// 山海意境工坊 · 离线历练明信片一键转朋友圈/即刻分享短文案
pub fn format_postcard_share_copy(postcard: &str, reading: &MetaphysicsReading) -> String {
    let term = cosmos::current_solar_term();
    let pal = deduce_oracle_color_palette(reading);
    format!(
        "📮【山海采风明信片 · {} · {}】\n🎨 今日意境色：{}（{}）\n{}\n\n#山海灵感 #零内耗日常",
        reading.ganzhi.day_ganzhi, term.name, pal.colors[0].0, pal.colors[0].1, postcard
    )
}

/// 宗门大殿 · 今日宗门晨钟箴言与招贤短帖
#[derive(Debug, Clone)]
pub struct SectMorningBell {
    pub bell_line: String,
    pub recruit_post: String,
}

pub fn deduce_sect_morning_bell(
    sect_name: &str,
    sect_creed: &str,
    reading: &MetaphysicsReading,
) -> SectMorningBell {
    let sname = if sect_name.trim().is_empty() {
        "山海自修小宗"
    } else {
        sect_name.trim()
    };
    let creed = if sect_creed.trim().is_empty() {
        "以真实行动炼心证道，不虚妄、不内耗"
    } else {
        sect_creed.trim()
    };
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let elem = reading.five_elements.lacking.name();
    let bell_line = format!(
        "🔔【{} · {}晨钟】{} · {}（宜补{}）：「{}」，今日只求顺手精进一小步。",
        sname, term.name, reading.ganzhi.day_ganzhi, hex_short, elem, creed
    );
    let recruit_post = format!(
        "🏯【{} · {}同修招贤】\n☯ 今日天时：{} · {}\n🌿 宗门信条：{}\n✨ 正在围绕「{}」轻松日更，不卷不内耗，欢迎同频道友一起搭伴打卡！",
        sname, term.name, reading.ganzhi.day_ganzhi, hex_short, creed, reading.personal_anchor
    );
    SectMorningBell {
        bell_line,
        recruit_post,
    }
}

/// 目标与见证 · 今日零压力 5 分钟破冰微步
#[derive(Debug, Clone)]
pub struct GoalMicroStep {
    pub headline: String,
    pub spark_text: String,
}

pub fn deduce_goal_micro_step(goal_title: &str, reading: &MetaphysicsReading) -> GoalMicroStep {
    let target = if goal_title.trim().is_empty() {
        reading.personal_anchor.as_str()
    } else {
        goal_title.trim()
    };
    let gate_short = reading
        .qimen
        .gate_name
        .split('·')
        .next()
        .unwrap_or(reading.qimen.gate_name)
        .trim();
    let elem = reading.five_elements.lacking.name();
    let action = match reading.five_elements.lacking {
        WuXing::Wood => "随手写下 3 个不追求完美的粗略点子",
        WuXing::Fire => "发 1 条 50 字以内的进展小动态给自己留个见证",
        WuXing::Earth => "把下一步拆成 3 行极简勾选清单",
        WuXing::Metal => "挑其中最小的一个卡点，花 5 分钟直接修掉或删掉",
        WuXing::Water => "泡杯温水静心翻看 3 分钟相关旧笔记找灵感",
    };
    let headline = format!(
        "🌱 今日「{} · 补{}」5 分钟微步：围绕『{}』，{}。",
        gate_short, elem, target, action
    );
    let spark_text = format!("【目标5分钟微步·{}】{} -> {}", gate_short, target, action);
    GoalMicroStep {
        headline,
        spark_text,
    }
}

/// 万象玄学盘 · 导出 16:9 极简桌搭壁纸 / Notion 封面签 (DESK_CARD.html)
pub fn export_desk_card_html(
    reading: &MetaphysicsReading,
    base_dir: &std::path::Path,
) -> Result<PathBuf, String> {
    let out_dir = base_dir.join("creator_shop");
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建桌搭壁纸目录失败: {e}"))?;
    let pal = deduce_oracle_color_palette(reading);
    let bios = deduce_bio_signatures(reading);
    let term = cosmos::current_solar_term();
    let hex_short = reading
        .iching
        .name
        .split('·')
        .next()
        .unwrap_or(reading.iching.name)
        .trim();
    let h0 = pal.colors[0].1;
    let h1 = pal.colors[1].1;
    let h2 = pal.colors[2].1;
    let motto = &bios[0].1;
    let meta = cosmos::social_meta_head_tags(
        &format!("16:9 桌搭壁纸签 · {}", hex_short),
        motto,
    );
    let html = format!(
        r#"<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>🖥️ 今日 16:9 桌搭壁纸签 · {hex}</title>
{meta}
<style>
  body {{ margin:0; min-height:100vh; display:flex; flex-direction:column; align-items:center; justify-content:center; background:#0d1016; color:#f5ebd6; font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; padding:24px; gap:18px; }}
  .desk {{ width:min(960px,100%); aspect-ratio:16/9; background:radial-gradient(circle at 18% 22%, {h0}28, transparent 52%), #121620; border:1px solid {h0}; border-radius:20px; padding:42px 52px; box-sizing:border-box; display:flex; flex-direction:column; justify-content:space-between; box-shadow:0 24px 60px rgba(0,0,0,.5); }}
  .top {{ display:flex; justify-content:space-between; align-items:center; font-size:14px; color:#d8c492; letter-spacing:1px; }}
  .mid {{ display:flex; align-items:center; gap:36px; }}
  .sym {{ font-size:96px; line-height:1; color:{h0}; }}
  .title {{ font-size:34px; font-weight:700; margin:0 0 10px; }}
  .motto {{ font-size:16px; color:#b8c3d6; margin:0; line-height:1.7; }}
  .bar {{ display:flex; gap:10px; align-items:center; }}
  .dot {{ width:28px; height:10px; border-radius:99px; }}
  .actions {{ display:flex; gap:12px; flex-wrap:wrap; }}
  button, a.btn {{ cursor:pointer; border:none; border-radius:10px; padding:10px 18px; font-size:13px; font-weight:600; text-decoration:none; }}
  .primary {{ background:{h0}; color:#111; }}
  .ghost {{ background:#232a38; color:#f5ebd6; }}
</style>
</head>
<body>
<div class="desk">
  <div class="top"><span>☯ {gz} · {term} · {hex} · 补{elem}</span><span>MUSE IMMORTAL · 零内耗灵感桌面</span></div>
  <div class="mid">
    <div class="sym">{sym}</div>
    <div>
      <h1 class="title">{anchor}</h1>
      <p class="motto">{motto}</p>
    </div>
  </div>
  <div class="bar">
    <span class="dot" style="background:{h0};"></span>
    <span class="dot" style="background:{h1};"></span>
    <span class="dot" style="background:{h2};"></span>
    <span style="font-size:12px;color:#8f9bb0;margin-left:8px;">今日东方色卡 · {theme}</span>
  </div>
</div>
<div class="actions">
  <button class="primary" onclick="downloadDeskPng()">📥 下载 1920×1080 壁纸 (PNG)</button>
  <a class="btn ghost" href="./PORTAL.html">🌌 返回个人门户</a>
</div>
<script>
function downloadDeskPng() {{
  const c = document.createElement('canvas'); c.width = 1920; c.height = 1080;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#121620'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.strokeStyle = '{h0}'; ctx.lineWidth = 6; ctx.strokeRect(56, 56, c.width - 112, c.height - 112);
  ctx.fillStyle = '#d8c492'; ctx.font = 'bold 30px sans-serif';
  ctx.fillText('☯ {gz} · {term} · {hex} · 补{elem}', 120, 150);
  ctx.fillStyle = '{h0}'; ctx.font = '200px serif';
  ctx.fillText('{sym}', 120, 590);
  ctx.fillStyle = '#f5ebd6'; ctx.font = 'bold 68px sans-serif';
  ctx.fillText('{anchor_js}', 380, 500, 1380);
  ctx.fillStyle = '#b8c3d6'; ctx.font = '32px sans-serif';
  ctx.fillText('{motto_js}', 380, 585, 1380);
  ['{h0}','{h1}','{h2}'].forEach((col, i) => {{
    ctx.fillStyle = col; ctx.fillRect(120 + i * 96, 910, 76, 22);
  }});
  ctx.fillStyle = '#8f9bb0'; ctx.font = '24px sans-serif';
  ctx.fillText('今日东方色卡 · {theme}', 430, 930);
  const a = document.createElement('a'); a.download = 'MUSE_DESK_1920x1080.png'; a.href = c.toDataURL('image/png'); a.click();
}}
</script>
</body>
</html>"#,
        hex = hex_short,
        meta = meta,
        h0 = h0,
        h1 = h1,
        h2 = h2,
        gz = reading.ganzhi.day_ganzhi,
        term = term.name,
        elem = reading.five_elements.lacking.name(),
        sym = reading.iching.symbol,
        anchor = reading
            .personal_anchor
            .replace('&', "&amp;")
            .replace('<', "&lt;")
            .replace('>', "&gt;"),
        anchor_js = reading.personal_anchor.replace('\'', ""),
        motto = motto
            .replace('&', "&amp;")
            .replace('<', "&lt;")
            .replace('>', "&gt;"),
        motto_js = motto.replace('\'', ""),
        theme = pal.theme_name,
    );
    let out_path = out_dir.join("DESK_CARD.html");
    std::fs::write(&out_path, html).map_err(|e| format!("写入 DESK_CARD.html 失败: {e}"))?;
    Ok(out_path)
}

pub struct MetaphysicsTabOutcome {
    pub celebrate: bool,
    pub saved_spark: Option<String>,
    pub ask_llm_prompt: Option<String>,
    pub send_to_creator: Option<(String, String, String)>,
    pub set_ambient: Option<crate::audio::AmbientScene>,
    pub play_wuxing_chord: Option<usize>,
}

#[allow(clippy::too_many_arguments)]
pub fn render_metaphysics_tab(
    ui: &mut egui::Ui,
    meta_profile: &mut MetaphysicsProfile,
    snap: &ImmortalSnapshot,
    insp: &mut InspirationState,
    market: &MarketState,
    fellowship: &FellowshipState,
    fun: &FunState,
    zen: &ZenFusionState,
    status_banner: &mut String,
) -> MetaphysicsTabOutcome {
    let mut out = MetaphysicsTabOutcome {
        celebrate: false,
        saved_spark: None,
        ask_llm_prompt: None,
        send_to_creator: None,
        set_ambient: None,
        play_wuxing_chord: None,
    };

    let reading = deduce_personal_reading(snap, insp, market, fun, zen, meta_profile);

    // Top Header + Optional Personal Input Bar
    theme::xianxia_card(ui, VIOLET, |ui| {
        ui.horizontal_wrapped(|ui| {
            theme::draw_cinnabar_seal(ui, "易", 32.0);
            ui.vertical(|ui| {
                ui.label(theme::kai_text(
                    "万象玄学推演盘 · 以我为盘，合参取灵感",
                    20.0,
                    GOLD_BRIGHT,
                ));
                ui.label(
                    RichText::new(
                        "拒绝无意义随机抽卡：基于你的真实灵根、五维修为、藏经阁、灵光匣与当下节气干支时辰，合参五行生克、周易卦象、奇门八门、紫微主星与塔罗原型，为你推演专属灵感与趣味起手式。",
                    )
                    .size(11.5)
                    .color(TEXT_PARCHMENT),
                );
            });
        });
        ui.add_space(8.0);
        ui.horizontal_wrapped(|ui| {
            ui.label(RichText::new("生辰/星座印记(选填):").size(11.5).color(TEXT_MUTED));
            let b_resp = ui.add(
                egui::TextEdit::singleline(&mut meta_profile.birth_signature)
                    .desired_width(175.0)
                    .hint_text("如 1995-08-12 卯时 / 双子"),
            );
            ui.label(RichText::new("当下想琢磨的事(选填):").size(11.5).color(TEXT_MUTED));
            let f_resp = ui.add(
                egui::TextEdit::singleline(&mut meta_profile.focus_question)
                    .desired_width(235.0)
                    .hint_text("留空则自动读取你的最新灵光/藏经阁"),
            );
            if b_resp.changed() || f_resp.changed() {
                meta_profile.save();
            }
            if theme::gold_button(ui, "☯ 刷新推演印记").clicked() {
                meta_profile.readings_count += 1;
                meta_profile.save();
                *status_banner = format!(
                    "已结合你的实况与{}{}起盘：{} · {}",
                    reading.ganzhi.day_ganzhi,
                    reading.ganzhi.shichen_name,
                    reading.iching.name,
                    reading.qimen.gate_name
                );
                out.celebrate = true;
            }
        });
        ui.add_space(4.0);
        ui.horizontal_wrapped(|ui| {
            theme::pill(
                ui,
                &format!("推演锚点（{}）：{}", reading.anchor_source, reading.personal_anchor),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
            theme::pill(
                ui,
                &format!(
                    "{} · {} · {}",
                    reading.ganzhi.solar_term_name,
                    reading.ganzhi.day_ganzhi,
                    reading.ganzhi.shichen_name
                ),
                AZURE_SOFT,
                AZURE,
            );
        });
    });

    ui.add_space(10.0);

    // Five Elements Visual Energy Bar Card
    theme::xianxia_card(ui, GOLD, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(theme::kai_text("① 五行生克能量盘（取自你的真实状态）", 17.5, GOLD_BRIGHT));
            theme::pill(
                ui,
                &format!("最旺：{}", reading.five_elements.dominant.domain_label()),
                JADE_SOFT,
                JADE,
            );
            theme::pill(
                ui,
                &format!("宜润：{}", reading.five_elements.lacking.domain_label()),
                CRIMSON_SOFT,
                VIOLET,
            );
            theme::pill(
                ui,
                &format!("通关相生：借{}生{}", reading.five_elements.bridge.name(), reading.five_elements.lacking.name()),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
        });
        ui.add_space(6.0);
        let max_score = reading
            .five_elements
            .scores
            .iter()
            .copied()
            .max()
            .unwrap_or(1)
            .max(1) as f32;
        ui.columns(5, |cols| {
            for (i, elem) in WuXing::ALL.iter().enumerate() {
                let sc = reading.five_elements.scores[i];
                let pct = (sc as f32 / max_score).clamp(0.08, 1.0);
                cols[i].vertical(|ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(elem.domain_label()).size(11.5).color(elem.color()).strong());
                        ui.label(RichText::new(format!("{sc}")).size(11.0).color(TEXT_MUTED));
                    });
                    ui.add(
                        egui::ProgressBar::new(pct)
                            .fill(elem.color())
                            .desired_height(8.0),
                    );
                });
            }
        });
        ui.add_space(6.0);
        ui.label(
            RichText::new(&reading.five_elements.diagnosis)
                .size(12.0)
                .color(TEXT_PARCHMENT),
        );
        let rec_scene = recommended_ambient(reading.five_elements.lacking);
        ui.add_space(6.0);
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new(format!(
                    "🎵 补缺调候声景推荐：{}（滋养{}行）",
                    rec_scene.label(),
                    reading.five_elements.lacking.name()
                ))
                .size(11.5)
                .color(AZURE),
            );
            if ui.small_button("🎵 一键播放补缺调候声景").clicked() {
                out.set_ambient = Some(rec_scene);
                out.celebrate = true;
            }
            let chord_lbl = crate::audio::wuxing_note_label(reading.five_elements.lacking.index());
            if ui
                .small_button(format!("🎶 听今日五音和弦（{}）", chord_lbl))
                .clicked()
            {
                out.play_wuxing_chord = Some(reading.five_elements.lacking.index());
            }
        });
        ui.add_space(6.0);
        let palette = deduce_oracle_color_palette(&reading);
        egui::Frame::none()
            .fill(BG_CARD_ALT)
            .rounding(Rounding::same(8.0))
            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
            .inner_margin(egui::Margin::symmetric(10.0, 6.0))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("🎨 今日东方色卡 · {}", palette.theme_name))
                            .size(12.0)
                            .color(GOLD_BRIGHT)
                            .strong(),
                    );
                    for (cname, hex, [r, g, b]) in palette.colors {
                        let (rect, _) = ui.allocate_exact_size(Vec2::new(14.0, 14.0), egui::Sense::hover());
                        ui.painter().rect_filled(rect, Rounding::same(3.0), Color32::from_rgb(r, g, b));
                        ui.label(
                            RichText::new(format!("{} {}", cname, hex))
                                .size(11.0)
                                .color(TEXT_PARCHMENT),
                        );
                    }
                    if ui.small_button("🎨 复制 CSS 变量").clicked() {
                        ui.ctx().copy_text(palette.css_vars.clone());
                        *status_banner = format!(
                            "🎨 已复制今日东方色卡「{}」CSS 变量！",
                            palette.theme_name
                        );
                    }
                    if ui.small_button("🖼️ 导出色卡海报 (PALETTE_CARD.html)").clicked() {
                        let base = crate::creator::CreatorState::storage_dir();
                        match export_oracle_palette_card_html(&reading, &base) {
                            Ok(path) => {
                                cosmos::open_path_in_os(&path.display().to_string());
                                *status_banner = format!(
                                    "🖼️ 今日东方色卡海报已生成（可离线下载 PNG）：{}",
                                    path.display()
                                );
                                out.celebrate = true;
                            }
                            Err(e) => *status_banner = e,
                        }
                    }
                    if ui.small_button("🖥️ 16:9 桌搭壁纸 (DESK_CARD.html)").clicked() {
                        let base = crate::creator::CreatorState::storage_dir();
                        match export_desk_card_html(&reading, &base) {
                            Ok(path) => {
                                cosmos::open_path_in_os(&path.display().to_string());
                                *status_banner = format!(
                                    "🖥️ 16:9 桌搭壁纸签已生成（可下载 1920×1080 PNG）：{}",
                                    path.display()
                                );
                                out.celebrate = true;
                            }
                            Err(e) => *status_banner = e,
                        }
                    }
                });
                ui.label(
                    RichText::new(format!("排版建议：{}", palette.typography_hint))
                        .size(11.0)
                        .color(TEXT_MUTED),
                );
                ui.add_space(4.0);
                let bios = deduce_bio_signatures(&reading);
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("✒️ 今日个人签名：")
                            .size(11.3)
                            .color(JADE)
                            .strong(),
                    );
                    for (style_lbl, bio_text) in bios {
                        if ui
                            .small_button(format!("📋 {}", style_lbl))
                            .on_hover_text(&bio_text)
                            .clicked()
                        {
                            ui.ctx().copy_text(bio_text.clone());
                            *status_banner = format!("✒️ 已复制「{}」签名：{}", style_lbl, bio_text);
                        }
                    }
                });
            });
    });

    ui.add_space(10.0);

    // 2x2 Metaphysical Synthesis Grid (responsive 2 cols -> 1 col)
    crate::responsive_two_cols!(
        ui,
        840.0,
        |left| {
            // Left Column: I-Ching + QiMen
            theme::xianxia_card(left, JADE, |ui| {
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(reading.iching.symbol)
                        .size(28.0)
                        .color(GOLD_BRIGHT),
                );
                ui.vertical(|ui| {
                    ui.label(theme::kai_text(
                        &format!("② 周易本卦 · {}", reading.iching.name),
                        17.0,
                        JADE,
                    ));
                    ui.label(
                        RichText::new(format!(
                            "上{} · 下{} · 第 {} 爻动",
                            reading.iching.upper_trigram,
                            reading.iching.lower_trigram,
                            reading.iching.changing_line
                        ))
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                });
            });
            ui.add_space(6.0);
            ui.label(RichText::new(reading.iching.verdict).size(12.5).color(TEXT_MAIN));
            ui.add_space(4.0);
            ui.label(
                RichText::new(format!("✨ 破局灵感切口：{}", reading.iching.creative_angle))
                    .size(12.0)
                    .color(GOLD_BRIGHT),
            );
            ui.label(
                RichText::new(format!("🌀 变卦提示：{}", reading.iching.transformed_hint))
                    .size(11.5)
                    .color(TEXT_PARCHMENT),
            );
        });

        left.add_space(10.0);

        theme::xianxia_card(left, AZURE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(theme::kai_text(
                    &format!("③ 奇门遁甲 · {}", reading.qimen.gate_name),
                    17.0,
                    AZURE,
                ));
                theme::pill(ui, reading.qimen.palace_direction, AZURE_SOFT, AZURE);
            });
            ui.add_space(4.0);
            let (bazi_label, pillars, day_master_note) =
                compute_bazi_pillars(&meta_profile.birth_signature, &reading.ganzhi);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new(bazi_label).size(12.0).color(GOLD_BRIGHT).strong());
                for (col_lbl, gz) in &pillars {
                    theme::pill(ui, &format!("{col_lbl} {gz}"), GOLD_SOFT, GOLD_BRIGHT);
                }
            });
            ui.label(RichText::new(&day_master_note).size(11.5).color(TEXT_MUTED));
            ui.add_space(4.0);
            ui.label(
                RichText::new(format!("时辰气场：{}", reading.ganzhi.shichen_vibe))
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(4.0);
            ui.label(
                RichText::new(format!("此刻最顺手：{}", reading.qimen.best_for))
                    .size(12.5)
                    .color(TEXT_MAIN)
                    .strong(),
            );
            ui.label(
                RichText::new(format!("趣味锦囊：{}", reading.qimen.playful_tip))
                    .size(12.0)
                    .color(TEXT_PARCHMENT),
            );
            ui.add_space(6.0);
            let pillars_str = pillars
                .iter()
                .map(|(k, v)| format!("{k}{v}"))
                .collect::<Vec<_>>()
                .join(" · ");
            ui.horizontal_wrapped(|ui| {
                if theme::gold_button(ui, "奇门遁甲深度解盘").clicked() {
                    let focus = if meta_profile.focus_question.trim().is_empty() {
                        reading.deduced_inspiration_title.clone()
                    } else {
                        meta_profile.focus_question.trim().to_string()
                    };
                    out.ask_llm_prompt = Some(format!(
                        "请以奇门遁甲（阴盘/时家奇门视角）深度解盘：\n\
                        - 落宫与八门：{}（{}）\n\
                        - 四柱干支：{}\n\
                        - 时辰气场：{}\n\
                        - 五行能量：最旺{}，待补{}（借{}通关）\n\
                        - 所问之事：{}\n\
                        请结合奇门门宫生克、方位择时与当下所问，给出清晰可验证的局势象征推演与今天可落地的破局动作（明标为象征假说，不断吉凶宿命）。",
                        reading.qimen.gate_name,
                        reading.qimen.palace_direction,
                        pillars_str,
                        reading.ganzhi.shichen_vibe,
                        reading.five_elements.dominant.name(),
                        reading.five_elements.lacking.name(),
                        reading.five_elements.bridge.name(),
                        focus
                    ));
                }
                if ui.button("四柱八字节律解盘").clicked() {
                    let focus = if meta_profile.focus_question.trim().is_empty() {
                        "近期个人成长与事业节律".to_string()
                    } else {
                        meta_profile.focus_question.trim().to_string()
                    };
                    out.ask_llm_prompt = Some(format!(
                        "请以传统子平四柱八字与五行调候视角解盘（仅作自我观察的象征沙盘与假说，不断寿命财运吉凶）：\n\
                        - 四柱八字（{}）：{}\n\
                        - {}\n\
                        - 当前关注主题：{}\n\
                        请分析日主五行特质、四柱五行偏枯与调候思路，并给出 2 条结合现实生活可验证的节律建议。",
                        bazi_label, pillars_str, day_master_note, focus
                    ));
                }
            });
        });
        },
        |right| {
            // Right Column: ZiWei x Tarot + Synthesized Deduced Inspiration Action Card
            theme::xianxia_card(right, VIOLET, |ui| {
            ui.label(theme::kai_text("④ 紫微主星 × 塔罗原型（东西合参）", 17.0, VIOLET));
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                theme::pill(ui, reading.east_west.ziwei_star, GOLD_SOFT, GOLD_BRIGHT);
                theme::pill(ui, reading.east_west.tarot_arcana, CRIMSON_SOFT, VIOLET);
            });
            ui.add_space(6.0);
            ui.label(
                RichText::new(format!("🌟 紫微照见：{}", reading.east_west.ziwei_trait))
                    .size(12.0)
                    .color(TEXT_MAIN),
            );
            ui.label(
                RichText::new(format!("🃏 塔罗映心：{}", reading.east_west.tarot_mirror))
                    .size(12.0)
                    .color(TEXT_PARCHMENT),
            );
            ui.add_space(4.0);
            ui.label(
                RichText::new(&reading.east_west.synthesis_line)
                    .size(11.5)
                    .color(JADE),
            );
        });

        right.add_space(10.0);

        theme::xianxia_card(right, GOLD_BRIGHT, |ui| {
            ui.label(theme::kai_text("合参推演 · 专属灵感结论", 17.5, GOLD_BRIGHT));
            ui.add_space(4.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0_f32))
                .inner_margin(egui::Margin::same(10.0_f32))
                .show(ui, |ui| {
                    ui.label(
                        RichText::new(&reading.deduced_inspiration_title)
                            .size(13.5)
                            .color(GOLD_BRIGHT)
                            .strong(),
                    );
                    ui.add_space(4.0);
                    ui.label(
                        RichText::new(&reading.deduced_inspiration_body)
                            .size(12.0)
                            .color(TEXT_MAIN),
                    );
                    ui.add_space(6.0);
                    ui.label(
                        RichText::new(&reading.fun_micro_ritual)
                            .size(12.0)
                            .color(JADE),
                    );
                });
            ui.add_space(8.0);
            ui.horizontal_wrapped(|ui| {
                if theme::jade_button(ui, "⚡ 一键收入灵光匣").clicked() {
                    let spark_txt = format!(
                        "{} — {} | {}",
                        reading.deduced_inspiration_title,
                        reading.iching.creative_angle,
                        reading.qimen.playful_tip
                    );
                    let _ = insp.add_spark(&spark_txt, "万象玄学推演");
                    *status_banner = format!(
                        "已将专属推演灵感「{}」收入灵光匣！",
                        reading.deduced_inspiration_title
                    );
                    out.saved_spark = Some(spark_txt);
                    out.celebrate = true;
                }
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new("请师尊深度解盘")
                                .size(12.5)
                                .color(GOLD_BRIGHT),
                        )
                        .fill(GOLD_SOFT)
                        .stroke(Stroke::new(1.0_f32, GOLD))
                        .min_size(Vec2::new(140.0, 30.0)),
                    )
                    .clicked()
                {
                    out.ask_llm_prompt = Some(reading.mentor_deep_prompt.clone());
                }
                if ui.button("🌐 导出玄学签卡 (ORACLE_CARD.html)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match export_oracle_card_html(&reading, &base) {
                        Ok(path) => {
                            cosmos::open_path_in_os(&path.display().to_string());
                            *status_banner = format!(
                                "☯ 万象玄学灵感签卡已生成并在浏览器打开（门户将自动收录）：{}",
                                path.display()
                            );
                            out.celebrate = true;
                        }
                        Err(e) => *status_banner = e,
                    }
                }
                if ui.button("📜 记入天机历谱").clicked() {
                    meta_profile.record_reading(&reading);
                    *status_banner = format!(
                        "已将今日「{} × {}」记入天机历谱（共 {} 条）！",
                        reading.iching.name,
                        reading.qimen.gate_name,
                        meta_profile.history.len()
                    );
                    out.celebrate = true;
                }
                if ui.button("💎 送去造物坊成器").clicked() {
                    let body = format!(
                        "### 万象推演脉络\n- 真实锚点：{}\n- 卦象与奇门：{} × {}（{}）\n- 东西合参：{} × {}\n\n### 核心灵感切口\n{}\n\n### 3 步轻盈成品大纲\n1. 开场钩子：{}\n2. 核心干货：围绕「{}」写 3 条你最顺手的真实经验\n3. 趣味彩蛋：{}\n",
                        reading.personal_anchor,
                        reading.iching.name,
                        reading.qimen.gate_name,
                        reading.qimen.palace_direction,
                        reading.east_west.ziwei_star,
                        reading.east_west.tarot_arcana,
                        reading.iching.creative_angle,
                        reading.fun_micro_ritual,
                        reading.personal_anchor,
                        reading.qimen.playful_tip,
                    );
                    out.send_to_creator = Some((
                        reading.deduced_inspiration_title.clone(),
                        format!("{}｜{}", reading.iching.creative_angle, reading.qimen.best_for),
                        body,
                    ));
                    out.celebrate = true;
                }
            });
            ui.add_space(4.0);
            let social_copies = build_oracle_social_copies(&reading);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("📋 一键复制轻文案：").size(11.5).color(TEXT_MUTED));
                if ui.small_button("💬 朋友圈一句话").clicked() {
                    ui.ctx().copy_text(social_copies.wechat.clone());
                    *status_banner = "💬 朋友圈轻文案已复制到剪贴板！".to_string();
                }
                if ui.small_button("📕 小红书标题+正文").clicked() {
                    ui.ctx().copy_text(social_copies.xiaohongshu.clone());
                    *status_banner = "📕 小红书灵感签文案已复制到剪贴板！".to_string();
                }
                if ui.small_button("⚡ 即刻短动态").clicked() {
                    ui.ctx().copy_text(social_copies.jike.clone());
                    *status_banner = "⚡ 即刻短动态文案已复制到剪贴板！".to_string();
                }
            });
            });
        },
    );

    ui.add_space(10.0);

    // Card 5: Today's 12-Shichen Inspiration Rhythm Timeline
    let rhythm = build_daily_shichen_rhythm(&reading);
    let selected_idx = meta_profile
        .selected_shichen
        .unwrap_or(reading.ganzhi.shichen_index)
        .min(11);
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(theme::kai_text(
                "⑤ 今日十二时辰灵感节律图（点击任意时辰预览灵感窗）",
                17.5,
                AZURE,
            ));
            theme::pill(
                ui,
                &format!("当前：{}", reading.ganzhi.shichen_name),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
            theme::pill(ui, "★5=补缺黄金窗 · ★4=相生流畅窗", JADE_SOFT, JADE);
        });
        ui.add_space(6.0);
        ui.horizontal_wrapped(|ui| {
            for slot in &rhythm {
                let is_sel = slot.index == selected_idx;
                let stars = "★".repeat(slot.synergy as usize);
                let btn_label = if slot.is_current {
                    format!("●{}({}) {}", slot.short_name, slot.element.name(), stars)
                } else {
                    format!("{}({}) {}", slot.short_name, slot.element.name(), stars)
                };
                let fill = if is_sel {
                    GOLD_SOFT
                } else if slot.synergy >= 5 {
                    JADE_SOFT
                } else {
                    BG_CARD_ALT
                };
                let stroke_c = if is_sel {
                    GOLD_BRIGHT
                } else if slot.is_current {
                    AZURE
                } else {
                    BORDER_SUBTLE
                };
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new(btn_label)
                                .size(11.5)
                                .color(if is_sel { GOLD_BRIGHT } else { slot.element.color() }),
                        )
                        .fill(fill)
                        .stroke(Stroke::new(1.0_f32, stroke_c))
                        .rounding(Rounding::same(6.0)),
                    )
                    .clicked()
                {
                    meta_profile.selected_shichen = Some(slot.index);
                }
            }
        });
        if let Some(slot) = rhythm.get(selected_idx) {
            ui.add_space(6.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0_f32))
                .inner_margin(egui::Margin::same(9.0_f32))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!("⏱ {} · {}", slot.label, slot.gate_name))
                                .size(12.5)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        theme::pill(
                            ui,
                            &format!("顺手：{}", slot.best_for),
                            AZURE_SOFT,
                            AZURE,
                        );
                    });
                    ui.label(RichText::new(&slot.mini_prompt).size(12.0).color(TEXT_PARCHMENT));
                    ui.add_space(4.0);
                    if ui.small_button("⚡ 将此时辰灵感收入灵光匣").clicked() {
                        let _ = insp.add_spark(&slot.mini_prompt, "时辰节律灵感");
                        *status_banner = format!("已将「{}」灵感收入灵光匣！", slot.short_name);
                        out.celebrate = true;
                    }
                });
        }
    });

    ui.add_space(10.0);

    // Row: Oracle History Pattern Reverse-Deduction + Cross-Domain Synastry Fusion
    ui.columns(2, |cols| {
        // Left: 天机历谱 · 个人灵感规律反推
        theme::xianxia_card(&mut cols[0], GOLD, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(theme::kai_text("⑥ 天机历谱 · 灵感规律反推", 17.0, GOLD_BRIGHT));
                theme::pill(
                    ui,
                    &format!("已录 {} 条", meta_profile.history.len()),
                    GOLD_SOFT,
                    GOLD,
                );
                if ui.small_button("📓 导出历谱手账").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match export_oracle_journal_html(meta_profile, &reading, &base) {
                        Ok(path) => {
                            cosmos::open_path_in_os(&path.display().to_string());
                            *status_banner =
                                format!("📓 玄学历谱手账已导出并打开：{}", path.display());
                            out.celebrate = true;
                        }
                        Err(e) => *status_banner = e,
                    }
                }
                if ui.small_button("🌸 导出本季回顾").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    let pet_state = crate::pet::PetState::load();
                    match export_season_review_html(
                        snap,
                        insp,
                        fun,
                        &pet_state,
                        zen,
                        meta_profile,
                        &reading,
                        &base,
                    ) {
                        Ok(path) => {
                            cosmos::open_path_in_os(&path.display().to_string());
                            *status_banner =
                                format!("🌸 本季山海灵感回顾页已导出并打开：{}", path.display());
                            out.celebrate = true;
                        }
                        Err(e) => *status_banner = e,
                    }
                }
                if ui.small_button("📅 月度高光 (MD)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match export_monthly_highlight_md(
                        meta_profile,
                        &reading,
                        insp,
                        market,
                        zen,
                        &base,
                    ) {
                        Ok((path, md)) => {
                            ui.ctx().copy_text(md);
                            cosmos::open_path_in_os(&path.display().to_string());
                            *status_banner = format!(
                                "📅 月度高光一页纸已生成并复制 Markdown：{}",
                                path.display()
                            );
                            out.celebrate = true;
                        }
                        Err(e) => *status_banner = e,
                    }
                }
            });
            ui.add_space(4.0);
            if let Some(insight) = analyze_oracle_patterns(&meta_profile.history) {
                egui::Frame::none()
                    .fill(JADE_SOFT)
                    .stroke(Stroke::new(1.0_f32, JADE.gamma_multiply(0.5)))
                    .rounding(Rounding::same(8.0_f32))
                    .inner_margin(egui::Margin::same(8.0_f32))
                    .show(ui, |ui| {
                        ui.label(RichText::new(&insight.summary).size(12.0).color(TEXT_MAIN));
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(
                                ui,
                                &format!("已应验 {} / {} 条", insight.resonated_count, insight.total_entries),
                                JADE_SOFT,
                                JADE,
                            );
                            theme::pill(ui, &format!("高频吉门：{}", insight.top_gate), GOLD_SOFT, GOLD_BRIGHT);
                            theme::pill(ui, &format!("高频卦象：{}", insight.top_hexagram), AZURE_SOFT, AZURE);
                            theme::pill(ui, &format!("黄金时辰：{}", insight.top_shichen), CRIMSON_SOFT, VIOLET);
                        });
                    });
                ui.add_space(6.0);
                let mut toggle_id: Option<u64> = None;
                for entry in meta_profile.history.iter().take(6) {
                    ui.horizontal_wrapped(|ui| {
                        let star_btn = if entry.resonated {
                            "✨ 已应验启发"
                        } else {
                            "☆ 点亮启发"
                        };
                        if ui.small_button(star_btn).clicked() {
                            toggle_id = Some(entry.id);
                        }
                        ui.label(
                            RichText::new(format!(
                                "{} {} · {}×{} · 「{}」",
                                entry.day_ganzhi,
                                entry.shichen_short,
                                entry.hexagram_name,
                                entry.gate_name,
                                entry.anchor.chars().take(16).collect::<String>()
                            ))
                            .size(11.5)
                            .color(if entry.resonated { GOLD_BRIGHT } else { TEXT_PARCHMENT }),
                        );
                    });
                }
                if let Some(id) = toggle_id {
                    let now_on = meta_profile.toggle_resonated(id);
                    *status_banner = if now_on {
                        "✨ 已点亮该条应验启发，个人玄学规律模型已更新！".to_string()
                    } else {
                        "已取消点亮该条历谱记录。".to_string()
                    };
                    if now_on {
                        out.celebrate = true;
                    }
                }
            } else {
                ui.label(
                    RichText::new("点击上方「📜 记入天机历谱」，把今天觉得带感的推演存下来；回头点亮「✨ 应验启发」，系统会自动反推你最出活的卦象与时辰规律！")
                        .size(12.0)
                        .color(TEXT_MUTED),
                );
            }
        });

        // Right: 跨界双盘合参（素材合盘 / 道友合盘）
        theme::xianxia_card(&mut cols[1], VIOLET, |ui| {
            ui.label(theme::kai_text("⑦ 跨界双盘合参 · 素材 / 道友火花推演", 17.0, VIOLET));
            ui.label(
                RichText::new("选两样素材（或一位寻缘阁道友），用五行生克 + 合卦算出它们撞在一起最妙的化学反应：")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.label(RichText::new("主体 A:").size(11.5).color(GOLD));
                ui.add(
                    egui::TextEdit::singleline(&mut meta_profile.synastry_a)
                        .desired_width(220.0)
                        .hint_text("留空则取你当前锚点"),
                );
            });
            ui.horizontal(|ui| {
                ui.label(RichText::new("主体 B:").size(11.5).color(JADE));
                ui.add(
                    egui::TextEdit::singleline(&mut meta_profile.synastry_b)
                        .desired_width(220.0)
                        .hint_text("可填另一条灵感/藏经阁/道友"),
                );
            });
            // Quick-fill chips from real user Sparks, Vault items, and Fellowship companions
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("快捷填入B:").size(11.0).color(TEXT_MUTED));
                for item in market.vault.iter().take(2) {
                    let short: String = item.title.chars().take(10).collect();
                    if ui.small_button(format!("📚 {short}")).clicked() {
                        meta_profile.synastry_b = item.title.clone();
                    }
                }
                for sp in insp.sparks.iter().skip(1).take(2) {
                    let short: String = sp.text.chars().take(10).collect();
                    if ui.small_button(format!("⚡ {short}")).clicked() {
                        meta_profile.synastry_b = sp.text.clone();
                    }
                }
                for comp in fellowship.companions.iter().take(2) {
                    if ui.small_button(format!("🤝 {}", comp.card.nickname)).clicked() {
                        meta_profile.synastry_b = format!(
                            "道友{}（{}）",
                            comp.card.nickname, comp.card.spirit_root
                        );
                    }
                }
            });
            ui.add_space(6.0);
            let syn = deduce_synastry_fusion(
                &meta_profile.synastry_a,
                &meta_profile.synastry_b,
                &reading,
            );
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, VIOLET.gamma_multiply(0.5)))
                .rounding(Rounding::same(8.0_f32))
                .inner_margin(egui::Margin::same(9.0_f32))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(RichText::new(&syn.spark_title).size(12.5).color(GOLD_BRIGHT).strong());
                        theme::pill(ui, syn.relation_label, CRIMSON_SOFT, VIOLET);
                        theme::pill(
                            ui,
                            &format!("{}×{} · {}", syn.elem_a.name(), syn.elem_b.name(), syn.hexagram_name),
                            GOLD_SOFT,
                            GOLD,
                        );
                    });
                    ui.label(RichText::new(&syn.chemistry_reading).size(11.5).color(TEXT_MAIN));
                    ui.label(RichText::new(&syn.collab_idea).size(11.5).color(JADE));
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("⚡ 把合盘火花收入灵光匣").clicked() {
                            let text = format!("{} — {} | {}", syn.spark_title, syn.chemistry_reading, syn.collab_idea);
                            let _ = insp.add_spark(&text, "双盘合参");
                            *status_banner = format!("已将合盘火花「{}」收入灵光匣！", syn.spark_title);
                            out.celebrate = true;
                        }
                        if ui.small_button("💎 合盘送造物坊").clicked() {
                            let body = format!(
                                "### 跨界合盘化学反应\n- 五行关系：{}（{} × {}）\n- 合卦：{}\n- 解读：{}\n\n### 跨界成品起手式\n{}\n",
                                syn.relation_label,
                                syn.elem_a.name(),
                                syn.elem_b.name(),
                                syn.hexagram_name,
                                syn.chemistry_reading,
                                syn.collab_idea,
                            );
                            out.send_to_creator = Some((
                                syn.spark_title.clone(),
                                syn.chemistry_reading.clone(),
                                body,
                            ));
                            out.celebrate = true;
                        }
                        if ui.small_button("💌 导出联名合参海报").clicked() {
                            let base = crate::creator::CreatorState::storage_dir();
                            match export_synastry_card_html(&syn, &reading, &base) {
                                Ok(path) => {
                                    cosmos::open_path_in_os(&path.display().to_string());
                                    *status_banner = format!(
                                        "💌 双盘联名合参海报已导出并打开：{}",
                                        path.display()
                                    );
                                    out.celebrate = true;
                                }
                                Err(e) => *status_banner = e,
                            }
                        }
                    });
                });
        });
    });

    ui.add_space(10.0);

    // 7. Zero-pressure Vent-to-Spark Hexagram Flip Toy
    theme::xianxia_card(ui, GOLD, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(theme::kai_text(
                "🌀 随手吐槽 → 动爻变卦转俏皮灵感（零压力小玩具）",
                14.5,
                GOLD_BRIGHT,
            ));
            theme::pill(
                ui,
                &format!("借第 {} 爻动化煞为趣", reading.iching.changing_line),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
        });
        ui.add_space(4.0);
        ui.horizontal_wrapped(|ui| {
            ui.label(RichText::new("此刻想吐槽：").size(12.0).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::singleline(&mut meta_profile.vent_input)
                    .hint_text("随便写句卡壳/烦心事，立刻按你的本卦变出俏皮反转灵感...")
                    .desired_width(340.0),
            );
            for preset in ["今天完全不想开工", "脑子卡壳没灵感", "改需求改到怀疑人生"] {
                if ui.small_button(preset).clicked() {
                    meta_profile.vent_input = preset.to_string();
                }
            }
        });
        if !meta_profile.vent_input.trim().is_empty() {
            let flip = deduce_vent_flip(&meta_profile.vent_input, &reading);
            ui.add_space(6.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .rounding(Rounding::same(8.0))
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .inner_margin(egui::Margin::symmetric(10.0, 8.0))
                .show(ui, |ui| {
                    ui.label(
                        RichText::new(format!("☯ 变卦解局：{}", flip.hexagram_flip))
                            .size(12.0)
                            .color(GOLD_BRIGHT)
                            .strong(),
                    );
                    ui.label(
                        RichText::new(&flip.playful_reframe)
                            .size(12.0)
                            .color(TEXT_MAIN),
                    );
                    ui.label(
                        RichText::new(&flip.turned_spark)
                            .size(12.0)
                            .color(JADE),
                    );
                    ui.add_space(4.0);
                    if ui.small_button("⚡ 把反转灵感收入灵光匣").clicked() {
                        let _ = insp.add_spark(&flip.turned_spark, "吐槽变卦");
                        *status_banner = "🌀 已把吐槽反转灵感收入灵光匣，化烦为趣！".into();
                        out.celebrate = true;
                    }
                });
        }
    });

    out
}

/// 根据生辰印记（如 "1994-06-15 卯时" 或 "1995-08-12 14:00"）推算公历四柱八字；
/// 若未填写合法日期，则展示当下时盘四柱并提示填写格式。
fn compute_bazi_pillars(
    birth_signature: &str,
    now_gz: &GanZhiTime,
) -> (&'static str, Vec<(&'static str, String)>, String) {
    const STEMS: [&str; 10] = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"];
    const BRANCHES: [&str; 12] = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];
    const STEM_WX: [&str; 10] = ["阳木", "阴木", "阳火", "阴火", "阳土", "阴土", "阳金", "阴金", "阳水", "阴水"];

    // Parse YYYY-MM-DD (or YYYY/MM/DD or YYYY.MM.DD)
    let mut nums: Vec<i32> = Vec::new();
    let mut cur = String::new();
    for ch in birth_signature.chars() {
        if ch.is_ascii_digit() {
            cur.push(ch);
        } else if !cur.is_empty() {
            if let Ok(v) = cur.parse::<i32>() {
                nums.push(v);
            }
            cur.clear();
        }
    }
    if !cur.is_empty() {
        if let Ok(v) = cur.parse::<i32>() {
            nums.push(v);
        }
    }

    if nums.len() >= 3 && (1900..=2100).contains(&nums[0]) && (1..=12).contains(&nums[1]) && (1..=31).contains(&nums[2]) {
        let (y, m, d) = (nums[0], nums[1], nums[2]);
        // Year pillar (approx Lichun cutoff at Feb 4)
        let eff_y = if m < 2 || (m == 2 && d < 4) { y - 1 } else { y };
        let y_idx = (eff_y - 4).rem_euclid(60) as usize;
        let y_stem = y_idx % 10;
        let y_branch = y_idx % 12;

        // Month pillar (Five Tigers formula, approximate solar term month)
        let solar_m = match (m, d) {
            (2, 4..=31) | (3, 1..=5) => 0,   // 寅
            (3, 6..=31) | (4, 1..=4) => 1,   // 卯
            (4, 5..=31) | (5, 1..=5) => 2,   // 辰
            (5, 6..=31) | (6, 1..=5) => 3,   // 巳
            (6, 6..=31) | (7, 1..=6) => 4,   // 午
            (7, 7..=31) | (8, 1..=7) => 5,   // 未
            (8, 8..=31) | (9, 1..=7) => 6,   // 申
            (9, 8..=31) | (10, 1..=7) => 7,  // 酉
            (10, 8..=31) | (11, 1..=6) => 8, // 戌
            (11, 7..=31) | (12, 1..=6) => 9, // 亥
            (12, 7..=31) | (1, 1..=5) => 10, // 子
            _ => 11,                          // 丑
        };
        let m_branch = (solar_m + 2) % 12;
        let m_stem = ((y_stem % 5) * 2 + 2 + solar_m) % 10;

        // Day pillar via Julian Day Number (1900-01-01 is JDN 2415021 = 甲戌 idx 10)
        let a = (14 - m) / 12;
        let y2 = y + 4800 - a;
        let m2 = m + 12 * a - 3;
        let jdn = d + (153 * m2 + 2) / 5 + 365 * y2 + y2 / 4 - y2 / 100 + y2 / 400 - 32045;
        let d_idx = (jdn - 2415021 + 10).rem_euclid(60) as usize;
        let d_stem = d_idx % 10;
        let d_branch = d_idx % 12;

        // Hour branch from Chinese branch char or 4th numeric token (0..23)
        let h_branch_opt = BRANCHES
            .iter()
            .position(|b| birth_signature.contains(b))
            .or_else(|| {
                nums.get(3)
                    .copied()
                    .filter(|h| (0..=23).contains(h))
                    .map(|h| (((h + 1) % 24) / 2) as usize)
            });
        let hour_gz = if let Some(hb) = h_branch_opt {
            let hs = ((d_stem % 5) * 2 + hb) % 10;
            format!("{}{}", STEMS[hs], BRANCHES[hb])
        } else {
            "待填时辰".to_string()
        };

        let pillars = vec![
            ("年柱", format!("{}{}", STEMS[y_stem], BRANCHES[y_branch])),
            ("月柱", format!("{}{}", STEMS[m_stem], BRANCHES[m_branch])),
            ("日柱", format!("{}{}", STEMS[d_stem], BRANCHES[d_branch])),
            ("时柱", hour_gz),
        ];
        let note = format!(
            "日主：{}（{}）｜按生辰「{}」推算（象征自省参考，非宿命论断）",
            STEMS[d_stem],
            STEM_WX[d_stem],
            birth_signature.trim()
        );
        return ("本命八字：", pillars, note);
    }

    let pillars = vec![
        ("日柱", now_gz.day_ganzhi.clone()),
        ("时辰", now_gz.shichen_name.to_string()),
    ];
    let note = "尚未填写公历生辰（可在上方生辰栏填如「1994-06-15 卯时」自动排出四柱八字），当前以起盘时柱推演。".to_string();
    ("当下时盘：", pillars, note)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::{DaoHeart, GrowthDimension, GrowthSummary, ImmortalProfile, SpiritRoot};

    fn sample_snapshot(nick: &str, root: &str, linggan: i64, yangqi: i64) -> ImmortalSnapshot {
        let mut snap = ImmortalSnapshot::default();
        snap.profile = Some(ImmortalProfile {
            nickname: nick.into(),
            spirit_root: SpiritRoot {
                primary: root.into(),
                label: root.into(),
                ..Default::default()
            },
            dao_heart: DaoHeart {
                vision: "做有趣又能给人灵感的本地创作工具".into(),
                interests: vec!["玄学".into(), "创作".into()],
                ..Default::default()
            },
            ..Default::default()
        });
        snap.growth_summary = Some(GrowthSummary {
            total_score: linggan + 25 + 18 + 20 + yangqi + 10,
            dimensions: vec![
                GrowthDimension { key: "linggan".into(), score: linggan, ..Default::default() },
                GrowthDimension { key: "lingli".into(), score: 25, ..Default::default() },
                GrowthDimension { key: "tipo".into(), score: 18, ..Default::default() },
                GrowthDimension { key: "liliang".into(), score: 20, ..Default::default() },
                GrowthDimension { key: "yangqi".into(), score: yangqi, ..Default::default() },
                GrowthDimension { key: "xinjing".into(), score: 10, ..Default::default() },
            ],
            ..Default::default()
        });
        snap
    }

    #[test]
    fn personal_metaphysics_reading_is_deterministic_and_responds_to_personal_state() {
        let snap_a = sample_snapshot("青云道友", "青木灵根", 90, 5);
        let mut insp = InspirationState::default();
        insp.add_spark("用周易讲清产品节奏", "创作").unwrap();
        let market = MarketState::default();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile {
            birth_signature: "1995-08-12 卯时".into(),
            focus_question: String::new(),
            readings_count: 0,
            ..Default::default()
        };

        let r1 = deduce_personal_reading_at(&snap_a, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        let r2 = deduce_personal_reading_at(&snap_a, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        // Zero randomness: identical personal inputs + timestamp => identical deduction
        assert_eq!(r1.iching.name, r2.iching.name);
        assert_eq!(r1.qimen.gate_name, r2.qimen.gate_name);
        assert_eq!(r1.east_west.ziwei_star, r2.east_west.ziwei_star);
        assert_eq!(r1.five_elements.dominant, WuXing::Wood);
        assert!(r1.personal_anchor.contains("周易"));

        // Changing personal profile & dominant dimension shifts Five Elements & Alchemy Pill
        let snap_b = sample_snapshot("玄冰道友", "玄水灵根", 5, 110);
        let r3 = deduce_personal_reading_at(&snap_b, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        assert_eq!(r3.five_elements.dominant, WuXing::Water);
        assert_ne!(r1.five_elements.dominant, r3.five_elements.dominant);
    }

    #[test]
    fn deduced_alchemy_pill_and_pet_oracle_note_align_with_personal_reading() {
        let snap = sample_snapshot("灵狐道友", "离火灵根", 20, 10);
        let mut insp = InspirationState::default();
        insp.add_spark("把枯燥科普写成武侠秘籍", "灵光").unwrap();
        let market = MarketState::default();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile::default();

        let reading = deduce_personal_reading_at(&snap, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        let pill = deduce_alchemy_pill(&reading, &["linggan".into(), "lingli".into()]);
        assert_eq!(pill.target_element, reading.five_elements.lacking);
        assert!(pill.grade.contains(reading.five_elements.lacking.name()));
        assert!(pill.inspiration_hook.contains("武侠秘籍"));

        let note = deduce_pet_oracle_note(PetSpecies::InkFox, "青墨", &reading);
        assert!(note.title.contains("青墨"));
        assert!(note.body.contains("武侠秘籍"));
        assert!(note.spark_text.contains("观象笺"));

        let tmp = std::env::temp_dir().join("muse_oracle_card_html_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let card_path = export_oracle_card_html(&reading, &tmp).unwrap();
        let raw = std::fs::read_to_string(&card_path).unwrap();
        assert!(raw.contains("og:title"));
        assert!(raw.contains("muse_portal_theme"));
        assert!(raw.contains("PORTAL.html"));
        assert!(raw.contains(reading.iching.name));
        assert!(raw.contains("武侠秘籍"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn shichen_rhythm_oracle_history_patterns_and_synastry_work_deterministically() {
        let snap = sample_snapshot("青云道友", "青木灵根", 80, 10);
        let mut insp = InspirationState::default();
        insp.add_spark("用茶艺比喻写代码重构", "灵感").unwrap();
        let market = MarketState::default();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile::default();

        let reading = deduce_personal_reading_at(&snap, &insp, &market, &fun, &zen, &profile, 1_797_158_400);

        // 1. 12-Shichen rhythm
        let rhythm = build_daily_shichen_rhythm(&reading);
        assert_eq!(rhythm.len(), 12);
        assert_eq!(rhythm.iter().filter(|s| s.is_current).count(), 1);
        assert!(rhythm.iter().all(|s| (1..=5).contains(&s.synergy)));
        assert!(rhythm.iter().any(|s| s.synergy == 5));

        // 2. Oracle History pattern reverse-deduction
        let history = vec![
            OracleHistoryEntry {
                id: 1,
                day_ganzhi: "甲子日".into(),
                shichen_short: "午时".into(),
                hexagram_name: "水火既济".into(),
                gate_name: "景门".into(),
                lacking_element: "水".into(),
                anchor: "写故事".into(),
                resonated: true,
            },
            OracleHistoryEntry {
                id: 2,
                day_ganzhi: "乙丑日".into(),
                shichen_short: "午时".into(),
                hexagram_name: "水火既济".into(),
                gate_name: "景门".into(),
                lacking_element: "水".into(),
                anchor: "做视频".into(),
                resonated: true,
            },
            OracleHistoryEntry {
                id: 3,
                day_ganzhi: "丙寅日".into(),
                shichen_short: "子时".into(),
                hexagram_name: "地天泰".into(),
                gate_name: "休门".into(),
                lacking_element: "金".into(),
                anchor: "复盘".into(),
                resonated: false,
            },
        ];
        let insight = analyze_oracle_patterns(&history).unwrap();
        assert_eq!(insight.total_entries, 3);
        assert_eq!(insight.resonated_count, 2);
        assert_eq!(insight.top_gate, "景门");
        assert_eq!(insight.top_hexagram, "水火既济");
        assert_eq!(insight.top_shichen, "午时");

        // 3. Cross-domain Synastry fusion
        let syn = deduce_synastry_fusion("茶艺比喻", "Rust工具开发", &reading);
        assert!(syn.spark_title.contains("茶艺比喻"));
        assert!(syn.spark_title.contains("Rust工具开发"));
        assert!(!syn.collab_idea.is_empty());

        // 4. Five-elements ambient mapping & deterministic Vent-to-Spark flip
        assert_eq!(recommended_ambient(WuXing::Wood), crate::audio::AmbientScene::NightBreeze);
        assert_eq!(recommended_ambient(WuXing::Water), crate::audio::AmbientScene::MountainStream);
        assert_eq!(recommended_ambient(WuXing::Metal), crate::audio::AmbientScene::TempleDrone);
        let flip1 = deduce_vent_flip("今天完全不想开工", &reading);
        let flip2 = deduce_vent_flip("今天完全不想开工", &reading);
        assert_eq!(flip1.turned_spark, flip2.turned_spark);
        assert!(flip1.turned_spark.contains("今天完全不想开工"));
        assert!(flip1.hexagram_flip.contains("爻动"));

        // 5. Destined Serendipity + ORACLE_JOURNAL.html + SYNASTRY_CARD.html exports
        let ser1 = deduce_destined_serendipity(&reading, &insp, &market, 0);
        let ser2 = deduce_destined_serendipity(&reading, &insp, &market, 0);
        assert_eq!(ser1.title, ser2.title);
        assert!(ser1.title.contains("命盘定向撞灵感"));

        let mut prof_with_hist = MetaphysicsProfile {
            birth_signature: "SECRET-BIRTH-1999".into(),
            history,
            ..Default::default()
        };
        prof_with_hist.readings_count = 3;
        let tmp = std::env::temp_dir().join("muse_oracle_journal_synastry_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let j_path = export_oracle_journal_html(&prof_with_hist, &reading, &tmp).expect("journal html");
        let j_html = std::fs::read_to_string(&j_path).unwrap();
        assert!(j_html.contains("万道玄学历谱手账"));
        assert!(j_html.contains("水火既济"));
        assert!(!j_html.contains("SECRET-BIRTH-1999"));

        let s_path = export_synastry_card_html(&syn, &reading, &tmp).expect("synastry html");
        let s_html = std::fs::read_to_string(&s_path).unwrap();
        assert!(s_html.contains("茶艺比喻"));
        assert!(s_html.contains("copySynastryInvite"));
        assert!(s_html.contains("downloadSynastryPng"));

        let card_path = export_oracle_card_html(&reading, &tmp).expect("oracle card html");
        let card_html = std::fs::read_to_string(&card_path).unwrap();
        assert!(card_html.contains("downloadOraclePng"));
        assert!(card_html.contains("copyPlatformText"));

        let pet_st = crate::pet::PetState::default();
        let rev_path = export_season_review_html(
            &snap,
            &insp,
            &fun,
            &pet_st,
            &zen,
            &prof_with_hist,
            &reading,
            &tmp,
        )
        .expect("season review html");
        let rev_html = std::fs::read_to_string(&rev_path).unwrap();
        assert!(rev_html.contains("本季山海灵感回顾"));
        assert!(!rev_html.contains("SECRET-BIRTH-1999"));

        let starters = build_three_tier_starters(&reading);
        assert_eq!(starters.len(), 3);
        assert!(starters[0].tier_badge.contains("1 分钟"));
        assert!(starters[2].title.contains(&reading.personal_anchor));

        // 6. Multi-platform social copies + Pet oracle nudge + Seasonal WuXing tea
        let copies = build_oracle_social_copies(&reading);
        assert!(copies.wechat.contains(&reading.personal_anchor));
        assert!(copies.xiaohongshu.contains("#万道灵感签"));
        assert!(copies.jike.contains(&reading.ganzhi.day_ganzhi));

        let pet_nudge = deduce_pet_oracle_nudge(PetSpecies::AzureCrane, "青团", &reading);
        assert!(pet_nudge.whisper.contains("青团"));
        assert_eq!(pet_nudge.micro_posts.len(), 3);

        let tea = deduce_seasonal_wuxing_tea(&reading);
        assert!(tea.name.contains(reading.ganzhi.solar_term_name));
        assert!(!tea.ingredients.is_empty());
        assert!(tea.story_note.contains(&reading.personal_anchor));

        // 7. Spark WuXing classifier, cross-element puzzle, and Outing Oracle
        assert_eq!(classify_spark_wuxing("写一段小红书吐槽文案", "随手"), WuXing::Fire);
        assert_eq!(classify_spark_wuxing("用 Rust 做个极简效率工具", "开发"), WuXing::Metal);
        let mut insp_puzzle = InspirationState::default();
        insp_puzzle.add_spark("写一段小红书吐槽文案", "表达").unwrap();
        insp_puzzle.add_spark("用 Rust 做个极简效率工具", "工具").unwrap();
        let (pa, pb, psum) = deduce_wuxing_spark_puzzle(&insp_puzzle.sparks, &reading, 0).unwrap();
        assert_ne!(pa, pb);
        assert!(psum.contains("跨五行拼图"));

        let outing = deduce_outing_oracle(&reading);
        assert!(!outing.direction.is_empty());
        assert!(outing.spot_vibe.contains("推荐去处"));

        // 8. Launch windows + Companion synastry snippet + WuXing pentatonic chord WAV
        let wins = deduce_launch_windows(&reading);
        assert_eq!(wins.len(), 2);
        assert!(wins[0].hook_opener.contains(&reading.personal_anchor));
        let (rel_badge, collab) = deduce_companion_match_snippet("青云道友", "水木灵根", &snap);
        assert!(rel_badge.contains("☯"));
        assert!(!collab.is_empty());
        let w0 = crate::audio::build_wuxing_chord_wav(0);
        let w4 = crate::audio::build_wuxing_chord_wav(4);
        assert_eq!(&w0[0..4], b"RIFF");
        assert_ne!(w0, w4);
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn iteration_17_to_20_vault_breath_palette_theater_and_mentor_helpers_work() {
        let snap = ImmortalSnapshot::default();
        let mut insp = InspirationState::default();
        insp.add_spark("用 Rust 做个治愈小工具", "工具").unwrap();
        insp.add_spark("分享 3 个顺手的小红书封面技巧", "表达").unwrap();
        let mut market = MarketState::default();
        market
            .add_vault_item(
                "《万道效率手札》",
                crate::market::AssetCategory::Code,
                "工具效率与复盘归档",
                "https://example.com/vault",
                "工具 效率",
                "自创",
            )
            .unwrap();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile {
            focus_question: "做个轻量桌面工具".into(),
            ..Default::default()
        };
        let reading = deduce_personal_reading(&snap, &insp, &market, &fun, &zen, &profile);

        // Vault oracle pick
        let pick = deduce_vault_oracle_pick(&reading, &market).expect("vault pick");
        assert_eq!(pick.item_title, "《万道效率手札》");
        assert!(pick.rewrite_spark.contains("应卦旧藏"));

        // Breath ritual
        let ritual = deduce_breath_ritual(&reading, 20);
        assert!(ritual.element_idx < 5);
        assert!(ritual.closing_stamp.contains("20 分钟"));

        // Feed JSON + Embed + Digest MD + Palette Card HTML
        let tmp = std::env::temp_dir().join("muse_iter17_20_helpers_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let feed_path = export_oracle_feed_json(&reading, &tmp).expect("oracle_feed.json");
        let feed_txt = std::fs::read_to_string(&feed_path).unwrap();
        assert!(feed_txt.contains("muse-oracle-feed-v1"));
        assert!(!feed_txt.contains("SECRET"));

        let embed = build_oracle_embed_snippet(&reading);
        assert!(embed.contains("Muse 今日一签"));

        let (digest_path, digest_md) =
            export_wuxing_spark_digest_md(&insp, &reading, &tmp).expect("SPARK_DIGEST.md");
        assert!(digest_path.is_file());
        assert!(digest_md.contains("五行灵感微刊"));

        let pal = deduce_oracle_color_palette(&reading);
        assert!(pal.css_vars.contains("--muse-primary"));
        let pal_path = export_oracle_palette_card_html(&reading, &tmp).expect("PALETTE_CARD.html");
        let pal_html = std::fs::read_to_string(&pal_path).unwrap();
        assert!(pal_html.contains("downloadPalettePng"));

        // Daily 3 easy wins + Pet mini-theater + Mentor prompts + 3-min drink
        let wins = deduce_daily_three_easy_wins(&reading, market.vault.len(), insp.sparks.len());
        assert_eq!(wins.len(), 3);
        let theater = deduce_pet_mini_theater(PetSpecies::InkFox, "墨团", &reading);
        assert!(theater.scene_line.contains("墨团"));
        let prompts = deduce_mentor_oracle_prompts(&reading, &insp);
        assert_eq!(prompts.len(), 3);
        assert!(prompts[0].1.contains(&reading.personal_anchor));
        let drink = deduce_three_min_wuxing_drink(&reading);
        assert!(!drink.drink_name.is_empty());
        assert!(drink.mood_tip.contains(drink.drink_name));

        // Fellowship icebreaker + Monthly highlight MD
        let ice = deduce_fellowship_icebreaker(&reading);
        assert!(ice.copy_card.contains("同修今日破冰签"));
        let (mh_path, mh_md) =
            export_monthly_highlight_md(&profile, &reading, &insp, &market, &zen, &tmp)
                .expect("MONTHLY_HIGHLIGHT.md");
        assert!(mh_path.is_file());
        assert!(mh_md.contains("月度山海高光一页纸"));

        // Walk card HTML + Creator bonus hint
        let walk_path = export_walk_card_html(&reading, &tmp).expect("WALK_CARD.html");
        let walk_html = std::fs::read_to_string(&walk_path).unwrap();
        assert!(walk_html.contains("downloadWalkPng"));
        let bonus = deduce_creator_bonus_hint(&reading);
        assert!(bonus.buyer_note.contains(&reading.personal_anchor));

        // Bio signatures + Postcard share copy
        let bios = deduce_bio_signatures(&reading);
        assert_eq!(bios.len(), 3);
        assert!(bios[0].1.contains(&reading.personal_anchor));
        let share = format_postcard_share_copy("山海归来测试明信片", &reading);
        assert!(share.contains("山海采风明信片"));
        assert!(share.contains("山海归来测试明信片"));

        // Sect morning bell + Goal micro step + 16:9 Desk wallpaper card
        let bell = deduce_sect_morning_bell("青云小宗", "不卷不内耗", &reading);
        assert!(bell.bell_line.contains("青云小宗"));
        assert!(bell.recruit_post.contains("不卷不内耗"));
        let step = deduce_goal_micro_step("上线个人小工具", &reading);
        assert!(step.headline.contains("上线个人小工具"));
        let desk_path = export_desk_card_html(&reading, &tmp).expect("DESK_CARD.html");
        let desk_html = std::fs::read_to_string(&desk_path).unwrap();
        assert!(desk_html.contains("downloadDeskPng"));

        let _ = std::fs::remove_dir_all(&tmp);
    }
}

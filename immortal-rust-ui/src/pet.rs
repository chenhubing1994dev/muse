use crate::gameplay::FunState;
use crate::market::MarketState;
use crate::models::ImmortalSnapshot;
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, Color32, FontId, Pos2, Rect, RichText, Rounding, Stroke, Vec2};
use serde::{Deserialize, Serialize};
use std::f32::consts::TAU;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum PetSpecies {
    InkFox,      // 墨尾灵狐 (linggan / lingli)
    AzureCrane,  // 青鸾仙鹤 (yangqi / xinjing)
    JadeTortoise,// 玄岳灵龟 (tipo / liliang)
    BaiZe,       // 白泽瑞兽 (balanced)
}

impl PetSpecies {
    pub fn name(self) -> &'static str {
        match self {
            Self::InkFox => "墨尾灵狐",
            Self::AzureCrane => "青鸾仙鹤",
            Self::JadeTortoise => "玄岳灵龟",
            Self::BaiZe => "白泽瑞兽",
        }
    }

    pub fn aura_title(self) -> &'static str {
        match self {
            Self::InkFox => "灵感与灵力脉 · 善衔创作奇思",
            Self::AzureCrane => "养气与心境脉 · 善守清静作息",
            Self::JadeTortoise => "体魄与力量脉 · 善助稳步执行",
            Self::BaiZe => "万道融通脉 · 善察全局因果",
        }
    }

    pub fn accent(self) -> Color32 {
        match self {
            Self::InkFox => VIOLET,
            Self::AzureCrane => JADE,
            Self::JadeTortoise => AZURE,
            Self::BaiZe => GOLD_BRIGHT,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct EvolutionStage {
    pub level: u8,
    pub title: &'static str,
    pub next_threshold: Option<u32>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InspirationSlip {
    pub title: String,
    pub prompt: String,
    pub source_note: String,
    pub created_at_epoch: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct PetState {
    pub pet_name: String,
    pub bond_xp: u32,
    pub pills_fed: u32,
    pub patrols_done: u32,
    pub cheers_received: u32,
    pub pets_count: u32,
    pub mood_line: String,
    pub inspirations: Vec<InspirationSlip>,
    pub last_micro_step_title: String,
    pub last_micro_step_body: String,
}

impl Default for PetState {
    fn default() -> Self {
        Self {
            pet_name: "青墨".to_string(),
            bond_xp: 10,
            pills_fed: 0,
            patrols_done: 0,
            cheers_received: 0,
            pets_count: 0,
            mood_line: "蜷在藏经阁案头打了个小盹，正等你一起修仙呢。".to_string(),
            inspirations: Vec::new(),
            last_micro_step_title: String::new(),
            last_micro_step_body: String::new(),
        }
    }
}

pub const PET_CHEER_CARDS: &[&str] = &[
    "主子今天已经很棒啦！哪怕只记下了一闪小灵感、喝了口温水，也是稳稳向前走的一步。",
    "别和任何人比进度，你按自己舒服的节奏做出好玩又真诚的小作品，本身就超酷的！",
    "累了就安心窝着听会儿竹雨声景吧，灵感最喜欢在放松发呆的时候偷偷跑出来。",
    "你走过的弯路和总结的小技巧，对正在找答案的人来说就是闪闪发光的宝藏哦！",
    "不必等十全十美再发布——先做出 70 分的小成品，世界会用真实的反馈帮你打磨到 100 分。",
    "愿今天有一笔意外的小收益、一杯合胃口的好茶，还有一句让你嘴角上扬的好消息！",
    "每一次真诚分享都在悄悄替你吸引同频的道友，好缘分和好财运都会顺路找上门来。",
    "深呼吸四秒——你已经拥有把热爱变成作品、把作品变成自由的能力，我们慢慢来，稳稳赢！",
];

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

fn html_escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}

impl PetState {
    /// Exports a shareable Spirit Pet Companion Card (`creator_shop/PET_CARD.html`)
    /// with 1-click copy for positive-energy daily greetings.
    pub fn export_pet_card_html(
        &self,
        snap: &ImmortalSnapshot,
        base_dir: &std::path::Path,
    ) -> Result<PathBuf, String> {
        let out_dir = base_dir.join("creator_shop");
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建灵宠名片目录失败: {e}"))?;
        let species = Self::derive_species(snap);
        let stage = self.evolution_stage(snap);
        let owner = snap
            .profile
            .as_ref()
            .map(|p| p.nickname.as_str())
            .filter(|s| !s.trim().is_empty())
            .unwrap_or("万道修仙者");
        let pet_name = if self.pet_name.trim().is_empty() {
            "青墨"
        } else {
            self.pet_name.trim()
        };
        let cheer_line = if self.mood_line.trim().is_empty() {
            "今天也在稳步发光，零压力前行就很棒！"
        } else {
            self.mood_line.trim()
        };
        let copy_plain = format!(
            "🐾 【万道伴生灵宠 · {}（{} · {}）】\n主人：{}\n灵脉：{}\n今日正能量签：{}\n#万道纪元 #正能量早晚安 #治愈灵宠",
            pet_name,
            species.name(),
            stage.title,
            owner,
            species.aura_title(),
            cheer_line
        );
        let pet_meta = crate::cosmos::social_meta_head_tags(
            &format!("{pet_name} · 万道伴生灵宠图鉴名片"),
            &format!(
                "{owner} 的伴生灵宠 {pet_name}（{} · {}），羁绊灵智 {}。",
                species.name(),
                stage.title,
                self.bond_xp
            ),
        );
        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{pet_name} · 万道伴生灵宠图鉴名片</title>
{pet_meta}
<style>
  :root {{ --bg:#0c0f17; --card:#161b29; --gold:#e8c470; --violet:#b894ff; --jade:#5fd4a7; --text:#f0f3f9; --muted:#9aa8be; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:24px;
          background:radial-gradient(circle at top,#221c38 0%,var(--bg) 72%); color:var(--text);
          font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper .card {{ background:linear-gradient(155deg,#fffaf0,#f3ead5); border-color:rgba(168,125,44,0.45); box-shadow:0 18px 44px rgba(74,56,22,0.12); }}
  body.paper h1, body.paper .stat b {{ color:#8c5e14; }}
  body.paper .aura, body.paper .stat span, body.paper .foot {{ color:#574d3d; }}
  body.paper .stat {{ background:rgba(140,94,20,0.06); border-color:rgba(140,94,20,0.2); }}
  body.paper .quote {{ background:rgba(21,122,85,0.08); color:#2b261d; }}
  body.paper .btn-ghost {{ color:#8c5e14; border-color:rgba(140,94,20,0.42); background:rgba(226,184,87,0.16); }}
  .card {{ max-width:580px; width:100%; background:linear-gradient(155deg,#1b2033,#111622);
           border:1px solid rgba(184,148,255,0.38); border-radius:22px; padding:32px;
           box-shadow:0 24px 60px rgba(0,0,0,0.48); }}
  .badges {{ display:flex; gap:8px; flex-wrap:wrap; }}
  .badge {{ padding:4px 12px; border-radius:999px; font-size:12px; font-weight:600;
            background:rgba(184,148,255,0.16); color:var(--violet); border:1px solid rgba(184,148,255,0.35); }}
  .badge.gold {{ background:rgba(232,196,112,0.14); color:var(--gold); border-color:rgba(232,196,112,0.35); }}
  h1 {{ margin:14px 0 6px; font-size:30px; color:var(--gold); letter-spacing:1px; }}
  .aura {{ color:var(--muted); font-size:13.5px; margin:0 0 18px; }}
  .stats {{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin:16px 0 20px; }}
  .stat {{ background:rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.08);
           border-radius:12px; padding:10px 8px; text-align:center; }}
  .stat b {{ display:block; font-size:18px; color:var(--gold); }}
  .stat span {{ font-size:11.5px; color:var(--muted); }}
  .quote {{ background:rgba(95,212,167,0.08); border-left:3px solid var(--jade); padding:14px 16px;
            border-radius:10px; line-height:1.75; font-size:15px; color:#eaf6f1; }}
  .actions {{ margin-top:22px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
  button, .btn-ghost {{ cursor:pointer; border:none; border-radius:10px; padding:9px 15px; font-weight:700;
            background:linear-gradient(135deg,#e8c470,#cfa042); color:#141923; font-size:13px; text-decoration:none; }}
  .btn-ghost {{ background:rgba(232,196,112,0.12); color:var(--gold); border:1px solid rgba(232,196,112,0.42); }}
  button:hover, .btn-ghost:hover {{ filter:brightness(1.06); }}
  .tip {{ font-size:12px; color:var(--jade); width:100%; }}
  .foot {{ margin-top:24px; padding-top:14px; border-top:1px solid rgba(255,255,255,0.08);
           font-size:12px; color:var(--muted); display:flex; justify-content:space-between; }}
  #pet-copy-src {{ display:none; }}
</style>
</head>
<body>
  <article class="card">
    <div class="badges">
      <span class="badge">🐾 {species}</span>
      <span class="badge gold">✨ Lv.{level} · {stage}</span>
    </div>
    <h1>{pet_name}</h1>
    <p class="aura">守护道友：{owner} ｜ {aura}</p>
    <div class="stats">
      <div class="stat"><b>{bond}</b><span>羁绊灵智</span></div>
      <div class="stat"><b>{pills}</b><span>投喂灵膳</span></div>
      <div class="stat"><b>{patrols}</b><span>巡阁寻宝</span></div>
      <div class="stat"><b>{cheers}</b><span>夸夸与抚摸</span></div>
    </div>
    <div class="quote">“{cheer}”</div>
    <pre id="pet-copy-src">{copy_plain}</pre>
    <div class="actions">
      <button onclick="copyCheer()">📋 复制正能量早晚安签</button>
      <button class="btn-ghost" onclick="togglePetTheme()">🌓 墨夜 / 宣纸</button>
      <a class="btn-ghost" href="PORTAL.html">← 返回门户</a>
      <span class="tip" id="copy-tip"></span>
    </div>
    <div class="foot">
      <span>零内耗陪伴 · 伴你创造真实价值</span>
      <span>万道纪元 · Muse Immortal</span>
    </div>
  </article>
<script>
function copyCheer() {{
  const text = document.getElementById('pet-copy-src').textContent;
  const tip = document.getElementById('copy-tip');
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => {{ tip.textContent = '已复制灵宠正能量签，快去分享好心情吧！'; }});
  }} else {{
    tip.textContent = '请手动复制上方文案';
  }}
}}
function togglePetTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>"#,
            pet_name = html_escape(pet_name),
            pet_meta = pet_meta,
            species = html_escape(species.name()),
            level = stage.level,
            stage = html_escape(stage.title),
            owner = html_escape(owner),
            aura = html_escape(species.aura_title()),
            bond = self.bond_xp,
            pills = self.pills_fed,
            patrols = self.patrols_done,
            cheers = self.cheers_received + self.pets_count,
            cheer = html_escape(cheer_line),
            copy_plain = html_escape(&copy_plain),
        );
        let out_path = out_dir.join("PET_CARD.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入灵宠名片失败: {e}"))?;
        Ok(out_path)
    }

    pub fn receive_positive_cheer(&mut self) -> &'static str {
        let idx = (self.cheers_received as usize) % PET_CHEER_CARDS.len();
        let msg = PET_CHEER_CARDS[idx];
        self.cheers_received += 1;
        self.bond_xp += 5;
        self.mood_line = msg.to_string();
        self.save();
        msg
    }

    pub fn pet_companion(&mut self, species: PetSpecies) -> String {
        self.pets_count += 1;
        self.bond_xp += 3;
        let reaction = match species {
            PetSpecies::InkFox => "蓬松的墨尾轻轻扫过你的手背，眯起眼睛发出一声软糯的呼噜~",
            PetSpecies::AzureCrane => "清脆轻啼一声，收起青羽把小脑袋乖巧地蹭在你掌心~",
            PetSpecies::JadeTortoise => "从玄玉甲里探出小脑袋，慢悠悠吐出一串闪闪发光的小灵泡~",
            PetSpecies::BaiZe => "眉心祥瑞微光一闪，温顺地蹭了蹭你的指尖，仿佛说今天一定顺遂~",
        };
        self.mood_line = reaction.to_string();
        self.save();
        format!("抚摸了{}：{}（亲密灵智 +3）", self.pet_name, reaction)
    }

    pub fn storage_path() -> PathBuf {
        let dir = std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"));
        dir.join("immortal_pet_state.json")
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

    /// Derives species branch naturally from the cultivator's real 6-dimension scores.
    pub fn derive_species(snap: &ImmortalSnapshot) -> PetSpecies {
        let Some(gs) = &snap.growth_summary else {
            return PetSpecies::BaiZe;
        };
        let score_of = |k: &str| -> i64 {
            gs.dimensions
                .iter()
                .find(|d| d.key == k)
                .map(|d| d.score.max(0))
                .unwrap_or(0)
        };
        let fox = score_of("linggan") + score_of("lingli");
        let crane = score_of("yangqi") + score_of("xinjing");
        let tortoise = score_of("tipo") + score_of("liliang");
        let max_v = fox.max(crane).max(tortoise);
        let min_v = fox.min(crane).min(tortoise);
        if max_v == 0 || (max_v - min_v) <= 5 {
            PetSpecies::BaiZe
        } else if fox >= crane && fox >= tortoise {
            PetSpecies::InkFox
        } else if crane >= fox && crane >= tortoise {
            PetSpecies::AzureCrane
        } else {
            PetSpecies::JadeTortoise
        }
    }

    /// Computes evolution stage from bond_xp + real cultivation resonance.
    pub fn evolution_stage(&self, snap: &ImmortalSnapshot) -> EvolutionStage {
        let real_resonance = snap
            .growth_summary
            .as_ref()
            .map(|g| (g.total_score.max(0) as u32) / 3)
            .unwrap_or(0);
        let power = self.bond_xp + real_resonance;
        if power >= 220 {
            EvolutionStage {
                level: 3,
                title: "化形护法",
                next_threshold: None,
            }
        } else if power >= 110 {
            EvolutionStage {
                level: 2,
                title: "伴生灵兽",
                next_threshold: Some(220),
            }
        } else if power >= 40 {
            EvolutionStage {
                level: 1,
                title: "初生幼灵",
                next_threshold: Some(110),
            }
        } else {
            EvolutionStage {
                level: 0,
                title: "太初灵蛋",
                next_threshold: Some(40),
            }
        }
    }

    pub fn feed_pill(&mut self, fun: &mut FunState, pill_name: &str) -> Result<String, String> {
        if !fun.consume_pill(pill_name) {
            return Err(format!("丹囊中没有「{pill_name}」，可先去「仙途奇遇 · 药王丹房」开炉炼丹"));
        }
        let (xp_gain, aura_msg) = match pill_name {
            "九霄剑心造物丹" | "太虚长生玉液丹" | "星河松风提神宴" | "五福灵芝菌菇养生锅" => (
                58,
                "周身金玉瑞光暴涨！绝品秘方令灵智瞬间贯通！",
            ),
            "青帝生春丹"
            | "碧落清暑丹"
            | "金桂凝神丹"
            | "玄冬温阳丹"
            | "明前春茶青团露"
            | "薄荷杨梅冰玉盏"
            | "金桂秋梨玉露羹"
            | "围炉陈皮姜枣暖煲" => (
                48,
                "感应到当季天地节气共鸣，双眼亮晶晶地转了个圈！",
            ),
            "万道合元丹" | "八宝灵韵佛跳墙" => (35, "周身灵光大盛！"),
            "天机破境丹" | "陈皮山药醒神茶" => (28, "灵台一片清明！"),
            "太和清心丹" | "龙虎精元丹" | "桂花莲子清心羹" | "菌菇虫草花老火暖汤" => {
                (22, "元气满满地晃了晃尾巴！")
            }
            _ => (16, "开心地舔了舔嘴角！"),
        };
        self.bond_xp += xp_gain;
        self.pills_fed += 1;
        self.mood_line = format!(
            "嗷呜一口吞下「{}」，{}（亲密灵智 +{}）",
            pill_name, aura_msg, xp_gain
        );
        self.save();
        Ok(format!(
            "已投喂「{}」，{} 亲密灵智 +{}（累计投喂 {} 枚灵丹）",
            pill_name, self.pet_name, xp_gain, self.pills_fed
        ))
    }

    pub fn patrol_for_inspiration(
        &mut self,
        snap: &ImmortalSnapshot,
        market: &MarketState,
    ) -> InspirationSlip {
        self.patrols_done += 1;
        self.bond_xp += 6;
        let species = Self::derive_species(snap);

        // Pick a real item from the user's Scripture Vault if available
        let vault_item = if !market.vault.is_empty() {
            let idx = (self.patrols_done as usize - 1) % market.vault.len();
            Some(&market.vault[idx])
        } else {
            None
        };

        let (title, prompt, source_note) = if let Some(v) = vault_item {
            let templates = [
                (
                    format!("跨界微思 · 重读《{}》", v.title),
                    format!(
                        "从你的藏经阁衔回《{}》（{}）：如果只用 5 分钟把其中最核心的一条做成明天就能用的小清单，你会留下哪 3 步？",
                        v.title,
                        v.category.label()
                    ),
                ),
                (
                    format!("坊市灵感 · 给《{}》写一句金句", v.title),
                    format!(
                        "假设要把《{}》摆上下山市集，试着用一句话向陌生道友说清它能解决什么痛点——写完后它本身就是极好的复盘笔记。",
                        v.title
                    ),
                ),
                (
                    format!("最小实践 · 激活《{}》", v.title),
                    format!(
                        "别让《{}》在藏经阁落灰啦！挑里面最小的一个概念或代码片段，花 5 分钟在手头项目里亲手试跑一遍。",
                        v.title
                    ),
                ),
            ];
            let (t, p) = &templates[(self.patrols_done as usize) % templates.len()];
            (
                t.clone(),
                p.clone(),
                format!("{} 巡游藏经阁衔回", species.name()),
            )
        } else {
            let general = [
                (
                    "破冰微挑战 · 记下第一件珍藏",
                    "藏经阁现在还很空旷，花 2 分钟把你最近常看的一本书、一份文档或一段代码收入藏经阁，让我下次巡山有得可衔！",
                ),
                (
                    "跨界奇思 · 技术与养生的交点",
                    "把今天最让你头疼的一个难题写成 3 行话，然后站起来拉伸 60 秒再回头看它——换个姿势常常直接冒出新解法。",
                ),
                (
                    "减法修心 · 砍掉一件伪待办",
                    "挑出今天清单里最不想做、其实也不急的一件事，果断划掉或推后，把省下的精力留给唯一重要的那一步。",
                ),
                (
                    "道友视角 · 写一段 50 字微分享",
                    "回想这周你踩过的一个小坑或学到的一个小技巧，写成 50 字短札记存进藏经阁，未来甚至能摆上青云坊市换灵石。",
                ),
            ];
            let (t, p) = general[(self.patrols_done as usize) % general.len()];
            (
                t.to_string(),
                p.to_string(),
                format!("{} 巡山衔回灵感玉简", species.name()),
            )
        };

        let slip = InspirationSlip {
            title,
            prompt,
            source_note,
            created_at_epoch: now_epoch(),
        };
        self.mood_line = format!("扑棱着灵气从山外飞回来，给你衔了一枚「{}」！", slip.title);
        self.inspirations.insert(0, slip.clone());
        self.inspirations.truncate(12);
        self.save();
        slip
    }

    pub fn respond_to_mood(&mut self, user_text: &str) -> (String, String, String) {
        let lower = user_text.to_lowercase();
        let (reply, step_title, step_body) = if lower.contains("累")
            || lower.contains("困")
            || lower.contains("倦")
            || lower.contains("疲")
        {
            (
                format!(
                    "{} 蹭了蹭你的手背：累了就别硬撑啦，修仙讲究一张一弛，先缓三分钟再说。",
                    self.pet_name
                ),
                "灵宠护心 · 3 分钟回神小憩".to_string(),
                "离开屏幕喝半杯温水、闭眼慢呼吸 10 次，不带任何负罪感地放空 3 分钟。".to_string(),
            )
        } else if lower.contains("卡")
            || lower.contains("难")
            || lower.contains("bug")
            || lower.contains("代码")
            || lower.contains("写不出")
        {
            (
                format!(
                    "{} 歪着头摇摇尾巴：大问题看着吓人，咱们先只啃掉最边上的一小块碎屑好不好？",
                    self.pet_name
                ),
                "灵宠破局 · 3 分钟最小切口".to_string(),
                "新建一块草稿，只写出「现在卡在哪一步 + 1 个最小复现/验证动作」，只做这 1 步。".to_string(),
            )
        } else if lower.contains("烦")
            || lower.contains("焦虑")
            || lower.contains("拖延")
            || lower.contains("不想")
        {
            (
                format!(
                    "{} 轻轻拍拍案头：不想动很正常呀，我也不惩罚你！咱定个超低门槛，做完 3 分钟就允许收工。",
                    self.pet_name
                ),
                "灵宠轻启动 · 3 分钟零压力起步".to_string(),
                "只打开要处理的文档或工程，写下第一行标题或清理 1 个小细节，满 3 分钟即可随时停下。".to_string(),
            )
        } else {
            (
                format!(
                    "{} 竖起耳朵认真记下啦：道友念头通达最重要，我把刚才的想法收束成一件 3 分钟能落地的轻功课！",
                    self.pet_name
                ),
                "灵宠拾遗 · 3 分钟轻行动".to_string(),
                format!("围绕「{}」，花 3 分钟写下 1 条最想推进的下一步，保持轻松节奏。", user_text.chars().take(24).collect::<String>()),
            )
        };

        self.bond_xp += 4;
        self.mood_line = reply.clone();
        self.last_micro_step_title = step_title.clone();
        self.last_micro_step_body = step_body.clone();
        self.save();
        (reply, step_title, step_body)
    }

    pub fn craft_stall_slogan(&mut self, species: PetSpecies) -> String {
        let slogans = [
            format!("【{}坐镇看摊】真材实料私家珍藏，道友路过不妨翻两页！", species.name()),
            format!("【{}衔宝特荐】藏经阁精选文档与阵法源码，童叟无欺以道会友！", self.pet_name),
            format!("【{}守摊吆喝】修炼路上少踩坑，进来淘一件顺手秘籍吧！", species.name()),
        ];
        let s = slogans[(self.patrols_done as usize + self.pills_fed as usize) % slogans.len()].clone();
        self.mood_line = format!("我帮你蹲在摊位前吆喝啦：「{}」", s);
        self.save();
        s
    }

    /// Builds a grounded prompt for the user's local LLM, reading a bounded excerpt
    /// from the newest local file in Scripture Vault if available on disk.
    pub fn build_vault_llm_prompt(
        &self,
        species: PetSpecies,
        market: &MarketState,
        user_msg: &str,
    ) -> String {
        let mut vault_ctx = String::new();
        for item in market.vault.iter().take(3) {
            vault_ctx.push_str(&format!(
                "- [{}] {}：{}\n",
                item.category.label(),
                item.title,
                item.summary
            ));
            let r = item.resource_ref.trim();
            if !r.is_empty() && !r.contains("://") {
                let p = std::path::Path::new(r);
                if p.is_file() {
                    if let Ok(text) = std::fs::read_to_string(p) {
                        let snippet: String = text.chars().take(400).collect();
                        if !snippet.trim().is_empty() {
                            vault_ctx.push_str(&format!("  摘录：{}\n", snippet.replace('\n', " ")));
                        }
                    }
                }
            }
        }
        if vault_ctx.is_empty() {
            vault_ctx.push_str("（藏经阁暂未收录本地文档）\n");
        }
        format!(
            "请扮演用户的伴生灵宠「{}」（{}），用温暖、俏皮、不説教的简短口吻回复，并在最后给出 1 件 3 分钟内就能完成的小事。\n【藏经阁近期藏品】\n{}\n【道友刚说的话】\n{}",
            self.pet_name,
            species.name(),
            vault_ctx,
            user_msg
        )
    }
}

pub struct PetRuntime {
    pub state: PetState,
    pub rename_input: String,
    pub mood_input: String,
    pub toast_msg: String,
    pub toast_is_err: bool,
    pub last_oracle_note: Option<crate::metaphysics::PetOracleNote>,
}

impl PetRuntime {
    pub fn new() -> Self {
        let state = PetState::load();
        let rename_input = state.pet_name.clone();
        Self {
            state,
            rename_input,
            mood_input: String::new(),
            toast_msg: String::new(),
            toast_is_err: false,
            last_oracle_note: None,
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

/// Custom GuoFeng animated pet portrait rendered on egui Painter.
pub fn draw_pet_canvas(
    ui: &mut egui::Ui,
    species: PetSpecies,
    stage: EvolutionStage,
    pet_name: &str,
    reduce_motion: bool,
) {
    let desired = Vec2::new(260.0, 220.0);
    let (rect, _) = ui.allocate_exact_size(desired, egui::Sense::hover());
    let painter = ui.painter_at(rect);
    let t = if reduce_motion {
        0.0_f32
    } else {
        ui.input(|i| i.time as f32)
    };
    let accent = species.accent();
    let center = Pos2::new(rect.center().x, rect.center().y - 6.0);

    // Spirit mirror background
    painter.rect(
        rect,
        Rounding::same(12.0),
        Color32::from_rgb(15, 22, 27),
        Stroke::new(1.5_f32, Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 140)),
    );

    // Outer lotus/moon halo
    let halo_r = 74.0 + (t * 1.6).sin() * 3.0;
    painter.circle_filled(
        center,
        halo_r,
        Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 20),
    );
    painter.circle_stroke(
        center,
        halo_r,
        Stroke::new(
            1.2_f32,
            Color32::from_rgba_unmultiplied(GOLD.r(), GOLD.g(), GOLD.b(), 110),
        ),
    );

    // Orbiting spirit motes for stage >= 1
    let orb_count = match stage.level {
        0 => 2,
        1 => 4,
        2 => 6,
        _ => 8,
    };
    for i in 0..orb_count {
        let ang = t * 0.9 + (i as f32) * (TAU / orb_count as f32);
        let p = Pos2::new(center.x + ang.cos() * 64.0, center.y + ang.sin() * 52.0);
        painter.circle_filled(
            p,
            if i % 2 == 0 { 3.5 } else { 2.3 },
            Color32::from_rgba_unmultiplied(GOLD_BRIGHT.r(), GOLD_BRIGHT.g(), GOLD_BRIGHT.b(), 180),
        );
    }

    // Bobbing motion
    let bob = (t * 2.2).sin() * 5.0;
    let body_c = Pos2::new(center.x, center.y + bob);

    if stage.level == 0 {
        // Primordial Spirit Egg
        painter.circle_filled(body_c, 34.0, Color32::from_rgb(235, 226, 206));
        painter.circle_stroke(body_c, 34.0, Stroke::new(2.0_f32, accent));
        // Glowing rune zigzag across egg
        let pts = [
            Pos2::new(body_c.x - 18.0, body_c.y - 4.0),
            Pos2::new(body_c.x - 6.0, body_c.y + 5.0),
            Pos2::new(body_c.x + 6.0, body_c.y - 6.0),
            Pos2::new(body_c.x + 18.0, body_c.y + 3.0),
        ];
        painter.add(egui::Shape::line(pts.to_vec(), Stroke::new(2.0_f32, accent)));
    } else {
        // Evolved spirit creature silhouette
        // Stage 3 transcendent halo
        if stage.level >= 3 {
            painter.circle_stroke(
                Pos2::new(body_c.x, body_c.y - 4.0),
                48.0,
                Stroke::new(2.0_f32, GOLD_BRIGHT),
            );
        }
        // Species-specific silhouette accents (ears / wings / shell / horns)
        match species {
            PetSpecies::InkFox => {
                // Fox ears
                let left_ear = vec![
                    Pos2::new(body_c.x - 24.0, body_c.y - 16.0),
                    Pos2::new(body_c.x - 18.0, body_c.y - 44.0),
                    Pos2::new(body_c.x - 4.0, body_c.y - 24.0),
                ];
                let right_ear = vec![
                    Pos2::new(body_c.x + 24.0, body_c.y - 16.0),
                    Pos2::new(body_c.x + 18.0, body_c.y - 44.0),
                    Pos2::new(body_c.x + 4.0, body_c.y - 24.0),
                ];
                painter.add(egui::Shape::convex_polygon(left_ear, accent, Stroke::new(1.2_f32, GOLD)));
                painter.add(egui::Shape::convex_polygon(right_ear, accent, Stroke::new(1.2_f32, GOLD)));
                // Swaying ink tail
                let tail_tip = Pos2::new(body_c.x + 42.0, body_c.y + 10.0 + (t * 3.0).sin() * 8.0);
                painter.line_segment([Pos2::new(body_c.x + 18.0, body_c.y + 16.0), tail_tip], Stroke::new(6.0_f32, accent));
                painter.circle_filled(tail_tip, 6.0, GOLD_BRIGHT);
            }
            PetSpecies::AzureCrane => {
                let wing_flap = (t * 2.8).sin() * 8.0;
                let lw = vec![
                    Pos2::new(body_c.x - 16.0, body_c.y),
                    Pos2::new(body_c.x - 56.0, body_c.y - 18.0 + wing_flap),
                    Pos2::new(body_c.x - 30.0, body_c.y + 16.0),
                ];
                let rw = vec![
                    Pos2::new(body_c.x + 16.0, body_c.y),
                    Pos2::new(body_c.x + 56.0, body_c.y - 18.0 + wing_flap),
                    Pos2::new(body_c.x + 30.0, body_c.y + 16.0),
                ];
                painter.add(egui::Shape::convex_polygon(lw, accent, Stroke::new(1.2_f32, GOLD_BRIGHT)));
                painter.add(egui::Shape::convex_polygon(rw, accent, Stroke::new(1.2_f32, GOLD_BRIGHT)));
            }
            PetSpecies::JadeTortoise => {
                // Jade hexagonal shell behind body
                painter.circle_filled(Pos2::new(body_c.x, body_c.y + 8.0), 34.0, Color32::from_rgb(28, 72, 68));
                painter.circle_stroke(Pos2::new(body_c.x, body_c.y + 8.0), 34.0, Stroke::new(2.0_f32, GOLD));
            }
            PetSpecies::BaiZe => {
                // Auspicious golden horns
                painter.line_segment(
                    [Pos2::new(body_c.x - 10.0, body_c.y - 24.0), Pos2::new(body_c.x - 24.0, body_c.y - 46.0)],
                    Stroke::new(3.0_f32, GOLD_BRIGHT),
                );
                painter.line_segment(
                    [Pos2::new(body_c.x + 10.0, body_c.y - 24.0), Pos2::new(body_c.x + 24.0, body_c.y - 46.0)],
                    Stroke::new(3.0_f32, GOLD_BRIGHT),
                );
            }
        }

        // Core spirit face/body
        painter.circle_filled(body_c, 28.0, Color32::from_rgb(240, 234, 218));
        painter.circle_stroke(body_c, 28.0, Stroke::new(2.0_f32, accent));
        // Expressive calm eyes
        painter.circle_filled(Pos2::new(body_c.x - 9.0, body_c.y - 2.0), 3.2, Color32::from_rgb(28, 32, 40));
        painter.circle_filled(Pos2::new(body_c.x + 9.0, body_c.y - 2.0), 3.2, Color32::from_rgb(28, 32, 40));
        // Gentle smile & cinnabar forehead mark
        painter.circle_filled(Pos2::new(body_c.x, body_c.y - 14.0), 2.5, Color32::from_rgb(198, 62, 54));
        painter.line_segment(
            [Pos2::new(body_c.x - 5.0, body_c.y + 8.0), Pos2::new(body_c.x + 5.0, body_c.y + 8.0)],
            Stroke::new(1.6_f32, Color32::from_rgb(90, 62, 50)),
        );
    }

    // Bottom nameplate inside mirror
    let label_rect = Rect::from_min_max(
        Pos2::new(rect.left() + 10.0, rect.bottom() - 28.0),
        Pos2::new(rect.right() - 10.0, rect.bottom() - 6.0),
    );
    painter.rect_filled(label_rect, Rounding::same(6.0), Color32::from_rgba_unmultiplied(10, 14, 18, 210));
    painter.text(
        label_rect.center(),
        egui::Align2::CENTER_CENTER,
        format!("{} · {}（{}）", pet_name, species.name(), stage.title),
        FontId::proportional(11.5),
        GOLD_BRIGHT,
    );
}

/// Actions returned from Pet Hall so `app.rs` can trigger backend growth confirm, local LLM, or celebration.
pub struct PetHallOutcome {
    pub celebrate: bool,
    pub confirm_micro_step: Option<(String, String)>,
    pub ask_local_llm: Option<String>,
    pub save_spark: Option<(String, String)>,
}

pub fn render_pet_hall(
    ui: &mut egui::Ui,
    pet_rt: &mut PetRuntime,
    fun: &mut FunState,
    market: &mut MarketState,
    snap: &ImmortalSnapshot,
    oracle_reading: &crate::metaphysics::MetaphysicsReading,
    reduce_motion: bool,
) -> PetHallOutcome {
    let mut outcome = PetHallOutcome {
        celebrate: false,
        confirm_micro_step: None,
        ask_local_llm: None,
        save_spark: None,
    };

    let species = PetState::derive_species(snap);
    let stage = pet_rt.state.evolution_stage(snap);

    // Header Banner
    theme::xianxia_card(ui, species.accent(), |ui| {
        ui.horizontal(|ui| {
            theme::draw_cinnabar_seal(ui, "灵", 34.0);
            ui.vertical(|ui| {
                ui.label(theme::kai_text("伴生灵宠 · 随身灵感书童", 21.0, GOLD_BRIGHT));
                ui.label(
                    RichText::new(
                        "随你的六维真实修为自然化形，吃丹药长灵智、巡藏经阁衔灵感、接住你的小情绪；忙时只打盹等你，永不饿死、绝不惩罚。",
                    )
                    .size(11.5)
                    .color(TEXT_PARCHMENT),
                );
            });
        });
        if !pet_rt.toast_msg.is_empty() {
            ui.add_space(6.0);
            let (bg, fg) = if pet_rt.toast_is_err {
                (CRIMSON_SOFT, GOLD)
            } else {
                (JADE_SOFT, JADE)
            };
            theme::pill(ui, &pet_rt.toast_msg, bg, fg);
        }
    });

    ui.add_space(10.0);

    // True 2-column responsive masonry: Left = Pet Canvas + 巡山灵感, Right = 投喂/夸夸/看摊 + 轻情绪树洞 (no dead-space gaps!)
    crate::responsive_two_cols!(
        ui,
        820.0,
        |left| {
            theme::xianxia_card(left, GOLD, |ui| {
            ui.horizontal(|ui| {
                draw_pet_canvas(
                    ui,
                    species,
                    stage,
                    &pet_rt.state.pet_name,
                    reduce_motion,
                );
                ui.add_space(8.0);
                ui.vertical(|ui| {
                    theme::pill(ui, species.name(), GOLD_SOFT, GOLD_BRIGHT);
                    ui.label(
                        RichText::new(species.aura_title())
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    ui.add_space(6.0);
                    ui.label(
                        RichText::new(format!(
                            "当前阶段：{} (Lv.{})",
                            stage.title, stage.level
                        ))
                        .size(13.0)
                        .color(JADE)
                        .strong(),
                    );
                    ui.label(
                        RichText::new(format!(
                            "亲密灵智：{} · 已喂灵丹 {} · 巡山 {} 次",
                            pet_rt.state.bond_xp, pet_rt.state.pills_fed, pet_rt.state.patrols_done
                        ))
                        .size(11.5)
                        .color(TEXT_MAIN),
                    );
                    if let Some(next_th) = stage.next_threshold {
                        ui.label(
                            RichText::new(format!("下一化形门槛：综合灵智 {next_th}"))
                                .size(11.0)
                                .color(TEXT_MUTED),
                        );
                    } else {
                        theme::pill(ui, "✨ 已达高阶化形护法", JADE_SOFT, JADE);
                    }
                    ui.add_space(8.0);
                    ui.horizontal(|ui| {
                        ui.add(
                            egui::TextEdit::singleline(&mut pet_rt.rename_input)
                                .desired_width(110.0)
                                .hint_text("灵宠名"),
                        );
                        if ui.small_button("改名").clicked() && !pet_rt.rename_input.trim().is_empty() {
                            pet_rt.state.pet_name = pet_rt.rename_input.trim().to_string();
                            pet_rt.state.save();
                            pet_rt.set_ok(format!("已为灵宠赐名「{}」", pet_rt.state.pet_name));
                        }
                    });
                });
            });
            ui.add_space(8.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::same(8.0))
                .show(ui, |ui| {
                    ui.label(
                        RichText::new(format!("💭 {} 说：{}", pet_rt.state.pet_name, pet_rt.state.mood_line))
                            .size(12.0)
                            .color(TEXT_PARCHMENT),
                    );
                });
            });

            left.add_space(10.0);
            theme::xianxia_card(left, VIOLET, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("🕊 巡山衔灵感（联动藏经阁）")
                            .size(14.5)
                            .color(VIOLET)
                            .strong(),
                    );
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if theme::gold_button(ui, "派灵宠衔回灵感玉简").clicked() {
                            let slip = pet_rt.state.patrol_for_inspiration(snap, market);
                            pet_rt.set_ok(format!("灵宠衔回新灵感：「{}」", slip.title));
                            outcome.celebrate = true;
                        }
                    });
                });
                ui.add_space(6.0);
                if pet_rt.state.inspirations.is_empty() {
                    ui.label(
                        RichText::new("点击右上角按钮，灵宠会结合你藏经阁里的书籍/文档/代码衔回一枚跨界微灵感。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                } else {
                    for slip in pet_rt.state.inspirations.iter().take(4) {
                        egui::Frame::none()
                            .fill(BG_CARD_ALT)
                            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                            .rounding(Rounding::same(8.0))
                            .inner_margin(egui::Margin::same(8.0))
                            .show(ui, |ui| {
                                ui.horizontal_wrapped(|ui| {
                                    theme::pill(ui, &slip.source_note, AZURE_SOFT, AZURE);
                                    ui.label(
                                        RichText::new(&slip.title)
                                            .size(12.5)
                                            .color(GOLD_BRIGHT)
                                            .strong(),
                                    );
                                });
                                ui.label(
                                    RichText::new(&slip.prompt)
                                        .size(11.5)
                                        .color(TEXT_PARCHMENT),
                                );
                            });
                        ui.add_space(5.0);
                    }
                }
            });
        },
        |right| {
            theme::xianxia_card(right, JADE, |ui| {
            ui.label(
                RichText::new("🍲 灵膳 / 丹药投喂（消耗药王灵厨实作品）")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            let available_pills: Vec<(String, String, u32)> = fun
                .refined_pills
                .iter()
                .filter(|p| p.count > 0)
                .map(|p| (p.name.clone(), p.grade.clone(), p.count))
                .collect();

            if available_pills.is_empty() {
                ui.label(
                    RichText::new(
                        "丹囊空空如也！先按 Ctrl+2 前往「仙途奇遇 · 药王丹房」开炉炼制丹药，即可回来投喂灵宠助其进化。",
                    )
                    .size(12.0)
                    .color(TEXT_MUTED),
                );
            } else {
                let mut feed_target: Option<String> = None;
                for (name, grade, cnt) in &available_pills {
                    ui.horizontal(|ui| {
                        theme::pill(ui, grade, GOLD_SOFT, GOLD);
                        ui.label(
                            RichText::new(format!("{} × {}", name, cnt))
                                .size(12.5)
                                .color(TEXT_MAIN),
                        );
                        if theme::jade_button(ui, "投喂 1 枚").clicked() {
                            feed_target = Some(name.clone());
                        }
                    });
                }
                if let Some(pname) = feed_target {
                    match pet_rt.state.feed_pill(fun, &pname) {
                        Ok(msg) => {
                            pet_rt.set_ok(msg);
                            outcome.celebrate = true;
                        }
                        Err(e) => pet_rt.set_err(e),
                    }
                }
            }

            ui.add_space(10.0);
            ui.separator();
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("☀ 灵宠暖心夸夸（零压力正能量充电）")
                        .size(13.5)
                        .color(JADE)
                        .strong(),
                );
                theme::pill(
                    ui,
                    &format!("已充电 {} 次", pet_rt.state.cheers_received),
                    JADE_SOFT,
                    JADE,
                );
            });
            ui.horizontal_wrapped(|ui| {
                if theme::jade_button(ui, "☀ 听灵宠夸夸 (+5 羁绊)").clicked() {
                    let cheer = pet_rt.state.receive_positive_cheer();
                    pet_rt.set_ok(format!("{}：{}", pet_rt.state.pet_name, cheer));
                    outcome.celebrate = true;
                }
                if ui.button("🖐 摸摸头安抚 (+3 羁绊)").clicked() {
                    let msg = pet_rt.state.pet_companion(species);
                    pet_rt.set_ok(msg);
                    outcome.celebrate = true;
                }
                if ui.button("🔮 观象衔笺 (+3 羁绊)").clicked() {
                    let note = crate::metaphysics::deduce_pet_oracle_note(
                        species,
                        &pet_rt.state.pet_name,
                        oracle_reading,
                    );
                    pet_rt.state.bond_xp += 3;
                    pet_rt.state.mood_line = format!("观你今日命盘，特意衔来「{}」！", note.title);
                    pet_rt.state.save();
                    pet_rt.set_ok(format!("{}已为你推演并衔回专属天机笺！", pet_rt.state.pet_name));
                    pet_rt.last_oracle_note = Some(note);
                    outcome.celebrate = true;
                }
                if ui.button("🌐 导出灵宠图鉴名片 (PET_CARD.html)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match pet_rt.state.export_pet_card_html(snap, &base) {
                        Ok(path) => {
                            crate::cosmos::open_path_in_os(&path.display().to_string());
                            pet_rt.set_ok(format!(
                                "灵宠图鉴名片已生成并在浏览器打开（门户将自动收录）：{}",
                                path.display()
                            ));
                            outcome.celebrate = true;
                        }
                        Err(e) => pet_rt.set_err(e),
                    }
                }
            });
            let pet_nudge = crate::metaphysics::deduce_pet_oracle_nudge(
                species,
                &pet_rt.state.pet_name,
                oracle_reading,
            );
            ui.add_space(6.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, JADE.gamma_multiply(0.5)))
                .rounding(Rounding::same(8.0_f32))
                .inner_margin(egui::Margin::same(8.0_f32))
                .show(ui, |ui| {
                    ui.label(
                        RichText::new(format!("🐾 今日命盘悄悄话：{}", pet_nudge.whisper))
                            .size(11.8)
                            .color(TEXT_MAIN),
                    );
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("📋 复制 3 句灵宠微文案").clicked() {
                            ui.ctx().copy_text(pet_nudge.micro_posts.join("\n\n"));
                            pet_rt.set_ok("📋 已复制 3 句灵宠微文案（朋友圈/小红书/即刻通用）！".to_string());
                        }
                        if ui.small_button("⚡ 悄悄话入灵光匣").clicked() {
                            outcome.save_spark =
                                Some((pet_nudge.whisper.clone(), "灵宠命盘悄悄话".to_string()));
                            pet_rt.set_ok("已将灵宠今日命盘悄悄话收入灵光匣！".to_string());
                            outcome.celebrate = true;
                        }
                    });
                });
            let theater = crate::metaphysics::deduce_pet_mini_theater(
                species,
                &pet_rt.state.pet_name,
                oracle_reading,
            );
            ui.add_space(6.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, GOLD.gamma_multiply(0.5)))
                .rounding(Rounding::same(8.0_f32))
                .inner_margin(egui::Margin::same(8.0_f32))
                .show(ui, |ui| {
                    ui.label(
                        RichText::new(format!("🎭 灵宠今日小剧场：{}", theater.scene_line))
                            .size(11.6)
                            .color(GOLD_BRIGHT),
                    );
                    ui.label(
                        RichText::new(&theater.question_prompt)
                            .size(11.4)
                            .color(TEXT_PARCHMENT),
                    );
                    ui.add_space(3.0);
                    if ui.small_button("✨ 接住灵宠递来的灵感（+亲密度）").clicked() {
                        pet_rt.state.bond_xp = pet_rt.state.bond_xp.saturating_add(4);
                        pet_rt.state.cheers_received = pet_rt.state.cheers_received.saturating_add(1);
                        pet_rt.state.save();
                        outcome.save_spark =
                            Some((theater.spark_text.clone(), "灵宠小剧场".to_string()));
                        pet_rt.set_ok("✨ 已接住灵宠递来的灵感并收入灵光匣，亲密度 +4！".to_string());
                        outcome.celebrate = true;
                    }
                });
            if let Some(note) = pet_rt.last_oracle_note.clone() {
                ui.add_space(6.0);
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, VIOLET.gamma_multiply(0.55)))
                    .rounding(Rounding::same(8.0_f32))
                    .inner_margin(egui::Margin::same(9.0_f32))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new(&note.title).size(12.5).color(GOLD_BRIGHT).strong());
                            theme::pill(ui, &note.tag, GOLD_SOFT, GOLD);
                        });
                        ui.label(RichText::new(&note.body).size(11.5).color(TEXT_PARCHMENT));
                        ui.add_space(4.0);
                        if ui.small_button("⚡ 将天机笺收入灵光匣").clicked() {
                            outcome.save_spark = Some((note.spark_text.clone(), "灵宠观象笺".to_string()));
                            pet_rt.set_ok(format!("已将「{}」收入灵光匣！", note.title));
                            outcome.celebrate = true;
                        }
                    });
            }
            ui.add_space(10.0);
            ui.separator();
            ui.add_space(6.0);
            ui.label(
                RichText::new("🏮 灵宠帮看摊（联动下山市集）")
                    .size(13.5)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            if let Some(ref mut stall) = market.user_stall {
                ui.label(
                    RichText::new(format!("当前摊位「{}」吆喝语：{}", stall.name, stall.slogan))
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
                if ui.small_button("📣 让灵宠换一句仙气吆喝语").clicked() {
                    let new_slogan = pet_rt.state.craft_stall_slogan(species);
                    stall.slogan = new_slogan.clone();
                    market.save();
                    pet_rt.set_ok(format!("灵宠已帮你更新摊位招牌吆喝语：{}", new_slogan));
                    outcome.celebrate = true;
                }
            } else {
                ui.label(
                    RichText::new("按 Ctrl+3 在「下山市集」开立个人摊位后，灵宠即可帮你看摊吆喝。")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            }
            });

            right.add_space(10.0);
            theme::xianxia_card(right, AZURE, |ui| {
            ui.label(
                RichText::new("💬 轻情绪树洞 · 3 分钟破冰小事")
                    .size(14.5)
                    .color(AZURE)
                    .strong(),
            );
            ui.label(
                RichText::new("卡壳、拖延、心烦或累了？随手吐槽一句，灵宠帮你拆成一件 3 分钟能做完的小事。")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut pet_rt.mood_input)
                        .desired_width(240.0)
                        .hint_text("例：今天写代码卡住了有点烦 / 帮我从藏经阁找点灵感..."),
                );
                if theme::jade_button(ui, "跟灵宠聊聊").clicked() && !pet_rt.mood_input.trim().is_empty() {
                    let msg = pet_rt.mood_input.trim().to_string();
                    pet_rt.mood_input.clear();
                    let (_reply, stitle, _sbody) = pet_rt.state.respond_to_mood(&msg);
                    pet_rt.set_ok(format!("灵宠为你生成了「{}」", stitle));
                    outcome.celebrate = true;
                }
                if theme::gold_button(ui, "🧠 本地AI读阁回话").clicked() {
                    let msg = if pet_rt.mood_input.trim().is_empty() {
                        "结合我藏经阁里的内容，给我今天一个 3 分钟就能起步的灵感吧".to_string()
                    } else {
                        let m = pet_rt.mood_input.trim().to_string();
                        pet_rt.mood_input.clear();
                        m
                    };
                    let prompt = pet_rt.state.build_vault_llm_prompt(species, market, &msg);
                    pet_rt.set_ok("已唤醒本地大模型结合藏经阁内容为灵宠生成回话...".into());
                    outcome.ask_local_llm = Some(prompt);
                }
            });

            if !pet_rt.state.last_micro_step_title.is_empty() {
                ui.add_space(8.0);
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, JADE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.label(
                            RichText::new(&pet_rt.state.last_micro_step_title)
                                .size(13.0)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        ui.label(
                            RichText::new(&pet_rt.state.last_micro_step_body)
                                .size(12.0)
                                .color(TEXT_PARCHMENT),
                        );
                        ui.add_space(6.0);
                        if theme::gold_button(ui, "✓ 我已实际完成这 3 分钟小事（+8 心境）").clicked() {
                            outcome.confirm_micro_step = Some((
                                pet_rt.state.last_micro_step_title.clone(),
                                pet_rt.state.last_micro_step_body.clone(),
                            ));
                            outcome.celebrate = true;
                        }
                    });
            }
            });
        },
    );

    outcome
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::market::AssetCategory;
    use crate::models::{GrowthDimension, GrowthSummary};

    fn snap_with_dims(dims: &[(&str, i64)], total: i64) -> ImmortalSnapshot {
        let mut s = ImmortalSnapshot::default();
        s.growth_summary = Some(GrowthSummary {
            total_score: total,
            dimensions: dims
                .iter()
                .map(|(k, sc)| GrowthDimension {
                    key: (*k).into(),
                    score: *sc,
                    ..Default::default()
                })
                .collect(),
            ..Default::default()
        });
        s
    }

    #[test]
    fn species_derives_from_dominant_real_dimensions() {
        let fox_snap = snap_with_dims(&[("linggan", 40), ("lingli", 30), ("tipo", 5)], 75);
        assert_eq!(PetState::derive_species(&fox_snap), PetSpecies::InkFox);

        let crane_snap = snap_with_dims(&[("yangqi", 50), ("xinjing", 35), ("liliang", 10)], 95);
        assert_eq!(PetState::derive_species(&crane_snap), PetSpecies::AzureCrane);

        let bal_snap = snap_with_dims(&[("linggan", 20), ("yangqi", 20), ("tipo", 20)], 60);
        assert_eq!(PetState::derive_species(&bal_snap), PetSpecies::BaiZe);
    }

    #[test]
    fn evolution_stages_scale_with_bond_and_cultivation() {
        let mut pet = PetState::default(); // bond_xp = 10
        let s0 = snap_with_dims(&[], 0);
        assert_eq!(pet.evolution_stage(&s0).level, 0);
        pet.bond_xp = 50;
        assert_eq!(pet.evolution_stage(&s0).level, 1);
        let s_high = snap_with_dims(&[], 600); // +200 resonance
        assert_eq!(pet.evolution_stage(&s_high).level, 3);
    }

    #[test]
    fn feed_pill_consumes_alchemy_pouch_and_boosts_bond() {
        let mut fun = FunState::default();
        fun.record_pill("万道合元丹", "天品 · 融通", "测试");
        let mut pet = PetState::default();
        let before = pet.bond_xp;
        assert!(pet.feed_pill(&mut fun, "万道合元丹").is_ok());
        assert_eq!(pet.bond_xp, before + 35);
        assert_eq!(pet.pills_fed, 1);
        // Second feed should fail since pouch now has 0
        assert!(pet.feed_pill(&mut fun, "万道合元丹").is_err());
    }

    #[test]
    fn patrol_uses_real_scripture_vault_items() {
        let snap = snap_with_dims(&[("linggan", 30)], 30);
        let mut market = MarketState::default();
        market
            .add_vault_item("《Rust 异步实战》", AssetCategory::Code, "测试", "", "", "自创")
            .unwrap();
        let mut pet = PetState::default();
        let slip = pet.patrol_for_inspiration(&snap, &market);
        assert!(slip.title.contains("Rust 异步实战"));
        assert_eq!(pet.inspirations.len(), 1);
    }

    #[test]
    fn pet_positive_cheer_boosts_mood_and_bond() {
        let mut pet = PetState::default();
        let before = pet.bond_xp;
        let c1 = pet.receive_positive_cheer();
        let c2 = pet.receive_positive_cheer();
        assert_ne!(c1, c2);
        assert_eq!(pet.cheers_received, 2);
        assert_eq!(pet.bond_xp, before + 10);
        assert_eq!(pet.mood_line, c2);
    }

    #[test]
    fn export_pet_card_html_writes_species_stage_and_cheer() {
        let mut pet = PetState::default();
        pet.pet_name = "星尘小狐".into();
        let cheer = pet.receive_positive_cheer();
        let snap = ImmortalSnapshot::default();
        let tmp = std::env::temp_dir().join("muse_pet_card_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = pet.export_pet_card_html(&snap, &tmp).expect("pet card exported");
        assert!(path.exists());
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("星尘小狐"));
        assert!(html.contains("白泽瑞兽"));
        assert!(html.contains(cheer));
        assert!(html.contains("og:title"));
        assert!(html.contains("togglePetTheme"));
        assert!(html.contains("PORTAL.html"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn pet_secret_pill_bonus_and_petting_interaction_work() {
        let mut pet = PetState::default();
        let mut fun = FunState::default();
        fun.record_pill("九霄剑心造物丹", "绝品 · 稀有秘方", "三绝合一");
        fun.record_pill("玄冬温阳丹", "仙品 · 冬季限定", "岁寒生光");

        let before = pet.bond_xp;
        let msg_rare = pet.feed_pill(&mut fun, "九霄剑心造物丹").unwrap();
        assert!(msg_rare.contains("+58"));
        assert_eq!(pet.bond_xp, before + 58);

        let msg_season = pet.feed_pill(&mut fun, "玄冬温阳丹").unwrap();
        assert!(msg_season.contains("+48"));
        assert_eq!(pet.bond_xp, before + 58 + 48);

        let pet_msg = pet.pet_companion(PetSpecies::InkFox);
        assert!(pet_msg.contains("+3"));
        assert_eq!(pet.pets_count, 1);
    }
}

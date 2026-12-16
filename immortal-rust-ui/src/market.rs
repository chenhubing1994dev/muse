use crate::adventure::{self, AdventureRuntime};
use crate::creator::{self, CreatorRuntime};
use crate::fellowship::{self, FellowshipRuntime};
use crate::models::ImmortalSnapshot;
use crate::theme::{
    self, AZURE, AZURE_SOFT, BG_CARD_ALT, BORDER_SUBTLE, CRIMSON, CRIMSON_SOFT, GOLD, GOLD_BRIGHT,
    GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, RichText, Rounding, Stroke, Vec2};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum AssetCategory {
    Book,
    Doc,
    Code,
    Treasure,
}

impl AssetCategory {
    pub fn label(self) -> &'static str {
        match self {
            Self::Book => "典籍书籍",
            Self::Doc => "道法文档",
            Self::Code => "阵法代码",
            Self::Treasure => "私家珍藏",
        }
    }

    pub fn all() -> [Self; 4] {
        [Self::Book, Self::Doc, Self::Code, Self::Treasure]
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum StallTier {
    BlueStone,
    BambooShop,
    ImmortalPavilion,
}

impl StallTier {
    pub fn name(self) -> &'static str {
        match self {
            Self::BlueStone => "青石散摊",
            Self::BambooShop => "紫竹雅铺",
            Self::ImmortalPavilion => "仙阁寄售",
        }
    }

    pub fn stall_fee(self) -> i64 {
        match self {
            Self::BlueStone => 20,
            Self::BambooShop => 60,
            Self::ImmortalPavilion => 150,
        }
    }

    pub fn max_slots(self) -> usize {
        match self {
            Self::BlueStone => 3,
            Self::BambooShop => 10,
            Self::ImmortalPavilion => 30,
        }
    }

    pub fn tax_pct(self) -> i64 {
        match self {
            Self::BlueStone => 8,
            Self::BambooShop => 5,
            Self::ImmortalPavilion => 3,
        }
    }

    pub fn perk_desc(self) -> &'static str {
        match self {
            Self::BlueStone => "入门市集地摊 · 最多上架 3 件 · 平台灵税 8%",
            Self::BambooShop => "自定义雅致招牌 · 最多上架 10 件 · 平台灵税 5%",
            Self::ImmortalPavilion => "坊市置顶寄售阁 · 最多上架 30 件 · 平台灵税 3%",
        }
    }

    pub fn all() -> [Self; 3] {
        [Self::BlueStone, Self::BambooShop, Self::ImmortalPavilion]
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VaultItem {
    pub id: String,
    pub title: String,
    pub category: AssetCategory,
    pub summary: String,
    pub resource_ref: String,
    pub tags: String,
    pub source_label: String,
    pub acquired_at_epoch: u64,
    #[serde(default)]
    pub pinned: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UserStall {
    pub stall_id: String,
    pub name: String,
    pub slogan: String,
    pub tier: StallTier,
    pub opened_at_epoch: u64,
    pub renewal_count: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketListing {
    pub listing_id: String,
    pub stall_name: String,
    pub seller_badge: String,
    pub is_user_listing: bool,
    pub title: String,
    pub category: AssetCategory,
    pub summary: String,
    pub resource_ref: String,
    pub price_stones: i64,
    pub tax_pct: i64,
    pub sold_count: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LedgerEntry {
    pub timestamp_epoch: u64,
    pub kind: String,
    pub delta_stones: i64,
    pub platform_fee: i64,
    pub note: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StallSharePack {
    pub format_version: String,
    pub stall_name: String,
    pub slogan: String,
    pub tier_name: String,
    pub listings: Vec<MarketListing>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct MarketState {
    pub vault: Vec<VaultItem>,
    pub user_stall: Option<UserStall>,
    pub user_listings: Vec<MarketListing>,
    pub imported_listings: Vec<MarketListing>,
    pub purchased_listing_ids: Vec<String>,
    pub ledger: Vec<LedgerEntry>,
    pub total_spent_stones: i64,
    pub total_earned_sales_stones: i64,
    pub total_platform_stall_fees: i64,
    pub total_platform_trade_tax: i64,
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

pub fn cached_official_listings() -> &'static [MarketListing] {
    static CACHE: std::sync::OnceLock<Vec<MarketListing>> = std::sync::OnceLock::new();
    CACHE.get_or_init(builtin_official_listings)
}

pub fn builtin_official_listings() -> Vec<MarketListing> {
    vec![
        MarketListing {
            listing_id: "official_yaowang_herbs_01".into(),
            stall_name: "药王丹宗 · 本草典籍摊".into(),
            seller_badge: "坊市官营".into(),
            is_user_listing: false,
            title: "《青囊本草养生与作息调律手札》".into(),
            category: AssetCategory::Book,
            summary: "梳理四季起居、护眼拉伸与轻断食节律，附 7 日温和养气清单。".into(),
            resource_ref: "sect://yaowang_dan/qingnang_handbook.md".into(),
            price_stones: 25,
            tax_pct: 5,
            sold_count: 0,
        },
        MarketListing {
            listing_id: "official_tianji_rust_02".into(),
            stall_name: "天机器宗 · 阵法代码铺".into(),
            seller_badge: "坊市官营".into(),
            is_user_listing: false,
            title: "《Rust + egui 本地桌面阵法脚手架》".into(),
            category: AssetCategory::Code,
            summary: "涵盖异步 Worker 线程、主题配色系统与零警告释放构建范式。".into(),
            resource_ref: "repo://immortal-rust-ui/src/theme.rs".into(),
            price_stones: 40,
            tax_pct: 5,
            sold_count: 0,
        },
        MarketListing {
            listing_id: "official_wendao_sop_03".into(),
            stall_name: "问道书院 · 玉简文库摊".into(),
            seller_badge: "坊市官营".into(),
            is_user_listing: false,
            title: "《个人知识库双链复盘与周度悟道 SOP》".into(),
            category: AssetCategory::Doc,
            summary: "把碎片灵感沉淀为可检索体系的 Markdown 模板与复盘问题集。".into(),
            resource_ref: "sect://wendao/weekly_review_sop.md".into(),
            price_stones: 30,
            tax_pct: 5,
            sold_count: 0,
        },
        MarketListing {
            listing_id: "official_chengxin_focus_04".into(),
            stall_name: "澄心剑阁 · 静修珍藏铺".into(),
            seller_badge: "坊市官营".into(),
            is_user_listing: false,
            title: "《四息吐纳与深度工作防走神私藏清单》".into(),
            category: AssetCategory::Treasure,
            summary: "25 分钟聚灵心法配套环境自查表与情绪降噪锦囊。".into(),
            resource_ref: "sect://chengxin/deep_focus_kit.md".into(),
            price_stones: 20,
            tax_pct: 5,
            sold_count: 0,
        },
        MarketListing {
            listing_id: "official_yaowang_prompt_05".into(),
            stall_name: "药王丹宗 · 本草典籍摊".into(),
            seller_badge: "坊市官营".into(),
            is_user_listing: false,
            title: "《本地大模型提示词炼丹与结构化输出秘录》".into(),
            category: AssetCategory::Doc,
            summary: "面向 Ollama / vLLM 的低幻觉系统提示词与验证清单。".into(),
            resource_ref: "sect://yaowang_dan/local_llm_prompts.md".into(),
            price_stones: 35,
            tax_pct: 5,
            sold_count: 0,
        },
        MarketListing {
            listing_id: "official_tianji_py_06".into(),
            stall_name: "天机器宗 · 阵法代码铺".into(),
            seller_badge: "坊市官营".into(),
            is_user_listing: false,
            title: "《Python 本地文件与 Git 证据采集脚本集》".into(),
            category: AssetCategory::Code,
            summary: "零云端依赖的本地工作成果扫描、哈希校验与脱敏导出范例。".into(),
            resource_ref: "repo://src/muse/immortal_ecosystem.py".into(),
            price_stones: 45,
            tax_pct: 5,
            sold_count: 0,
        },
    ]
}

impl MarketState {
    pub fn storage_dir() -> PathBuf {
        std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"))
    }

    pub fn storage_path() -> PathBuf {
        Self::storage_dir().join("immortal_market_state.json")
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

    /// Honestly derives total Spirit Stones earned from real cultivation score and completed meditation.
    /// Includes an 80-stone welcome grant so new cultivators can open a starter BlueStone stall.
    pub fn earned_from_cultivation(snap: &ImmortalSnapshot, meditation_completed: u32) -> i64 {
        let score = snap
            .growth_summary
            .as_ref()
            .map(|g| g.total_score.max(0))
            .unwrap_or(0);
        80 + score * 2 + (meditation_completed as i64) * 15
    }

    pub fn available_stones(&self, snap: &ImmortalSnapshot, meditation_completed: u32) -> i64 {
        (Self::earned_from_cultivation(snap, meditation_completed)
            + self.total_earned_sales_stones
            - self.total_spent_stones)
            .max(0)
    }

    pub fn add_vault_item(
        &mut self,
        title: &str,
        category: AssetCategory,
        summary: &str,
        resource_ref: &str,
        tags: &str,
        source_label: &str,
    ) -> Result<VaultItem, String> {
        let clean_title = title.trim();
        if clean_title.is_empty() {
            return Err("藏品标题不能为空".into());
        }
        let item = VaultItem {
            id: format!("vault_{}_{}", now_epoch(), self.vault.len() + 1),
            title: clean_title.to_string(),
            category,
            summary: if summary.trim().is_empty() {
                "收入藏经阁的私家珍藏典籍".to_string()
            } else {
                summary.trim().to_string()
            },
            resource_ref: resource_ref.trim().to_string(),
            tags: tags.trim().to_string(),
            source_label: source_label.to_string(),
            acquired_at_epoch: now_epoch(),
            pinned: false,
        };
        self.vault.insert(0, item.clone());
        self.save();
        Ok(item)
    }

    pub fn open_or_upgrade_stall(
        &mut self,
        tier: StallTier,
        name: &str,
        slogan: &str,
        available_stones: i64,
    ) -> Result<String, String> {
        let clean_name = name.trim();
        if clean_name.is_empty() {
            return Err("请先给你的摊位取个响亮的招牌名".into());
        }
        let fee = tier.stall_fee();
        if available_stones < fee {
            return Err(format!(
                "灵石不足：开设/续期「{}」需缴纳平台摊位费 {} 灵石，当前可用 {} 灵石（完成修炼或打坐可获灵石）",
                tier.name(),
                fee,
                available_stones
            ));
        }

        let is_upgrade_or_renew = self.user_stall.is_some();
        let next_renewal = self
            .user_stall
            .as_ref()
            .map(|s| s.renewal_count + 1)
            .unwrap_or(1);
        let stall = UserStall {
            stall_id: format!("stall_{}", now_epoch()),
            name: clean_name.to_string(),
            slogan: if slogan.trim().is_empty() {
                "真诚分享，童叟无欺，以道会友".to_string()
            } else {
                slogan.trim().to_string()
            },
            tier,
            opened_at_epoch: now_epoch(),
            renewal_count: next_renewal,
        };

        self.total_spent_stones += fee;
        self.total_platform_stall_fees += fee;
        self.ledger.insert(
            0,
            LedgerEntry {
                timestamp_epoch: now_epoch(),
                kind: if is_upgrade_or_renew {
                    "摊位升级/续期费".into()
                } else {
                    "开摊平台摊位费".into()
                },
                delta_stones: -fee,
                platform_fee: fee,
                note: format!("「{}」({}) 缴纳平台摊位费 {} 灵石", stall.name, tier.name(), fee),
            },
        );
        // Update stall name & tax on existing user listings
        for listing in &mut self.user_listings {
            listing.stall_name = stall.name.clone();
            listing.tax_pct = tier.tax_pct();
        }
        self.user_stall = Some(stall.clone());
        self.save();
        Ok(format!(
            "已{}「{}」（{}），缴纳平台摊位费 {} 灵石，当前货架上限 {} 件",
            if is_upgrade_or_renew { "升级/续期" } else { "开立" },
            stall.name,
            tier.name(),
            fee,
            tier.max_slots()
        ))
    }

    pub fn list_vault_item_on_stall(
        &mut self,
        vault_id: &str,
        price_stones: i64,
    ) -> Result<String, String> {
        let Some(stall) = self.user_stall.clone() else {
            return Err("请先在下山市集开立摊位（缴纳摊位费）后再上架藏品".into());
        };
        if self.user_listings.len() >= stall.tier.max_slots() {
            return Err(format!(
                "当前「{}」货架已满（上限 {} 件），可升级摊位或下架旧藏品",
                stall.tier.name(),
                stall.tier.max_slots()
            ));
        }
        let price = price_stones.clamp(1, 9999);
        let Some(item) = self.vault.iter().find(|v| v.id == vault_id).cloned() else {
            return Err("未在藏经阁中找到该藏品".into());
        };
        let listing = MarketListing {
            listing_id: format!("list_{}_{}", now_epoch(), self.user_listings.len() + 1),
            stall_name: stall.name.clone(),
            seller_badge: format!("我的摊位 · {}", stall.tier.name()),
            is_user_listing: true,
            title: item.title.clone(),
            category: item.category,
            summary: item.summary.clone(),
            resource_ref: item.resource_ref.clone(),
            price_stones: price,
            tax_pct: stall.tier.tax_pct(),
            sold_count: 0,
        };
        self.user_listings.insert(0, listing);
        self.save();
        Ok(format!(
            "已将藏经阁藏品「{}」下山上架至「{}」，定价 {} 灵石（成交灵税 {}%）",
            item.title,
            stall.name,
            price,
            stall.tier.tax_pct()
        ))
    }

    pub fn unlist_user_listing(&mut self, listing_id: &str) {
        self.user_listings.retain(|l| l.listing_id != listing_id);
        self.save();
    }

    pub fn buy_listing(
        &mut self,
        listing: &MarketListing,
        available_stones: i64,
    ) -> Result<String, String> {
        if listing.is_user_listing {
            return Err("这是你自己摊位的藏品，无需重复购买".into());
        }
        if self
            .purchased_listing_ids
            .iter()
            .any(|id| id == &listing.listing_id)
        {
            return Err(format!("「{}」已在你的藏经阁中，无需重复购入", listing.title));
        }
        if available_stones < listing.price_stones {
            return Err(format!(
                "灵石不足：购入「{}」需 {} 灵石，当前可用 {} 灵石",
                listing.title, listing.price_stones, available_stones
            ));
        }
        let platform_tax = ((listing.price_stones * listing.tax_pct) / 100).max(1);
        self.total_spent_stones += listing.price_stones;
        self.total_platform_trade_tax += platform_tax;
        self.purchased_listing_ids.push(listing.listing_id.clone());
        self.ledger.insert(
            0,
            LedgerEntry {
                timestamp_epoch: now_epoch(),
                kind: "坊市购入典籍".into(),
                delta_stones: -listing.price_stones,
                platform_fee: platform_tax,
                note: format!(
                    "购入「{}」（{}，含平台灵税 {} 灵石）并自动收入藏经阁",
                    listing.title, listing.stall_name, platform_tax
                ),
            },
        );
        self.vault.insert(
            0,
            VaultItem {
                id: format!("bought_{}_{}", now_epoch(), self.vault.len() + 1),
                title: listing.title.clone(),
                category: listing.category,
                summary: listing.summary.clone(),
                resource_ref: listing.resource_ref.clone(),
                tags: format!("市集购入,{}", listing.category.label()),
                source_label: format!("市集购入 · {}", listing.stall_name),
                acquired_at_epoch: now_epoch(),
                pinned: false,
            },
        );
        self.save();
        Ok(format!(
            "已花费 {} 灵石（含平台灵税 {}）购入「{}」，自动收入藏经阁！",
            listing.price_stones, platform_tax, listing.title
        ))
    }

    pub fn toggle_vault_pin(&mut self, item_id: &str) -> Option<bool> {
        let item = self.vault.iter_mut().find(|v| v.id == item_id)?;
        item.pinned = !item.pinned;
        let state = item.pinned;
        self.save();
        Some(state)
    }

    pub fn draw_random_vault_item(&self, seed: usize) -> Option<&VaultItem> {
        if self.vault.is_empty() {
            return None;
        }
        Some(&self.vault[seed % self.vault.len()])
    }

    /// Exports a public-safe browsable HTML Scripture Vault Bookshelf (`creator_shop/VAULT_INDEX.html`)
    /// with category pills, live keyword filtering, dark/paper theme sync, and OpenGraph meta,
    /// hiding local filesystem paths for privacy.
    pub fn export_vault_index_html(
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
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建藏经阁目录失败: {e}"))?;
        let mut ordered: Vec<&VaultItem> = self.vault.iter().collect();
        ordered.sort_by_key(|v| !v.pinned);
        let cards_html = if ordered.is_empty() {
            "<p class=\"empty\">藏经阁书架尚空，收录你的第一份笔记、模板或工具后即可一键生成公开书架！</p>".to_string()
        } else {
            ordered
                .iter()
                .map(|v| {
                    let cat_key = match v.category {
                        AssetCategory::Book => "book",
                        AssetCategory::Doc => "doc",
                        AssetCategory::Code => "code",
                        AssetCategory::Treasure => "treasure",
                    };
                    let pin_badge = if v.pinned {
                        "<span class=\"pin\">★ 镇阁推荐</span>"
                    } else {
                        ""
                    };
                    let safe_link = if v.resource_ref.starts_with("https://")
                        || v.resource_ref.starts_with("http://")
                    {
                        format!(
                            "<a class=\"ext\" href=\"{}\" target=\"_blank\" rel=\"noopener noreferrer\">🔗 查看公开链接</a>",
                            esc(&v.resource_ref)
                        )
                    } else {
                        String::new()
                    };
                    let tags_html = if v.tags.trim().is_empty() {
                        String::new()
                    } else {
                        format!("<span class=\"tags\">🏷 {}</span>", esc(v.tags.trim()))
                    };
                    format!(
                        "<article class=\"item{pin_cls}\" data-cat=\"{cat_key}\"><div class=\"top\">{pin_badge}<span class=\"cat\">{cat}</span>{tags}</div><h3>{title}</h3><p>{summary}</p>{link}</article>",
                        pin_cls = if v.pinned { " pinned" } else { "" },
                        cat_key = cat_key,
                        pin_badge = pin_badge,
                        cat = esc(v.category.label()),
                        tags = tags_html,
                        title = esc(&v.title),
                        summary = esc(&v.summary),
                        link = safe_link,
                    )
                })
                .collect::<Vec<_>>()
                .join("\n      ")
        };
        let vault_meta = crate::cosmos::social_meta_head_tags(
            "万道藏经阁 · 公开数字资产书架",
            &format!("收录 {} 件真实可复用的笔记、代码工具、模板与灵感珍藏。", self.vault.len()),
        );
        let html = format!(
            r#"<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>万道藏经阁 · 公开数字资产书架</title>
{vault_meta}
<style>
  :root {{ --bg:#0c0f16; --card:#151b26; --gold:#e8c470; --jade:#5cd1a4; --text:#f0f3f9; --muted:#9aa8be; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:32px 20px 56px; background:radial-gradient(circle at top,#1a2436 0%,var(--bg) 68%);
          color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; transition:background 0.2s, color 0.2s; }}
  body.paper {{ background:#f6f1e4; color:#2b261d; }}
  body.paper h1, body.paper .item h3 {{ color:#8c5e14; }}
  body.paper .sub, body.paper .tags, body.paper footer {{ color:#574d3d; }}
  body.paper .item {{ background:#fffdf7; border-color:rgba(140,94,20,0.24); }}
  body.paper .item p {{ color:#3b3326; }}
  body.paper .search, body.paper .cat-btn {{ background:#fffdf7; color:#2b261d; border-color:rgba(140,94,20,0.28); }}
  body.paper .cat-btn.active {{ background:#8c5e14; color:#fffaf0; border-color:#8c5e14; }}
  .wrap {{ max-width:920px; margin:0 auto; }}
  header {{ text-align:center; margin-bottom:24px; }}
  .badge {{ display:inline-block; padding:4px 14px; border-radius:999px; font-size:12px;
            background:rgba(232,196,112,0.14); color:var(--gold); border:1px solid rgba(232,196,112,0.35); }}
  h1 {{ margin:12px 0 8px; font-size:30px; color:var(--gold); }}
  .sub {{ color:var(--muted); font-size:14px; margin:0; }}
  .toolbar {{ margin-top:16px; display:flex; justify-content:center; gap:8px; flex-wrap:wrap; }}
  .cat-btn {{ cursor:pointer; padding:5px 13px; border-radius:999px; border:1px solid rgba(255,255,255,0.14); background:#131823; color:#b8c4d4; font-size:12.5px; font-weight:600; }}
  .cat-btn.active {{ background:rgba(232,196,112,0.22); color:var(--gold); border-color:rgba(232,196,112,0.62); }}
  .search {{ width:100%; max-width:460px; margin:16px auto 0; display:block; padding:10px 14px; border-radius:12px;
             border:1px solid rgba(255,255,255,0.14); background:#131823; color:var(--text); font-size:13.5px; outline:none; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:14px; margin-top:22px; }}
  .item {{ background:var(--card); border:1px solid rgba(232,196,112,0.24); border-radius:14px; padding:18px; }}
  .item.pinned {{ border-color:rgba(232,196,112,0.7); box-shadow:0 8px 24px rgba(232,196,112,0.1); }}
  .top {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:8px; }}
  .pin {{ font-size:11.5px; padding:2px 8px; border-radius:999px; background:rgba(232,196,112,0.2); color:var(--gold); font-weight:700; }}
  .cat {{ font-size:11.5px; padding:2px 8px; border-radius:999px; background:rgba(92,209,164,0.14); color:var(--jade); }}
  .tags {{ font-size:11.5px; color:var(--muted); }}
  .item h3 {{ margin:0 0 8px; font-size:16px; color:var(--gold); }}
  .item p {{ margin:0 0 10px; font-size:13.5px; line-height:1.65; color:#dce4f0; }}
  .ext {{ font-size:12.5px; color:var(--jade); text-decoration:none; font-weight:600; }}
  .empty {{ text-align:center; color:var(--muted); grid-column:1/-1; padding:24px 0; }}
  footer {{ margin-top:36px; text-align:center; font-size:12px; color:var(--muted); }}
  footer a {{ color:var(--gold); text-decoration:none; margin:0 6px; }}
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <span class="badge">📚 藏经阁 · 知识资产归档（共 {count} 件）</span>
      <h1>我的藏经阁数字书架</h1>
      <p class="sub">沉淀真实可复用的笔记、代码工具、模板与灵感珍藏（自动隐藏本机私密路径）</p>
      <input id="vault-q" class="search" type="search" placeholder="🔍 检索藏经阁标题、分类或标签..." oninput="filterVault()" />
      <div class="toolbar">
        <button class="cat-btn active" onclick="setVaultCat('all', this)">📚 全部</button>
        <button class="cat-btn" onclick="setVaultCat('book', this)">📖 书籍</button>
        <button class="cat-btn" onclick="setVaultCat('doc', this)">📄 文档</button>
        <button class="cat-btn" onclick="setVaultCat('code', this)">💻 代码</button>
        <button class="cat-btn" onclick="setVaultCat('treasure', this)">💎 珍藏</button>
        <button class="cat-btn" onclick="toggleVaultTheme()">🌓 墨夜 / 宣纸</button>
      </div>
    </header>
    <main class="grid" id="vault-grid">
      {cards_html}
    </main>
    <footer>
      <a href="PORTAL.html">🌌 返回个人数字门户</a> ｜ <a href="index.html">🏮 前往作品小店</a>
    </footer>
  </div>
<script>
let activeVaultCat = 'all';
function setVaultCat(cat, btn) {{
  activeVaultCat = cat || 'all';
  document.querySelectorAll('.toolbar .cat-btn').forEach(b => {{
    if (b.getAttribute('onclick') && b.getAttribute('onclick').startsWith('setVaultCat')) {{
      b.classList.toggle('active', b === btn);
    }}
  }});
  filterVault();
}}
function filterVault() {{
  const q = (document.getElementById('vault-q').value || '').trim().toLowerCase();
  document.querySelectorAll('#vault-grid .item').forEach(el => {{
    const catOk = activeVaultCat === 'all' || el.getAttribute('data-cat') === activeVaultCat;
    const textOk = !q || el.textContent.toLowerCase().includes(q);
    el.style.display = (catOk && textOk) ? '' : 'none';
  }});
}}
function toggleVaultTheme() {{
  const isPaper = document.body.classList.toggle('paper');
  try {{ localStorage.setItem('muse_portal_theme', isPaper ? 'paper' : 'dark'); }} catch (e) {{}}
}}
try {{ if (localStorage.getItem('muse_portal_theme') === 'paper') document.body.classList.add('paper'); }} catch (e) {{}}
</script>
</body>
</html>"#,
            vault_meta = vault_meta,
            count = self.vault.len(),
            cards_html = cards_html,
        );
        let out_path = out_dir.join("VAULT_INDEX.html");
        std::fs::write(&out_path, html).map_err(|e| format!("写入藏经阁书架失败: {e}"))?;
        Ok(out_path)
    }

    pub fn export_user_stall_pack(&self) -> Result<(String, PathBuf), String> {
        let Some(stall) = &self.user_stall else {
            return Err("请先开立个人摊位后再导出坊市玉简包".into());
        };
        let pack = StallSharePack {
            format_version: "muse_immortal_stall_v1".into(),
            stall_name: stall.name.clone(),
            slogan: stall.slogan.clone(),
            tier_name: stall.tier.name().into(),
            listings: self.user_listings.clone(),
        };
        let json = serde_json::to_string_pretty(&pack).map_err(|e| e.to_string())?;
        let out_path = Self::storage_dir().join("my_stall_pack.json");
        if let Some(parent) = out_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let _ = std::fs::write(&out_path, &json);
        Ok((json, out_path))
    }

    pub fn import_peer_stall_pack(&mut self, json_str: &str) -> Result<usize, String> {
        let pack: StallSharePack =
            serde_json::from_str(json_str.trim()).map_err(|e| format!("玉简 JSON 格式无效: {e}"))?;
        let mut added = 0usize;
        for mut item in pack.listings {
            item.is_user_listing = false;
            item.seller_badge = format!("道友玉简摊 · {}", pack.tier_name);
            item.stall_name = pack.stall_name.clone();
            item.listing_id = format!("peer_{}_{}", pack.stall_name, item.listing_id);
            if !self
                .imported_listings
                .iter()
                .any(|e| e.listing_id == item.listing_id)
            {
                self.imported_listings.insert(0, item);
                added += 1;
            }
        }
        self.save();
        Ok(added)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MarketTab {
    ScriptureVault,
    DownMountainMarket,
    CreatorStudio,
    AdventureHub,
    FellowshipHall,
}

pub struct MarketRuntime {
    pub state: MarketState,
    pub creator: CreatorRuntime,
    pub adventure: AdventureRuntime,
    pub fellowship: FellowshipRuntime,
    pub active_tab: MarketTab,
    pub filter_category: Option<AssetCategory>,
    pub vault_search_query: String,
    pub vault_pinned_only: bool,
    pub market_search_query: String,
    pub market_unowned_only: bool,
    // Vault form
    pub new_vault_title: String,
    pub new_vault_cat: AssetCategory,
    pub new_vault_summary: String,
    pub new_vault_ref: String,
    pub new_vault_tags: String,
    // Stall form
    pub stall_name_input: String,
    pub stall_slogan_input: String,
    pub selected_tier: StallTier,
    // Quick listing price per vault item
    pub list_price_input: i64,
    // Peer pack import/export
    pub peer_pack_json: String,
    pub exported_pack_preview: String,
    // Inline feedback toast
    pub toast_msg: String,
    pub toast_is_err: bool,
}

pub struct MarketOutcome {
    pub celebrate: bool,
    pub ask_llm_prompt: Option<String>,
}

impl MarketRuntime {
    pub fn new() -> Self {
        let state = MarketState::load();
        let (init_name, init_slogan, init_tier) = if let Some(ref s) = state.user_stall {
            (s.name.clone(), s.slogan.clone(), s.tier)
        } else {
            (
                "青云散修杂货铺".to_string(),
                "自藏典籍、文档与阵法代码，诚意互通".to_string(),
                StallTier::BlueStone,
            )
        };
        Self {
            state,
            creator: CreatorRuntime::new(),
            adventure: AdventureRuntime::new(),
            fellowship: FellowshipRuntime::new(),
            active_tab: MarketTab::DownMountainMarket,
            filter_category: None,
            vault_search_query: String::new(),
            vault_pinned_only: false,
            market_search_query: String::new(),
            market_unowned_only: false,
            new_vault_title: String::new(),
            new_vault_cat: AssetCategory::Doc,
            new_vault_summary: String::new(),
            new_vault_ref: String::new(),
            new_vault_tags: "自藏,干货".to_string(),
            stall_name_input: init_name,
            stall_slogan_input: init_slogan,
            selected_tier: init_tier,
            list_price_input: 30,
            peer_pack_json: String::new(),
            exported_pack_preview: String::new(),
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

    /// Renders the dual-layer Scripture Vault + Down-Mountain Market hall.
    pub fn render_hall(
        &mut self,
        ui: &mut egui::Ui,
        snap: &ImmortalSnapshot,
        meditation_completed: u32,
        sparks_count: usize,
        fused_count: usize,
        serendipity_stamps: u32,
    ) -> MarketOutcome {
        let mut out = MarketOutcome {
            celebrate: false,
            ask_llm_prompt: None,
        };
        let available = self.state.available_stones(snap, meditation_completed);
        let earned_total = MarketState::earned_from_cultivation(snap, meditation_completed);

        // Top Overview & Mode Switcher
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal(|ui| {
                theme::draw_cinnabar_seal(ui, "市", 34.0);
                ui.vertical(|ui| {
                    ui.label(theme::kai_text("下山坊市 · 藏经 · 历练 · 寻缘阁", 21.0, GOLD_BRIGHT));
                    ui.label(
                        RichText::new(
                            "内修藏经、下山赶集、历练分享与寻缘同修：摆摊流通、沉淀典籍、交流游玩攻略、结识道友道侣同修。",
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
                    &format!("💎 可用灵石 {}", available),
                    GOLD_SOFT,
                    GOLD_BRIGHT,
                );
                theme::pill(
                    ui,
                    &format!("✨ 修炼产出 {}", earned_total),
                    JADE_SOFT,
                    JADE,
                );
                theme::pill(
                    ui,
                    &format!(
                        "🏛 已缴平台摊位费 {} · 灵税 {}",
                        self.state.total_platform_stall_fees, self.state.total_platform_trade_tax
                    ),
                    AZURE_SOFT,
                    AZURE,
                );
                theme::pill(
                    ui,
                    &format!("📚 藏经阁藏品 {} 件", self.state.vault.len()),
                    CRIMSON_SOFT,
                    GOLD,
                );
            });
            ui.add_space(8.0);
            ui.horizontal_wrapped(|ui| {
                let is_market = self.active_tab == MarketTab::DownMountainMarket;
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new("🏮 下山市集 · 摆摊淘货")
                                .size(13.0)
                                .color(if is_market { GOLD_BRIGHT } else { TEXT_MAIN }),
                        )
                        .fill(if is_market { GOLD_SOFT } else { BG_CARD_ALT })
                        .stroke(Stroke::new(
                            1.0_f32,
                            if is_market { GOLD } else { BORDER_SUBTLE },
                        ))
                        .rounding(Rounding::same(7.0))
                        .min_size(Vec2::new(165.0, 32.0)),
                    )
                    .clicked()
                {
                    self.active_tab = MarketTab::DownMountainMarket;
                }
                let is_creator = self.active_tab == MarketTab::CreatorStudio;
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new("💎 造物坊 · 打包变现")
                                .size(13.0)
                                .color(if is_creator { GOLD_BRIGHT } else { TEXT_MAIN }),
                        )
                        .fill(if is_creator { CRIMSON_SOFT } else { BG_CARD_ALT })
                        .stroke(Stroke::new(
                            1.0_f32,
                            if is_creator { GOLD } else { BORDER_SUBTLE },
                        ))
                        .rounding(Rounding::same(7.0))
                        .min_size(Vec2::new(158.0, 32.0)),
                    )
                    .clicked()
                {
                    self.active_tab = MarketTab::CreatorStudio;
                }
                let is_vault = self.active_tab == MarketTab::ScriptureVault;
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new("📚 藏经阁 · 私家珍藏库")
                                .size(13.5)
                                .color(if is_vault { JADE } else { TEXT_MAIN }),
                        )
                        .fill(if is_vault { JADE_SOFT } else { BG_CARD_ALT })
                        .stroke(Stroke::new(
                            1.0_f32,
                            if is_vault { JADE } else { BORDER_SUBTLE },
                        ))
                        .rounding(Rounding::same(7.0))
                        .min_size(Vec2::new(175.0, 32.0)),
                    )
                    .clicked()
                {
                    self.active_tab = MarketTab::ScriptureVault;
                }
                let is_adv = self.active_tab == MarketTab::AdventureHub;
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new("🗺 历练攻略茶馆")
                                .size(13.0)
                                .color(if is_adv { AZURE } else { TEXT_MAIN }),
                        )
                        .fill(if is_adv { AZURE_SOFT } else { BG_CARD_ALT })
                        .stroke(Stroke::new(
                            1.0_f32,
                            if is_adv { AZURE } else { BORDER_SUBTLE },
                        ))
                        .rounding(Rounding::same(7.0))
                        .min_size(Vec2::new(148.0, 32.0)),
                    )
                    .clicked()
                {
                    self.active_tab = MarketTab::AdventureHub;
                }
                let is_fel = self.active_tab == MarketTab::FellowshipHall;
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new("🤝 寻缘 · 道友道侣")
                                .size(13.0)
                                .color(if is_fel { VIOLET } else { TEXT_MAIN }),
                        )
                        .fill(if is_fel { GOLD_SOFT } else { BG_CARD_ALT })
                        .stroke(Stroke::new(
                            1.0_f32,
                            if is_fel { VIOLET } else { BORDER_SUBTLE },
                        ))
                        .rounding(Rounding::same(7.0))
                        .min_size(Vec2::new(152.0, 32.0)),
                    )
                    .clicked()
                {
                    self.active_tab = MarketTab::FellowshipHall;
                }
                ui.add_space(12.0);
                ui.label(
                    RichText::new("品类筛选：").size(11.5).color(TEXT_MUTED),
                );
                if ui
                    .selectable_label(self.filter_category.is_none(), "全部")
                    .clicked()
                {
                    self.filter_category = None;
                }
                for cat in AssetCategory::all() {
                    if ui
                        .selectable_label(self.filter_category == Some(cat), cat.label())
                        .clicked()
                    {
                        self.filter_category = Some(cat);
                    }
                }
            });

            if !self.toast_msg.is_empty() {
                ui.add_space(6.0);
                let (bg, fg) = if self.toast_is_err {
                    (CRIMSON_SOFT, CRIMSON)
                } else {
                    (JADE_SOFT, JADE)
                };
                theme::pill(ui, &self.toast_msg, bg, fg);
            }
        });

        ui.add_space(10.0);

        match self.active_tab {
            MarketTab::ScriptureVault => {
                if self.render_vault_tab(ui) {
                    out.celebrate = true;
                }
            }
            MarketTab::DownMountainMarket => {
                if self.render_market_tab(ui, available) {
                    out.celebrate = true;
                }
            }
            MarketTab::CreatorStudio => {
                let c_out = creator::render_creator_tab(
                    ui,
                    &mut self.creator,
                    &mut self.state,
                    &self.adventure.state.user_posts,
                    sparks_count,
                    fused_count,
                    serendipity_stamps,
                );
                if c_out.celebrate {
                    out.celebrate = true;
                }
                if c_out.ask_llm_prompt.is_some() {
                    out.ask_llm_prompt = c_out.ask_llm_prompt;
                }
            }
            MarketTab::AdventureHub => {
                let author = snap
                    .profile
                    .as_ref()
                    .map(|p| p.nickname.as_str())
                    .unwrap_or("青云散修");
                if adventure::render_adventure_tab(ui, &mut self.adventure, &mut self.state, author) {
                    out.celebrate = true;
                }
            }
            MarketTab::FellowshipHall => {
                if fellowship::render_fellowship_tab(ui, &mut self.fellowship, snap) {
                    out.celebrate = true;
                }
            }
        }

        out
    }

    fn render_vault_tab(&mut self, ui: &mut egui::Ui) -> bool {
        let mut celebrate = false;

        // Add new item to Scripture Vault
        theme::xianxia_card(ui, JADE, |ui| {
            ui.label(
                RichText::new("收录私家典籍 / 文档 / 代码 / 珍藏入阁")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.add_space(6.0);
            let form_w = ui.available_width();
            ui.horizontal_wrapped(|ui| {
                ui.label("标题");
                ui.add(
                    egui::TextEdit::singleline(&mut self.new_vault_title)
                        .desired_width((form_w * 0.30).clamp(160.0, 280.0))
                        .hint_text("例：《Rust 实战笔记》或脚本名"),
                );
                ui.label("品类");
                for cat in AssetCategory::all() {
                    ui.selectable_value(&mut self.new_vault_cat, cat, cat.label());
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("简介");
                ui.add(
                    egui::TextEdit::singleline(&mut self.new_vault_summary)
                        .desired_width((form_w * 0.40).clamp(180.0, 360.0))
                        .hint_text("一句话说明这份藏品的价值与用途"),
                );
                ui.label("路径/链接");
                ui.add(
                    egui::TextEdit::singleline(&mut self.new_vault_ref)
                        .desired_width((form_w * 0.30).clamp(150.0, 260.0))
                        .hint_text("D:\\docs\\... 或 Git/网址"),
                );
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("标签");
                let tags_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.new_vault_tags)
                        .desired_width((form_w * 0.26).clamp(140.0, 240.0))
                        .hint_text("逗号分隔（Enter 收入）"),
                );
                let enter_add =
                    tags_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if theme::jade_button(ui, "📥 收入藏经阁").clicked() || enter_add {
                    let cat = self.new_vault_cat;
                    let res = self.state.add_vault_item(
                        &self.new_vault_title,
                        cat,
                        &self.new_vault_summary,
                        &self.new_vault_ref,
                        &self.new_vault_tags,
                        "自创/私家归档",
                    );
                    match res {
                        Ok(item) => {
                            self.new_vault_title.clear();
                            self.new_vault_summary.clear();
                            self.new_vault_ref.clear();
                            self.set_ok(format!("已将「{}」收入藏经阁！", item.title));
                            celebrate = true;
                        }
                        Err(e) => self.set_err(e),
                    }
                }
            });
        });

        ui.add_space(10.0);

        // Vault list + 1-click publish to Down-Mountain Market
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("藏经阁典籍架（共 {} 件）", self.state.vault.len()))
                        .size(14.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                ui.add_space(10.0);
                ui.label(RichText::new("一键下山摆摊定价：").size(12.0).color(TEXT_MUTED));
                ui.add(
                    egui::DragValue::new(&mut self.list_price_input)
                        .range(1..=9999)
                        .suffix(" 灵石"),
                );
                ui.add_space(8.0);
                if ui.small_button("🎲 随机抽典温故").clicked() {
                    if let Some(drawn) = self.state.draw_random_vault_item(now_epoch() as usize) {
                        let msg = format!(
                            "🎲 今日温故抽典：《{}》（{}）— {} ｜ 花 5 分钟翻看一次或打包成轻量笔记吧！",
                            drawn.title,
                            drawn.category.label(),
                            drawn.summary
                        );
                        self.set_ok(msg);
                        celebrate = true;
                    } else {
                        self.set_err("藏经阁尚空，先收入第一件典籍后再抽典温故吧！".into());
                    }
                }
                if !self.state.vault.is_empty() && ui.small_button("📋 复制书目 (MD)").clicked() {
                    let mut md = format!("# 藏经阁书目清单（共 {} 件）\n\n", self.state.vault.len());
                    for v in &self.state.vault {
                        let pin = if v.pinned { "★ " } else { "" };
                        md.push_str(&format!(
                            "- {}**《{}》**（{}）— {}\n",
                            pin,
                            v.title,
                            v.category.label(),
                            v.summary
                        ));
                    }
                    ui.ctx().copy_text(md);
                    self.set_ok(format!(
                        "📋 已复制藏经阁 {} 件典籍书目为 Markdown！",
                        self.state.vault.len()
                    ));
                }
                if ui.small_button("🌐 导出藏经阁书架 (VAULT_INDEX.html)").clicked() {
                    let base = crate::creator::CreatorState::storage_dir();
                    match self.state.export_vault_index_html(&base) {
                        Ok(path) => {
                            crate::cosmos::open_path_in_os(&path.display().to_string());
                            self.set_ok(format!(
                                "藏经阁数字书架已生成并在浏览器打开（门户将自动收录）：{}",
                                path.display()
                            ));
                            celebrate = true;
                        }
                        Err(e) => self.set_err(e),
                    }
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                let search_w = (ui.available_width() * 0.34).clamp(180.0, 300.0);
                ui.add(
                    egui::TextEdit::singleline(&mut self.vault_search_query)
                        .desired_width(search_w)
                        .hint_text("🔍 搜典籍标题 / 摘要 / 标签..."),
                );
                if !self.vault_search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    self.vault_search_query.clear();
                }
                ui.selectable_value(&mut self.vault_pinned_only, false, "全部藏品");
                ui.selectable_value(&mut self.vault_pinned_only, true, "★ 仅看镇阁置顶");
            });
            ui.add_space(6.0);

            if let Some(pick) = crate::metaphysics::deduce_quick_vault_oracle_pick(&self.state) {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .rounding(Rounding::same(8.0))
                    .stroke(Stroke::new(1.0_f32, VIOLET))
                    .inner_margin(egui::Margin::symmetric(10.0, 8.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(
                                RichText::new(format!("📖 今日应卦旧藏 · 《{}》", pick.item_title))
                                    .size(12.5)
                                    .color(GOLD_BRIGHT)
                                    .strong(),
                            );
                            theme::pill(ui, &pick.element_badge, GOLD_SOFT, GOLD);
                            if ui.small_button("✨ 转成今日火花").clicked() {
                                let mut insp = crate::inspiration::InspirationState::load();
                                if insp.add_spark(&pick.rewrite_spark, "应卦旧藏").is_ok() {
                                    self.set_ok(format!(
                                        "✨ 已将旧藏《{}》的应卦微改写灵感收入灵光匣！",
                                        pick.item_title
                                    ));
                                    celebrate = true;
                                }
                            }
                        });
                        ui.label(
                            RichText::new(&pick.why_today)
                                .size(11.5)
                                .color(TEXT_PARCHMENT),
                        );
                    });
                ui.add_space(6.0);
            }

            let vault_q = self.vault_search_query.trim().to_lowercase();
            let pinned_only = self.vault_pinned_only;
            let filter_cat = self.filter_category;
            let total_vault = self.state.vault.len();
            let mut filtered: Vec<&VaultItem> = self
                .state
                .vault
                .iter()
                .filter(|v| filter_cat.map(|c| c == v.category).unwrap_or(true))
                .filter(|v| !pinned_only || v.pinned)
                .filter(|v| {
                    vault_q.is_empty()
                        || theme::contains_ignore_case(&v.title, &vault_q)
                        || theme::contains_ignore_case(&v.summary, &vault_q)
                        || theme::contains_ignore_case(&v.tags, &vault_q)
                })
                .collect();
            filtered.sort_by_key(|v| !v.pinned);

            let mut copied_list_count: Option<usize> = None;
            if total_vault > 0 {
                ui.horizontal_wrapped(|ui| {
                    theme::pill(
                        ui,
                        &format!("显示 {} / {} 册", filtered.len(), total_vault),
                        AZURE_SOFT,
                        AZURE,
                    );
                    if !filtered.is_empty() && ui.small_button("📋 复制当前列表 (MD)").clicked() {
                        use std::fmt::Write as _;
                        let mut md = format!("# 藏经阁典籍清单（{} 册）\n\n", filtered.len());
                        for item in &filtered {
                            let pin = if item.pinned { "★ " } else { "" };
                            let _ = write!(
                                md,
                                "- **{}《{}》** [{} · {}] — {}",
                                pin,
                                item.title,
                                item.category.label(),
                                item.source_label,
                                item.summary
                            );
                            if !item.resource_ref.is_empty() {
                                let _ = write!(md, "（{}）", item.resource_ref);
                            }
                            md.push('\n');
                        }
                        ui.ctx().copy_text(md);
                        copied_list_count = Some(filtered.len());
                    }
                });
                ui.add_space(4.0);
            }

            if filtered.is_empty() {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(if self.state.vault.is_empty() {
                            "藏经阁暂无藏品。你可以在上方登记自己的书籍/文档/代码，或前往「下山市集」用灵石淘换典籍自动入阁。"
                        } else {
                            "当前筛选条件下暂无匹配典籍，可清空关键词或切换「全部藏品」查看。"
                        })
                        .size(12.0)
                        .color(TEXT_MUTED),
                    );
                    if !self.state.vault.is_empty()
                        && (self.filter_category.is_some()
                            || self.vault_pinned_only
                            || !self.vault_search_query.is_empty())
                        && ui.small_button("🔄 重置筛选").clicked()
                    {
                        self.filter_category = None;
                        self.vault_pinned_only = false;
                        self.vault_search_query.clear();
                    }
                });
            } else {
                let mut publish_id: Option<String> = None;
                let mut toggle_pin_id: Option<String> = None;
                let mut copied_vault_title: Option<String> = None;
                for item in filtered {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(
                            1.0_f32,
                            if item.pinned { GOLD } else { BORDER_SUBTLE },
                        ))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::same(10.0))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                if item.pinned {
                                    theme::pill(ui, "★ 镇阁", GOLD_SOFT, GOLD_BRIGHT);
                                }
                                theme::pill(ui, item.category.label(), AZURE_SOFT, AZURE);
                                theme::pill(ui, &item.source_label, GOLD_SOFT, GOLD);
                                ui.label(
                                    RichText::new(&item.title)
                                        .size(14.0)
                                        .color(TEXT_MAIN)
                                        .strong(),
                                );
                                let pin_label = if item.pinned { "取消置顶" } else { "★ 置顶" };
                                if ui.small_button(pin_label).clicked() {
                                    toggle_pin_id = Some(item.id.clone());
                                }
                                if ui.small_button("📋 复制").clicked() {
                                    let mut clip = format!(
                                        "【{} · {}】{}\n{}",
                                        item.category.label(),
                                        item.source_label,
                                        item.title,
                                        item.summary
                                    );
                                    if !item.resource_ref.is_empty() {
                                        clip.push_str(&format!("\n位置/引用：{}", item.resource_ref));
                                    }
                                    ui.ctx().copy_text(clip);
                                    copied_vault_title = Some(item.title.clone());
                                }
                                if theme::gold_button(ui, "🏮 一键下山摆摊").clicked() {
                                    publish_id = Some(item.id.clone());
                                }
                            });
                            ui.label(
                                RichText::new(&item.summary)
                                    .size(12.0)
                                    .color(TEXT_PARCHMENT),
                            );
                            if !item.resource_ref.is_empty() {
                                ui.label(
                                    RichText::new(format!("位置/引用：{}", item.resource_ref))
                                        .size(11.0)
                                        .color(TEXT_MUTED),
                                );
                            }
                        });
                    ui.add_space(6.0);
                }
                if let Some(cnt) = copied_list_count {
                    self.set_ok(format!("已复制当前 {} 册藏经阁清单为 Markdown", cnt));
                }
                if let Some(title) = copied_vault_title {
                    self.set_ok(format!("已复制典籍「{}」内容到剪贴板", title));
                }
                if let Some(pid) = toggle_pin_id {
                    if let Some(is_pinned) = self.state.toggle_vault_pin(&pid) {
                        self.set_ok(if is_pinned {
                            "已将典籍设为★镇阁推荐（置顶展示并同步至公开书架）".into()
                        } else {
                            "已取消典籍置顶状态".into()
                        });
                    }
                }
                if let Some(vid) = publish_id {
                    match self
                        .state
                        .list_vault_item_on_stall(&vid, self.list_price_input)
                    {
                        Ok(msg) => {
                            self.set_ok(msg);
                            self.active_tab = MarketTab::DownMountainMarket;
                            celebrate = true;
                        }
                        Err(e) => self.set_err(e),
                    }
                }
            }
        });

        celebrate
    }

    fn render_market_tab(&mut self, ui: &mut egui::Ui, available_stones: i64) -> bool {
        let mut celebrate = false;

        // Row 1: Stall Creation / Upgrade (with Platform Stall Fee) + My Stall Management
        crate::responsive_two_cols!(ui, 760.0, |ui| {
            theme::xianxia_card(ui, GOLD, |ui| {
                ui.label(
                    RichText::new("🏮 开立 / 升级个人摊位（平台收摊位费）")
                        .size(14.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                if let Some(ref stall) = self.state.user_stall {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(
                            ui,
                            &format!("当前摊位：{} ({})", stall.name, stall.tier.name()),
                            JADE_SOFT,
                            JADE,
                        );
                        theme::pill(
                            ui,
                            &format!(
                                "货架 {}/{} · 平台灵税 {}%",
                                self.state.user_listings.len(),
                                stall.tier.max_slots(),
                                stall.tier.tax_pct()
                            ),
                            GOLD_SOFT,
                            GOLD,
                        );
                    });
                } else {
                    ui.label(
                        RichText::new("尚未开摊：选择摊位档位并向坊市平台缴纳灵石摊位费，即可摆摊寄售藏经阁珍藏。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                }
                ui.add_space(6.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label("招牌名");
                    let w = (ui.available_width() - 60.0).clamp(140.0, 260.0);
                    ui.add(
                        egui::TextEdit::singleline(&mut self.stall_name_input)
                            .desired_width(w),
                    );
                });
                let mut submit_stall = false;
                ui.horizontal_wrapped(|ui| {
                    ui.label("吆喝语");
                    let w = (ui.available_width() - 60.0).clamp(160.0, 320.0);
                    let resp = ui.add(
                        egui::TextEdit::singleline(&mut self.stall_slogan_input)
                            .hint_text("如：诚心交流，童叟无欺（回车开摊/续期）")
                            .desired_width(w),
                    );
                    if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        submit_stall = true;
                    }
                });
                ui.add_space(6.0);
                for tier in StallTier::all() {
                    let sel = self.selected_tier == tier;
                    ui.horizontal_wrapped(|ui| {
                        ui.radio_value(
                            &mut self.selected_tier,
                            tier,
                            format!("{}（摊位费 {} 灵石）", tier.name(), tier.stall_fee()),
                        );
                        if sel {
                            theme::pill(ui, &format!("灵税 {}%", tier.tax_pct()), AZURE_SOFT, AZURE);
                        }
                    });
                    ui.label(
                        RichText::new(format!("   {}", tier.perk_desc()))
                            .size(11.0)
                            .color(TEXT_MUTED),
                    );
                }
                ui.add_space(6.0);
                let btn_label = if self.state.user_stall.is_some() {
                    format!(
                        "🪙 缴纳 {} 灵石升级/续期摊位",
                        self.selected_tier.stall_fee()
                    )
                } else {
                    format!(
                        "🏮 缴纳 {} 灵石开立摊位",
                        self.selected_tier.stall_fee()
                    )
                };
                if theme::gold_button(ui, &btn_label).clicked() || submit_stall {
                    let tier = self.selected_tier;
                    match self.state.open_or_upgrade_stall(
                        tier,
                        &self.stall_name_input,
                        &self.stall_slogan_input,
                        available_stones,
                    ) {
                        Ok(msg) => {
                            self.set_ok(msg);
                            celebrate = true;
                        }
                        Err(e) => self.set_err(e),
                    }
                }
            });
        }, |ui| {
            theme::xianxia_card(ui, VIOLET, |ui| {
                ui.label(
                    RichText::new("📦 我的摊位货架 & 坊市玉简互通")
                        .size(14.5)
                        .color(VIOLET)
                        .strong(),
                );
                if self.state.user_listings.is_empty() {
                    ui.label(
                        RichText::new(
                            "货架空空如也。切到「藏经阁 · 私家珍藏库」点击「一键下山摆摊」即可把书籍/文档/代码摆上摊位。",
                        )
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                } else {
                    let mut to_remove: Option<String> = None;
                    for item in &self.state.user_listings {
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(ui, item.category.label(), AZURE_SOFT, AZURE);
                            ui.label(
                                RichText::new(format!(
                                    "{} · {} 灵石（税{}%）",
                                    item.title, item.price_stones, item.tax_pct
                                ))
                                .size(12.0)
                                .color(TEXT_MAIN),
                            );
                            if ui.small_button("下架").clicked() {
                                to_remove = Some(item.listing_id.clone());
                            }
                        });
                    }
                    if let Some(rem) = to_remove {
                        self.state.unlist_user_listing(&rem);
                        self.set_ok("已将藏品从摊位下架".into());
                    }
                }

                ui.add_space(8.0);
                ui.separator();
                ui.add_space(6.0);
                let mut copy_shelf_md: Option<(String, usize)> = None;
                ui.horizontal_wrapped(|ui| {
                    if ui.small_button("📜 导出我的摊位玉简 JSON").clicked() {
                        match self.state.export_user_stall_pack() {
                            Ok((json, path)) => {
                                self.exported_pack_preview = json;
                                self.set_ok(format!("已导出摊位玉简至 {}", path.display()));
                            }
                            Err(e) => self.set_err(e),
                        }
                    }
                    if !self.exported_pack_preview.is_empty() && ui.small_button("📋 复制玉简").clicked() {
                        ui.ctx().copy_text(self.exported_pack_preview.clone());
                        self.set_ok("已复制摊位玉简 JSON 到剪贴板，可发给道友导入逛摊".into());
                    }
                    if !self.state.user_listings.is_empty()
                        && ui.small_button("📋 复制上架清单 (MD)").clicked()
                    {
                        let count = self.state.user_listings.len();
                        let mut md = format!("# 我的坊市摊位上架清单（共 {count} 件）\n\n");
                        for item in &self.state.user_listings {
                            md.push_str(&format!(
                                "- [{}] **{}** — {} 灵石（灵税 {}%）\n",
                                item.category.label(),
                                item.title,
                                item.price_stones,
                                item.tax_pct
                            ));
                        }
                        copy_shelf_md = Some((md, count));
                    }
                });
                if let Some((md, count)) = copy_shelf_md {
                    ui.ctx().copy_text(md);
                    self.set_ok(format!("已复制 {} 件摊位上架清单 (Markdown)", count));
                }
                ui.add_space(4.0);
                ui.add(
                    egui::TextEdit::multiline(&mut self.peer_pack_json)
                        .desired_rows(2)
                        .desired_width(f32::INFINITY)
                        .hint_text("粘贴其他道友导出的摊位玉简 JSON，导入后即可在下方市集淘货..."),
                );
                let pack_ready = !self.peer_pack_json.trim().is_empty();
                if ui
                    .add_enabled(pack_ready, egui::Button::new("📥 导入道友玉简摊").small())
                    .clicked()
                {
                    match self.state.import_peer_stall_pack(&self.peer_pack_json) {
                        Ok(cnt) => {
                            self.peer_pack_json.clear();
                            self.set_ok(format!("已成功导入 {} 件道友摊位藏品至坊市！", cnt));
                            celebrate = true;
                        }
                        Err(e) => self.set_err(e),
                    }
                }
            });
        });

        ui.add_space(10.0);

        // Row 2: Browse Market Stalls (Official Sect Stalls + Imported Peer Stalls)
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("🛒 青云坊市在售典籍（官营宗门摊 + 道友玉简摊 · 购入自动入藏经阁）")
                        .size(14.5)
                        .color(JADE)
                        .strong(),
                );
                let m_search_w = (ui.available_width() * 0.30).clamp(170.0, 280.0);
                ui.add(
                    egui::TextEdit::singleline(&mut self.market_search_query)
                        .desired_width(m_search_w)
                        .hint_text("🔍 搜典籍名 / 摘要 / 摊位..."),
                );
                if !self.market_search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    self.market_search_query.clear();
                }
                ui.selectable_value(&mut self.market_unowned_only, false, "全部在售");
                ui.selectable_value(&mut self.market_unowned_only, true, "仅看未购入");
            });
            ui.add_space(6.0);

            let filter_cat = self.filter_category;
            let market_q = self.market_search_query.trim().to_lowercase();
            let unowned_only = self.market_unowned_only;
            let browse_items: Vec<&MarketListing> = self
                .state
                .imported_listings
                .iter()
                .chain(cached_official_listings().iter())
                .filter(|l| filter_cat.map(|c| c == l.category).unwrap_or(true))
                .filter(|l| {
                    !unowned_only
                        || !self
                            .state
                            .purchased_listing_ids
                            .iter()
                            .any(|id| id == &l.listing_id)
                })
                .filter(|l| {
                    market_q.is_empty()
                        || theme::contains_ignore_case(&l.title, &market_q)
                        || theme::contains_ignore_case(&l.summary, &market_q)
                        || theme::contains_ignore_case(&l.stall_name, &market_q)
                })
                .collect();
            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!("命中 {} 件在售典籍", browse_items.len()),
                    AZURE_SOFT,
                    AZURE,
                );
                if !browse_items.is_empty() && ui.small_button("📋 复制在售典籍 (MD)").clicked() {
                    use std::fmt::Write as _;
                    let mut md = format!("# 下山市集在售典籍（{} 件）\n\n", browse_items.len());
                    for item in &browse_items {
                        let _ = writeln!(
                            md,
                            "- **《{}》** [{} · {}] — {} 灵石：{}",
                            item.title,
                            item.category.label(),
                            item.stall_name,
                            item.price_stones,
                            item.summary
                        );
                    }
                    ui.ctx().copy_text(md);
                    self.toast_msg =
                        format!("已复制 {} 件在售典籍清单为 Markdown", browse_items.len());
                    self.toast_is_err = false;
                }
            });
            ui.add_space(4.0);

            let avail = ui.available_width();
            let col_n = if avail >= 760.0 { 2 } else { 1 };
            let card_w = ((avail - (col_n as f32 - 1.0) * 10.0) / col_n as f32 - 24.0)
                .clamp(260.0, 560.0);

            let mut buy_target: Option<MarketListing> = None;
            if browse_items.is_empty() {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("当前筛选条件下暂无在售典籍，可清空搜索词或切换「全部在售」查看。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    if (self.filter_category.is_some()
                        || self.market_unowned_only
                        || !self.market_search_query.is_empty())
                        && ui.small_button("🔄 重置筛选").clicked()
                    {
                        self.filter_category = None;
                        self.market_unowned_only = false;
                        self.market_search_query.clear();
                    }
                });
            } else {
                egui::Grid::new("market_browse_grid")
                    .num_columns(col_n)
                    .spacing(Vec2::new(10.0, 10.0))
                    .show(ui, |ui| {
                        for (idx, item) in browse_items.iter().enumerate() {
                            let owned = self
                                .state
                                .purchased_listing_ids
                                .iter()
                                .any(|id| id == &item.listing_id);
                            egui::Frame::none()
                                .fill(BG_CARD_ALT)
                                .stroke(Stroke::new(
                                    1.0_f32,
                                    if owned { JADE } else { BORDER_SUBTLE },
                                ))
                                .rounding(Rounding::same(8.0))
                                .inner_margin(egui::Margin::same(10.0))
                                .show(ui, |ui| {
                                    ui.set_width(card_w);
                                    ui.horizontal_wrapped(|ui| {
                                        theme::pill(ui, item.category.label(), AZURE_SOFT, AZURE);
                                        theme::pill(ui, &item.seller_badge, GOLD_SOFT, GOLD);
                                        ui.label(
                                            RichText::new(&item.stall_name)
                                                .size(11.0)
                                                .color(TEXT_MUTED),
                                        );
                                    });
                                    ui.add_space(3.0);
                                    ui.label(
                                        RichText::new(&item.title)
                                            .size(14.0)
                                            .color(GOLD_BRIGHT)
                                            .strong(),
                                    );
                                    ui.label(
                                        RichText::new(&item.summary)
                                            .size(11.5)
                                            .color(TEXT_PARCHMENT),
                                    );
                                    ui.add_space(5.0);
                                    ui.horizontal_wrapped(|ui| {
                                        theme::pill(
                                            ui,
                                            &format!(
                                                "💎 {} 灵石（含{}%平台灵税）",
                                                item.price_stones, item.tax_pct
                                            ),
                                            GOLD_SOFT,
                                            GOLD,
                                        );
                                        if owned {
                                            theme::pill(ui, "✓ 已入藏经阁", JADE_SOFT, JADE);
                                        } else if theme::jade_button(ui, "购入并入藏经阁")
                                            .clicked()
                                        {
                                            buy_target = Some((*item).clone());
                                        }
                                    });
                                });
                            if (idx + 1) % col_n == 0 {
                                ui.end_row();
                            }
                        }
                    });
            }

            if let Some(target) = buy_target {
                match self.state.buy_listing(&target, available_stones) {
                    Ok(msg) => {
                        self.set_ok(msg);
                        celebrate = true;
                    }
                    Err(e) => self.set_err(e),
                }
            }
        });

        ui.add_space(10.0);

        // Row 3: Transparent Platform Ledger
        theme::xianxia_card(ui, AZURE, |ui| {
            let mut copy_ledger_md: Option<(String, usize)> = None;
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("📒 坊市平台账房（摊位费 · 灵税 · 购入明细）")
                        .size(14.0)
                        .color(AZURE)
                        .strong(),
                );
                if !self.state.ledger.is_empty() {
                    ui.label(
                        RichText::new(format!("共 {} 条", self.state.ledger.len()))
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    if ui.small_button("📋 复制账房明细 (MD)").clicked() {
                        let count = self.state.ledger.len().min(50);
                        let mut md = format!(
                            "# 坊市平台账房明细（最近 {count} / 共 {} 条）\n\n- 累计摊位费：{} 灵石\n\n",
                            self.state.ledger.len(),
                            self.state.total_platform_stall_fees,
                        );
                        for entry in self.state.ledger.iter().take(50) {
                            md.push_str(&format!(
                                "- [{}] {:+} 灵石 — {}\n",
                                entry.kind, entry.delta_stones, entry.note
                            ));
                        }
                        copy_ledger_md = Some((md, count));
                    }
                }
            });
            if let Some((md, count)) = copy_ledger_md {
                ui.ctx().copy_text(md);
                self.set_ok(format!("已复制 {} 条坊市账房明细 (Markdown)", count));
            }
            if self.state.ledger.is_empty() {
                ui.label(
                    RichText::new("尚无坊市流水。开立摊位或购入典籍后，每一笔灵石收支与平台摊位费/灵税都将透明记账。")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            } else {
                for entry in self.state.ledger.iter().take(10) {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, &entry.kind, AZURE_SOFT, AZURE);
                        theme::pill(
                            ui,
                            &format!("{:+} 灵石", entry.delta_stones),
                            if entry.delta_stones >= 0 { JADE_SOFT } else { GOLD_SOFT },
                            if entry.delta_stones >= 0 { JADE } else { GOLD },
                        );
                        ui.label(
                            RichText::new(&entry.note).size(11.5).color(TEXT_MAIN),
                        );
                    });
                }
            }
        });

        celebrate
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::GrowthSummary;

    fn sample_snap(score: i64) -> ImmortalSnapshot {
        let mut s = ImmortalSnapshot::default();
        s.growth_summary = Some(GrowthSummary {
            total_score: score,
            ..Default::default()
        });
        s
    }

    #[test]
    fn available_stones_derives_honestly_from_cultivation() {
        let snap = sample_snap(50);
        let state = MarketState::default();
        // 80 starter + 50*2 + 2*15 = 210
        assert_eq!(state.available_stones(&snap, 2), 210);
    }

    #[test]
    fn open_stall_deducts_platform_fee_and_enforces_slots() {
        let snap = sample_snap(10); // 100 stones
        let mut state = MarketState::default();
        let avail = state.available_stones(&snap, 0);
        assert!(state
            .open_or_upgrade_stall(StallTier::BlueStone, "测试小摊", "诚心交流", avail)
            .is_ok());
        assert_eq!(state.total_platform_stall_fees, 20);
        assert_eq!(state.available_stones(&snap, 0), 80);

        for i in 0..3 {
            let item = state
                .add_vault_item(
                    &format!("典籍{i}"),
                    AssetCategory::Book,
                    "测试",
                    "",
                    "",
                    "自创",
                )
                .unwrap();
            assert!(state.list_vault_item_on_stall(&item.id, 15).is_ok());
        }
        let item4 = state
            .add_vault_item("典籍4", AssetCategory::Code, "超上限", "", "", "自创")
            .unwrap();
        assert!(state.list_vault_item_on_stall(&item4.id, 15).is_err());
    }

    #[test]
    fn buy_official_listing_adds_to_vault_and_records_platform_tax() {
        let snap = sample_snap(20); // 120 stones
        let mut state = MarketState::default();
        let official = builtin_official_listings()[0].clone(); // 25 stones, 5% tax
        let avail = state.available_stones(&snap, 0);
        assert!(state.buy_listing(&official, avail).is_ok());
        assert_eq!(state.vault.len(), 1);
        assert_eq!(state.vault[0].title, official.title);
        assert_eq!(state.total_platform_trade_tax, 1); // 25 * 5 / 100 = 1
        assert_eq!(state.available_stones(&snap, 0), 95);
        // Duplicate purchase prevented
        let avail2 = state.available_stones(&snap, 0);
        assert!(state.buy_listing(&official, avail2).is_err());
    }

    #[test]
    fn export_and_import_stall_pack_roundtrips() {
        let mut seller = MarketState::default();
        seller
            .open_or_upgrade_stall(StallTier::BambooShop, "青云书肆", "道友互助", 200)
            .unwrap();
        let item = seller
            .add_vault_item("《阵法源码》", AssetCategory::Code, "实战代码", "repo://a", "", "自创")
            .unwrap();
        seller.list_vault_item_on_stall(&item.id, 42).unwrap();

        let (json, _) = seller.export_user_stall_pack().unwrap();
        let mut buyer = MarketState::default();
        let imported = buyer.import_peer_stall_pack(&json).unwrap();
        assert_eq!(imported, 1);
        assert_eq!(buyer.imported_listings[0].title, "《阵法源码》");
        assert!(!buyer.imported_listings[0].is_user_listing);
    }

    #[test]
    fn export_vault_index_html_lists_items_and_hides_local_paths() {
        let mut st = MarketState::default();
        let item = st
            .add_vault_item(
                "《Rust 极速脚本集》",
                AssetCategory::Code,
                "自动化效率脚本合集",
                "/private/local-vault-secret/local.rs",
                "Rust,效率",
                "自创",
            )
            .unwrap();
        assert_eq!(st.toggle_vault_pin(&item.id), Some(true));
        assert!(st.draw_random_vault_item(0).is_some());
        let tmp = std::env::temp_dir().join("muse_vault_index_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let path = st.export_vault_index_html(&tmp).expect("vault html exported");
        assert!(path.exists());
        let html = std::fs::read_to_string(&path).unwrap();
        assert!(html.contains("《Rust 极速脚本集》"));
        assert!(html.contains("自动化效率脚本合集"));
        assert!(html.contains("★ 镇阁推荐"));
        assert!(html.contains("setVaultCat"));
        assert!(html.contains("toggleVaultTheme"));
        assert!(html.contains("og:title"));
        assert!(!html.contains("local-vault-secret"));
        let _ = std::fs::remove_dir_all(&tmp);
    }
}

use super::*;

pub(super) struct CachedCosmosView {
    fingerprint: u64,
    nodes: std::sync::Arc<Vec<DaoSkillNode>>,
    unlocked_count: usize,
    weekly: std::sync::Arc<WeeklyRitualPlan>,
}

pub(super) fn cosmos_view_fingerprint(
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

pub(super) fn cached_cosmos_view(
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

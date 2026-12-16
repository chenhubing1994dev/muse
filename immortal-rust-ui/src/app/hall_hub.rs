use super::*;

impl ImmortalApp {
    pub(super) fn render_hub(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.as_str();

        let hero_sub = snap
            .growth_summary
            .as_ref()
            .map(|g| {
                format!(
                    "{} · 第{}境「{}」 · 道果 {} · {}",
                    profile.nickname, g.realm.level, g.realm.name, g.total_score, g.realm.tagline
                )
            })
            .unwrap_or_else(|| format!("{} · 灵脉贯通，大道可期", profile.nickname));
        theme::draw_banner_header(
            ui,
            self.textures.hero_banner.as_ref(),
            "灵",
            "万道仙山 · 问道中枢",
            &hero_sub,
            132.0,
        );
        ui.add_space(12.0);

        // Quick Metaphysics Shichen Inspiration Strip on Hub (memoized per state/minute)
        let (hub_reading, starters, easy_wins, _) = self.cached_reading_bundle(snap);
        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!(
                        "☯ {} · {}",
                        hub_reading.ganzhi.day_ganzhi,
                        hub_reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时")
                    ),
                    CRIMSON_SOFT,
                    VIOLET,
                );
                theme::pill(ui, hub_reading.iching.name, GOLD_SOFT, GOLD_BRIGHT);
                theme::pill(ui, hub_reading.qimen.gate_name, AZURE_SOFT, AZURE);
                ui.label(
                    RichText::new(format!(
                        "借{}生{} · {}",
                        hub_reading.five_elements.bridge.name(),
                        hub_reading.five_elements.lacking.name(),
                        hub_reading.iching.creative_angle
                    ))
                    .size(12.0)
                    .color(TEXT_PARCHMENT),
                );
                if ui.small_button("⚡ 顺手收灵感").clicked() {
                    let _ = self.inspiration.state.add_spark(
                        &format!(
                            "{} — {}",
                            hub_reading.deduced_inspiration_title,
                            hub_reading.iching.creative_angle
                        ),
                        "首页时辰灵感",
                    );
                    self.set_status("已将此刻时辰灵感收入灵光匣！", ToastKind::Success);
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
                if ui.small_button("📋 复制今日签").clicked() {
                    use std::fmt::Write as _;
                    let mut card = format!(
                        "☯ {} · {}｜{} × {}\n借{}生{} · {}\n\n🌿 今日三件不费力小事：\n",
                        hub_reading.ganzhi.day_ganzhi,
                        hub_reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时"),
                        hub_reading.iching.name,
                        hub_reading.qimen.gate_name,
                        hub_reading.five_elements.bridge.name(),
                        hub_reading.five_elements.lacking.name(),
                        hub_reading.iching.creative_angle,
                    );
                    for (idx, w) in easy_wins.iter().enumerate() {
                        let chk = if self.daily_wins_done[idx] { "x" } else { " " };
                        let _ = writeln!(card, "- [{}] {}", chk, w);
                    }
                    ui.ctx().copy_text(card);
                    self.set_status("📋 已复制今日时辰灵感签与三件小事！", ToastKind::Info);
                }
                if ui.small_button("☯ 打开万象盘").clicked() {
                    self.gameplay_tab = GameplaySubTab::Metaphysics;
                    self.active_hall = Hall::Gameplay;
                }
            });
            let rec_scene =
                crate::metaphysics::recommended_ambient(hub_reading.five_elements.lacking);
            ui.add_space(6.0);
            let mut render_starter_card = |ui: &mut egui::Ui, i: usize, opt: &crate::metaphysics::EnergyStarterOption| {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::symmetric(8.0, 6.0))
                    .show(ui, |ui| {
                        theme::pill(ui, opt.tier_badge, GOLD_SOFT, GOLD_BRIGHT);
                        ui.add_space(2.0);
                        ui.label(
                            RichText::new(&opt.title)
                                .size(11.8)
                                .color(TEXT_MAIN)
                                .strong(),
                        );
                        ui.label(
                            RichText::new(&opt.subtitle)
                                .size(10.8)
                                .color(TEXT_MUTED),
                        );
                        ui.add_space(3.0);
                        if ui.small_button(opt.btn_label).clicked() {
                            self.zen_fusion.state.ambient_scene = rec_scene;
                            self.zen_fusion.state.save();
                            audio::set_ambient_scene(rec_scene, self.sound_enabled);
                            match i {
                                0 => {
                                    self.gameplay_tab = GameplaySubTab::Metaphysics;
                                    self.active_hall = Hall::Gameplay;
                                    self.set_status(
                                        format!("🌀 已开启「{}」并切入吐槽变卦小玩具！", rec_scene.label()),
                                        ToastKind::Info,
                                    );
                                }
                                1 => {
                                    self.gameplay_tab = GameplaySubTab::Inspiration;
                                    self.active_hall = Hall::Gameplay;
                                    self.set_status(
                                        format!("☯ 已开启「{}」并进入命盘定向撞灵感！", rec_scene.label()),
                                        ToastKind::Info,
                                    );
                                }
                                _ => {
                                    let body = format!(
                                        "### 万象推演起手式\n- 锚点：{}\n- 卦象与奇门：{} × {}\n- 切口：{}\n",
                                        hub_reading.personal_anchor,
                                        hub_reading.iching.name,
                                        hub_reading.qimen.gate_name,
                                        hub_reading.iching.creative_angle
                                    );
                                    self.market.creator.prefill_from_draft(
                                        &hub_reading.deduced_inspiration_title,
                                        hub_reading.iching.creative_angle,
                                        &body,
                                    );
                                    self.market.active_tab =
                                        crate::market::MarketTab::CreatorStudio;
                                    self.active_hall = Hall::Market;
                                    self.set_status(
                                        format!("🚀 已开启「{}」并为你铺好造物坊草稿！", rec_scene.label()),
                                        ToastKind::Success,
                                    );
                                }
                            }
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                    });
            };
            if ui.available_width() >= 680.0 {
                ui.columns(3, |cols| {
                    for (i, opt) in starters.iter().enumerate() {
                        render_starter_card(&mut cols[i], i, opt);
                    }
                });
            } else {
                for (i, opt) in starters.iter().enumerate() {
                    render_starter_card(ui, i, opt);
                    ui.add_space(4.0);
                }
            }
            ui.add_space(6.0);
            let done_cnt = self.daily_wins_done.iter().filter(|&&d| d).count();
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("🌿 今日三件不费力小事 ({}/3)：", done_cnt))
                        .size(11.5)
                        .color(JADE)
                        .strong(),
                );
                for (idx, text) in easy_wins.iter().enumerate() {
                    let was_done = self.daily_wins_done[idx];
                    let lbl = if was_done {
                        format!("✓ {}", text)
                    } else {
                        format!("○ {}", text)
                    };
                    if ui.selectable_label(was_done, RichText::new(lbl).size(11.0)).clicked() {
                        self.daily_wins_done[idx] = !was_done;
                        if self.daily_wins_done[idx] {
                            audio::play_wuxing_chord(
                                hub_reading.five_elements.lacking.index(),
                                self.sound_enabled,
                            );
                            let now_done = self.daily_wins_done.iter().filter(|&&d| d).count();
                            let msg = if now_done == 3 {
                                "✨ 今日三件不费力小事全点亮啦！松弛又有成就感的一天～".to_string()
                            } else {
                                format!("🌿 已轻点亮第 {} 件顺手小事，好节奏！", idx + 1)
                            };
                            self.set_status(msg, ToastKind::Success);
                            if now_done == 3 {
                                self.gameplay.trigger_celebration();
                            }
                        }
                    }
                }
            });
        });
        ui.add_space(8.0);

        // Top Overview Row: Realm Orb + 6-Axis Radar + Spirit Root Seal (responsive 3 -> 2+1 -> 1)
        crate::responsive_three_cols!(
            ui,
            920.0,
            |c0| {
                theme::xianxia_card(c0, GOLD, |ui| {
                ui.label(RichText::new("境界法印").color(GOLD).strong());
                if let Some(g) = &snap.growth_summary {
                    let next_lbl: std::borrow::Cow<'static, str> = g
                        .realm
                        .next_realm_name
                        .as_deref()
                        .map(|n| std::borrow::Cow::Owned(format!("下一境: {n} (-{})", g.realm.points_to_next)))
                        .unwrap_or(std::borrow::Cow::Borrowed("已臻至境"));
                    ui.vertical_centered(|ui| {
                        theme::draw_realm_orb(
                            ui,
                            &g.realm.name,
                            g.realm.level,
                            g.total_score,
                            g.realm.progress_pct,
                            &next_lbl,
                            self.reduce_motion,
                        );
                    });
                    ui.label(RichText::new(&g.realm.tagline).size(11.5).color(TEXT_MUTED));
                }
                });
            },
            |c1| {
                theme::xianxia_card(c1, JADE, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("六维修为星图").color(JADE).strong());
                    if let Some(g) = &snap.growth_summary {
                        if ui.small_button("📋 复制修为简报 (MD)").clicked() {
                            use std::fmt::Write as _;
                            let mut md = format!(
                                "# {} · 修为简报\n\n- 当前境界：第 {} 境「{}」（道果 {}）\n- 正式证道记录：{} 条\n\n## 六维修为\n",
                                profile.nickname,
                                g.realm.level,
                                g.realm.name,
                                g.total_score,
                                g.counts.official_events,
                            );
                            for d in &g.dimensions {
                                let _ = writeln!(
                                    md,
                                    "- **{}**：{} 分（{} 次记录）",
                                    d.name, d.score, d.event_count
                                );
                            }
                            ui.ctx().copy_text(md);
                            self.set_status("📋 已复制六维修为简报 (Markdown)！", ToastKind::Info);
                        }
                    }
                    if ui.small_button("🎯 去立大道志向").clicked() {
                        self.active_hall = Hall::Goals;
                    }
                });
                if let Some(g) = &snap.growth_summary {
                    ui.vertical_centered(|ui| {
                        theme::draw_dimension_radar(ui, &g.dimensions);
                    });
                    ui.label(
                        RichText::new(format!(
                            "正式记录 {} · 推演隔离 {} · 待证 {}",
                            g.counts.official_events,
                            g.counts.simulation_events_excluded,
                            g.counts.candidate_events_excluded
                        ))
                        .size(11.0)
                        .color(TEXT_MUTED),
                    );
                }
                });
            },
            |c2| {
                theme::xianxia_card(c2, AZURE, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("灵根印记").color(AZURE).strong());
                    let toggle_txt = if profile.spirit_root.hidden {
                        "显露灵根"
                    } else {
                        "隐藏灵根"
                    };
                    if ui.small_button(toggle_txt).clicked() {
                        let mut sr = serde_json::to_value(&profile.spirit_root).unwrap_or(json!({}));
                        if let Some(obj) = sr.as_object_mut() {
                            obj.insert("hidden".to_string(), json!(!profile.spirit_root.hidden));
                        }
                        self.trigger_post(
                            "切换灵根显隐",
                            "/api/v1/immortal/profile",
                            json!({
                                "profile_id": pid,
                                "nickname": profile.nickname,
                                "avatar_style": profile.avatar_style,
                                "mentor_persona": profile.mentor_persona,
                                "spirit_root": sr
                            }),
                            true,
                        );
                    }
                });
                ui.add_space(6.0);
                if profile.spirit_root.hidden {
                    ui.label(RichText::new("已隐去灵根标签，专注当下行动。").color(TEXT_MUTED));
                } else {
                    let lbl = if profile.spirit_root.label.is_empty() {
                        "万道初生灵根"
                    } else {
                        &profile.spirit_root.label
                    };
                    ui.label(RichText::new(lbl).size(16.0).color(GOLD).strong());
                    ui.label(
                        RichText::new("（仅作成长倾向参考，可随时重置或隐藏）")
                            .size(11.0)
                            .color(TEXT_MUTED),
                    );
                }
                ui.add_space(10.0);
                ui.label(RichText::new("快捷操作").color(TEXT_MUTED).size(11.5));
                if theme::gold_button(ui, "✦ 今日问师尊 · 生成三件功课").clicked() {
                    let default_wish = snap
                        .goals
                        .first()
                        .map(|g| format!("围绕当前目标「{}」安排今日三件可落地修炼功课", g.title))
                        .unwrap_or_else(|| "制定今日三件轻松可落地的修炼功课".to_string());
                    self.trigger_post(
                        "生成今日修炼功课",
                        "/api/v1/immortal/mentor/plan",
                        json!({
                            "profile_id": pid,
                            "wish": default_wish
                        }),
                        true,
                    );
                }
                if ui.button("🌿 休养一日（无负罪感）").clicked() {
                    self.trigger_post(
                        "记录休养一日",
                        "/api/v1/immortal/events/record",
                        json!({
                            "profile_id": pid,
                            "event_type": "user_rest_or_decline",
                            "dimension": "xinjing",
                            "reason": "主动休养调息，保护长期可持续修炼"
                        }),
                        true,
                    );
                }
                });
            },
        );

        ui.add_space(12.0);

        // Uplifting Inspiration & Value Compass (zero restriction, instant joy & creator momentum)
        theme::xianxia_card(ui, JADE, |ui| {
            let (mile_title, _) = self.market.creator.state.milestone_badge();
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("☀ 今日灵感与生财罗盘")
                        .size(15.5)
                        .color(JADE)
                        .strong(),
                );
                if ui
                    .add(
                        egui::Button::new(
                            RichText::new(format!("⚡ 灵光匣 {} 条（点此查看）", self.inspiration.state.sparks.len()))
                                .size(11.5)
                                .color(AZURE)
                                .strong(),
                        )
                        .fill(AZURE_SOFT)
                        .stroke(Stroke::new(1.0_f32, AZURE.gamma_multiply(0.6)))
                        .rounding(Rounding::same(12.0)),
                    )
                    .clicked()
                {
                    self.gameplay_tab = GameplaySubTab::Inspiration;
                    self.active_hall = Hall::Gameplay;
                }
                theme::pill(
                    ui,
                    &format!("📦 造物坊作品 {} 件", self.market.creator.state.packs.len()),
                    GOLD_SOFT,
                    GOLD,
                );
                theme::pill(
                    ui,
                    &format!(
                        "💰 现实实收 ¥{:.2} · {}",
                        self.market.creator.state.total_rmb(),
                        mile_title
                    ),
                    CRIMSON_SOFT,
                    GOLD_BRIGHT,
                );
                theme::pill(
                    ui,
                    &format!("🎁 奇遇印章 {} 枚", self.inspiration.state.serendipity_stamps),
                    JADE_SOFT,
                    JADE,
                );
            });
            ui.add_space(6.0);
            // Interactive 5-Step Inspiration -> Creation -> Storefront -> Income Value Loop
            let shop_exists = self.creator_shop_exists();
            let loop_steps = cosmos::evaluate_value_loop(
                &self.inspiration.state,
                &self.market.creator.state,
                shop_exists,
            );
            let done_steps = loop_steps.iter().filter(|s| s.done).count();
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("🌟 五步生财流光（{}/5）：", done_steps))
                        .size(11.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                for st in &loop_steps {
                    let prefix = if st.done { "✦" } else { "○" };
                    let btn_txt = format!("{} {} ({})", prefix, st.label, st.detail);
                    let fg = if st.done { JADE } else { TEXT_PARCHMENT };
                    let bg = if st.done { JADE_SOFT } else { BG_CARD_ALT };
                    if ui
                        .add(
                            egui::Button::new(RichText::new(btn_txt).size(11.5).color(fg))
                                .fill(bg)
                                .stroke(Stroke::new(
                                    1.0_f32,
                                    if st.done { JADE } else { BORDER_SUBTLE },
                                ))
                                .rounding(Rounding::same(12.0)),
                        )
                        .clicked()
                    {
                        match st.step_no {
                            1 | 2 => {
                                self.gameplay_tab = GameplaySubTab::Inspiration;
                                self.active_hall = Hall::Gameplay;
                            }
                            _ => {
                                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                                self.active_hall = Hall::Market;
                            }
                        }
                    }
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if ui.small_button("⚡ 去记一条灵光 / 碰撞生财点子").clicked() {
                    self.gameplay_tab = GameplaySubTab::Inspiration;
                    self.active_hall = Hall::Gameplay;
                }
                if ui.small_button("💎 进入造物坊打包作品并生成落地页").clicked() {
                    self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                    self.active_hall = Hall::Market;
                }
                if ui.small_button("🎋 打开山海声景 / 呼吸 / 离线派遣").clicked() {
                    self.gameplay_tab = GameplaySubTab::ZenFusion;
                    self.active_hall = Hall::Gameplay;
                }
                let term = cosmos::current_solar_term();
                if ui
                    .small_button(format!("🌿 节气【{}】与万道技能树", term.name))
                    .clicked()
                {
                    self.gameplay_tab = GameplaySubTab::Cosmos;
                    self.active_hall = Hall::Gameplay;
                }
                if ui.small_button("🎁 抽一张山海奇遇盲盒").clicked() {
                    self.gameplay_tab = GameplaySubTab::Inspiration;
                    self.active_hall = Hall::Gameplay;
                }
                if ui.small_button("🚀 一键构建全站个人宇宙").clicked() {
                    self.run_publish_full_universe();
                }
            });
        });

        ui.add_space(12.0);

        // Today's 3 Daily Actions
        theme::xianxia_card(ui, GOLD, |ui| {
            let mut active_cnt = 0usize;
            let mut completed_cnt = 0usize;
            let mut deferred_cnt = 0usize;
            for a in &snap.daily_actions {
                if a.status == "deferred" {
                    deferred_cnt += 1;
                } else {
                    active_cnt += 1;
                    if a.status == "completed" {
                        completed_cnt += 1;
                    }
                }
            }
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("今日三件修炼功课").size(16.0).color(GOLD).strong());
                if active_cnt > 0 {
                    theme::pill(
                        ui,
                        &format!("今日完成 {} / {}", completed_cnt, active_cnt),
                        if completed_cnt == active_cnt {
                            GOLD_SOFT
                        } else {
                            JADE_SOFT
                        },
                        if completed_cnt == active_cnt {
                            GOLD_BRIGHT
                        } else {
                            JADE
                        },
                    );
                    if ui.small_button("📋 复制今日清单").clicked() {
                        use std::fmt::Write as _;
                        let mut md = String::from("# 今日修炼功课清单\n\n");
                        for a in snap.daily_actions.iter().filter(|a| a.status != "deferred") {
                            let mark = if a.status == "completed" { "x" } else { " " };
                            let _ = writeln!(
                                md,
                                "- [{}] {}（约 {} 分钟）",
                                mark, a.title, a.estimated_minutes
                            );
                        }
                        ui.ctx().copy_text(md);
                        self.set_status(
                            format!("已复制 {} 项今日修炼功课为 Markdown 清单！", active_cnt),
                            ToastKind::Success,
                        );
                    }
                }
                ui.label(
                    RichText::new("（点选接令、点「分身」代拟草稿，或完成后直接证道入账）")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            });
            ui.add_space(6.0);
            if active_cnt == 0 {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("当前没有待办功课，可点击「今日问师尊」生成新功课。").color(TEXT_MUTED));
                    if ui.small_button("🧠 前往师尊殿生成功课").clicked() {
                        self.active_hall = Hall::Mentor;
                    }
                });
            } else {
                for act in snap.daily_actions.iter().filter(|a| a.status != "deferred") {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(8.0_f32))
                        .inner_margin(egui::Margin::same(10.0_f32))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                let slot_cn = match act.slot.as_str() {
                                    "primary" => "主修",
                                    "alt_1" => "备选一",
                                    "alt_2" => "备选二",
                                    other => other,
                                };
                                let (status_cn, st_bg, st_fg) = match act.status.as_str() {
                                    "recommended" => ("待接令", GOLD_SOFT, GOLD),
                                    "accepted" => ("修炼中", GOLD_SOFT, GOLD_BRIGHT),
                                    "dispatched" => ("分身已接单", AZURE_SOFT, AZURE),
                                    "completed" => ("已证道", JADE_SOFT, JADE),
                                    "resting" => ("休养中", theme::BG_CARD, VIOLET),
                                    "deferred" => ("已暂缓", theme::BG_CARD, TEXT_MUTED),
                                    other => (other, JADE_SOFT, JADE),
                                };
                                theme::pill(ui, slot_cn, GOLD_SOFT, GOLD);
                                theme::pill(ui, status_cn, st_bg, st_fg);
                                theme::pill(ui, &format!("{} 分钟", act.estimated_minutes), AZURE_SOFT, AZURE);
                                if let Some(tk) = &act.commander_ticket {
                                    let (bg, fg, lbl) = match tk.status.as_str() {
                                        "waiting_approval" => (CRIMSON_SOFT, CRIMSON, "分身待确认"),
                                        "succeeded" => (JADE_SOFT, JADE, "草稿已拟好"),
                                        _ => (GOLD_SOFT, GOLD, "分身待命"),
                                    };
                                    theme::pill(ui, lbl, bg, fg);
                                } else if act.has_draft {
                                    theme::pill(ui, "草稿已拟好", JADE_SOFT, JADE);
                                }
                                ui.label(RichText::new(&act.title).size(14.5).color(TEXT_MAIN).strong());
                            });
                            ui.label(RichText::new(&act.concrete_step).size(12.5).color(TEXT_MAIN));
                            if !act.reason.is_empty() {
                                ui.label(RichText::new(format!("师尊点拨：{}", act.reason)).size(11.5).color(TEXT_MUTED));
                            }
                            ui.horizontal_wrapped(|ui| {
                                if act.status == "recommended" {
                                    if ui.button("接令").clicked() {
                                        self.trigger_post(
                                            "接令功课",
                                            "/api/v1/immortal/actions/respond",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id,
                                                "decision": "accept"
                                            }),
                                            true,
                                        );
                                    }
                                }
                                let tk_status = act
                                    .commander_ticket
                                    .as_ref()
                                    .map(|t| t.status.as_str())
                                    .unwrap_or("");
                                if let Some(tk) = &act.commander_ticket {
                                    if tk.status == "waiting_approval" {
                                        if theme::gold_button(ui, "同意分身代办").clicked() {
                                            self.trigger_approval(&tk.ticket_id, "approve");
                                        }
                                        if ui.button("取消代办").clicked() {
                                            self.trigger_approval(&tk.ticket_id, "reject");
                                        }
                                    }
                                }
                                if act.status != "completed" && act.status != "resting" {
                                    if theme::jade_button(ui, "功成证道 (+15)").clicked() {
                                        self.trigger_post(
                                            "完成修炼功课",
                                            "/api/v1/immortal/actions/complete",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id,
                                                "evidence_ref": "Rust 客户端用户确认完成",
                                                "evidence_summary": "Rust 客户端用户确认完成"
                                            }),
                                            true,
                                        );
                                    }
                                    let has_draft = act.has_draft || tk_status == "succeeded";
                                    let is_drafting = self.drafting_action_id.as_deref() == Some(act.action_id.as_str());
                                    if is_drafting {
                                        ui.spinner();
                                        ui.add_enabled(false, egui::Button::new("分身中…"));
                                    } else if has_draft {
                                        if theme::gold_button(ui, "查看草稿").clicked() {
                                            let client = self.client();
                                            let tx = self.tx.clone();
                                            let p_c = pid.to_string();
                                            let a_c = act.action_id.clone();
                                            self.busy = true;
                                            self.set_status("正在打开草稿…", ToastKind::Info);
                                            thread::spawn(move || {
                                                let res = client.fetch_action_draft(&p_c, &a_c);
                                                let _ = tx.send(WorkerMsg::ActionDone {
                                                    label: "查看草稿".into(),
                                                    result: res,
                                                    refresh: false,
                                                });
                                            });
                                        }
                                        if ui.button("重拟").clicked() {
                                            self.drafting_action_id = Some(act.action_id.clone());
                                            self.trigger_post(
                                                "分身",
                                                "/api/v1/immortal/actions/execute_worker",
                                                json!({
                                                    "profile_id": pid,
                                                    "action_id": act.action_id,
                                                    "auto_dispatch": true,
                                                    "use_local_llm": true,
                                                    "regenerate": true
                                                }),
                                                true,
                                            );
                                        }
                                    } else if tk_status != "waiting_approval" {
                                        if ui.button("分身").clicked() {
                                            self.drafting_action_id = Some(act.action_id.clone());
                                            self.trigger_post(
                                                "分身",
                                                "/api/v1/immortal/actions/execute_worker",
                                                json!({
                                                    "profile_id": pid,
                                                    "action_id": act.action_id,
                                                    "auto_dispatch": true,
                                                    "use_local_llm": true
                                                }),
                                                true,
                                            );
                                        }
                                    }
                                    if ui.button("暂缓").clicked() {
                                        self.trigger_post(
                                            "暂缓功课",
                                            "/api/v1/immortal/actions/respond",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id,
                                                "decision": "defer"
                                            }),
                                            true,
                                        );
                                    }
                                }
                                if ui.small_button("⚡ 收入灵光").clicked() {
                                    let spark_txt = if act.concrete_step.trim().is_empty() {
                                        act.title.clone()
                                    } else {
                                        format!("{} — {}", act.title, act.concrete_step)
                                    };
                                    match self.inspiration.state.add_spark(&spark_txt, "今日功课") {
                                        Ok(_) => {
                                            self.set_status(
                                                format!("已将功课「{}」收入灵光匣！", act.title),
                                                ToastKind::Success,
                                            );
                                            self.gameplay.trigger_celebration();
                                        }
                                        Err(e) => self.set_status(e, ToastKind::Error),
                                    }
                                }
                            });
                        });
                    ui.add_space(6.0);
                }
            }
            if deferred_cnt > 0 {
                egui::CollapsingHeader::new(
                    RichText::new(format!("已暂缓的功课（{} 项，已移出今日待办）", deferred_cnt))
                        .size(11.5)
                        .color(TEXT_MUTED),
                )
                .default_open(false)
                .show(ui, |ui| {
                    for d_act in snap.daily_actions.iter().filter(|a| a.status == "deferred") {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new(format!("· {}", d_act.title)).size(12.0).color(TEXT_MUTED));
                            if ui.small_button("恢复接令").clicked() {
                                self.trigger_post(
                                    "恢复功课",
                                    "/api/v1/immortal/actions/respond",
                                    json!({
                                        "profile_id": pid,
                                        "action_id": d_act.action_id,
                                        "decision": "accept"
                                    }),
                                    true,
                                );
                            }
                        });
                    }
                });
            }
        });

        ui.add_space(12.0);

        // Heart Demon 5-card Zero-Typing Relief
        theme::xianxia_card(ui, CRIMSON, |ui| {
            ui.label(RichText::new("心魔试炼 · 零输入破障").size(15.0).color(CRIMSON).strong());
            ui.label(
                RichText::new("遇阻或疲惫时直接点选状态，师尊立即给出 5 分钟极小步或无负罪感休养：")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                let obstacles = [
                    ("procrastination", "拖延卡顿 · 启动阻力大"),
                    ("too_many_goals", "目标过多 · 注意力分散"),
                    ("overloaded_plan", "计划过重 · 步子太大"),
                    ("missing_feedback", "缺少反馈 · 看不到进展"),
                    ("low_energy", "精力不足 · 需要休整"),
                ];
                for (key, label) in obstacles {
                    if ui.button(label).clicked() {
                        self.trigger_post(
                            &format!("破除心魔：{label}"),
                            "/api/v1/immortal/mentor/obstacle",
                            json!({
                                "profile_id": pid,
                                "obstacle_kind": key,
                                "create_micro_action": true,
                                "choose_rest": key == "low_energy"
                            }),
                            true,
                        );
                    }
                }
            });
        });
    }

}

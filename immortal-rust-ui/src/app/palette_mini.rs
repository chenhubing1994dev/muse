use super::*;

impl ImmortalApp {
    pub(super) fn cycle_realm_theme(&mut self) {
        let all = zen_fusion::RealmTheme::all();
        let cur = all
            .iter()
            .position(|t| *t == self.zen_fusion.state.realm_theme)
            .unwrap_or(0);
        let next = all[(cur + 1) % all.len()];
        self.zen_fusion.state.realm_theme = next;
        self.zen_fusion.state.save();
        self.set_status(format!("🎨 万象意境主题已切换：{}", next.label()), ToastKind::Info);
    }

    pub(super) fn cycle_ambient_scene(&mut self) {
        let all = audio::AmbientScene::all();
        let cur = all
            .iter()
            .position(|s| *s == self.zen_fusion.state.ambient_scene)
            .unwrap_or(0);
        let next = all[(cur + 1) % all.len()];
        self.zen_fusion.state.ambient_scene = next;
        self.zen_fusion.state.save();
        audio::set_ambient_scene(next, self.sound_enabled);
        self.set_status(format!("🎵 山海声景已切换：{}", next.label()), ToastKind::Info);
    }

    pub(super) fn execute_palette_action(&mut self, ctx: &egui::Context, action: PaletteAction) {
        match action {
            PaletteAction::GoHub => self.active_hall = Hall::Hub,
            PaletteAction::GoInspiration => {
                self.gameplay_tab = GameplaySubTab::Inspiration;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoMetaphysics => {
                self.gameplay_tab = GameplaySubTab::Metaphysics;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoZenFusion => {
                self.gameplay_tab = GameplaySubTab::ZenFusion;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoCosmos => {
                self.gameplay_tab = GameplaySubTab::Cosmos;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoAlchemy => {
                self.gameplay_tab = GameplaySubTab::Alchemy;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoCreatorStudio => {
                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoMarket => {
                self.market.active_tab = crate::market::MarketTab::DownMountainMarket;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoVault => {
                self.market.active_tab = crate::market::MarketTab::ScriptureVault;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoAdventure => {
                self.market.active_tab = crate::market::MarketTab::AdventureHub;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoFellowship => {
                self.market.active_tab = crate::market::MarketTab::FellowshipHall;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoPet => self.active_hall = Hall::Pet,
            PaletteAction::GoMentor => self.active_hall = Hall::Mentor,
            PaletteAction::GoLoreVault => {
                self.active_hall = Hall::Mentor;
                self.lore_vault_open = true;
                if self.lore_vault.is_none() {
                    self.trigger_fetch_lore_vault(
                        self.lore_search_query.clone(),
                        self.selected_persona.clone(),
                    );
                }
                self.set_status("📚 已直达私藏秘阁（Fascon RRF 检索）", ToastKind::Info);
            }
            PaletteAction::GoGoals => self.active_hall = Hall::Goals,
            PaletteAction::GoSects => self.active_hall = Hall::Sects,
            PaletteAction::GoChronicle => self.active_hall = Hall::Chronicle,
            PaletteAction::GoSettings => self.active_hall = Hall::Settings,
            PaletteAction::GoApprovalQueue => {
                self.active_hall = Hall::Settings;
                self.ticket_status_filter = "waiting_approval".to_string();
                self.trigger_fetch_tickets();
                self.set_status("⚖ 已打开 Commander 待审批工单队列", ToastKind::Info);
            }
            PaletteAction::RefreshSnapshot => {
                self.trigger_refresh();
                self.trigger_fetch_tickets();
                self.set_status("↻ 正在同步全量灵脉快照与工单队列…", ToastKind::Info);
            }
            PaletteAction::ExportShopHome => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_shop_home_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🏮 个人小店主页已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportJoyReport => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_joy_report_html(
                    &base,
                    self.inspiration.state.sparks.len(),
                    self.inspiration.state.fused_ideas.len(),
                    self.inspiration.state.serendipity_stamps,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🎉 快乐与生财喜报卡已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportUniversePortal => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let nodes = cosmos::evaluate_skill_tree(
                    &self.inspiration.state,
                    &self.market.creator.state,
                    &self.gameplay.fun,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                );
                let unlocked = nodes.iter().filter(|n| n.unlocked).count();
                if let Ok(path) = cosmos::export_universe_portal_html(
                    &self.market.creator.state,
                    term,
                    unlocked,
                    nodes.len(),
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🌌 万道个人门户全站已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::PublishFullUniverse => {
                self.run_publish_full_universe();
            }
            PaletteAction::ExportTestimonialWall => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_testimonial_wall_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🌟 真实买家回音墙已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportVaultIndex => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.state.export_vault_index_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("📚 藏经阁公开数字书架已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportServicesCard => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_services_card_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🤝 创作者合作价目单已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportSkillTree => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let nodes = cosmos::evaluate_skill_tree(
                    &self.inspiration.state,
                    &self.market.creator.state,
                    &self.gameplay.fun,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                );
                if let Ok(path) = cosmos::export_skill_tree_html(
                    &self.market.creator.state,
                    &nodes,
                    term,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🌳 万道现实技能树图鉴已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportAboutPage => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let nodes = cosmos::evaluate_skill_tree(
                    &self.inspiration.state,
                    &self.market.creator.state,
                    &self.gameplay.fun,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                );
                if let Ok(path) = cosmos::export_about_page_html(
                    &self.market.creator.state,
                    &self.inspiration.state,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                    &nodes,
                    term,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("🪪 创作者自述与近况页已生成：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportSectCard => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                if let Ok(path) = cosmos::export_sect_card_html(
                    snap_ref,
                    &self.market.creator.state,
                    term,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(format!("🏯 宗门公开招生页已生成：{}", path.display()), ToastKind::Success);
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportOracleCard => {
                let base = crate::creator::CreatorState::storage_dir();
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                if let Ok(path) = crate::metaphysics::export_oracle_card_html(&reading, &base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(format!("☯ 万象玄学灵感签卡已生成：{}", path.display()), ToastKind::Success);
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportOracleJournal => {
                let base = crate::creator::CreatorState::storage_dir();
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                if let Ok(path) = crate::metaphysics::export_oracle_journal_html(
                    &self.meta_profile,
                    &reading,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(format!("📓 玄学历谱手账已生成：{}", path.display()), ToastKind::Success);
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::PlayLackingAmbient => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let scene =
                    crate::metaphysics::recommended_ambient(reading.five_elements.lacking);
                self.zen_fusion.state.ambient_scene = scene;
                self.zen_fusion.state.save();
                audio::set_ambient_scene(scene, self.sound_enabled);
                self.set_status(
                    format!(
                        "🎵 已按五行补{}切换调候声景：{}",
                        reading.five_elements.lacking.name(),
                        scene.label()
                    ),
                    ToastKind::Info,
                );
                self.gameplay.trigger_celebration();
            }
            PaletteAction::RollDestinedSpark => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let _ = self.inspiration.state.next_serendipity();
                let destined = crate::metaphysics::deduce_destined_serendipity(
                    &reading,
                    &self.inspiration.state,
                    &self.market.state,
                    self.inspiration.state.current_serendipity_idx,
                );
                let _ = self.inspiration.state.add_spark(
                    &format!("{} — {}", destined.title, destined.prompt),
                    "命盘奇遇",
                );
                self.set_status(format!("☯ 已撞出并收入灵光匣：{}", destined.title), ToastKind::Success);
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            PaletteAction::ExportSparkDigest => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok((path, md)) = crate::metaphysics::export_wuxing_spark_digest_md(
                    &self.inspiration.state,
                    &reading,
                    &base,
                ) {
                    ctx.copy_text(md);
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("📰 五行灵感微刊已合成并复制 Markdown：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportMonthlyHighlight => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok((path, md)) = crate::metaphysics::export_monthly_highlight_md(
                    &self.meta_profile,
                    &reading,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.zen_fusion.state,
                    &base,
                ) {
                    ctx.copy_text(md);
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.set_status(
                        format!("📅 月度高光一页纸已生成并复制 Markdown：{}", path.display()),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::CopyOraclePaletteCss => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let pal = crate::metaphysics::deduce_oracle_color_palette(&reading);
                ctx.copy_text(pal.css_vars);
                self.set_status(format!("🎨 已复制今日东方色卡「{}」CSS 变量！", pal.theme_name), ToastKind::Success);
                audio::play_wuxing_chord(
                    reading.five_elements.lacking.index(),
                    self.sound_enabled,
                );
            }
            PaletteAction::CopyOracleEmbed => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_deref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let snippet = crate::metaphysics::build_oracle_embed_snippet(&reading);
                ctx.copy_text(snippet);
                self.set_status("🔮 已复制「今日一签」博客/Notion 嵌入代码！", ToastKind::Success);
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            PaletteAction::BackupNow => {
                self.run_full_backup();
            }
            PaletteAction::ToggleMiniWidget => {
                if self.mini_widget_mode {
                    self.exit_mini_widget(ctx);
                } else {
                    self.enter_mini_widget(ctx);
                }
            }
            PaletteAction::CycleAmbient => self.cycle_ambient_scene(),
            PaletteAction::CycleTheme => self.cycle_realm_theme(),
            PaletteAction::RestDay => {
                if let Some(pid) = self.current_profile_id() {
                    self.trigger_post(
                        "记录休养一日",
                        "/api/v1/immortal/events/record",
                        json!({
                            "profile_id": pid,
                            "event_type": "user_rest_or_decline",
                            "dimension": "xinjing",
                            "reason": "通过神念令主动休养调息，无负罪感"
                        }),
                        true,
                    );
                }
            }
        }
    }

    pub(super) fn enter_mini_widget(&mut self, ctx: &egui::Context) {
        self.mini_widget_mode = true;
        ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(Vec2::new(340.0, 460.0)));
        ctx.send_viewport_cmd(egui::ViewportCommand::WindowLevel(
            egui::WindowLevel::AlwaysOnTop,
        ));
        audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
    }

    pub(super) fn exit_mini_widget(&mut self, ctx: &egui::Context) {
        self.mini_widget_mode = false;
        ctx.send_viewport_cmd(egui::ViewportCommand::WindowLevel(
            egui::WindowLevel::Normal,
        ));
        ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(Vec2::new(1360.0, 860.0)));
        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
    }

    pub(super) fn render_mini_widget(&mut self, ctx: &egui::Context) {
        if !ctx.wants_keyboard_input() && ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
            self.exit_mini_widget(ctx);
            return;
        }
        egui::CentralPanel::default()
            .frame(
                egui::Frame::none()
                    .fill(theme::BG_DEEP)
                    .inner_margin(egui::Margin::same(12.0_f32)),
            )
            .show(ctx, |ui| {
                static EMPTY_SNAP: std::sync::OnceLock<Arc<ImmortalSnapshot>> =
                    std::sync::OnceLock::new();
                let snap = self.snapshot.clone().unwrap_or_else(|| {
                    Arc::clone(EMPTY_SNAP.get_or_init(|| Arc::new(ImmortalSnapshot::default())))
                });
                let species = pet::PetState::derive_species(&snap);
                let stage = self.pet.state.evolution_stage(&snap);
                let stones = self
                    .market
                    .state
                    .available_stones(&snap, self.gameplay.fun.meditation_sessions_completed);

                ui.horizontal_wrapped(|ui| {
                    ui.label(theme::kai_text("万道伴修挂件", 17.0, GOLD_BRIGHT));
                    let th_short = self.zen_fusion.state.realm_theme.short_label();
                    if ui
                        .small_button(RichText::new(th_short).color(VIOLET))
                        .on_hover_text("一键切换万象意境主题 (Ctrl+Shift+T)")
                        .clicked()
                    {
                        self.cycle_realm_theme();
                    }
                    let amb_short = self.zen_fusion.state.ambient_scene.short_label();
                    if ui
                        .small_button(amb_short)
                        .on_hover_text("一键切换山海氛围音 (Ctrl+Shift+A)")
                        .clicked()
                    {
                        self.cycle_ambient_scene();
                    }
                    if theme::gold_button(ui, "展开完整九殿 (Esc)").clicked() {
                        self.exit_mini_widget(ctx);
                    }
                });
                ui.add_space(6.0);

                ui.vertical_centered(|ui| {
                    pet::draw_pet_canvas(
                        ui,
                        species,
                        stage,
                        &self.pet.state.pet_name,
                        self.reduce_motion,
                    );
                });
                ui.add_space(6.0);

                ui.horizontal_wrapped(|ui| {
                    if let Some(ref g) = snap.growth_summary {
                        theme::pill(
                            ui,
                            &format!("Lv.{} {}", g.realm.level, g.realm.name),
                            GOLD_SOFT,
                            GOLD,
                        );
                    }
                    theme::pill(ui, &format!("💎 {} 灵石", stones), AZURE_SOFT, AZURE);
                });

                ui.add_space(6.0);
                let mini_reading = self.cached_personal_reading(&snap);
                let mini_pal = crate::metaphysics::deduce_oracle_color_palette(&mini_reading);
                let [pr, pg, pb] = mini_pal.colors[0].2;
                let mini_accent = egui::Color32::from_rgb(pr, pg, pb);
                theme::xianxia_card(ui, mini_accent, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!(
                                "☯ {} · {}",
                                mini_reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时"),
                                mini_reading.iching.name.split('·').next().unwrap_or(mini_reading.iching.name).trim()
                            ))
                            .size(12.5)
                            .color(GOLD_BRIGHT)
                            .strong(),
                        );
                        theme::pill(
                            ui,
                            mini_reading.qimen.gate_name.split('·').next().unwrap_or(mini_reading.qimen.gate_name).trim(),
                            AZURE_SOFT,
                            AZURE,
                        );
                    });
                    ui.label(
                        RichText::new(mini_reading.iching.creative_angle)
                            .size(11.0)
                            .color(TEXT_PARCHMENT),
                    );
                    let mini_pet_nudge = crate::metaphysics::deduce_pet_oracle_nudge(
                        species,
                        &self.pet.state.pet_name,
                        &mini_reading,
                    );
                    ui.label(
                        RichText::new(format!("🐾 {}", mini_pet_nudge.whisper))
                            .size(10.5)
                            .color(JADE),
                    );
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("⚡ 收灵感").clicked() {
                            let _ = self.inspiration.state.add_spark(
                                &format!(
                                    "{} — {}",
                                    mini_reading.deduced_inspiration_title,
                                    mini_reading.iching.creative_angle
                                ),
                                "迷你挂件灵感",
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        if ui.small_button("🎵 补缺声景").clicked() {
                            let scene = crate::metaphysics::recommended_ambient(
                                mini_reading.five_elements.lacking,
                            );
                            self.zen_fusion.state.ambient_scene = scene;
                            self.zen_fusion.state.save();
                            audio::set_ambient_scene(scene, self.sound_enabled);
                            self.gameplay.trigger_celebration();
                        }
                        if ui.small_button("🎶 五音").clicked() {
                            audio::play_wuxing_chord(
                                mini_reading.five_elements.lacking.index(),
                                self.sound_enabled,
                            );
                        }
                        if ui.small_button("🥤 微补饮").clicked() {
                            let drink =
                                crate::metaphysics::deduce_three_min_wuxing_drink(&mini_reading);
                            self.gameplay.fun.record_pill(
                                drink.drink_name,
                                "三分钟微补饮",
                                &drink.mood_tip,
                            );
                            let _ = self.inspiration.state.add_spark(
                                &format!("【今日微补饮·{}】{}", drink.drink_name, drink.prep_line),
                                "迷你挂件治愈",
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_wuxing_chord(
                                mini_reading.five_elements.lacking.index(),
                                self.sound_enabled,
                            );
                        }
                        if ui.small_button("🎲 撞灵光").clicked() {
                            let _ = self.inspiration.state.next_serendipity();
                            let hit = crate::metaphysics::deduce_destined_serendipity(
                                &mini_reading,
                                &self.inspiration.state,
                                &self.market.state,
                                self.inspiration.state.current_serendipity_idx,
                            );
                            let _ = self.inspiration.state.add_spark(
                                &format!("{} — {}", hit.title, hit.prompt),
                                "迷你挂件奇遇",
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        if ui.small_button("☯ 万象盘").clicked() {
                            self.gameplay_tab = GameplaySubTab::Metaphysics;
                            self.active_hall = Hall::Gameplay;
                            self.exit_mini_widget(ctx);
                        }
                    });
                });

                ui.add_space(6.0);
                theme::xianxia_card(ui, JADE, |ui| {
                    let rem = (self.gameplay.med_target_secs - self.gameplay.med_elapsed_secs)
                        .max(0.0) as u64;
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!(
                                "🧘 聚灵打坐 {:02}:{:02}",
                                rem / 60,
                                rem % 60
                            ))
                            .size(14.0)
                            .color(JADE)
                            .strong(),
                        );
                        if self.gameplay.med_running {
                            if ui.small_button("暂停").clicked() {
                                self.gameplay.med_running = false;
                                self.gameplay.med_last_frame_time = None;
                            }
                        } else if theme::jade_button(ui, "起修").clicked() {
                            self.gameplay.med_running = true;
                            self.gameplay.med_last_frame_time = None;
                            audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
                        }
                        if ui.small_button("重置").clicked() {
                            self.gameplay.med_running = false;
                            self.gameplay.med_elapsed_secs = 0.0;
                            self.gameplay.med_last_frame_time = None;
                        }
                    });
                });

                ui.add_space(4.0);
                // Daily Solar Term & Micro-Monetization Fortune Spark in Floating Spirit Orb
                let mini_term = cosmos::current_solar_term();
                let daily_prompt = cosmos::daily_spark_prompt(self.inspiration.state.twist_seed as usize);
                theme::xianxia_card(ui, GOLD, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, &format!("🌿 {}", mini_term.name), GOLD_SOFT, GOLD_BRIGHT);
                        if ui.small_button("🎲 换一签").clicked() {
                            self.inspiration.state.twist_seed =
                                self.inspiration.state.twist_seed.wrapping_add(1);
                            self.inspiration.state.save();
                            audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
                        }
                        if ui.small_button("⚡ 收灵签").clicked() {
                            if self
                                .inspiration
                                .state
                                .add_spark(daily_prompt, "挂件顺风灵签")
                                .is_ok()
                            {
                                self.pet.state.mood_line =
                                    "已帮主子收好今日顺风生财灵签！".into();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        }
                    });
                    ui.add_space(3.0);
                    ui.label(RichText::new(daily_prompt).size(11.0).color(TEXT_MAIN));
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("🛠 直达造物坊").clicked() {
                            self.exit_mini_widget(ctx);
                            self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                            self.active_hall = Hall::Market;
                        }
                        if ui.small_button("📜 直达天机周报").clicked() {
                            self.exit_mini_widget(ctx);
                            self.gameplay_tab = GameplaySubTab::Cosmos;
                            self.active_hall = Hall::Gameplay;
                        }
                        if ui.small_button("🧠 问灵宠AI").clicked() {
                            self.exit_mini_widget(ctx);
                            self.active_hall = Hall::Mentor;
                            if let Some(pid) = self.current_profile_id() {
                                let prompt = format!(
                                    "请以温暖可爱的伴生灵宠「{}」的口吻，结合当前【{}】节气与今天这条顺风灵签「{}」，给我一句鼓励和 1 个 10 分钟内就能轻松动手的小行动建议！",
                                    self.pet.state.pet_name, mini_term.name, daily_prompt
                                );
                                self.trigger_post(
                                    "灵宠挂件 · 本地AI暖心灵感",
                                    "/api/v1/immortal/mentor/ask",
                                    json!({
                                        "profile_id": pid,
                                        "question": prompt
                                    }),
                                    false,
                                );
                            }
                        }
                    });
                });
                ui.add_space(4.0);
                ui.horizontal_wrapped(|ui| {
                    let resp = ui.add(
                        egui::TextEdit::singleline(&mut self.inspiration.spark_input)
                            .desired_width((ui.available_width() - 68.0).clamp(160.0, 260.0))
                            .hint_text("⚡ 3秒记一闪灵光（Enter 直存）..."),
                    );
                    let enter_save =
                        resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                    if (ui.small_button("收入匣").clicked() || enter_save)
                        && !self.inspiration.spark_input.trim().is_empty()
                    {
                        let trimmed = self.inspiration.spark_input.trim();
                        if self.inspiration.state.add_spark(trimmed, "挂件灵光").is_ok() {
                            let preview: String = trimmed.chars().take(18).collect();
                            self.inspiration.spark_input.clear();
                            self.pet.state.mood_line =
                                format!("帮主子把「{}」收进灵光匣啦！", preview);
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                    }
                });
                ui.add_space(4.0);
                ui.label(
                    RichText::new(format!(
                        "💭 {}：{}",
                        self.pet.state.pet_name, self.pet.state.mood_line
                    ))
                    .size(11.0)
                    .color(TEXT_PARCHMENT),
                );
            });
    }
}

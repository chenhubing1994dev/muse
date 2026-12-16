use super::*;

impl ImmortalApp {
    pub(super) fn render_gameplay(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.as_str();

        theme::draw_banner_header(
            ui,
            self.textures.sect_banner.as_ref(),
            "灵",
            "天机灵感炉 · 奇遇灵厨与打坐",
            "零束缚激发灵感与生财切口 · 灵光发酵 · 山海奇遇盲盒 · 药食同源灵厨与沉浸打坐",
            124.0,
        );
        ui.add_space(8.0);
        ui.horizontal_wrapped(|ui| {
            let is_insp = self.gameplay_tab == GameplaySubTab::Inspiration;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("⚡ 灵光匣 · 天机灵感炉与奇遇")
                            .size(13.0)
                            .color(if is_insp { GOLD_BRIGHT } else { TEXT_MAIN }),
                    )
                    .fill(if is_insp { GOLD_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_insp { GOLD } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(225.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Inspiration;
            }
            let is_meta = self.gameplay_tab == GameplaySubTab::Metaphysics;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("☯ 万象玄学推演 · 五行·周易·奇门·紫微")
                            .size(13.0)
                            .color(if is_meta { GOLD_BRIGHT } else { TEXT_MAIN }),
                    )
                    .fill(if is_meta { CRIMSON_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_meta { VIOLET } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(260.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Metaphysics;
            }
            let is_zen = self.gameplay_tab == GameplaySubTab::ZenFusion;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("🎋 山海意境工坊 · 声景·派遣·星图")
                            .size(13.0)
                            .color(if is_zen { AZURE } else { TEXT_MAIN }),
                    )
                    .fill(if is_zen { AZURE_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_zen { AZURE } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(240.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::ZenFusion;
            }
            let is_cosmos = self.gameplay_tab == GameplaySubTab::Cosmos;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("🌿 节气洞天 · 万道技能树")
                            .size(13.0)
                            .color(if is_cosmos { VIOLET } else { TEXT_MAIN }),
                    )
                    .fill(if is_cosmos { CRIMSON_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_cosmos { VIOLET } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(195.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Cosmos;
            }
            let is_alc = self.gameplay_tab == GameplaySubTab::Alchemy;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("🍲 药王灵厨 · 打坐与灵签称号")
                            .size(13.0)
                            .color(if is_alc { JADE } else { TEXT_MAIN }),
                    )
                    .fill(if is_alc { JADE_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_alc { JADE } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(220.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Alchemy;
            }
        });
        ui.add_space(10.0);

        if self.gameplay_tab == GameplaySubTab::Metaphysics {
            self.render_inline_mentor_result(ui, "师尊深度解盘结果");
            let m_out = crate::metaphysics::render_metaphysics_tab(
                ui,
                &mut self.meta_profile,
                snap,
                &mut self.inspiration.state,
                &self.market.state,
                &self.market.fellowship.state,
                &self.gameplay.fun,
                &self.zen_fusion.state,
                &mut self.status_banner,
            );
            if m_out.celebrate {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            if let Some(scene) = m_out.set_ambient {
                self.zen_fusion.state.ambient_scene = scene;
                self.zen_fusion.state.save();
                audio::set_ambient_scene(scene, self.sound_enabled);
                self.set_status(
                    format!("🎵 已按五行补缺切换调候声景：{}", scene.label()),
                    ToastKind::Info,
                );
            }
            if let Some(el_idx) = m_out.play_wuxing_chord {
                audio::play_wuxing_chord(el_idx, self.sound_enabled);
                self.set_status(
                    format!(
                        "🎶 正在奏响今日主卦五音和弦：{}",
                        audio::wuxing_note_label(el_idx)
                    ),
                    ToastKind::Info,
                );
            }
            if let Some((title, pitch, body)) = m_out.send_to_creator {
                self.market.creator.prefill_from_draft(&title, &pitch, &body);
                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                self.active_hall = Hall::Market;
                self.set_status(format!("💎 已将「{}」送入造物坊草稿！", title), ToastKind::Success);
                return;
            }
            if let Some(prompt) = m_out.ask_llm_prompt {
                self.trigger_mentor_ask_stream(
                    "万象玄学盘 · 师尊深度解盘",
                    json!({
                        "profile_id": pid,
                        "question": prompt,
                        "mentor_persona": "shushu",
                        "mentor_model": self.custom_mentor_model.trim(),
                        "mentor_base_url": self.custom_mentor_base_url.trim()
                    }),
                );
            }
            self.render_inline_mentor_result(ui, "师尊深度解盘结果");
            return;
        }

        if self.gameplay_tab == GameplaySubTab::Cosmos {
            let c_out = cosmos::render_cosmos_tab(
                ui,
                &mut self.inspiration.state,
                &self.market.creator.state,
                &self.gameplay.fun,
                &self.market.adventure.state,
                &self.market.fellowship.state,
                &self.zen_fusion.state,
                &mut self.status_banner,
            );
            if c_out.celebrate {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            if let Some(prompt) = c_out.ask_llm_prompt {
                if let Some(pid) = self.current_profile_id() {
                    self.trigger_mentor_ask_stream(
                        "天机周报 · 本地AI定制下周方案",
                        json!({
                            "profile_id": pid,
                            "question": prompt,
                            "mentor_persona": self.selected_persona,
                            "mentor_model": self.custom_mentor_model.trim(),
                            "mentor_base_url": self.custom_mentor_base_url.trim()
                        }),
                    );
                }
            }
            self.render_inline_mentor_result(ui, "天机周报 · 师尊定制方案");
            return;
        }

        if self.gameplay_tab == GameplaySubTab::ZenFusion {
            let zen_reading = self.cached_personal_reading(snap);
            if zen_fusion::render_zen_fusion_tab(
                ui,
                &mut self.zen_fusion,
                &mut self.inspiration.state,
                &self.market.creator.state,
                &self.market.state,
                &zen_reading,
                self.sound_enabled,
                self.reduce_motion,
            ) {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            return;
        }

        if self.gameplay_tab == GameplaySubTab::Inspiration {
            let insp_reading = self.cached_personal_reading(snap);
            let out = inspiration::render_inspiration_tab(
                ui,
                &mut self.inspiration,
                &mut self.market.state,
                &insp_reading,
            );
            if out.celebrate {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            if let Some(idea) = out.send_to_creator {
                self.market.creator.prefill_from_idea(&idea);
                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                self.active_hall = Hall::Market;
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                return;
            }
            if let Some(prompt) = out.ask_llm_prompt {
                self.trigger_mentor_ask_stream(
                    "天机灵感炉 · 本地AI生财展开",
                    json!({
                        "profile_id": pid,
                        "question": prompt,
                        "mentor_persona": self.selected_persona,
                        "mentor_model": self.custom_mentor_model.trim(),
                        "mentor_base_url": self.custom_mentor_base_url.trim()
                    }),
                );
            }
            self.render_inline_mentor_result(ui, "天机灵感炉 · 师尊展开结果");
            return;
        }

        // Row 1: Daily Fortune Tube + Immersive Meditation Focus Timer (responsive)
        crate::responsive_two_cols!(ui, 760.0, |ui| {
            theme::xianxia_card(ui, GOLD, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(theme::kai_text("天机灵签 · 每日奇遇", 19.0, GOLD_BRIGHT));
                    if theme::gold_button(ui, "🎋 摇签问天机").clicked() {
                        self.gameplay.fun.fortune_draws_count += 1;
                        let idx = gameplay::pick_fortune_index(self.gameplay.fun.fortune_draws_count);
                        self.gameplay.fun.last_fortune_idx = Some(idx);
                        self.gameplay.fun.save();
                        self.gameplay.trigger_celebration();
                        audio::play_sfx(SfxKind::FortuneRattle, self.sound_enabled);
                    }
                });
                ui.add_space(6.0);
                if let Some(idx) = self.gameplay.fun.last_fortune_idx {
                    let slip = &FORTUNE_SLIPS[idx % FORTUNE_SLIPS.len()];
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, slip.rank, GOLD_SOFT, GOLD_BRIGHT);
                        ui.label(theme::kai_text(slip.title, 17.0, GOLD));
                    });
                    ui.label(RichText::new(format!("「{}」", slip.poem)).size(13.0).color(TEXT_PARCHMENT));
                    ui.label(RichText::new(format!("今日吉道：{}", slip.lucky_dao)).size(11.5).color(JADE));
                    ui.add_space(6.0);
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(8.0_f32))
                        .inner_margin(egui::Margin::same(10.0_f32))
                        .show(ui, |ui| {
                            ui.label(RichText::new(slip.quest_title).color(TEXT_MAIN).strong());
                            ui.label(RichText::new(slip.quest_step).size(11.5).color(TEXT_MUTED));
                            ui.add_space(4.0);
                            ui.horizontal_wrapped(|ui| {
                                if theme::jade_button(ui, "✓ 我已完成此奇遇微步 (+12)").clicked() {
                                    self.trigger_post(
                                        slip.quest_title,
                                        "/api/v1/immortal/events/record",
                                        json!({
                                            "profile_id": pid,
                                            "event_type": "user_confirmed",
                                            "dimension": slip.dimension,
                                            "reason": format!("天机奇遇完成：{} — {}", slip.title, slip.quest_title)
                                        }),
                                        true,
                                    );
                                }
                                if ui.small_button("⚡ 收入灵光匣").clicked() {
                                    let _ = self.inspiration.state.add_spark(
                                        &format!("【{}·{}】{} — {}", slip.rank, slip.title, slip.quest_title, slip.quest_step),
                                        "今日灵签",
                                    );
                                    self.set_status(format!("已将灵签「{}」收入灵光匣！", slip.title), ToastKind::Success);
                                    self.gameplay.trigger_celebration();
                                }
                                if ui.small_button("📋 复制灵签").clicked() {
                                    let share = format!(
                                        "🎋 今日天机灵签 · 【{}】{}\n「{}」\n今日吉道：{}\n奇遇微步：{} — {}",
                                        slip.rank,
                                        slip.title,
                                        slip.poem,
                                        slip.lucky_dao,
                                        slip.quest_title,
                                        slip.quest_step
                                    );
                                    ui.ctx().copy_text(share);
                                    self.set_status(
                                        format!("📋 已复制灵签「{}」分享文案！", slip.title),
                                        ToastKind::Info,
                                    );
                                }
                            });
                        });
                } else {
                    ui.label(
                        RichText::new("点击「摇签问天机」，抽取今日仙途灵签与 5 分钟零压力奇遇微步。")
                            .color(TEXT_MUTED),
                    );
                }
            });
        }, |ui| {
            theme::xianxia_card(ui, JADE, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(theme::kai_text("聚灵打坐 · 沉浸专注", 19.0, JADE));
                    ui.label(
                        RichText::new(format!("累计圆满 {} 次", self.gameplay.fun.meditation_sessions_completed))
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                });
                ui.horizontal_wrapped(|ui| {
                    ui.vertical_centered(|ui| {
                        let prog = (self.gameplay.med_elapsed_secs / self.gameplay.med_target_secs.max(1.0)) as f32;
                        let rem = (self.gameplay.med_target_secs - self.gameplay.med_elapsed_secs).max(0.0);
                        gameplay::draw_meditation_vortex(
                            ui,
                            prog,
                            rem,
                            self.gameplay.med_running,
                            self.reduce_motion,
                        );
                    });
                    ui.vertical(|ui| {
                        ui.label(RichText::new("选择周天时长：").size(12.0).color(TEXT_MUTED));
                        ui.horizontal_wrapped(|ui| {
                            for (mins, lbl) in [
                                (5.0, "5分破冰"),
                                (15.0, "15分小周天"),
                                (25.0, "25分大周天"),
                                (45.0, "45分深度闭关"),
                            ] {
                                let selected = (self.gameplay.med_target_secs - mins * 60.0).abs() < 1.0;
                                if ui
                                    .add_enabled(
                                        !self.gameplay.med_running,
                                        egui::SelectableLabel::new(selected, lbl),
                                    )
                                    .clicked()
                                {
                                    self.gameplay.med_target_secs = mins * 60.0;
                                    self.gameplay.med_elapsed_secs = 0.0;
                                    self.gameplay.med_completed_banner = false;
                                }
                            }
                        });
                        ui.add_space(6.0);
                        ui.horizontal_wrapped(|ui| {
                            if !self.gameplay.med_running {
                                if theme::jade_button(ui, "▶ 开始入定").clicked() {
                                    if self.gameplay.med_elapsed_secs >= self.gameplay.med_target_secs {
                                        self.gameplay.med_elapsed_secs = 0.0;
                                    }
                                    self.gameplay.med_completed_banner = false;
                                    self.gameplay.med_running = true;
                                }
                            } else if ui.button("⏸ 暂歇收功").clicked() {
                                self.gameplay.med_running = false;
                            }
                            if ui.button("↺ 重置").clicked() {
                                self.gameplay.med_running = false;
                                self.gameplay.med_elapsed_secs = 0.0;
                                self.gameplay.med_completed_banner = false;
                            }
                        });
                        if self.gameplay.med_completed_banner {
                            ui.add_space(6.0);
                            ui.label(RichText::new("✦ 周天圆满！灵气归元").color(GOLD_BRIGHT).strong());
                            if theme::gold_button(ui, "记入真实专注道果 (+15)").clicked() {
                                self.gameplay.med_completed_banner = false;
                                let mins = (self.gameplay.med_target_secs / 60.0).round() as i64;
                                self.trigger_post(
                                    "聚灵打坐圆满记道果",
                                    "/api/v1/immortal/events/record",
                                    json!({
                                        "profile_id": pid,
                                        "event_type": "user_completed",
                                        "dimension": "xinjing",
                                        "reason": format!("完成 {mins} 分钟沉浸式聚灵打坐专注")
                                    }),
                                    true,
                                );
                            }
                        }
                    });
                });
            });
        });

        ui.add_space(10.0);

        // Row 2: Full-width adaptive Dual-Mode Alchemy Furnace & Culinary Kitchen (药王丹房 · 药食同源灵厨)
        theme::xianxia_card(ui, VIOLET, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(theme::kai_text("药王丹房 · 药食同源灵厨", 19.0, GOLD_BRIGHT));
                    ui.selectable_value(
                        &mut self.gameplay.furnace_mode,
                        gameplay::FurnaceMode::AlchemyPill,
                        "丹炉炼丹",
                    );
                    ui.selectable_value(
                        &mut self.gameplay.furnace_mode,
                        gameplay::FurnaceMode::CulinaryCuisine,
                        "仙厨灵膳",
                    );
                });
                let is_food = self.gameplay.furnace_mode == gameplay::FurnaceMode::CulinaryCuisine;
                ui.label(
                    RichText::new(if is_food {
                        "药食同源不苦口：六维修为凝聚温润食材，任选 2~3 味烹制治愈灵膳茶饮（附现实饮食灵感，可投喂灵宠）："
                    } else {
                        "传统仙侠丹道：六维真实修为自动凝聚本草灵草，任选 2~3 味投入丹炉炼制纪念灵丹（不虚增正式道果）："
                    })
                    .size(11.5)
                    .color(TEXT_MUTED),
                );
                ui.add_space(6.0);
                let herbs = gameplay::derive_herbs_from_snapshot(snap);
                let seasonal_secret = gameplay::current_seasonal_secret();
                let mut secret_req_joined = String::with_capacity(48);
                for req in seasonal_secret.required_dims {
                    if let Some(h) = herbs.iter().find(|h| h.dim_key == req) {
                        if !secret_req_joined.is_empty() {
                            secret_req_joined.push_str(" + ");
                        }
                        secret_req_joined.push_str(if is_food { h.food_name } else { h.herb_name });
                    }
                }
                let secret_title = if is_food {
                    seasonal_secret.dish_name
                } else {
                    seasonal_secret.pill_name
                };
                ui.horizontal_wrapped(|ui| {
                    theme::pill(
                        ui,
                        &format!("✨ {}", seasonal_secret.season_label),
                        GOLD_SOFT,
                        GOLD_BRIGHT,
                    );
                    ui.label(
                        RichText::new(format!(
                            "当季秘方「{}」配伍：{}",
                            secret_title,
                            secret_req_joined
                        ))
                        .size(11.5)
                        .color(TEXT_PARCHMENT),
                    );
                    if ui.small_button("✨ 一键配齐当季秘方").clicked() {
                        self.gameplay.selected_herbs = seasonal_secret
                            .required_dims
                            .iter()
                            .map(|s| (*s).to_string())
                            .collect();
                    }
                });
                ui.add_space(4.0);
                ui.horizontal_wrapped(|ui| {
                    gameplay::draw_alchemy_furnace(
                        ui,
                        self.gameplay.alchemy_brewing_secs,
                        self.gameplay.selected_herbs.len(),
                        self.reduce_motion,
                    );
                    ui.vertical(|ui| {
                        ui.horizontal_wrapped(|ui| {
                            for h in &herbs {
                                let sel = self.gameplay.selected_herbs.iter().any(|k| k == h.dim_key);
                                let display_name = if is_food { h.food_name } else { h.herb_name };
                                let txt = format!("{display_name} ×{}", h.count);
                                if ui.selectable_label(sel, txt).on_hover_text(h.flavor).clicked() {
                                    if sel {
                                        self.gameplay.selected_herbs.retain(|k| k != h.dim_key);
                                    } else if self.gameplay.selected_herbs.len() < 3 {
                                        self.gameplay.selected_herbs.push(h.dim_key.to_string());
                                    }
                                }
                            }
                        });
                        ui.add_space(6.0);
                        let can_brew = self.gameplay.alchemy_brewing_secs <= 0.0
                            && !self.gameplay.selected_herbs.is_empty();
                        let brew_btn_txt = if is_food { "🍲 开火烹制灵膳" } else { "🔥 开炉炼丹" };
                        ui.horizontal_wrapped(|ui| {
                            if ui
                                .add_enabled(can_brew, egui::Button::new(RichText::new(brew_btn_txt).color(theme::BG_DEEP).strong()).fill(GOLD))
                                .clicked()
                            {
                                self.gameplay.alchemy_brewing_secs = 2.0;
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                            if ui
                                .add(
                                    egui::Button::new(
                                        RichText::new("☯ 按我命盘辨证开炉（零失败奇丹）")
                                            .color(GOLD_BRIGHT)
                                            .strong(),
                                    )
                                    .fill(CRIMSON_SOFT)
                                    .stroke(Stroke::new(1.0_f32, VIOLET)),
                                )
                                .clicked()
                            {
                                let reading = self.cached_personal_reading(snap);
                                let deduced = crate::metaphysics::deduce_alchemy_pill(
                                    &reading,
                                    &self.gameplay.selected_herbs,
                                );
                                self.gameplay.fun.record_pill(
                                    &deduced.name,
                                    &deduced.grade,
                                    &deduced.effect_note,
                                );
                                let _ = self.inspiration.state.add_spark(
                                    &deduced.inspiration_hook,
                                    "辨证炼丹",
                                );
                                self.gameplay.last_refined_toast = format!(
                                    "☯ 辨证补{}成丹「{}」（{}）！{} — 专属丹评灵感已自动收入灵光匣！",
                                    deduced.target_element.name(),
                                    deduced.name,
                                    deduced.grade,
                                    deduced.effect_note
                                );
                                self.gameplay.trigger_celebration();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                            if ui
                                .button("🍵 按节气+五行配今日茶饮并导出食单卡")
                                .clicked()
                            {
                                let tea_reading = self.cached_personal_reading(snap);
                                let tea = crate::metaphysics::deduce_seasonal_wuxing_tea(&tea_reading);
                                self.gameplay.fun.record_pill(
                                    &tea.name,
                                    &tea.grade,
                                    &tea.story_note,
                                );
                                let base = crate::creator::CreatorState::storage_dir();
                                match gameplay::export_recipe_card_html(
                                    &tea.name,
                                    &tea.grade,
                                    &tea.story_note,
                                    &tea.ingredients,
                                    &base,
                                ) {
                                    Ok(path) => {
                                        crate::cosmos::open_path_in_os(&path.display().to_string());
                                        self.gameplay.last_refined_toast = format!(
                                            "🍵 今日节气五行茶饮「{}」已生成并导出食单卡：{}",
                                            tea.name,
                                            path.display()
                                        );
                                        self.gameplay.trigger_celebration();
                                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                                    }
                                    Err(e) => self.gameplay.last_refined_toast = e,
                                }
                            }
                            let drink_reading = self.cached_personal_reading(snap);
                            let drink = crate::metaphysics::deduce_three_min_wuxing_drink(&drink_reading);
                            if ui
                                .button(format!("🥤 今日 3 分钟微补饮：{}", drink.drink_name))
                                .on_hover_text(format!("{}｜{}", drink.prep_line, drink.mood_tip))
                                .clicked()
                            {
                                self.gameplay.fun.record_pill(
                                    drink.drink_name,
                                    "三分钟微补饮",
                                    &drink.mood_tip,
                                );
                                let _ = self.inspiration.state.add_spark(
                                    &format!("【今日微补饮·{}】{}（{}）", drink.drink_name, drink.prep_line, drink.mood_tip),
                                    "药食治愈",
                                );
                                self.gameplay.last_refined_toast = format!(
                                    "🥤 已记为今日治愈小事：「{}」— {}",
                                    drink.drink_name, drink.prep_line
                                );
                                self.gameplay.trigger_celebration();
                                audio::play_wuxing_chord(
                                    drink_reading.five_elements.lacking.index(),
                                    self.sound_enabled,
                                );
                            }
                            let has_recipe_source = !self.gameplay.selected_herbs.is_empty()
                                || !self.gameplay.fun.refined_pills.is_empty();
                            if ui
                                .add_enabled(
                                    has_recipe_source,
                                    egui::Button::new("🌐 导出食谱海报 (RECIPE_CARD.html)"),
                                )
                                .clicked()
                            {
                                let (r_name, r_grade, r_note, r_ings): (String, String, String, Vec<String>) =
                                    if !self.gameplay.selected_herbs.is_empty() {
                                        let month = gameplay::current_month_now();
                                        let (n, g, e, _) = if is_food {
                                            gameplay::match_culinary_recipe_with_month(
                                                &self.gameplay.selected_herbs,
                                                month,
                                            )
                                        } else {
                                            gameplay::match_alchemy_recipe_with_month(
                                                &self.gameplay.selected_herbs,
                                                month,
                                            )
                                        };
                                        let ings = self
                                            .gameplay
                                            .selected_herbs
                                            .iter()
                                            .filter_map(|k| {
                                                herbs.iter().find(|h| h.dim_key == k).map(|h| {
                                                    if is_food { h.food_name } else { h.herb_name }.to_string()
                                                })
                                            })
                                            .collect();
                                        (n.to_string(), g.to_string(), e.to_string(), ings)
                                    } else {
                                        let last = self.gameplay.fun.refined_pills.last().unwrap();
                                        (
                                            last.name.clone(),
                                            last.grade.clone(),
                                            last.effect_note.clone(),
                                            vec!["当季六维灵材".to_string()],
                                        )
                                    };
                                let base = crate::creator::CreatorState::storage_dir();
                                match gameplay::export_recipe_card_html(&r_name, &r_grade, &r_note, &r_ings, &base) {
                                    Ok(path) => {
                                        crate::cosmos::open_path_in_os(&path.display().to_string());
                                        self.gameplay.last_refined_toast = format!(
                                            "食谱海报已生成并在浏览器打开（门户将自动收录）：{}",
                                            path.display()
                                        );
                                        self.gameplay.trigger_celebration();
                                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                                    }
                                    Err(e) => self.gameplay.last_refined_toast = e,
                                }
                            }
                            if ui
                                .add_enabled(has_recipe_source, egui::Button::new("⚡ 收入灵光匣"))
                                .clicked()
                            {
                                let (r_name, r_grade, r_note) = if !self.gameplay.selected_herbs.is_empty() {
                                    let month = gameplay::current_month_now();
                                    let (n, g, e, _) = if is_food {
                                        gameplay::match_culinary_recipe_with_month(
                                            &self.gameplay.selected_herbs,
                                            month,
                                        )
                                    } else {
                                        gameplay::match_alchemy_recipe_with_month(
                                            &self.gameplay.selected_herbs,
                                            month,
                                        )
                                    };
                                    (n.to_string(), g.to_string(), e.to_string())
                                } else {
                                    let last = self.gameplay.fun.refined_pills.last().unwrap();
                                    (last.name.clone(), last.grade.clone(), last.effect_note.clone())
                                };
                                let _ = self.inspiration.state.add_spark(
                                    &format!("【药食同源】{}（{}）— {}", r_name, r_grade, r_note),
                                    "药食同源灵厨",
                                );
                                self.gameplay.last_refined_toast =
                                    format!("已将「{}」收入灵光匣，可发酵为食疗内容或数字作品！", r_name);
                                self.gameplay.trigger_celebration();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        });
                        if !self.gameplay.last_refined_toast.is_empty() {
                            ui.label(RichText::new(&self.gameplay.last_refined_toast).size(11.5).color(JADE));
                        }
                    });
                });
                // Custom & Classic Rare-Book Recipe Workshop (古籍抽选 / 自拟丹方)
                ui.add_space(10.0);
                ui.separator();
                ui.add_space(6.0);
                const CLASSIC_RECIPES: [(&str, &str, &str); 8] = [
                    ("桂圆红枣暖心饮", "桂圆肉 + 去核红枣 + 陈皮丝", "出自《饮膳正要》思路：温润甘甜，适合冬夜手脚凉、熬夜后小啜"),
                    ("陈皮紫苏理气饮", "新会老陈皮 + 干紫苏叶 + 生姜两片", "出自《本草纲目拾遗》日常代茶思路：解腻理气，阴雨沉闷时极舒爽"),
                    ("雪梨百合润燥羹", "雪梨 + 干百合 + 银耳 + 少量冰糖", "出自《随息居饮食谱》：秋燥暖气房咽干时温炖一碗，润而不腻"),
                    ("山药莲子固元汤", "铁棍山药 + 去芯莲子 + 芡实 + 红枣", "出自《千金食治》食养思路：平和养脾胃，久坐脑力消耗大时极稳"),
                    ("枸杞菊花明目茶", "杭白菊 + 宁夏枸杞 + 决明子微炒", "出自《遵生八笺》清饮：长时间盯屏幕用眼酸涩时的日常清茶"),
                    ("梅花雪水清心粥", "粳米 + 干白梅花 + 冰糖少许", "出自南宋《山家清供》雅膳：清香疏郁，适合心浮气躁时慢煮一碗"),
                    ("生姜红糖温中饮", "老姜切片 + 古法红糖 + 葱白一小段", "出自《老老恒言》民间家常方：受凉初起或雨淋后趁热饮用发微汗"),
                    ("黑芝麻核桃乌发糊", "九蒸九晒黑芝麻 + 核桃仁 + 炒糯米粉", "出自《本草纲目》谷果食养：早起冲调一碗，香气厚实耐饿"),
                ];
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("古籍丹方 · 自拟配方").size(14.0).color(GOLD_BRIGHT).strong());
                    if theme::gold_button(ui, "随机从古籍抽一方").clicked() {
                        let seed = std::time::SystemTime::now()
                            .duration_since(std::time::UNIX_EPOCH)
                            .map(|d| d.subsec_nanos() as usize)
                            .unwrap_or(0);
                        let idx = (self.classic_recipe_idx + 1 + (seed % CLASSIC_RECIPES.len()))
                            % CLASSIC_RECIPES.len();
                        self.classic_recipe_idx = idx;
                        let (n, ing, note) = CLASSIC_RECIPES[idx];
                        self.custom_recipe_name = n.to_string();
                        self.custom_recipe_ingredients = ing.to_string();
                        self.custom_recipe_note = note.to_string();
                        self.set_status(format!("已从古籍中抽得「{}」", n), ToastKind::Info);
                    }
                    for (idx, (name, ing, note)) in CLASSIC_RECIPES.iter().enumerate() {
                        if ui.small_button(*name).clicked() {
                            self.classic_recipe_idx = idx;
                            self.custom_recipe_name = (*name).to_string();
                            self.custom_recipe_ingredients = (*ing).to_string();
                            self.custom_recipe_note = (*note).to_string();
                        }
                    }
                });
                ui.add_space(6.0);
                let field_w = (ui.available_width() - 24.0).max(200.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label("丹方名称：");
                    ui.add(
                        egui::TextEdit::singleline(&mut self.custom_recipe_name)
                            .desired_width((field_w * 0.28).clamp(130.0, 240.0))
                            .hint_text("如：陈皮紫苏理气饮"),
                    );
                    ui.label("配伍/食材：");
                    ui.add(
                        egui::TextEdit::singleline(&mut self.custom_recipe_ingredients)
                            .desired_width((field_w * 0.42).clamp(180.0, 380.0))
                            .hint_text("填入你自拟或古籍中的食材/药材配伍"),
                    );
                });
                ui.horizontal_wrapped(|ui| {
                    ui.label("出处/心得：");
                    ui.add(
                        egui::TextEdit::singleline(&mut self.custom_recipe_note)
                            .desired_width((field_w * 0.65).clamp(220.0, 560.0))
                            .hint_text("可选：古籍出处、火候或个人体会"),
                    );
                    if theme::jade_button(ui, "录入/炼制此方").clicked() {
                        let r_name = self.custom_recipe_name.trim();
                        if r_name.is_empty() {
                            self.set_status("请先填写丹方名称，或点击上方古籍随机抽一方。", ToastKind::Warning);
                        } else {
                            let r_ing = self.custom_recipe_ingredients.trim();
                            let r_note = self.custom_recipe_note.trim();
                            let full_note = if r_ing.is_empty() {
                                r_note.to_string()
                            } else if r_note.is_empty() {
                                format!("配伍：{r_ing}")
                            } else {
                                format!("配伍：{r_ing}｜{r_note}")
                            };
                            self.gameplay
                                .fun
                                .record_pill(r_name, "自拟/古籍方", &full_note);
                            self.gameplay.last_refined_toast =
                                format!("已将「{}」录入丹药图鉴（{}）", r_name, full_note);
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            self.set_status(format!("✓ 已录入丹方「{}」到图鉴！", r_name), ToastKind::Success);
                        }
                    }
                    if ui.button("请药王谷采药翁考据此方").clicked() {
                        let r_name = self.custom_recipe_name.trim();
                        let r_ing = self.custom_recipe_ingredients.trim();
                        if r_name.is_empty() && r_ing.is_empty() {
                            self.set_status("请先填写或抽选一个丹方，再请采药翁考据。", ToastKind::Warning);
                        } else {
                            let q = format!(
                                "请从古籍本草、民间铃医验方视角考据「{}」（配伍：{}，备注：{}）：讲清它的古籍出处或民间渊源、古人配伍思路、以及需要避坑的风险禁忌（不开剂量处方）。",
                                r_name, r_ing, self.custom_recipe_note.trim()
                            );
                            self.trigger_mentor_ask_stream(
                                "药王谷采药翁 · 丹方考据",
                                json!({
                                    "profile_id": pid,
                                    "question": q,
                                    "mentor_persona": "pianfang",
                                    "mentor_model": self.custom_mentor_model.trim(),
                                    "mentor_base_url": self.custom_mentor_base_url.trim()
                                }),
                            );
                        }
                    }
                });

                if !self.gameplay.fun.refined_pills.is_empty() {
                    ui.add_space(10.0);
                    ui.separator();
                    ui.add_space(6.0);
                    let total_kinds = self.gameplay.fun.refined_pills.len();
                    let total_portions: u32 =
                        self.gameplay.fun.refined_pills.iter().map(|p| p.count).sum();
                    let mut copy_pouch_md = false;
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new("我的灵膳 & 丹药图鉴（可去 Ctrl+4 投喂伴生灵宠）：")
                                .size(12.0)
                                .color(GOLD),
                        );
                        theme::pill(
                            ui,
                            &format!("共 {} 种 · 累计 {} 份", total_kinds, total_portions),
                            GOLD_SOFT,
                            GOLD_BRIGHT,
                        );
                        if ui.small_button("📋 复制图鉴 (MD)").clicked() {
                            copy_pouch_md = true;
                        }
                        if ui.small_button("🐾 去灵宠洞府投喂").clicked() {
                            self.active_hall = Hall::Pet;
                        }
                    });
                    if copy_pouch_md {
                        use std::fmt::Write as _;
                        let mut md = format!(
                            "# 🍲 我的灵膳 & 丹药图鉴（共 {} 种 · 累计 {} 份）\n\n",
                            total_kinds, total_portions
                        );
                        for (i, pill) in self.gameplay.fun.refined_pills.iter().enumerate() {
                            if pill.effect_note.is_empty() {
                                let _ = writeln!(
                                    md,
                                    "{}. **{}** ×{}（{}）",
                                    i + 1,
                                    pill.name,
                                    pill.count,
                                    pill.grade
                                );
                            } else {
                                let _ = writeln!(
                                    md,
                                    "{}. **{}** ×{}（{}）— {}",
                                    i + 1,
                                    pill.name,
                                    pill.count,
                                    pill.grade,
                                    pill.effect_note
                                );
                            }
                        }
                        ui.ctx().copy_text(md);
                        self.set_status(
                            format!("📋 已复制 {} 种灵膳/丹药图鉴（Markdown）！", total_kinds),
                            ToastKind::Info,
                        );
                    }
                    ui.add_space(4.0);
                    let avail_w = ui.available_width().max(260.0);
                    let col_count = ((avail_w / 245.0).floor() as usize).clamp(1, 4);
                    let card_w = ((avail_w - (col_count as f32 - 1.0) * 8.0) / col_count as f32).max(180.0);
                    egui::Grid::new("alchemy_pills_adaptive_grid")
                        .num_columns(col_count)
                        .spacing([8.0, 8.0])
                        .show(ui, |ui| {
                            for (i, pill) in self.gameplay.fun.refined_pills.iter().enumerate() {
                                ui.allocate_ui_with_layout(
                                    egui::vec2(card_w, 0.0),
                                    egui::Layout::top_down(egui::Align::LEFT),
                                    |ui| {
                                        egui::Frame::none()
                                            .fill(BG_CARD_ALT)
                                            .stroke(Stroke::new(1.0_f32, GOLD.gamma_multiply(0.45)))
                                            .rounding(Rounding::same(8.0))
                                            .inner_margin(egui::Margin::same(8.0))
                                            .show(ui, |ui| {
                                                ui.set_min_width(card_w - 18.0);
                                                ui.horizontal_wrapped(|ui| {
                                                    ui.label(
                                                        RichText::new(&pill.name)
                                                            .size(13.0)
                                                            .color(GOLD_BRIGHT)
                                                            .strong(),
                                                    );
                                                    ui.label(
                                                        RichText::new(format!("×{}", pill.count))
                                                            .size(12.0)
                                                            .color(JADE)
                                                            .strong(),
                                                    );
                                                });
                                                ui.label(
                                                    RichText::new(&pill.grade)
                                                        .size(11.0)
                                                        .color(AZURE),
                                                );
                                                if !pill.effect_note.is_empty() {
                                                    ui.label(
                                                        RichText::new(&pill.effect_note)
                                                            .size(11.0)
                                                            .color(TEXT_MUTED),
                                                    );
                                                }
                                            });
                                    },
                                );
                                if (i + 1) % col_count == 0 {
                                    ui.end_row();
                                }
                            }
                        });
                }
        });

        self.render_inline_mentor_result(ui, "药王谷采药翁 · 丹方考据");

        ui.add_space(10.0);
        theme::xianxia_card(ui, AZURE, |ui| {
                let badges = gameplay::compute_titles(snap, &self.gameplay.fun);
                let total_badges = badges.len();
                let unlocked_badges = badges.iter().filter(|b| b.unlocked).count();
                let pct = if total_badges > 0 {
                    (unlocked_badges * 100) / total_badges
                } else {
                    0
                };
                ui.horizontal_wrapped(|ui| {
                    ui.label(theme::kai_text("仙途称号 · 成就勋章墙", 19.0, AZURE));
                    theme::pill(
                        ui,
                        &format!("已解锁 {} / {} · {}%", unlocked_badges, total_badges, pct),
                        if unlocked_badges == total_badges {
                            GOLD_SOFT
                        } else {
                            JADE_SOFT
                        },
                        if unlocked_badges == total_badges {
                            GOLD_BRIGHT
                        } else {
                            JADE
                        },
                    );
                    let locked_badges = total_badges.saturating_sub(unlocked_badges);
                    for (key, lbl) in [
                        ("all", format!("全部 ({total_badges})")),
                        ("unlocked", format!("已解锁 ({unlocked_badges})")),
                        ("locked", format!("未解锁 ({locked_badges})")),
                    ] {
                        let sel = self.title_filter == key;
                        if ui
                            .selectable_label(
                                sel,
                                RichText::new(lbl)
                                    .size(11.0)
                                    .color(if sel { GOLD } else { TEXT_MUTED }),
                            )
                            .clicked()
                            && !sel
                        {
                            self.title_filter = key.to_string();
                        }
                    }
                    if ui.small_button("📋 复制称号榜 (MD)").clicked() {
                        use std::fmt::Write as _;
                        let mut md = format!(
                            "# 🏅 修炼里程碑称号榜（已解锁 {unlocked_badges}/{total_badges}）\n\n"
                        );
                        for b in &badges {
                            let mark = if b.unlocked { "x" } else { " " };
                            let eq = if b.unlocked && self.gameplay.fun.equipped_title == b.title {
                                "（当前佩戴）"
                            } else {
                                ""
                            };
                            let _ = writeln!(md, "- [{mark}] **【{}】**{} — {}", b.title, eq, b.desc);
                        }
                        ui.ctx().copy_text(md);
                        self.set_status(
                            format!("🏅 已复制修炼称号榜（{unlocked_badges}/{total_badges}）！"),
                            ToastKind::Info,
                        );
                    }
                });
                ui.add(
                    egui::ProgressBar::new(unlocked_badges as f32 / total_badges.max(1) as f32)
                        .desired_height(6.0)
                        .fill(JADE),
                );
                ui.label(
                    RichText::new("全部称号均由真实修炼里程碑解锁，点击已解锁称号即可佩戴在道号旁：")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
                ui.add_space(6.0);
                let filter_mode: u8 = match self.title_filter.as_str() {
                    "unlocked" => 1,
                    "locked" => 2,
                    _ => 0,
                };
                let mut shown = 0usize;
                for b in badges {
                    let keep = match filter_mode {
                        1 => b.unlocked,
                        2 => !b.unlocked,
                        _ => true,
                    };
                    if !keep {
                        continue;
                    }
                    shown += 1;
                    ui.horizontal_wrapped(|ui| {
                        if b.unlocked {
                            let eq = self.gameplay.fun.equipped_title == b.title;
                            theme::pill(
                                ui,
                                &format!("【{}】", b.title),
                                if eq { GOLD_SOFT } else { JADE_SOFT },
                                if eq { GOLD_BRIGHT } else { JADE },
                            );
                            ui.label(RichText::new(b.desc).size(11.5).color(TEXT_MAIN));
                            if eq {
                                ui.label(RichText::new("佩戴中").size(11.0).color(GOLD));
                                if ui.small_button("卸下").clicked() {
                                    self.gameplay.fun.equipped_title.clear();
                                    self.gameplay.fun.save();
                                    self.set_status("已卸下当前佩戴称号", ToastKind::Info);
                                }
                            } else if ui.small_button("佩戴").clicked() {
                                self.gameplay.fun.equipped_title = b.title.to_string();
                                self.gameplay.fun.save();
                                self.gameplay.trigger_celebration();
                                self.set_status(
                                    format!("已佩戴称号【{}】！", b.title),
                                    ToastKind::Success,
                                );
                            }
                        } else {
                            theme::pill(ui, &format!("未解锁 · {}", b.title), BG_CARD_ALT, TEXT_MUTED);
                            ui.label(RichText::new(b.desc).size(11.0).color(TEXT_MUTED));
                        }
                    });
                }
                if shown == 0 {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new("当前筛选下暂无称号，可切换「全部」查看所有修炼里程碑。")
                                .size(11.5)
                                .color(TEXT_MUTED),
                        );
                        if self.title_filter != "all" && ui.small_button("🔄 切换全部").clicked() {
                            self.title_filter = "all".to_string();
                        }
                    });
                }
        });
    }

}

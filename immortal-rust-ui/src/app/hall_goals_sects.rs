use super::*;

impl ImmortalApp {
    pub(super) fn render_goals(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.as_str();

        let goal_reading = self.cached_personal_reading(snap);
        let active_goal_title = snap
            .goals
            .first()
            .map(|g| g.title.as_str())
            .unwrap_or(self.new_goal_title.as_str());
        let micro_step =
            crate::metaphysics::deduce_goal_micro_step(active_goal_title, &goal_reading);
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(&micro_step.headline)
                        .size(12.2)
                        .color(TEXT_PARCHMENT),
                );
                if ui.small_button("✨ 收入灵光匣").clicked() {
                    if self
                        .inspiration
                        .state
                        .add_spark(&micro_step.spark_text, "目标微步")
                        .is_ok()
                    {
                        self.set_status("🌱 已将今日 5 分钟目标微步收入灵光匣！", ToastKind::Success);
                        self.gameplay.trigger_celebration();
                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                    }
                }
            });
        });
        ui.add_space(6.0);

        theme::xianxia_card(ui, GOLD, |ui| {
            ui.label(RichText::new("大道志向与渡劫里程碑").size(16.0).color(GOLD).strong());
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("零输入道志预设：").size(11.5).color(TEXT_MUTED));
                for (title, path, days) in [
                    ("7日打磨并上架1份轻量作品包", "chuangzuo_dao", 7_i64),
                    ("14日整理藏经阁10篇精选笔记", "zhihui_dao", 14_i64),
                    ("7日温润早睡与本草茶饮节律", "yangsheng_dao", 7_i64),
                    ("21日每天25分钟专注剑心块", "zilv_dao", 21_i64),
                ] {
                    if ui.small_button(title).clicked() {
                        self.new_goal_title = title.to_string();
                        self.new_goal_path = path.to_string();
                        self.new_goal_days = days;
                    }
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                let gw = (ui.available_width() * 0.40).clamp(180.0, 340.0);
                let goal_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.new_goal_title)
                        .desired_width(gw)
                        .hint_text("输入新的阶段目标（Enter 立下道志）..."),
                );
                let selected_path_name = snap
                    .dao_paths
                    .iter()
                    .find(|d| d.key == self.new_goal_path)
                    .map(|d| d.name.as_str())
                    .unwrap_or(&self.new_goal_path);
                egui::ComboBox::from_id_salt("goal_dao_path_cb")
                    .selected_text(selected_path_name)
                    .width(110.0)
                    .show_ui(ui, |ui| {
                        for dp in &snap.dao_paths {
                            let active = self.new_goal_path == dp.key;
                            if ui.selectable_label(active, &dp.name).clicked() && !active {
                                self.new_goal_path = dp.key.clone();
                            }
                        }
                    });
                ui.add(egui::DragValue::new(&mut self.new_goal_days).range(3..=365).suffix(" 天"));
                let enter_goal =
                    goal_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if (theme::gold_button(ui, "+ 立下道志").clicked() || enter_goal)
                    && !self.new_goal_title.trim().is_empty()
                {
                    let payload = json!({
                        "profile_id": pid,
                        "title": self.new_goal_title.trim(),
                        "dao_path": self.new_goal_path,
                        "target_days": self.new_goal_days
                    });
                    self.new_goal_title.clear();
                    self.trigger_post("创建大道志向", "/api/v1/immortal/goals", payload, true);
                }
            });
            ui.add_space(8.0);
            let active_cnt = snap.goals.iter().filter(|g| g.status == "active").count();
            let done_cnt = snap.goals.len().saturating_sub(active_cnt);
            let mut copy_goals_md = false;
            ui.horizontal_wrapped(|ui| {
                for (val, lbl) in [
                    ("all", format!("全部 ({})", snap.goals.len())),
                    ("active", format!("进行中 ({active_cnt})")),
                    ("completed", format!("已达成 ({done_cnt})")),
                ] {
                    let active = self.goal_status_filter == val;
                    if ui.selectable_label(active, lbl).clicked() && !active {
                        self.goal_status_filter = val.to_string();
                    }
                }
                if !snap.goals.is_empty() && ui.small_button("📋 复制道志清单 (MD)").clicked() {
                    copy_goals_md = true;
                }
            });
            if !snap.goals.is_empty() {
                ui.add_space(3.0);
                let goal_frac = done_cnt as f32 / snap.goals.len().max(1) as f32;
                ui.add(
                    egui::ProgressBar::new(goal_frac)
                        .desired_height(6.0)
                        .fill(GOLD),
                );
            }
            ui.add_space(4.0);
            let goal_filter_mode: u8 = match self.goal_status_filter.as_str() {
                "active" => 1,
                "completed" => 2,
                _ => 0,
            };
            if copy_goals_md {
                use std::fmt::Write as _;
                let mut md = format!(
                    "# 🌱 大道志向清单（已达成 {done_cnt} / {}）\n\n",
                    snap.goals.len()
                );
                for g in snap.goals.iter().filter(|g| match goal_filter_mode {
                    1 => g.status == "active",
                    2 => g.status != "active",
                    _ => true,
                }) {
                    let chk = if g.status == "active" { " " } else { "x" };
                    let _ = writeln!(
                        md,
                        "- [{}] **{}**（{}天 · {}）",
                        chk, g.title, g.target_days, g.dao_path
                    );
                }
                ui.ctx().copy_text(md);
                self.set_status("📋 已复制当前大道志向清单（Markdown）！", ToastKind::Info);
            }
            let mut shown_goals = 0usize;
            for g in snap.goals.iter().filter(|g| match goal_filter_mode {
                1 => g.status == "active",
                2 => g.status != "active",
                _ => true,
            }) {
                shown_goals += 1;
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            let (p_bg, p_fg) = if g.status == "active" {
                                (JADE_SOFT, JADE)
                            } else {
                                (GOLD_SOFT, GOLD_BRIGHT)
                            };
                            theme::pill(ui, &g.status, p_bg, p_fg);
                            ui.label(RichText::new(&g.title).size(14.0).color(TEXT_MAIN).strong());
                            ui.label(RichText::new(format!("({}天 · {})", g.target_days, g.dao_path)).size(11.5).color(TEXT_MUTED));
                            if g.status == "active" {
                                if theme::gold_button(ui, "⚡ 渡劫达成 (+35)").clicked() {
                                    self.trigger_post(
                                        &format!("渡劫达成：{}", g.title),
                                        "/api/v1/immortal/events/record",
                                        json!({
                                            "profile_id": pid,
                                            "event_type": "project_milestone",
                                            "dimension": g.dimension,
                                            "source_ref": g.goal_id,
                                            "evidence_ref": format!("goal-milestone:{}", g.goal_id),
                                            "reason": format!("完成阶段志向：{}", g.title)
                                        }),
                                        true,
                                    );
                                }
                                if ui.small_button("🧠 请师尊拆解").clicked() {
                                    self.mentor_question = format!(
                                        "请帮我把「{}」（{}天）拆解成今天 15 分钟就能开始的无痛第一步。",
                                        g.title, g.target_days
                                    );
                                    self.active_hall = Hall::Mentor;
                                }
                                if ui.small_button("⚡ 收入灵光").clicked() {
                                    let _ = self.inspiration.state.add_spark(
                                        &format!("大道志向：{}（{}天 · {}）", g.title, g.target_days, g.dao_path),
                                        "大道志向",
                                    );
                                    self.set_status("已将此道志收入「⚡ 灵光匣」！", ToastKind::Success);
                                }
                            }
                        });
                    });
                ui.add_space(5.0);
            }
            if shown_goals == 0 {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(if snap.goals.is_empty() {
                            "尚未立下大道志向，可点击上方预设或输入阶段目标。"
                        } else {
                            "当前筛选条件下暂无道志，可切换「全部」查看。"
                        })
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                    if !snap.goals.is_empty()
                        && self.goal_status_filter != "all"
                        && ui.small_button("🔄 切换全部").clicked()
                    {
                        self.goal_status_filter = "all".to_string();
                    }
                });
            }
        });

        ui.add_space(10.0);

        crate::responsive_two_cols!(ui, 760.0, |ui| {
            theme::xianxia_card(ui, JADE, |ui| {
                ui.label(RichText::new("本地现实证据采集").size(15.0).color(JADE).strong());
                ui.horizontal_wrapped(|ui| {
                    ui.label("扫描最近 Git 提交数：");
                    ui.add(egui::DragValue::new(&mut self.git_max_commits).range(1..=20));
                    if ui.button("扫描 Git 候选证据").clicked() {
                        self.trigger_post(
                            "扫描本地 Git 证据",
                            "/api/v1/immortal/evidence/scan_local",
                            json!({
                                "profile_id": pid,
                                "max_commits": self.git_max_commits,
                                "dimension": "lingli"
                            }),
                            true,
                        );
                    }
                });
                ui.add_space(6.0);
                ui.horizontal_wrapped(|ui| {
                    let sw = (ui.available_width() * 0.38).clamp(120.0, 220.0);
                    ui.label("工作区子目录：");
                    let sub_resp = ui.add(
                        egui::TextEdit::singleline(&mut self.artifact_subdir)
                            .desired_width(sw)
                            .hint_text("如 src / docs（Enter 扫描）"),
                    );
                    let enter_scan =
                        sub_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                    if ui.button("扫描作品文件").clicked() || enter_scan {
                        self.trigger_post(
                            "扫描本地作品文件",
                            "/api/v1/immortal/evidence/scan_artifacts",
                            json!({
                                "profile_id": pid,
                                "subdir": self.artifact_subdir.trim(),
                                "max_files": 6,
                                "dimension": "linggan"
                            }),
                            true,
                        );
                    }
                });

                let cand_count = snap
                    .timeline
                    .iter()
                    .filter(|ev| ev.verification_status == "candidate_unverified" && ev.revoked_at.is_none())
                    .take(6)
                    .count();
                if cand_count > 0 {
                    ui.add_space(8.0);
                    ui.label(
                        RichText::new(format!("待确认候选证据（{} 条，确认后计入 +20 道果）：", cand_count))
                            .size(11.5)
                            .color(GOLD),
                    );
                    for ev in snap
                        .timeline
                        .iter()
                        .filter(|ev| ev.verification_status == "candidate_unverified" && ev.revoked_at.is_none())
                        .take(6)
                    {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new(&ev.reason).size(11.5).color(TEXT_MAIN));
                            if theme::jade_button(ui, "✓ 确认计入修为").clicked() {
                                self.trigger_post(
                                    "确认候选证据",
                                    "/api/v1/immortal/evidence/confirm",
                                    json!({
                                        "profile_id": pid,
                                        "candidate_event_id": ev.event_id,
                                        "dimension": ev.dimension
                                    }),
                                    true,
                                );
                            }
                        });
                    }
                }
            });
        }, |ui| {
            theme::xianxia_card(ui, AZURE, |ui| {
                ui.label(RichText::new("本地授权连接器（.ics / .csv）").size(15.0).color(AZURE).strong());
                ui.horizontal_wrapped(|ui| {
                    for (ctype, clbl) in [
                        ("local_ics_calendar", "日历 .ics"),
                        ("local_activity_csv", "活动 .csv"),
                    ] {
                        let active = self.connector_type == ctype;
                        if ui.selectable_label(active, clbl).clicked() && !active {
                            self.connector_type = ctype.to_string();
                        }
                    }
                });
                let path_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.connector_file_path)
                        .hint_text("输入本地 .ics / .csv 文件路径（回车授权导入）")
                        .desired_width(f32::INFINITY),
                );
                let path_ready = !self.connector_file_path.trim().is_empty();
                let enter_import = path_ready
                    && path_resp.lost_focus()
                    && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if ui
                    .add_enabled(path_ready, egui::Button::new("明确授权并导入本地文件"))
                    .clicked()
                    || enter_import
                {
                    self.trigger_post(
                        "导入本地授权连接器",
                        "/api/v1/immortal/connectors/import_local",
                        json!({
                            "profile_id": pid,
                            "connector_type": self.connector_type,
                            "file_path": self.connector_file_path.trim(),
                            "consent_granted": true
                        }),
                        true,
                    );
                }
                ui.add_space(6.0);
                for c in &snap.connectors {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, &c.consent_status, JADE_SOFT, JADE);
                        ui.label(RichText::new(format!("{} (导入 {})", c.connector_type, c.imported_count)).size(11.5));
                        if c.consent_status == "granted" && ui.small_button("撤销授权").clicked() {
                            self.trigger_post(
                                "撤销连接器授权",
                                "/api/v1/immortal/connectors/revoke",
                                json!({ "profile_id": pid, "connector_id": c.connector_id }),
                                true,
                            );
                        }
                    });
                }
            });
        });
    }

    pub(super) fn render_sects(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.as_str();

        theme::draw_banner_header(
            ui,
            self.textures.sect_banner.as_ref(),
            "宗",
            "万道宗门 · 丹鼎问道与开宗立派",
            "十二大道兴趣宗门（含药王丹宗）· 筑基凝元解锁自创宗门与招收弟子",
            124.0,
        );
        ui.add_space(10.0);

        let sect_reading = self.cached_personal_reading(snap);
        let (bell_name, bell_creed) = snap
            .custom_sects
            .first()
            .map(|s| (s.name.as_str(), s.creed.as_str()))
            .unwrap_or((self.custom_sect_name.as_str(), self.custom_sect_creed.as_str()));
        let bell = crate::metaphysics::deduce_sect_morning_bell(bell_name, bell_creed, &sect_reading);
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new(&bell.bell_line).size(12.0).color(TEXT_PARCHMENT));
                if ui.small_button("📋 复制今日招贤短帖").clicked() {
                    ui.ctx().copy_text(bell.recruit_post.clone());
                    self.set_status("🔔 已复制今日宗门招贤短帖！", ToastKind::Success);
                    self.gameplay.trigger_celebration();
                }
            });
        });
        ui.add_space(8.0);

        // Custom Sect Founding & Disciple Recruitment
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("🏯 开宗立派与招收弟子").size(16.0).color(GOLD).strong());
                if let Some(st) = &snap.sect_founding_status {
                    if st.eligible {
                        theme::pill(
                            ui,
                            &format!("已解锁开宗 · 弟子上限 {} 人", st.max_disciples),
                            JADE_SOFT,
                            JADE,
                        );
                    } else {
                        theme::pill(
                            ui,
                            &format!("需 {}（还差 {} 道果）", st.required_realm, st.points_needed),
                            CRIMSON_SOFT,
                            CRIMSON,
                        );
                    }
                }
                if ui
                    .small_button("🏯 导出宗门公开招生页 (SECT_CARD.html)")
                    .clicked()
                {
                    let base = crate::creator::CreatorState::storage_dir();
                    let term = cosmos::current_solar_term();
                    match cosmos::export_sect_card_html(snap, &self.market.creator.state, term, &base)
                    {
                        Ok(path) => {
                            cosmos::open_path_in_os(&path.display().to_string());
                            self.set_status(
                                format!("🏯 宗门公开招生页已生成并打开：{}", path.display()),
                                ToastKind::Success,
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        Err(e) => self.error_banner = Some(e),
                    }
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("零输入开宗预设：").size(11.5).color(TEXT_MUTED));
                for (name, path, creed) in [
                    ("百草炼丹阁", "yangsheng_dao", "采本草之精华，调饮食与作息以养元神"),
                    ("青云垂钓宗", "xinjing_dao", "观水静心，稳杆待机，不急不躁"),
                    ("独立造物社", "chuangzuo_dao", "以真实可运行作品证道，拒绝空谈"),
                    ("墨香书院", "zhihui_dao", "日积跬步，著书立说，以文字明心见性"),
                ] {
                    if ui.small_button(name).clicked() {
                        self.custom_sect_name = name.to_string();
                        self.custom_sect_path = path.to_string();
                        self.custom_sect_creed = creed.to_string();
                    }
                }
            });
            ui.horizontal_wrapped(|ui| {
                let avail_w = ui.available_width();
                ui.label("宗门名：");
                ui.add(
                    egui::TextEdit::singleline(&mut self.custom_sect_name)
                        .desired_width((avail_w * 0.22).clamp(130.0, 210.0)),
                );
                ui.label("宗旨：");
                let creed_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.custom_sect_creed)
                        .desired_width((avail_w * 0.36).clamp(180.0, 340.0)),
                );
                let eligible = snap
                    .sect_founding_status
                    .as_ref()
                    .map(|s| s.eligible)
                    .unwrap_or(false);
                let enter_found =
                    creed_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if (ui
                    .add_enabled(eligible, egui::Button::new("✦ 开宗立派").fill(GOLD))
                    .clicked()
                    || (eligible && enter_found))
                    && !self.custom_sect_name.trim().is_empty()
                {
                    self.trigger_post(
                        "开宗立派",
                        "/api/v1/immortal/sect/found",
                        json!({
                            "profile_id": pid,
                            "name": self.custom_sect_name.trim(),
                            "dao_path": self.custom_sect_path,
                            "creed": self.custom_sect_creed.trim(),
                            "challenge_title": self.custom_sect_challenge.trim()
                        }),
                        true,
                    );
                }
            });

            if !snap.custom_sects.is_empty() {
                ui.add_space(8.0);
                for sect in &snap.custom_sects {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, GOLD.gamma_multiply(0.5)))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::same(10.0))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                ui.label(RichText::new(&sect.name).size(15.0).color(GOLD).strong());
                                theme::pill(ui, &format!("拜师令 {}", sect.invite_code), GOLD_SOFT, GOLD);
                                if ui.small_button("复制拜师令").clicked() {
                                    ui.ctx().copy_text(sect.invite_code.clone());
                                    self.set_status(format!("已复制拜师令 {}", sect.invite_code), ToastKind::Info);
                                }
                                ui.label(
                                    RichText::new(format!("门下弟子 {} 人", sect.disciples.len()))
                                        .size(11.5)
                                        .color(JADE),
                                );
                            });
                            ui.label(RichText::new(&sect.creed).size(12.0).color(TEXT_MUTED));
                            ui.horizontal_wrapped(|ui| {
                                let dw = (ui.available_width() * 0.28).clamp(120.0, 200.0);
                                let d_resp = ui.add(
                                    egui::TextEdit::singleline(&mut self.disciple_name)
                                        .desired_width(dw)
                                        .hint_text("弟子道号（Enter 招收）"),
                                );
                                for (dk, dlbl) in [
                                    ("local_member", "亲传/同修"),
                                    ("invited_peer", "受邀道友"),
                                    ("ai_avatar", "护法AI分身"),
                                ] {
                                    let active = self.disciple_kind == dk;
                                    if ui.selectable_label(active, dlbl).clicked() && !active {
                                        self.disciple_kind = dk.to_string();
                                    }
                                }
                                let enter_rec = d_resp.lost_focus()
                                    && ui.input(|i| i.key_pressed(egui::Key::Enter));
                                if theme::jade_button(ui, "+ 收入门墙").clicked() || enter_rec {
                                    let dname = if self.disciple_name.trim().is_empty() {
                                        "青囊护法分身".to_string()
                                    } else {
                                        self.disciple_name.trim().to_string()
                                    };
                                    self.disciple_name.clear();
                                    self.trigger_post(
                                        &format!("招收弟子：{dname}"),
                                        "/api/v1/immortal/sect/recruit",
                                        json!({
                                            "profile_id": pid,
                                            "sect_id": sect.sect_id,
                                            "disciple_name": dname,
                                            "disciple_kind": self.disciple_kind,
                                            "role_title": self.disciple_role
                                        }),
                                        true,
                                    );
                                }
                            });
                            for d in &sect.disciples {
                                ui.horizontal_wrapped(|ui| {
                                    theme::pill(ui, &d.disciple_kind, AZURE_SOFT, AZURE);
                                    ui.label(RichText::new(format!("{} · {}", d.disciple_name, d.role_title)).size(12.0));
                                    if ui.small_button("请离").clicked() {
                                        self.trigger_post(
                                            "请离弟子",
                                            "/api/v1/immortal/sect/dismiss",
                                            json!({
                                                "profile_id": pid,
                                                "sect_id": sect.sect_id,
                                                "disciple_id": d.disciple_id
                                            }),
                                            true,
                                        );
                                    }
                                });
                            }
                        });
                    ui.add_space(6.0);
                }
            }
        });

        ui.add_space(10.0);

        // 12 Interest Sects Grid
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("十二万道宗门（共 {} 宗 · 含药王丹宗）", snap.sect_catalog.len()))
                        .size(15.5)
                        .color(JADE)
                        .strong(),
                );
                if ui.small_button("📦 导出功法包").clicked() {
                    self.trigger_post(
                        "导出隐私脱敏功法包",
                        "/api/v1/immortal/sect/export_pack",
                        json!({ "profile_id": pid }),
                        false,
                    );
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                let sw = (ui.available_width() * 0.36).clamp(180.0, 320.0);
                ui.add(
                    egui::TextEdit::singleline(&mut self.sect_search_query)
                        .desired_width(sw)
                        .hint_text("🔍 按宗门名 / 理念 / 试炼 / 大道筛选..."),
                );
                if !self.sect_search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    self.sect_search_query.clear();
                }
            });
            ui.add_space(6.0);

            let sect_q = self.sect_search_query.trim().to_lowercase();
            let filtered_sects: Vec<_> = snap
                .sect_catalog
                .iter()
                .filter(|sect| {
                    sect_q.is_empty()
                        || theme::contains_ignore_case(&sect.name, &sect_q)
                        || theme::contains_ignore_case(&sect.tagline, &sect_q)
                        || theme::contains_ignore_case(&sect.challenge_title, &sect_q)
                        || theme::contains_ignore_case(&sect.dao_path, &sect_q)
                })
                .collect();

            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!("匹配 {} / {} 个宗门", filtered_sects.len(), snap.sect_catalog.len()),
                    AZURE_SOFT,
                    AZURE,
                );
                if !filtered_sects.is_empty() && ui.small_button("📋 复制宗门名录 (MD)").clicked()
                {
                    use std::fmt::Write as _;
                    let mut md = format!("# 万道宗门名录（{} 个）\n\n", filtered_sects.len());
                    for sect in &filtered_sects {
                        let _ = writeln!(
                            md,
                            "- **{}**（{}）— {} | 试炼：{}",
                            sect.name, sect.dao_path, sect.tagline, sect.challenge_title
                        );
                    }
                    ui.ctx().copy_text(md);
                    self.set_status(
                        format!("已复制 {} 个宗门名录为 Markdown", filtered_sects.len()),
                        ToastKind::Success,
                    );
                }
            });
            ui.add_space(4.0);

            if filtered_sects.is_empty() {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("未找到匹配的宗门，可清空筛选词或点击上方自建兴趣宗门。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    if !self.sect_search_query.is_empty()
                        && ui.small_button("🔄 重置筛选").clicked()
                    {
                        self.sect_search_query.clear();
                    }
                });
            } else {
                let avail = ui.available_width();
                let col_count = if avail >= 960.0 {
                    3
                } else if avail >= 620.0 {
                    2
                } else {
                    1
                };
                let card_w = ((avail - (col_count as f32 - 1.0) * 14.0) / col_count as f32
                    - 24.0)
                    .clamp(220.0, 360.0);
                egui::Grid::new("sect_grid_12")
                    .num_columns(col_count)
                    .spacing(Vec2::new(10.0, 10.0))
                    .show(ui, |ui| {
                        for (idx, sect) in filtered_sects.iter().enumerate() {
                            egui::Frame::none()
                                .fill(BG_CARD_ALT)
                                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                                .rounding(Rounding::same(8.0))
                                .inner_margin(egui::Margin::same(10.0))
                                .show(ui, |ui| {
                                    ui.set_width(card_w);
                                    ui.label(RichText::new(&sect.name).color(GOLD).strong());
                                    ui.label(RichText::new(&sect.tagline).size(11.5).color(TEXT_MUTED));
                                    if !sect.challenge_title.is_empty() {
                                        ui.label(
                                            RichText::new(format!("试炼：{}", sect.challenge_title))
                                                .size(10.8)
                                                .color(AZURE),
                                        );
                                    }
                                    ui.add_space(4.0);
                                    if ui.small_button("加入 7 日试炼").clicked() {
                                        self.trigger_post(
                                            &format!("加入{}", sect.name),
                                            "/api/v1/immortal/sect/join_challenge",
                                            json!({ "profile_id": pid, "sect_id": sect.sect_id }),
                                            true,
                                        );
                                    }
                                });
                            if (idx + 1) % col_count == 0 {
                                ui.end_row();
                            }
                        }
                    });
            }
        });

        ui.add_space(10.0);
        theme::xianxia_card(ui, AZURE, |ui| {
            ui.label(RichText::new("导入外部功法包（自动安全审计）").color(AZURE).strong());
            ui.add(
                egui::TextEdit::multiline(&mut self.import_pack_json)
                    .desired_rows(2)
                    .desired_width(f32::INFINITY)
                    .hint_text("粘贴功法包 JSON..."),
            );
            ui.horizontal_wrapped(|ui| {
                if ui.button("安全审计并导入").clicked() && !self.import_pack_json.trim().is_empty() {
                    if let Ok(pack) = serde_json::from_str::<Value>(&self.import_pack_json) {
                        self.trigger_post(
                            "审计并导入功法包",
                            "/api/v1/immortal/sect/import_pack",
                            json!({ "profile_id": pid, "pack": pack }),
                            true,
                        );
                    } else {
                        let msg = "功法包不是合法 JSON".to_string();
                        self.error_banner = Some(msg.clone());
                        self.push_toast(msg, ToastKind::Error);
                    }
                }
                if !self.import_pack_json.trim().is_empty() && ui.small_button("📋 复制功法包 JSON").clicked() {
                    ui.ctx().copy_text(self.import_pack_json.clone());
                    self.set_status("已复制功法包 JSON 到剪贴板", ToastKind::Info);
                }
            });
        });
    }

    pub(super) fn render_chronicle(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.as_str();

        crate::responsive_two_cols!(ui, 760.0, |ui| {
            theme::xianxia_card(ui, VIOLET, |ui| {
                ui.label(RichText::new("天道推演沙盘（纯推演，不计入正式修为）").color(VIOLET).strong());
                let sim_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.sim_goal_text)
                        .desired_width(f32::INFINITY)
                        .hint_text("输入想推演的现实目标或阶段项目（Enter 推演）…"),
                );
                let enter_sim =
                    sim_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                ui.add_space(4.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("每周投入：").size(11.5).color(TEXT_MUTED));
                    ui.add(egui::DragValue::new(&mut self.sim_weekly_hours).range(1..=40).suffix(" 小时"));
                    ui.label(RichText::new("周期：").size(11.5).color(TEXT_MUTED));
                    ui.add(egui::DragValue::new(&mut self.sim_horizon_weeks).range(1..=26).suffix(" 周"));
                    if (theme::gold_button(ui, "🔮 推演 3 条路径").clicked() || enter_sim)
                        && !self.sim_goal_text.trim().is_empty()
                    {
                        self.trigger_post(
                            "天道路径推演",
                            "/api/v1/immortal/simulator/run",
                            json!({
                                "profile_id": pid,
                                "wish": self.sim_goal_text.trim(),
                                "weekly_hours": self.sim_weekly_hours,
                                "horizon_weeks": self.sim_horizon_weeks
                            }),
                            true,
                        );
                    }
                });
                ui.add_space(8.0);
                ui.label(RichText::new("破境纪念与成长报告").color(GOLD).strong());
                let mut enter_chr = false;
                ui.horizontal_wrapped(|ui| {
                    let tw = (ui.available_width() * 0.34).clamp(140.0, 260.0);
                    let topic_resp = ui.add(
                        egui::TextEdit::singleline(&mut self.chronicle_topic)
                            .desired_width(tw)
                            .hint_text("可选：自定义破境主题（Enter 生成分镜）"),
                    );
                    if topic_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        enter_chr = true;
                    }
                    for (plat, plbl) in [
                        ("douyin", "抖音"),
                        ("bilibili", "B站"),
                        ("xiaohongshu", "小红书"),
                    ] {
                        let active = self.chronicle_platform == plat;
                        if ui.selectable_label(active, plbl).clicked() && !active {
                            self.chronicle_platform = plat.to_string();
                        }
                    }
                    ui.checkbox(&mut self.chronicle_dispatch_vf, "附带视频工坊审批单");
                });
                ui.horizontal_wrapped(|ui| {
                    if ui.button("🎬 生成破境短片分镜").clicked() || enter_chr {
                        self.trigger_post(
                            "生成破境分镜",
                            "/api/v1/immortal/chronicle/generate",
                            json!({
                                "profile_id": pid,
                                "topic": self.chronicle_topic.trim(),
                                "platform": self.chronicle_platform,
                                "dispatch_video_factory": self.chronicle_dispatch_vf
                            }),
                            false,
                        );
                    }
                    if ui.button("📄 导出 Markdown 成长报告").clicked() {
                        self.trigger_post(
                            "生成成长报告",
                            "/api/v1/immortal/chronicle/report",
                            json!({ "profile_id": pid }),
                            false,
                        );
                    }
                });
            });
        }, |ui| {
            theme::xianxia_card(ui, AZURE, |ui| {
                ui.label(
                    RichText::new(format!(
                        "数字分身实态（注册 {} · 可执行 {}）",
                        snap.avatars_report.registered_count, snap.avatars_report.executable_count
                    ))
                    .color(AZURE)
                    .strong(),
                );
                for av in &snap.avatars_report.avatars {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(
                            ui,
                            &av.status_label,
                            if av.executable_now { JADE_SOFT } else { CRIMSON_SOFT },
                            if av.executable_now { JADE } else { CRIMSON },
                        );
                        ui.label(RichText::new(format!("{} · {}", av.display_name, av.title)).size(12.0));
                    });
                }
            });
        });

        let mut clear_sim = false;
        let mut sim_spark_to_add: Option<String> = None;
        let mut sim_copy_md: Option<String> = None;
        if let Some(sim_val) = self.last_sim_result.as_ref() {
            ui.add_space(10.0);
            theme::xianxia_card(ui, VIOLET, |ui| {
                let wish = sim_val.get("wish").and_then(|v| v.as_str()).unwrap_or("阶段目标");
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("🔮 天道三路径推演结果 ·「{wish}」"))
                            .size(14.5)
                            .color(VIOLET)
                            .strong(),
                    );
                    theme::pill(ui, "ai_simulation · 0 正式成长值", CRIMSON_SOFT, VIOLET);
                    if ui.small_button("📋 复制推演方案 (MD)").clicked() {
                        let mut md = format!("# 🔮 天道三路径推演 ·「{wish}」\n\n");
                        if let Some(scenarios) = sim_val.get("scenarios").and_then(|v| v.as_array()) {
                            for (i, sc) in scenarios.iter().enumerate() {
                                let lbl = sc.get("label").and_then(|v| v.as_str()).unwrap_or("路径");
                                let wh = sc.get("weekly_hours").and_then(|v| v.as_i64()).unwrap_or(0);
                                let th = sc.get("total_hours").and_then(|v| v.as_i64()).unwrap_or(0);
                                let diff = sc.get("difficulty").and_then(|v| v.as_str()).unwrap_or("中");
                                let suit = sc.get("suitable_when").and_then(|v| v.as_str()).unwrap_or("");
                                md.push_str(&format!(
                                    "## 路径 {} · {}（难度：{} · {}h/周 · 共{}h）\n",
                                    i + 1, lbl, diff, wh, th
                                ));
                                if let Some(ms) = sc.get("expected_milestones").and_then(|v| v.as_array()) {
                                    for m in ms {
                                        if let Some(s) = m.as_str() {
                                            md.push_str(&format!("- {}\n", s));
                                        }
                                    }
                                }
                                if let Some(r0) = sc
                                    .get("risks")
                                    .and_then(|v| v.as_array())
                                    .and_then(|rs| rs.first())
                                    .and_then(|v| v.as_str())
                                {
                                    md.push_str(&format!("- ⚠ 风险：{}\n", r0));
                                }
                                if !suit.is_empty() {
                                    md.push_str(&format!("- 适用：{}\n", suit));
                                }
                                md.push('\n');
                            }
                        }
                        if let Some(step) = sim_val.get("low_cost_validation_step").and_then(|v| v.as_str()) {
                            md.push_str(&format!("**🌱 明日 20 分钟低成本验证**：{}\n", step));
                        }
                        sim_copy_md = Some(md);
                    }
                    if ui.small_button("✕ 收起").clicked() {
                        clear_sim = true;
                    }
                });
                if let Some(scenarios) = sim_val.get("scenarios").and_then(|v| v.as_array()) {
                    ui.add_space(6.0);
                    let avail = ui.available_width();
                    let col_n = if avail >= 840.0 { 3 } else { 1 };
                    let card_w = ((avail - (col_n as f32 - 1.0) * 10.0) / col_n as f32 - 22.0)
                        .clamp(220.0, 460.0);
                    egui::Grid::new("tiandao_sim_grid")
                        .num_columns(col_n)
                        .spacing(Vec2::new(10.0, 8.0))
                        .show(ui, |ui| {
                            for (idx, sc) in scenarios.iter().enumerate() {
                                let lbl = sc.get("label").and_then(|v| v.as_str()).unwrap_or("路径");
                                let wh = sc.get("weekly_hours").and_then(|v| v.as_i64()).unwrap_or(0);
                                let th = sc.get("total_hours").and_then(|v| v.as_i64()).unwrap_or(0);
                                let diff = sc.get("difficulty").and_then(|v| v.as_str()).unwrap_or("中");
                                let suit = sc.get("suitable_when").and_then(|v| v.as_str()).unwrap_or("");
                                let accent = match idx {
                                    0 => JADE,
                                    1 => GOLD_BRIGHT,
                                    _ => AZURE,
                                };
                                egui::Frame::none()
                                    .fill(BG_CARD_ALT)
                                    .stroke(Stroke::new(1.0_f32, accent.gamma_multiply(0.55)))
                                    .rounding(Rounding::same(8.0))
                                    .inner_margin(egui::Margin::same(10.0))
                                    .show(ui, |ui| {
                                        ui.set_width(card_w);
                                        ui.horizontal_wrapped(|ui| {
                                            ui.label(RichText::new(lbl).color(accent).strong().size(13.0));
                                            theme::pill(
                                                ui,
                                                &format!("难度:{diff} · {wh}h/周 · 共{th}h"),
                                                GOLD_SOFT,
                                                GOLD,
                                            );
                                        });
                                        if let Some(ms) = sc.get("expected_milestones").and_then(|v| v.as_array()) {
                                            for m in ms {
                                                if let Some(s) = m.as_str() {
                                                    ui.label(RichText::new(format!("• {s}")).size(11.5).color(TEXT_MAIN));
                                                }
                                            }
                                        }
                                        if let Some(rs) = sc.get("risks").and_then(|v| v.as_array()) {
                                            if let Some(r0) = rs.first().and_then(|v| v.as_str()) {
                                                ui.label(RichText::new(format!("⚠ {r0}")).size(11.0).color(CRIMSON));
                                            }
                                        }
                                        if !suit.is_empty() {
                                            ui.label(RichText::new(format!("适用：{suit}")).size(10.8).color(TEXT_MUTED));
                                        }
                                    });
                                if (idx + 1) % col_n == 0 {
                                    ui.end_row();
                                }
                            }
                        });
                }
                if let Some(step) = sim_val.get("low_cost_validation_step").and_then(|v| v.as_str()) {
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        ui.label(RichText::new(format!("🌱 明日 20 分钟低成本验证：{step}")).size(11.8).color(JADE));
                        if ui.small_button("⚡ 收入灵光匣").clicked() {
                            sim_spark_to_add = Some(step.to_string());
                        }
                    });
                }
                if let Some(disc) = sim_val.get("disclaimer").and_then(|v| v.as_str()) {
                    ui.label(RichText::new(disc).size(10.5).color(TEXT_MUTED));
                }
            });
        }
        if let Some(md) = sim_copy_md {
            ui.ctx().copy_text(md);
            self.set_status("🔮 已复制天道三路径推演方案（Markdown）！", ToastKind::Info);
        }
        if let Some(step) = sim_spark_to_add {
            let _ = self.inspiration.state.add_spark(&step, "天道推演验证步");
            self.set_status("已将天道验证微步收入灵光匣！", ToastKind::Success);
            self.gameplay.trigger_celebration();
        }
        if clear_sim {
            self.last_sim_result = None;
        }

        let mut clear_chr = false;
        let mut chr_copy_text: Option<(String, &'static str)> = None;
        let mut exec_vf_ticket_id: Option<String> = None;
        if let Some(chr_val) = self.last_chronicle_result.as_ref() {
            ui.add_space(10.0);
            theme::xianxia_card(ui, GOLD, |ui| {
                let topic = chr_val
                    .get("topic")
                    .and_then(|v| v.as_str())
                    .or_else(|| chr_val.get("report_path").and_then(|v| v.as_str()))
                    .unwrap_or("成长纪事产物");
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("🎬 破境纪事产物 · {topic}"))
                            .size(14.0)
                            .color(GOLD_BRIGHT)
                            .strong(),
                    );
                    if let Some(sha) = chr_val
                        .get("storyboard_sha256")
                        .or_else(|| chr_val.get("report_sha256"))
                        .and_then(|v| v.as_str())
                    {
                        let short = sha
                            .char_indices()
                            .nth(12)
                            .map(|(i, _)| &sha[..i])
                            .unwrap_or(sha);
                        theme::pill(ui, &format!("SHA256:{short}…"), JADE_SOFT, JADE);
                    }
                    if let Some(md) = chr_val.get("report_markdown").and_then(|v| v.as_str()) {
                        if ui.small_button("📋 复制报告").clicked() {
                            chr_copy_text = Some((md.to_string(), "已复制 Markdown 成长报告"));
                        }
                    } else if let Some(scenes) = chr_val.get("scenes").and_then(|v| v.as_array()) {
                        if !scenes.is_empty() && ui.small_button("📋 复制分镜").clicked() {
                            let mut md = format!("# 🎬 破境短片分镜 · {topic}\n\n");
                            for sc in scenes {
                                let idx = sc.get("scene_index").and_then(|v| v.as_i64()).unwrap_or(0);
                                let t = sc.get("title").and_then(|v| v.as_str()).unwrap_or("");
                                let nar = sc.get("narration").and_then(|v| v.as_str()).unwrap_or("");
                                md.push_str(&format!("- **第 {idx} 幕 · {t}**：{nar}\n"));
                            }
                            chr_copy_text = Some((md, "已复制破境短片分镜（Markdown）"));
                        }
                    }
                    if ui.small_button("✕ 收起").clicked() {
                        clear_chr = true;
                    }
                });
                if let Some(path) = chr_val
                    .get("storyboard_path")
                    .or_else(|| chr_val.get("report_path"))
                    .and_then(|v| v.as_str())
                {
                    ui.label(RichText::new(format!("产物路径：{path}")).size(11.0).color(TEXT_MUTED));
                }
                if let Some(scenes) = chr_val.get("scenes").and_then(|v| v.as_array()) {
                    ui.add_space(4.0);
                    for sc in scenes {
                        let idx = sc.get("scene_index").and_then(|v| v.as_i64()).unwrap_or(0);
                        let t = sc.get("title").and_then(|v| v.as_str()).unwrap_or("");
                        let nar = sc.get("narration").and_then(|v| v.as_str()).unwrap_or("");
                        ui.label(
                            RichText::new(format!("第 {idx} 幕 · {t}：{nar}"))
                                .size(12.0)
                                .color(TEXT_MAIN),
                        );
                    }
                }
                if let Some(md) = chr_val.get("report_markdown").and_then(|v| v.as_str()) {
                    ui.add_space(4.0);
                    egui::ScrollArea::vertical()
                        .id_salt("chronicle_report_md_scroll")
                        .max_height(180.0)
                        .show(ui, |ui| {
                            theme::render_styled_markdown(ui, md);
                        });
                }
                if let Some(note) = chr_val.get("honesty_note").and_then(|v| v.as_str()) {
                    ui.label(RichText::new(note).size(10.5).color(TEXT_MUTED));
                }
                let vf_ticket = chr_val
                    .get("video_factory_ticket_id")
                    .and_then(|v| v.as_str())
                    .or_else(|| {
                        chr_val
                            .get("video_factory_handoff")
                            .and_then(|h| h.get("ticket_id"))
                            .and_then(|v| v.as_str())
                    })
                    .or_else(|| chr_val.get("ticket_id").and_then(|v| v.as_str()));
                if let Some(tid) = vf_ticket {
                    if !tid.trim().is_empty() {
                        let status = chr_val
                            .get("video_factory_handoff")
                            .and_then(|h| h.get("status"))
                            .or_else(|| chr_val.get("status"))
                            .and_then(|v| v.as_str())
                            .unwrap_or("waiting_approval");
                        ui.add_space(6.0);
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(
                                ui,
                                &format!("视频工坊工单 · {status}"),
                                AZURE_SOFT,
                                AZURE,
                            );
                            if ui
                                .small_button("🎞 触发视频工坊编排（审批制）")
                                .on_hover_text("仅在本地执行受控编排校验，绝不自动外发")
                                .clicked()
                            {
                                exec_vf_ticket_id = Some(tid.to_string());
                            }
                        });
                    }
                }
            });
        }
        if let Some((txt, msg)) = chr_copy_text {
            ui.ctx().copy_text(txt);
            self.set_status(msg, ToastKind::Info);
        }
        if let Some(tid) = exec_vf_ticket_id {
            self.trigger_post(
                "交接视频工坊",
                "/api/v1/immortal/chronicle/execute",
                json!({
                    "profile_id": pid,
                    "ticket_id": tid
                }),
                false,
            );
        }
        if clear_chr {
            self.last_chronicle_result = None;
        }

        ui.add_space(10.0);
        crate::responsive_two_cols!(ui, 760.0, |ui| {
            theme::xianxia_card(ui, GOLD, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("周度复盘与悟道心法墙").color(GOLD).strong());
                    if (snap.weekly_summary.is_some() || !snap.philosophy_experiences.is_empty())
                        && ui.small_button("📋 复制周复盘 (MD)").clicked()
                    {
                        let mut md = String::from("# 📜 周度复盘与悟道心法\n\n");
                        if let Some(ws) = &snap.weekly_summary {
                            md.push_str(&format!(
                                "- 近 {} 天道果：{:+}｜完成 {} 次｜休养 {} 次｜进行中目标 {}\n",
                                ws.window_days,
                                ws.weekly_score_delta,
                                ws.completed_count,
                                ws.rest_or_decline_count,
                                ws.active_goals_count
                            ));
                            if !ws.next_breakthrough.is_empty() {
                                md.push_str(&format!("- 下一突破方向：{}\n", ws.next_breakthrough));
                            }
                            md.push('\n');
                        }
                        if !snap.philosophy_experiences.is_empty() {
                            md.push_str("## 悟道心法\n");
                            for ph in snap.philosophy_experiences.iter().take(5) {
                                md.push_str(&format!("- [{}] {}\n", ph.kind, ph.summary));
                            }
                        }
                        ui.ctx().copy_text(md);
                        self.set_status("📜 已复制周度复盘与悟道心法（Markdown）！", ToastKind::Info);
                    }
                });
                if let Some(ws) = &snap.weekly_summary {
                    ui.label(
                        RichText::new(format!(
                            "近 {} 天道果 {:+} · 完成 {} 次 · 休养 {} 次 · 进行中目标 {}",
                            ws.window_days,
                            ws.weekly_score_delta,
                            ws.completed_count,
                            ws.rest_or_decline_count,
                            ws.active_goals_count
                        ))
                        .size(12.0)
                        .color(JADE),
                    );
                    if !ws.next_breakthrough.is_empty() {
                        ui.label(RichText::new(&ws.next_breakthrough).size(11.5).color(TEXT_MUTED));
                    }
                }
                ui.add_space(6.0);
                if snap.philosophy_experiences.is_empty() {
                    ui.label(RichText::new("尚未沉淀悟道心法，可在「师尊问道」点击悟道沉淀。").size(11.5).color(TEXT_MUTED));
                } else {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!("已沉淀悟道心法（{} 条）", snap.philosophy_experiences.len()))
                                .size(11.5)
                                .color(GOLD),
                        );
                        if ui.small_button("📋 复制悟道心法 (MD)").clicked() {
                            let mut md = format!("# 悟道心法沉淀（{} 条）\n\n", snap.philosophy_experiences.len());
                            for ph in &snap.philosophy_experiences {
                                md.push_str(&format!("- [{}] {}\n", ph.kind, ph.summary));
                            }
                            ui.ctx().copy_text(md);
                            self.set_status("已复制悟道心法为 Markdown", ToastKind::Success);
                        }
                    });
                    for ph in snap.philosophy_experiences.iter().take(5) {
                        ui.label(RichText::new(format!("• [{}] {}", ph.kind, ph.summary)).size(11.5).color(TEXT_MAIN));
                    }
                }
            });
        }, |ui| {
            theme::xianxia_card(ui, JADE, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("生态知识沉淀与真金桥").color(JADE).strong());
                    if let Some(eco) = &snap.ecosystem {
                        if !eco.knowledge_nodes.is_empty()
                            && ui.small_button("📋 复制知识节点 (MD)").clicked()
                        {
                            let mut md = format!("# 生态知识节点（{} 条）\n\n", eco.knowledge_nodes.len());
                            for kn in &eco.knowledge_nodes {
                                md.push_str(&format!(
                                    "- **[{} · {}]** {} — {}\n",
                                    kn.node_type, kn.status, kn.title, kn.summary
                                ));
                            }
                            ui.ctx().copy_text(md);
                            self.set_status("已复制生态知识节点为 Markdown", ToastKind::Success);
                        }
                    }
                });
                ui.horizontal_wrapped(|ui| {
                    let kw = ui.available_width();
                    ui.add(
                        egui::TextEdit::singleline(&mut self.knowledge_title)
                            .desired_width((kw * 0.34).clamp(120.0, 200.0))
                            .hint_text("知识标题"),
                    );
                    let sum_resp = ui.add(
                        egui::TextEdit::singleline(&mut self.knowledge_summary)
                            .desired_width((kw * 0.44).clamp(150.0, 260.0))
                            .hint_text("一句话摘要（Enter 沉淀）"),
                    );
                    let enter_kn =
                        sum_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                    if (ui.small_button("沉淀节点").clicked() || enter_kn)
                        && !self.knowledge_title.trim().is_empty()
                    {
                        let payload = json!({
                            "profile_id": pid,
                            "title": self.knowledge_title.trim(),
                            "summary": self.knowledge_summary.trim(),
                            "node_type": "method"
                        });
                        self.knowledge_title.clear();
                        self.knowledge_summary.clear();
                        self.trigger_post(
                            "沉淀修仙知识节点",
                            "/api/v1/immortal/knowledge/capture",
                            payload,
                            true,
                        );
                    }
                });
                if let Some(eco) = &snap.ecosystem {
                    ui.label(
                        RichText::new(format!(
                            "知识节点 {} · 改进提案 {} · 真实订单 {}（沙盘隔离 {}）",
                            eco.knowledge_nodes.len(),
                            eco.improvement_proposals.len(),
                            eco.money_bridge.real_orders_count,
                            eco.money_bridge.simulation_orders_isolated_count
                        ))
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                    for ord in eco.money_bridge.real_orders.iter().filter(|o| o.qualifies_for_milestone).take(3) {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new(format!("{} ({})", ord.title, ord.status)).size(11.5));
                            if ui.small_button("同步真实里程碑").clicked() {
                                self.trigger_post(
                                    "同步真实成交里程碑",
                                    "/api/v1/immortal/money/sync_milestone",
                                    json!({ "profile_id": pid, "order_id": ord.order_id, "dimension": "liliang" }),
                                    true,
                                );
                            }
                        });
                    }
                }
                ui.add_space(6.0);
                egui::CollapsingHeader::new(
                    RichText::new("🧬 提出功法进化提案（进入人工审批队列）")
                        .size(11.8)
                        .color(AZURE),
                )
                .id_salt("chronicle_propose_improvement")
                .show(ui, |ui| {
                    let imp_w = ui.available_width();
                    ui.horizontal_wrapped(|ui| {
                        ui.add(
                            egui::TextEdit::singleline(&mut self.imp_title)
                                .desired_width((imp_w * 0.40).clamp(130.0, 210.0))
                                .hint_text("提案标题"),
                        );
                        ui.add(
                            egui::TextEdit::singleline(&mut self.imp_problem)
                                .desired_width((imp_w * 0.50).clamp(160.0, 260.0))
                                .hint_text("观察到的修炼痛点"),
                        );
                    });
                    ui.horizontal_wrapped(|ui| {
                        let hyp_resp = ui.add(
                            egui::TextEdit::singleline(&mut self.imp_hypothesis)
                                .desired_width((imp_w * 0.65).clamp(180.0, 320.0))
                                .hint_text("改进假设与验证方式（Enter 提交）"),
                        );
                        let ready = !self.imp_title.trim().is_empty()
                            && !self.imp_problem.trim().is_empty()
                            && !self.imp_hypothesis.trim().is_empty();
                        let enter_imp =
                            hyp_resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                        if ui
                            .add_enabled(ready, egui::Button::new("提交提案"))
                            .clicked()
                            || (ready && enter_imp)
                        {
                            let payload = json!({
                                "profile_id": pid,
                                "title": self.imp_title.trim(),
                                "problem": self.imp_problem.trim(),
                                "hypothesis": self.imp_hypothesis.trim()
                            });
                            self.imp_title.clear();
                            self.imp_problem.clear();
                            self.imp_hypothesis.clear();
                            self.trigger_post(
                                "提交功法进化提案",
                                "/api/v1/immortal/improvements/propose",
                                payload,
                                true,
                            );
                        }
                    });
                });
            });
        });

        ui.add_space(10.0);
        theme::xianxia_card(ui, JADE, |ui| {
            let total_ev = snap.timeline.len();
            let sim_ev = snap
                .timeline
                .iter()
                .filter(|ev| ev.source_type == "simulation" || ev.event_type == "ai_simulation")
                .count();
            let real_ev = total_ev.saturating_sub(sim_ev);
            let mut copy_timeline_md = false;
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("近期成长时间线（可撤回）").color(JADE).strong());
                ui.add_space(6.0);
                for (key, label) in [
                    ("all", format!("全部 ({})", total_ev)),
                    ("real", format!("真实成长 ({})", real_ev)),
                    ("sim", format!("AI 推演 ({})", sim_ev)),
                ] {
                    let selected = self.timeline_filter == key;
                    if ui
                        .selectable_label(
                            selected,
                            RichText::new(label)
                                .size(11.0)
                                .color(if selected { GOLD } else { TEXT_MUTED }),
                        )
                        .clicked()
                        && !selected
                    {
                        self.timeline_filter = key.to_string();
                    }
                }
                if total_ev > 0 && ui.small_button("📋 复制时间线 (MD)").clicked() {
                    copy_timeline_md = true;
                }
            });
            ui.add_space(4.0);
            let tl_filter_mode: u8 = match self.timeline_filter.as_str() {
                "real" => 1,
                "sim" => 2,
                _ => 0,
            };
            let matches_tl_filter = |source: &str, kind: &str| -> bool {
                let is_sim = source == "simulation" || kind == "ai_simulation";
                match tl_filter_mode {
                    1 => !is_sim,
                    2 => is_sim,
                    _ => true,
                }
            };
            if copy_timeline_md {
                use std::fmt::Write as _;
                let mut md = String::from("# 📜 近期成长时间线\n\n");
                let mut count = 0usize;
                for ev in snap
                    .timeline
                    .iter()
                    .filter(|ev| matches_tl_filter(&ev.source_type, &ev.event_type))
                    .take(15)
                {
                    count += 1;
                    let revoked_tag = if ev.revoked_at.is_some() { " [已撤回]" } else { "" };
                    let _ = writeln!(
                        md,
                        "- `{:+}分` [{}]{} {}",
                        ev.score_delta, ev.verification_status, revoked_tag, ev.reason
                    );
                }
                ui.ctx().copy_text(md);
                self.set_status(
                    format!("📜 已复制 {} 条成长时间线记录（Markdown）！", count),
                    ToastKind::Info,
                );
            }
            let mut shown_events = 0usize;
            for ev in snap
                .timeline
                .iter()
                .filter(|ev| matches_tl_filter(&ev.source_type, &ev.event_type))
                .take(15)
            {
                shown_events += 1;
                let is_revoked = ev.revoked_at.is_some();
                let is_sim = ev.source_type == "simulation" || ev.event_type == "ai_simulation";
                let (delta_bg, delta_fg) = if is_revoked {
                    (BG_CARD_ALT, TEXT_MUTED)
                } else if is_sim || ev.score_delta == 0 {
                    (CRIMSON_SOFT, VIOLET)
                } else {
                    (JADE_SOFT, JADE)
                };
                ui.horizontal_wrapped(|ui| {
                    theme::pill(ui, &format!("{:+}分", ev.score_delta), delta_bg, delta_fg);
                    theme::pill(ui, &ev.verification_status, AZURE_SOFT, AZURE);
                    let mut txt = RichText::new(&ev.reason)
                        .size(12.0)
                        .color(if is_revoked { TEXT_MUTED } else { TEXT_MAIN });
                    if is_revoked {
                        txt = txt.strikethrough();
                    }
                    ui.label(txt);
                    if !is_revoked && !ev.reason.trim().is_empty() && ui.small_button("⚡ 收入灵光").clicked() {
                        match self.inspiration.state.add_spark(ev.reason.trim(), "成长时间线") {
                            Ok(_) => {
                                self.set_status("已将该条成长记录收入灵光匣！", ToastKind::Success);
                                self.gameplay.trigger_celebration();
                            }
                            Err(e) => self.set_status(e, ToastKind::Error),
                        }
                    }
                    if !is_revoked && ev.score_delta > 0 && ui.small_button("撤回").clicked() {
                        self.trigger_post(
                            "撤回成长记录",
                            "/api/v1/immortal/events/revoke",
                            json!({
                                "profile_id": pid,
                                "event_id": ev.event_id,
                                "reason": "Rust 客户端用户主动撤回"
                            }),
                            true,
                        );
                    }
                });
            }
            if shown_events == 0 {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(if snap.timeline.is_empty() {
                            "暂无成长记录，完成主殿功课或记录一次真实修炼即可留痕。"
                        } else {
                            "当前筛选条件下暂无成长记录，可切换“全部”查看。"
                        })
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                    if !snap.timeline.is_empty()
                        && self.timeline_filter != "all"
                        && ui.small_button("🔄 切换全部").clicked()
                    {
                        self.timeline_filter = "all".to_string();
                    }
                });
            }
        });
    }

}

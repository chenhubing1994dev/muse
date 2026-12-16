use super::*;

impl ImmortalApp {
    pub(super) fn render_settings(&mut self, ui: &mut egui::Ui, snap: Option<&ImmortalSnapshot>) {
        // One-Click Local Sovereign Asset Backup & Restore (万道乾坤袋)
        if self.backup_status.is_none() {
            let dir = crate::backup::data_dir();
            self.backup_status = Some(crate::backup::inspect_backup_status(&dir));
        }
        let (bk_has_latest, bk_file_count, bk_size_kb, bk_snapshot_count) = self
            .backup_status
            .as_ref()
            .map(|b| (b.has_latest, b.latest_file_count, b.latest_size_kb, b.snapshot_count))
            .unwrap_or((false, 0, 0.0, 0));
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("📦 万道乾坤袋 · 全量本地资产一键备份与跨机恢复")
                        .size(16.0)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                if bk_has_latest {
                    theme::pill(
                        ui,
                        &format!(
                            "最新乾坤袋：{} 份资产 · {:.1} KB",
                            bk_file_count, bk_size_kb
                        ),
                        JADE_SOFT,
                        JADE,
                    );
                    theme::pill(
                        ui,
                        &format!("历史快照：{} 份", bk_snapshot_count),
                        AZURE_SOFT,
                        AZURE,
                    );
                } else {
                    theme::pill(ui, "尚未创建本地乾坤袋备份", GOLD_SOFT, GOLD);
                }
            });
            ui.label(
                RichText::new(
                    "把你的灵光匣、创意发酵、数字作品包、真实收益账本、同修名片、灵宠羁绊与山海声景打包成单个 JSON 乾坤袋，随时安心迁移。",
                )
                .size(12.0)
                .color(TEXT_PARCHMENT),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if theme::gold_button(ui, "📦 一键打包全量备份").clicked() {
                    self.run_full_backup();
                }
                if self.backup_restore_confirm {
                    if ui.button("⚠ 确认覆盖并恢复最新乾坤袋").clicked() {
                        self.backup_restore_confirm = false;
                        let dir = crate::backup::data_dir();
                        match crate::backup::restore_latest_backup(&dir) {
                            Ok(count) => {
                                self.reload_all_local_states();
                                self.backup_status =
                                    Some(crate::backup::inspect_backup_status(&dir));
                                self.set_status(
                                    format!("已从最新乾坤袋恢复 {} 份本地资产并完成热重载！", count),
                                    ToastKind::Success,
                                );
                                self.gameplay.trigger_celebration();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                            Err(e) => {
                                self.set_status(e, ToastKind::Error);
                            }
                        }
                    }
                    if ui.button("取消").clicked() {
                        self.backup_restore_confirm = false;
                    }
                } else if ui
                    .add_enabled(
                        bk_has_latest,
                        egui::Button::new("♻ 从最新乾坤袋恢复并热重载"),
                    )
                    .on_disabled_hover_text("请先点击左侧「一键打包全量备份」生成乾坤袋后再恢复")
                    .clicked()
                {
                    self.backup_restore_confirm = true;
                }
                if ui.button("📂 打开备份目录").clicked() {
                    crate::backup::open_backups_dir(&crate::backup::data_dir());
                }
                if ui.small_button("🔄 刷新状态").clicked() {
                    let dir = crate::backup::data_dir();
                    self.backup_status = Some(crate::backup::inspect_backup_status(&dir));
                }
            });
        });
        ui.add_space(10.0);

        theme::xianxia_card(ui, AZURE, |ui| {
            ui.label(RichText::new("本地后端灵脉连接").size(16.0).color(AZURE).strong());
            ui.horizontal_wrapped(|ui| {
                let avail_w = ui.available_width();
                ui.label("API 地址：");
                let api_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.api_url)
                        .desired_width((avail_w * 0.34).clamp(180.0, 320.0)),
                );
                ui.label("Bearer Token：");
                let tok_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.token)
                        .password(true)
                        .desired_width((avail_w * 0.26).clamp(150.0, 260.0)),
                );
                let enter_conn = (api_resp.lost_focus() || tok_resp.lost_focus())
                    && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if theme::gold_button(ui, "重新连接").clicked() || enter_conn {
                    self.trigger_refresh();
                    self.trigger_discover_models();
                }
                if !self.api_url.trim().is_empty() && ui.small_button("📋 复制地址").clicked() {
                    ui.ctx().copy_text(self.api_url.trim().to_string());
                    self.set_status("已复制本地后端 API 地址", ToastKind::Info);
                }
            });
        });

        if let Some(s) = snap {
            if let Some(p) = &s.profile {
                let pid = p.profile_id.as_str();
                ui.add_space(10.0);
                theme::xianxia_card(ui, JADE, |ui| {
                    ui.label(RichText::new("数据导出与记忆主权").size(15.0).color(JADE).strong());
                    if !s.memory_candidates.is_empty() {
                        ui.label(
                            RichText::new(format!("待审阅记忆候选（{} 条，未经确认不写入长期记忆）：", s.memory_candidates.len()))
                                .size(12.0)
                                .color(GOLD),
                        );
                        for mc in &s.memory_candidates {
                            ui.horizontal_wrapped(|ui| {
                                theme::pill(ui, &mc.kind, GOLD_SOFT, GOLD);
                                ui.label(RichText::new(&mc.content).size(12.0));
                                if theme::jade_button(ui, "确认记住").clicked() {
                                    self.trigger_post(
                                        "确认长期记忆",
                                        "/api/v1/immortal/memory/confirm",
                                        json!({ "profile_id": pid, "candidate_id": mc.id }),
                                        true,
                                    );
                                }
                            });
                        }
                        ui.add_space(6.0);
                    }
                    if !s.user_memories.is_empty() {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new(format!("已确认记忆（{} 条，可随时遗忘）：", s.user_memories.len())).size(12.0).color(AZURE));
                            if ui.small_button("📋 复制记忆 (MD)").clicked() {
                                use std::fmt::Write as _;
                                let mut md = format!("# 🧠 已确认长期记忆（共 {} 条）\n\n", s.user_memories.len());
                                for (i, mem) in s.user_memories.iter().enumerate() {
                                    let _ = writeln!(md, "{}. {}", i + 1, mem.content);
                                }
                                ui.ctx().copy_text(md);
                                self.set_status(
                                    format!("📋 已复制 {} 条长期记忆（Markdown）！", s.user_memories.len()),
                                    ToastKind::Info,
                                );
                            }
                        });
                        for mem in s.user_memories.iter().take(6) {
                            ui.horizontal_wrapped(|ui| {
                                ui.label(RichText::new(format!("• {}", mem.content)).size(11.5));
                                if ui.small_button("📋 复制").clicked() {
                                    ui.ctx().copy_text(mem.content.clone());
                                    self.set_status("已复制该条长期记忆", ToastKind::Info);
                                }
                                if ui.small_button("撤回遗忘").clicked() {
                                    self.trigger_post(
                                        "撤回个人记忆",
                                        "/api/v1/immortal/memory/retract",
                                        json!({ "profile_id": pid, "memory_id": mem.id }),
                                        true,
                                    );
                                }
                            });
                        }
                        if s.user_memories.len() > 6 {
                            let rest_cnt = s.user_memories.len() - 6;
                            egui::CollapsingHeader::new(
                                RichText::new(format!("🗂 展开其余 {} 条长期记忆", rest_cnt))
                                    .size(11.5)
                                    .color(AZURE),
                            )
                            .id_salt("settings_more_memories")
                            .default_open(false)
                            .show(ui, |ui| {
                                for mem in s.user_memories.iter().skip(6) {
                                    ui.horizontal_wrapped(|ui| {
                                        ui.label(RichText::new(format!("• {}", mem.content)).size(11.5));
                                        if ui.small_button("📋 复制").clicked() {
                                            ui.ctx().copy_text(mem.content.clone());
                                            self.set_status("已复制该条长期记忆", ToastKind::Info);
                                        }
                                        if ui.small_button("撤回遗忘").clicked() {
                                            self.trigger_post(
                                                "撤回个人记忆",
                                                "/api/v1/immortal/memory/retract",
                                                json!({ "profile_id": pid, "memory_id": mem.id }),
                                                true,
                                            );
                                        }
                                    });
                                }
                            });
                        }
                        ui.add_space(6.0);
                    }
                    ui.horizontal_wrapped(|ui| {
                        if ui.button("📤 导出后端修仙主档 (JSON)").clicked() {
                            self.trigger_export();
                        }
                        if theme::gold_button(ui, "📦 导出全量合集（主档+丹房+市集+灵宠）").clicked() {
                            let bundle = json!({
                                "format": "muse_immortal_full_backup_v1",
                                "snapshot": s,
                                "fun_state": self.gameplay.fun,
                                "inspiration_state": self.inspiration.state,
                                "zen_fusion_state": self.zen_fusion.state,
                                "creator_state": self.market.creator.state,
                                "market_state": self.market.state,
                                "adventure_state": self.market.adventure.state,
                                "fellowship_state": self.market.fellowship.state,
                                "pet_state": self.pet.state,
                                "metaphysics_profile": self.meta_profile,
                            });
                            if let Ok(pretty) = serde_json::to_string_pretty(&bundle) {
                                let out_dir = crate::market::MarketState::storage_dir();
                                let _ = std::fs::create_dir_all(&out_dir);
                                let out_path = out_dir.join("muse_immortal_full_backup.json");
                                let _ = std::fs::write(&out_path, &pretty);
                                self.exported_json_preview = pretty.chars().take(4000).collect();
                                self.set_status(
                                    format!("✓ 全量档案已备份至 {}", out_path.display()),
                                    ToastKind::Success,
                                );
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        }
                    });
                    if !self.exported_json_preview.is_empty() {
                        ui.add_space(4.0);
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new("导出内容预览：").size(11.5).color(TEXT_MUTED));
                            if ui.small_button("📋 复制预览").clicked() {
                                ui.ctx().copy_text(self.exported_json_preview.clone());
                                self.set_status("📋 已复制导出预览内容到剪贴板！", ToastKind::Info);
                            }
                            if ui.small_button("✕ 收起").clicked() {
                                self.exported_json_preview.clear();
                            }
                        });
                        if !self.exported_json_preview.is_empty() {
                            egui::ScrollArea::vertical().max_height(150.0).show(ui, |ui| {
                                ui.monospace(&self.exported_json_preview);
                            });
                        }
                    }
                });

                ui.add_space(10.0);
                if self.commander_tickets.is_none() {
                    self.trigger_fetch_tickets();
                }
                theme::xianxia_card(ui, AZURE, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new("⚖ Commander 治理与审批工单队列")
                                .size(14.5)
                                .color(AZURE)
                                .strong(),
                        );
                        if let Some(ref tk) = self.commander_tickets {
                            if tk.counts.waiting_approval > 0 {
                                theme::pill(
                                    ui,
                                    &format!("待审批 {}", tk.counts.waiting_approval),
                                    CRIMSON_SOFT,
                                    CRIMSON,
                                );
                            }
                            theme::pill(
                                ui,
                                &format!("已完成 {}", tk.counts.succeeded),
                                JADE_SOFT,
                                JADE,
                            );
                            theme::pill(
                                ui,
                                &format!("总计 {}", tk.counts.total),
                                GOLD_SOFT,
                                GOLD,
                            );
                        }
                        if ui.small_button("🔄 刷新队列").clicked() {
                            self.trigger_fetch_tickets();
                        }
                        let mut copy_tickets_md = false;
                        if self
                            .commander_tickets
                            .as_ref()
                            .map(|tk| !tk.tickets.is_empty())
                            .unwrap_or(false)
                            && ui.small_button("📋 复制工单清单 (MD)").clicked()
                        {
                            copy_tickets_md = true;
                        }
                        if copy_tickets_md {
                            if let Some(ref tk) = self.commander_tickets {
                                use std::fmt::Write as _;
                                let mut md = format!(
                                    "# ⚖ Commander 治理工单清单（待审批 {} · 已完成 {} · 总计 {}）\n\n",
                                    tk.counts.waiting_approval, tk.counts.succeeded, tk.counts.total
                                );
                                for item in &tk.tickets {
                                    let _ = writeln!(
                                        md,
                                        "- [{}] (risk:{}) **{}** (`{}`)",
                                        item.status, item.risk_level, item.title, item.task_id
                                    );
                                }
                                ui.ctx().copy_text(md);
                                self.set_status(
                                    format!("⚖ 已复制 {} 条治理工单清单（Markdown）！", tk.tickets.len()),
                                    ToastKind::Info,
                                );
                            }
                        }
                    });
                    ui.add_space(4.0);
                    let mut filter_changed = false;
                    let tk_counts = self.commander_tickets.as_ref().map(|tk| {
                        (
                            tk.counts.total,
                            tk.counts.waiting_approval,
                            tk.counts.queued,
                            tk.counts.succeeded,
                            tk.counts.failed,
                        )
                    });
                    ui.horizontal_wrapped(|ui| {
                        let tabs: [(&str, &str, Option<usize>); 5] = [
                            ("all", "全部", tk_counts.map(|c| c.0)),
                            ("waiting_approval", "待审批", tk_counts.map(|c| c.1)),
                            ("queued", "排队中", tk_counts.map(|c| c.2)),
                            ("succeeded", "已完成", tk_counts.map(|c| c.3)),
                            ("failed", "失败", tk_counts.map(|c| c.4)),
                        ];
                        for (val, lbl, cnt) in tabs {
                            let selected = self.ticket_status_filter == val;
                            let text = match cnt {
                                Some(n) => std::borrow::Cow::Owned(format!("{lbl} ({n})")),
                                None => std::borrow::Cow::Borrowed(lbl),
                            };
                            let color = if val == "waiting_approval" && cnt.unwrap_or(0) > 0 {
                                CRIMSON
                            } else if selected {
                                GOLD
                            } else {
                                TEXT_MAIN
                            };
                            if ui
                                .selectable_label(selected, RichText::new(text.as_ref()).color(color))
                                .clicked()
                                && !selected
                            {
                                self.ticket_status_filter = val.to_string();
                                filter_changed = true;
                            }
                        }
                    });
                    if filter_changed {
                        self.trigger_fetch_tickets();
                    }
                    ui.add_space(6.0);
                    if let Some(tk) = self.commander_tickets.as_ref().map(Arc::clone) {
                        if tk.tickets.is_empty() {
                            ui.label(
                                RichText::new("当前筛选条件下暂无治理工单记录。")
                                    .size(11.5)
                                    .color(TEXT_MUTED),
                            );
                        } else {
                            egui::ScrollArea::vertical()
                                .id_salt("commander_tickets_scroll")
                                .max_height(180.0)
                                .show(ui, |ui| {
                                    for item in &tk.tickets {
                                        let (st_bg, st_fg) = match item.status.as_str() {
                                            "waiting_approval" => (CRIMSON_SOFT, CRIMSON),
                                            "succeeded" => (JADE_SOFT, JADE),
                                            "failed" => (CRIMSON_SOFT, CRIMSON),
                                            _ => (GOLD_SOFT, GOLD),
                                        };
                                        let risk_lbl: std::borrow::Cow<'static, str> = match item.risk_level.as_str() {
                                            "low" => std::borrow::Cow::Borrowed("risk:low"),
                                            "medium" => std::borrow::Cow::Borrowed("risk:medium"),
                                            "high" => std::borrow::Cow::Borrowed("risk:high"),
                                            "critical" => std::borrow::Cow::Borrowed("risk:critical"),
                                            other => std::borrow::Cow::Owned(format!("risk:{other}")),
                                        };
                                        ui.horizontal_wrapped(|ui| {
                                            theme::pill(ui, &item.status, st_bg, st_fg);
                                            theme::pill(
                                                ui,
                                                &risk_lbl,
                                                AZURE_SOFT,
                                                AZURE,
                                            );
                                            ui.label(
                                                RichText::new(&item.title)
                                                    .size(12.0)
                                                    .color(TEXT_MAIN),
                                            );
                                            if ui.small_button("📋 单号").clicked() {
                                                ui.ctx().copy_text(item.task_id.clone());
                                                self.set_status(
                                                    format!("已复制工单号 {}", item.task_id),
                                                    ToastKind::Info,
                                                );
                                            }
                                            if item.status == "waiting_approval" {
                                                let confirm_mode: u8 = self
                                                    .ticket_decision_confirm
                                                    .as_ref()
                                                    .filter(|(tid, _)| tid == &item.task_id)
                                                    .map(|(_, dec)| if dec == "approve" { 1 } else { 2 })
                                                    .unwrap_or(0);
                                                if confirm_mode != 0 {
                                                    let (confirm_lbl, dec_str) = if confirm_mode == 1 {
                                                        ("⚠ 确认批准放行", "approve")
                                                    } else {
                                                        ("⚠ 确认驳回", "reject")
                                                    };
                                                    if ui.small_button(confirm_lbl).clicked() {
                                                        self.ticket_decision_confirm = None;
                                                        self.trigger_approval(&item.task_id, dec_str);
                                                    }
                                                    if ui.small_button("取消").clicked() {
                                                        self.ticket_decision_confirm = None;
                                                    }
                                                } else {
                                                    if ui.small_button("✓ 批准").clicked() {
                                                        self.ticket_decision_confirm = Some((
                                                            item.task_id.clone(),
                                                            "approve".to_string(),
                                                        ));
                                                    }
                                                    if ui.small_button("✕ 驳回").clicked() {
                                                        self.ticket_decision_confirm = Some((
                                                            item.task_id.clone(),
                                                            "reject".to_string(),
                                                        ));
                                                    }
                                                }
                                            }
                                        });
                                        ui.add_space(2.0);
                                    }
                                });
                        }
                    } else {
                        ui.label(
                            RichText::new("正在加载 Commander 工单队列…")
                                .size(11.5)
                                .color(TEXT_MUTED),
                        );
                    }
                });

                ui.add_space(10.0);
                theme::xianxia_card(ui, CRIMSON, |ui| {
                    ui.label(RichText::new("危险区：停用或彻底删除档案").color(CRIMSON).strong());
                    ui.label(
                        RichText::new(format!(
                            "停用确认口令：{}  |  彻底删除口令：{}",
                            s.confirmation_phrases.deactivate, s.confirmation_phrases.hard_delete
                        ))
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                    ui.horizontal_wrapped(|ui| {
                        let pw = (ui.available_width() * 0.42).clamp(160.0, 280.0);
                        ui.add(
                            egui::TextEdit::singleline(&mut self.danger_phrase)
                                .hint_text("输入上方确认口令后解锁操作")
                                .desired_width(pw),
                        );
                        let phrase_ready = !self.danger_phrase.trim().is_empty();
                        if ui
                            .add_enabled(phrase_ready, egui::Button::new("停用档案"))
                            .clicked()
                        {
                            self.trigger_post(
                                "停用档案",
                                "/api/v1/immortal/data/delete",
                                json!({
                                    "profile_id": pid,
                                    "mode": "deactivate",
                                    "confirmation_phrase": self.danger_phrase.trim()
                                }),
                                true,
                            );
                        }
                        if ui
                            .add_enabled(phrase_ready, egui::Button::new("彻底删除"))
                            .clicked()
                        {
                            self.trigger_post(
                                "彻底删除档案",
                                "/api/v1/immortal/data/delete",
                                json!({
                                    "profile_id": pid,
                                    "mode": "hard_delete",
                                    "confirmation_phrase": self.danger_phrase.trim()
                                }),
                                true,
                            );
                        }
                    });
                });
            }
        }

        ui.add_space(10.0);
        theme::xianxia_card(ui, AZURE, |ui| {
            ui.label(
                RichText::new("⌨ 全局快捷键速查（Windows Ctrl / macOS Cmd）")
                    .size(14.0)
                    .color(AZURE)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                for (key, desc) in [
                    ("Ctrl+K", "天机神念令（全局命令面板）"),
                    ("Ctrl+1~9", "直达九大仙殿"),
                    ("F5", "刷新同步灵脉"),
                    ("Ctrl+Shift+T", "切换万象意境主题"),
                    ("Ctrl+Shift+A", "切换山海氛围音"),
                    ("Ctrl+Shift+M", "切换迷你伴修挂件"),
                    ("Esc", "关闭浮窗 / 退出挂件"),
                ] {
                    theme::pill(ui, &format!("{key} · {desc}"), AZURE_SOFT, AZURE);
                }
            });
        });
    }
}

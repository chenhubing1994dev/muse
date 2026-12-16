use super::*;

impl ImmortalApp {
    pub(super) fn render_inline_mentor_result(&mut self, ui: &mut egui::Ui, heading: &str) {
        if !self.streaming_active
            && self.streaming_thinking.is_empty()
            && self.last_mentor_answer.is_empty()
        {
            return;
        }
        ui.add_space(10.0);
        theme::xianxia_card(ui, GOLD_BRIGHT, |ui| {
            ui.horizontal_wrapped(|ui| {
                let title = if self.streaming_active {
                    format!("☯ {heading}（师尊实时推演中…）")
                } else {
                    format!("☯ {heading}")
                };
                ui.label(RichText::new(title).size(15.0).color(GOLD_BRIGHT).strong());
                let tog = if self.show_thinking {
                    "▾ 收起思考"
                } else {
                    "▸ 查看思考"
                };
                if (!self.streaming_thinking.is_empty() || self.streaming_active)
                    && ui.small_button(tog).clicked()
                {
                    self.show_thinking = !self.show_thinking;
                }
                if !self.last_mentor_answer.is_empty() && ui.small_button("📋 复制结果").clicked() {
                    ui.ctx().copy_text(self.last_mentor_answer.clone());
                    self.set_status("已复制师尊解盘结果到剪贴板", ToastKind::Info);
                }
                if !self.streaming_active
                    && !self.last_mentor_answer.is_empty()
                    && ui
                        .small_button("📚 沉淀入秘阁")
                        .on_hover_text("将本条解盘答复一键收入私藏秘阁")
                        .clicked()
                {
                    if let Some(pid) = self.current_profile_id() {
                        let dom = match self.selected_persona.as_str() {
                            "guji" => "classics",
                            "shenhua" => "mythology",
                            "pianfang" | "yaowang" => "remedies",
                            "shushu" => "divination",
                            "yiwen" | "jianghu" => "anecdotes",
                            _ => "divination",
                        };
                        let text_body = self.last_mentor_answer.clone();
                        self.trigger_post(
                            "收录私藏秘阁笔记",
                            "/api/v1/immortal/mentor/lore",
                            json!({
                                "profile_id": pid,
                                "domain": dom,
                                "title": heading,
                                "source": format!("师尊解盘 · {}", heading),
                                "tier": "T3",
                                "text": text_body
                            }),
                            false,
                        );
                    }
                }
                if !self.streaming_active && ui.small_button("✕ 收起").clicked() {
                    self.last_mentor_answer.clear();
                    self.streaming_thinking.clear();
                }
            });
            if self.show_thinking && (self.streaming_active || !self.streaming_thinking.is_empty()) {
                ui.add_space(6.0);
                egui::Frame::none()
                    .fill(BG_SIDEBAR)
                    .stroke(Stroke::new(1.0_f32, AZURE.gamma_multiply(0.45)))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(8.0))
                    .show(ui, |ui| {
                        egui::ScrollArea::vertical()
                            .id_salt("inline_mentor_thinking_scroll")
                            .max_height(130.0)
                            .stick_to_bottom(true)
                            .show(ui, |ui| {
                                let txt = if self.streaming_thinking.is_empty() {
                                    "正在连接本地大模型，等待首个思考 token…"
                                } else {
                                    &self.streaming_thinking
                                };
                                ui.label(RichText::new(txt).color(TEXT_MUTED).size(11.5));
                            });
                    });
            }
            if !self.last_mentor_answer.is_empty() {
                ui.add_space(6.0);
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, GOLD.gamma_multiply(0.45)))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        theme::render_styled_markdown(ui, &self.last_mentor_answer);
                    });
            }
        });
    }

    pub(super) fn render_mentor(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.as_str();

        // Local Mentor Model Selector
        theme::xianxia_card(ui, AZURE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("师尊本地模型配置").size(16.0).color(AZURE).strong());
                if ui.small_button("🔍 探测本机模型").clicked() {
                    self.trigger_discover_models();
                }
            });
            ui.add_space(6.0);
            if let Some(m) = &self.mentor_models {
                if !m.available_models.is_empty() {
                    ui.label(RichText::new("已发现本机在线模型（点击选用）：").size(11.5).color(JADE));
                    ui.horizontal_wrapped(|ui| {
                        for am in &m.available_models {
                            if ui.button(format!("{} ({})", am.model_id, am.source)).clicked() {
                                self.custom_mentor_model = am.model_id.clone();
                                self.custom_mentor_base_url = am.base_url.clone();
                            }
                        }
                    });
                }
                if !m.preset_models.is_empty() {
                    ui.label(RichText::new("常用本地预设：").size(11.5).color(TEXT_MUTED));
                    ui.horizontal_wrapped(|ui| {
                        for pm in &m.preset_models {
                            if ui.small_button(&pm.label).clicked() {
                                self.custom_mentor_model = pm.model_id.clone();
                                self.custom_mentor_base_url = pm.base_url.clone();
                            }
                        }
                    });
                }
            }
            ui.add_space(6.0);
            let mut enter_save_mentor = false;
            ui.horizontal_wrapped(|ui| {
                let fw = (ui.available_width() * 0.30).clamp(150.0, 260.0);
                ui.label(RichText::new("自定义模型名：").color(TEXT_MAIN));
                let m_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.custom_mentor_model)
                        .hint_text("如：qwen3:8b / deepseek-r1")
                        .desired_width(fw),
                );
                ui.label(RichText::new("本地接口地址：").color(TEXT_MAIN));
                let u_resp = ui.add(
                    egui::TextEdit::singleline(&mut self.custom_mentor_base_url)
                        .hint_text("如：http://127.0.0.1:11434/v1（回车保存）")
                        .desired_width(fw),
                );
                if (m_resp.lost_focus() || u_resp.lost_focus())
                    && ui.input(|i| i.key_pressed(egui::Key::Enter))
                {
                    enter_save_mentor = true;
                }
                if !self.custom_mentor_base_url.trim().is_empty()
                    && ui.small_button("📋 复制接口").clicked()
                {
                    ui.ctx().copy_text(self.custom_mentor_base_url.trim().to_string());
                    self.set_status("已复制本地大模型接口地址", ToastKind::Info);
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("师尊风格：").color(TEXT_MAIN).strong());
                for p in &snap.mentor_personas {
                    let selected = self.selected_persona == p.key;
                    let btn = egui::Button::new(
                        RichText::new(&p.name)
                            .size(12.5)
                            .color(if selected { GOLD_BRIGHT } else { TEXT_MAIN })
                            .strong(),
                    )
                    .fill(if selected { GOLD_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        if selected { 1.5_f32 } else { 1.0_f32 },
                        if selected { GOLD_BRIGHT } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(6.0));
                    if ui
                        .add(btn)
                        .on_hover_text(format!("{} — {}", p.title, p.style))
                        .clicked()
                        && !selected
                    {
                        self.selected_persona = p.key.clone();
                    }
                }
                if theme::gold_button(ui, "保存师尊设定").clicked() || enter_save_mentor {
                    let mut dh = serde_json::to_value(&profile.dao_heart).unwrap_or(json!({}));
                    if let Some(obj) = dh.as_object_mut() {
                        obj.insert("mentor_model".to_string(), json!(self.custom_mentor_model.trim()));
                        obj.insert(
                            "mentor_base_url".to_string(),
                            json!(self.custom_mentor_base_url.trim()),
                        );
                    }
                    self.trigger_post(
                        "保存师尊模型与风格",
                        "/api/v1/immortal/profile",
                        json!({
                            "profile_id": pid,
                            "nickname": profile.nickname,
                            "avatar_style": profile.avatar_style,
                            "mentor_persona": self.selected_persona,
                            "dao_heart": dh
                        }),
                        true,
                    );
                }
                if ui.button("🚀 启动本地大模型").clicked() {
                    self.trigger_post(
                        "启动本地大模型",
                        "/api/v1/immortal/mentor/start_llm",
                        json!({}),
                        false,
                    );
                }
                if ui.button("⚡ 测试默认/当前模型").clicked() {
                    let test_model = self.custom_mentor_model.trim();
                    let test_base = self.custom_mentor_base_url.trim();
                    self.trigger_mentor_ask_stream(
                        "测试默认模型",
                        json!({
                            "profile_id": pid,
                            "question": "请用你的专长风格简短自我介绍，并分享一条你珍藏的冷门典故或隐学线索。",
                            "use_local_llm": true,
                            "mentor_persona": self.selected_persona,
                            "mentor_model": test_model,
                            "mentor_base_url": test_base,
                            "local_llm_model": test_model,
                            "local_llm_base_url": test_base
                        }),
                    );
                }
            });
            if let Some(cur_p) = snap.mentor_personas.iter().find(|p| p.key == self.selected_persona) {
                ui.add_space(4.0);
                ui.add(
                    egui::Label::new(
                        RichText::new(format!(
                            "当前师尊【{} · {}】：{}（私藏古籍/偏方/异闻可放入 data/immortal_lore/*.md 自动检索）",
                            cur_p.name, cur_p.title, cur_p.style
                        ))
                        .size(12.0)
                        .color(TEXT_PARCHMENT),
                    )
                    .wrap(),
                );
            }
        });

        ui.add_space(10.0);

        // Private Lore Vault (Fascon CSR BM25)
        self.render_lore_vault(ui, snap, &pid);

        ui.add_space(10.0);

        // Quick Mentor Actions + Multi-turn Q&A
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("师尊问答传功").size(16.0).color(GOLD).strong());
                if !snap.mentor_messages.is_empty() {
                    theme::pill(
                        ui,
                        &format!("{} 条记录", snap.mentor_messages.len()),
                        GOLD_SOFT,
                        GOLD,
                    );
                }
                if ui.button("📜 本周复盘").clicked() {
                    self.trigger_post(
                        "生成周度复盘",
                        "/api/v1/immortal/mentor/review",
                        json!({ "profile_id": pid }),
                        true,
                    );
                }
                if ui.button("💡 悟道沉淀").clicked() {
                    if let Some(ev) = snap.timeline.iter().find(|e| {
                        e.revoked_at.is_none()
                            && e.source_type != "simulation"
                            && e.event_type != "ai_simulation"
                    }) {
                        let q_draft = self.mentor_question.trim();
                        let reflection: String = if !q_draft.is_empty() {
                            q_draft.chars().take(600).collect()
                        } else if let Some(last_mentor) = snap
                            .mentor_messages
                            .iter()
                            .rev()
                            .find(|m| m.role != "user" && !m.content.trim().is_empty())
                        {
                            last_mentor.content.trim().chars().take(600).collect()
                        } else if !ev.reason.trim().is_empty() {
                            format!("悟道沉淀：{}", ev.reason.trim())
                                .chars()
                                .take(600)
                                .collect()
                        } else {
                            "今日悟道沉淀：专注现实微动作与实践复盘。".to_string()
                        };
                        self.trigger_post(
                            "提炼悟道心法",
                            "/api/v1/immortal/philosophy/distill",
                            json!({
                                "profile_id": pid,
                                "event_id": ev.event_id,
                                "reflection": reflection,
                                "user_authorized": true
                            }),
                            true,
                        );
                    } else {
                        self.set_status(
                            "请先完成至少 1 项真实修炼行动或休养记录，再点击悟道沉淀。",
                            ToastKind::Warning,
                        );
                    }
                }
                if !snap.mentor_messages.is_empty() && ui.small_button("📋 复制对话").clicked() {
                    use std::fmt::Write as _;
                    let mut md = String::from("# 师尊问答传功记录\n\n");
                    for m in &snap.mentor_messages {
                        let speaker = if m.role == "user" { "道友" } else { "师尊" };
                        let _ = writeln!(md, "### {}\n{}\n", speaker, m.content.trim());
                    }
                    ui.ctx().copy_text(md);
                    self.set_status(
                        format!("已复制 {} 条师尊问答为 Markdown！", snap.mentor_messages.len()),
                        ToastKind::Success,
                    );
                }
                if self.mentor_clear_confirm {
                    if ui.small_button("⚠ 确认清空对话").clicked() {
                        self.mentor_clear_confirm = false;
                        self.last_mentor_answer.clear();
                        self.streaming_thinking.clear();
                        self.trigger_post(
                            "清空师尊对话记录",
                            "/api/v1/immortal/mentor/clear",
                            json!({ "profile_id": pid }),
                            true,
                        );
                    }
                    if ui.small_button("取消").clicked() {
                        self.mentor_clear_confirm = false;
                    }
                } else if ui.small_button("🗑 清空对话").clicked() {
                    self.mentor_clear_confirm = true;
                }
            });
            ui.add_space(6.0);
            ui.separator();
            ui.add_space(6.0);

            if self.streaming_active || !self.streaming_thinking.is_empty() {
                egui::Frame::none()
                    .fill(BG_SIDEBAR)
                    .stroke(Stroke::new(1.0_f32, AZURE.gamma_multiply(0.45)))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            let hdr = if self.streaming_active {
                                "🧠 师尊思考过程（实时推演中…）"
                            } else {
                                "🧠 师尊思考过程"
                            };
                            ui.label(RichText::new(hdr).color(AZURE).strong().size(12.0));
                            let tog = if self.show_thinking { "▾ 收起" } else { "▸ 展开" };
                            if ui.small_button(tog).clicked() {
                                self.show_thinking = !self.show_thinking;
                            }
                            if !self.streaming_thinking.is_empty() && ui.small_button("📋 复制思考").clicked() {
                                ui.ctx().copy_text(self.streaming_thinking.clone());
                                self.set_status("已复制师尊思考过程", ToastKind::Success);
                            }
                            if !self.streaming_active && ui.small_button("✕ 清空").clicked() {
                                self.streaming_thinking.clear();
                            }
                        });
                        if self.show_thinking {
                            ui.add_space(4.0);
                            egui::ScrollArea::vertical()
                                .id_salt("mentor_thinking_scroll")
                                .max_height(140.0)
                                .stick_to_bottom(true)
                                .show(ui, |ui| {
                                    let txt = if self.streaming_thinking.is_empty() {
                                        "正在连接本地大模型，等待首个思考 token…"
                                    } else {
                                        &self.streaming_thinking
                                    };
                                    ui.label(RichText::new(txt).color(TEXT_MUTED).size(11.5));
                                });
                        }
                    });
                ui.add_space(6.0);
            } else if self.busy {
                egui::Frame::none()
                    .fill(GOLD_SOFT)
                    .stroke(Stroke::new(1.0_f32, GOLD))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::symmetric(10.0, 6.0))
                    .show(ui, |ui| {
                        ui.label(
                            RichText::new("⏳ 正在执行请求，请稍候…")
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                    });
                ui.add_space(6.0);
            }
            let already_in_history = !self.streaming_active
                && snap
                    .mentor_messages
                    .iter()
                    .rev()
                    .find(|m| m.role != "user")
                    .map(|m| m.content.trim() == self.last_mentor_answer.trim())
                    .unwrap_or(false);
            if (self.streaming_active && !self.last_mentor_answer.is_empty())
                || (!self.last_mentor_answer.is_empty() && !already_in_history)
            {
                egui::Frame::none()
                    .fill(GOLD_SOFT)
                    .stroke(Stroke::new(1.5_f32, GOLD))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            let title = if self.streaming_active {
                                "✨ 师尊正在传功（实时生成中…）"
                            } else {
                                "✨ 师尊最新回复"
                            };
                            ui.label(RichText::new(title).color(GOLD_BRIGHT).strong());
                            if !self.last_mentor_answer.is_empty() && ui.small_button("📋 复制").clicked() {
                                ui.ctx().copy_text(self.last_mentor_answer.clone());
                                self.set_status("已复制师尊最新回复到剪贴板", ToastKind::Info);
                            }
                            if !self.streaming_active && !self.last_mentor_answer.is_empty() {
                                if ui.small_button("⚡ 收入灵光匣").clicked() {
                                    let snippet: String =
                                        self.last_mentor_answer.chars().take(180).collect();
                                    let _ = self.inspiration.state.add_spark(
                                        &format!("【师尊传功】{snippet}"),
                                        "师尊悟道",
                                    );
                                    self.set_status("已将师尊最新回复收入灵光匣！", ToastKind::Success);
                                    self.gameplay.trigger_celebration();
                                }
                                if ui.small_button("✕ 收起").clicked() {
                                    self.last_mentor_answer.clear();
                                }
                            }
                        });
                        ui.add_space(4.0);
                        theme::render_styled_markdown(ui, &self.last_mentor_answer);
                    });
                ui.add_space(8.0);
            }

            egui::ScrollArea::vertical()
                .max_height(320.0)
                .stick_to_bottom(true)
                .show(ui, |ui| {
                    if snap.mentor_messages.is_empty() {
                        ui.label(RichText::new("尚未请教师尊，可在下方直接发问或点击快捷问题。").color(TEXT_MUTED));
                    }
                    for msg in &snap.mentor_messages {
                        let is_user = msg.role == "user";
                        egui::Frame::none()
                            .fill(if is_user { AZURE_SOFT } else { BG_CARD_ALT })
                            .stroke(Stroke::new(
                                1.0_f32,
                                if is_user {
                                    AZURE.gamma_multiply(0.45)
                                } else {
                                    GOLD.gamma_multiply(0.35)
                                },
                            ))
                            .rounding(Rounding::same(8.0))
                            .inner_margin(egui::Margin::same(10.0))
                            .show(ui, |ui| {
                                ui.horizontal_wrapped(|ui| {
                                    ui.label(
                                        RichText::new(if is_user { "弟子" } else { "师尊" })
                                            .color(if is_user { AZURE } else { GOLD_BRIGHT })
                                            .strong(),
                                    );
                                    if !msg.model_id.is_empty() {
                                        theme::pill(ui, &msg.model_id, GOLD_SOFT, GOLD);
                                    }
                                    if !is_user {
                                        if ui.small_button("📋 复制").clicked() {
                                            ui.ctx().copy_text(msg.content.clone());
                                            self.set_status("已复制师尊答复到剪贴板", ToastKind::Info);
                                        }
                                        if ui.small_button("⚡ 收入灵光匣").clicked() {
                                            let snippet: String = msg.content.chars().take(180).collect();
                                            let _ = self.inspiration.state.add_spark(
                                                &format!("【师尊传功】{snippet}"),
                                                "师尊悟道",
                                            );
                                            self.set_status("已将师尊答复收入灵光匣！", ToastKind::Success);
                                            self.gameplay.trigger_celebration();
                                        }
                                        if ui
                                            .small_button("📚 沉淀入秘阁")
                                            .on_hover_text("将本条师尊答复一键写入本地私藏秘阁并建立 Fascon BM25 索引")
                                            .clicked()
                                        {
                                            let dom = match self.selected_persona.as_str() {
                                                "guji" => "classics",
                                                "shenhua" => "mythology",
                                                "pianfang" | "yaowang" => "remedies",
                                                "shushu" => "divination",
                                                "yiwen" | "jianghu" => "anecdotes",
                                                _ => "classics",
                                            };
                                            let title_line: String = msg
                                                .content
                                                .lines()
                                                .find(|l| !l.trim().is_empty())
                                                .unwrap_or("师尊传道摘记")
                                                .trim_start_matches('#')
                                                .trim()
                                                .chars()
                                                .take(28)
                                                .collect();
                                            let src = if msg.model_id.is_empty() {
                                                "师尊传道录".to_string()
                                            } else {
                                                format!("师尊传道录 · {}", msg.model_id)
                                            };
                                            self.lore_vault_open = true;
                                            self.trigger_post(
                                                "收录私藏秘阁笔记",
                                                "/api/v1/immortal/mentor/lore",
                                                json!({
                                                    "profile_id": pid,
                                                    "domain": dom,
                                                    "title": if title_line.is_empty() { "师尊传道摘记".to_string() } else { title_line },
                                                    "source": src,
                                                    "tier": "T3",
                                                    "text": msg.content
                                                }),
                                                false,
                                            );
                                        }
                                    }
                                });
                                ui.add_space(4.0);
                                if is_user {
                                    ui.label(RichText::new(&msg.content).color(TEXT_MAIN));
                                } else {
                                    theme::render_styled_markdown(ui, &msg.content);
                                }
                            });
                        ui.add_space(8.0);
                    }
                });

            ui.add_space(8.0);
            let (_, _, _, oracle_prompts) = self.cached_reading_bundle(snap);
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("☯ 命盘定制直问：")
                        .size(11.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                for (btn_lbl, full_q) in oracle_prompts.iter() {
                    if ui
                        .small_button(*btn_lbl)
                        .on_hover_text(full_q)
                        .clicked()
                    {
                        self.trigger_mentor_ask_stream(
                            "向师尊请教",
                            json!({
                                "profile_id": pid,
                                "question": full_q,
                                "mentor_persona": self.selected_persona,
                                "mentor_model": self.custom_mentor_model.trim(),
                                "mentor_base_url": self.custom_mentor_base_url.trim()
                            }),
                        );
                    }
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                for q in [
                    "《串雅内外编》里的走方郎中“顶串截”三法是什么来历？",
                    "《山海经》里西王母最原始的形象和后世传说有什么暗线差异？",
                    "老天涯神贴和清代笔记《酉阳杂俎》里有哪些耐人寻味的坊间隐秘？",
                    "奇门、六壬、梅花易数作为观象沙盘，各自怎么看局？",
                    "我今天只有20分钟，该先做哪件最关键的事？",
                    "给我一个 15 分钟就能完成的无痛破冰微步",
                ] {
                    if ui.small_button(q).clicked() {
                        self.mentor_question = q.to_string();
                    }
                }
            });
            ui.horizontal_wrapped(|ui| {
                let input_w = (ui.available_width() - 120.0).clamp(220.0, 680.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut self.mentor_question)
                        .desired_width(input_w)
                        .hint_text("向师尊请教修炼或现实目标问题（按 Enter 发送）..."),
                );
                let enter_pressed =
                    resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if (theme::gold_button(ui, "传音问师尊").clicked() || enter_pressed)
                    && !self.mentor_question.trim().is_empty()
                {
                    let q = self.mentor_question.trim().to_string();
                    self.mentor_question.clear();
                    self.trigger_mentor_ask_stream(
                        "向师尊请教",
                        json!({
                            "profile_id": pid,
                            "question": q,
                            "mentor_persona": self.selected_persona,
                            "mentor_model": self.custom_mentor_model.trim(),
                            "mentor_base_url": self.custom_mentor_base_url.trim()
                        }),
                    );
                }
            });
        });
    }

    fn render_lore_vault(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot, pid: &str) {
        let vault_arc = self.lore_vault.as_ref().map(Arc::clone);
        let stats = vault_arc
            .as_ref()
            .map(|v| &v.stats)
            .unwrap_or(&snap.lore_stats);
        let backend_label = if stats.backend.is_empty() {
            "待加载"
        } else {
            stats.backend.as_str()
        };
        let is_fascon = stats.backend.starts_with("fascon");

        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("📚 私藏秘阁（本地典籍 / 异闻 / 偏方知识库）")
                        .size(15.0)
                        .color(VIOLET)
                        .strong(),
                );
                theme::pill(
                    ui,
                    &format!("索引：{backend_label}"),
                    if is_fascon { JADE_SOFT } else { GOLD_SOFT },
                    if is_fascon { JADE } else { GOLD },
                );
                theme::pill(
                    ui,
                    &format!("{} 篇 · {} 切片", stats.file_count, stats.chunk_count),
                    AZURE_SOFT,
                    AZURE,
                );
                let toggle_lbl = if self.lore_vault_open {
                    "▾ 收起秘阁"
                } else {
                    "▸ 展开检索与录入"
                };
                if ui.small_button(toggle_lbl).clicked() {
                    self.lore_vault_open = !self.lore_vault_open;
                    if self.lore_vault_open && self.lore_vault.is_none() {
                        self.trigger_fetch_lore_vault(
                            self.lore_search_query.clone(),
                            self.selected_persona.clone(),
                        );
                    }
                }
                if self.lore_vault_open && ui.small_button("🔄 刷新索引").clicked() {
                    self.trigger_fetch_lore_vault(
                        self.lore_search_query.clone(),
                        self.selected_persona.clone(),
                    );
                }
            });

            if !self.lore_vault_open {
                return;
            }

            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                let search_w = (ui.available_width() - 160.0).clamp(180.0, 440.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut self.lore_search_query)
                        .desired_width(search_w)
                        .hint_text("输入古籍书名、神话人物、偏方或关键词检索私藏与内置典藏…"),
                );
                let enter = resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if ui.button("🔍 即时检索").clicked() || enter {
                    self.trigger_fetch_lore_vault(
                        self.lore_search_query.clone(),
                        self.selected_persona.clone(),
                    );
                }
                if !self.lore_search_query.is_empty() && ui.small_button("清空").clicked() {
                    self.lore_search_query.clear();
                    self.trigger_fetch_lore_vault(String::new(), self.selected_persona.clone());
                }
            });

            if let Some(vault) = self.lore_vault.clone() {
                if !vault.query.is_empty() {
                    let use_hybrid = self.lore_hybrid_mode && !vault.hybrid_hits.is_empty();
                    let hit_count = if use_hybrid {
                        vault.hybrid_hits.len()
                    } else {
                        vault.user_hits.len() + vault.builtin_hits.len()
                    };
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!(
                                "检索「{}」：融合 {} 条（私藏 {} · 内置 {}）",
                                vault.query,
                                vault.hybrid_hits.len(),
                                vault.user_hits.len(),
                                vault.builtin_hits.len()
                            ))
                            .size(12.0)
                            .color(GOLD_BRIGHT),
                        );
                        if !vault.rerank_backend.is_empty() && vault.rerank_backend != "empty" {
                            let is_rrf = vault.rerank_backend.starts_with("fascon");
                            theme::pill(
                                ui,
                                &format!("重排：{}", vault.rerank_backend),
                                if is_rrf { JADE_SOFT } else { GOLD_SOFT },
                                if is_rrf { JADE } else { GOLD },
                            );
                        }
                        ui.selectable_value(&mut self.lore_hybrid_mode, true, "⚡ RRF 融合排序");
                        ui.selectable_value(&mut self.lore_hybrid_mode, false, "分源对照");
                        if hit_count > 0 && ui.small_button("📋 复制检索结果 (MD)").clicked() {
                            use std::fmt::Write as _;
                            let mut md = format!(
                                "# 秘阁典藏检索：「{}」（{} 条）\n\n",
                                vault.query, hit_count
                            );
                            let mut push_hit = |tag: &str, h: &crate::models::LoreHitItem| {
                                let _ = writeln!(
                                    md,
                                    "## [{} · {}] {}\n- 出处：{}\n\n{}\n",
                                    tag, h.credibility, h.topic, h.source, h.content
                                );
                            };
                            if use_hybrid {
                                for h in &vault.hybrid_hits {
                                    let tag = if h.origin == "user_lore" {
                                        "私藏·RRF"
                                    } else if h.origin == "builtin_kb" {
                                        "内置·RRF"
                                    } else {
                                        "融合"
                                    };
                                    push_hit(tag, h);
                                }
                            } else {
                                for h in &vault.user_hits {
                                    push_hit("私藏", h);
                                }
                                for h in &vault.builtin_hits {
                                    push_hit("内置", h);
                                }
                            }
                            ui.ctx().copy_text(md);
                            self.set_status(
                                format!("已复制 {} 条秘阁检索结果为 Markdown", hit_count),
                                ToastKind::Success,
                            );
                        }
                    });
                    let mut spark_to_save: Option<String> = None;
                    egui::ScrollArea::vertical()
                        .id_salt("lore_search_hits_scroll")
                        .max_height(165.0)
                        .show(ui, |ui| {
                            let mut render_hit = |ui: &mut egui::Ui,
                                                  tag: &str,
                                                  hit: &crate::models::LoreHitItem| {
                                let is_user_hit = tag.starts_with("私藏");
                                egui::Frame::none()
                                    .fill(BG_CARD_ALT)
                                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                                    .rounding(Rounding::same(6.0))
                                    .inner_margin(egui::Margin::same(6.0))
                                    .show(ui, |ui| {
                                        ui.horizontal_wrapped(|ui| {
                                            theme::pill(
                                                ui,
                                                tag,
                                                if is_user_hit { JADE_SOFT } else { GOLD_SOFT },
                                                if is_user_hit { JADE } else { GOLD_BRIGHT },
                                            );
                                            theme::pill(ui, &hit.credibility, AZURE_SOFT, AZURE);
                                            ui.label(
                                                RichText::new(&hit.topic)
                                                    .color(TEXT_MAIN)
                                                    .strong()
                                                    .size(12.0),
                                            );
                                            if ui.small_button("带此典故问师尊").clicked() {
                                                self.mentor_question = format!(
                                                    "请结合「{}」（{}）展开考据与深挖：",
                                                    hit.topic, hit.source
                                                );
                                            }
                                            if ui.small_button("⚡ 收入灵光匣").clicked() {
                                                spark_to_save = Some(format!(
                                                    "【秘阁典故·{}】{}（出处：{}）",
                                                    hit.topic,
                                                    hit.content.trim(),
                                                    hit.source
                                                ));
                                            }
                                        });
                                        ui.label(
                                            RichText::new(&hit.content)
                                                .size(11.5)
                                                .color(TEXT_PARCHMENT),
                                        );
                                        ui.label(
                                            RichText::new(format!("出处：{}", hit.source))
                                                .size(10.5)
                                                .color(TEXT_MUTED),
                                        );
                                    });
                                ui.add_space(4.0);
                            };
                            if use_hybrid {
                                for hit in &vault.hybrid_hits {
                                    let tag = if hit.origin == "user_lore" {
                                        "私藏·RRF"
                                    } else if hit.origin == "builtin_kb" {
                                        "内置·RRF"
                                    } else {
                                        "融合"
                                    };
                                    render_hit(ui, tag, hit);
                                }
                            } else {
                                for hit in &vault.user_hits {
                                    render_hit(ui, "私藏", hit);
                                }
                                for hit in &vault.builtin_hits {
                                    render_hit(ui, "内置", hit);
                                }
                            }
                        });
                    if let Some(spark_txt) = spark_to_save {
                        match self.inspiration.state.add_spark(&spark_txt, "秘阁典故") {
                            Ok(_) => {
                                self.inspiration.state.save();
                                self.set_status("已将秘阁典故收入灵光匣", ToastKind::Success);
                            }
                            Err(e) => {
                                self.set_status(format!("收入灵光匣失败：{e}"), ToastKind::Error);
                            }
                        }
                    }
                }

                ui.add_space(6.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("已收录私藏笔记（{} 篇）：", vault.notes.len()))
                            .size(12.0)
                            .color(TEXT_MAIN)
                            .strong(),
                    );
                    for (dom_key, dom_lbl) in [
                        ("all", "全部"),
                        ("classics", "古籍"),
                        ("mythology", "神话"),
                        ("remedies", "偏方"),
                        ("divination", "术数"),
                        ("anecdotes", "异闻"),
                    ] {
                        let active = self.lore_domain_filter == dom_key;
                        if ui.selectable_label(active, dom_lbl).clicked() && !active {
                            self.lore_domain_filter = dom_key.to_string();
                            self.trigger_fetch_lore_vault(
                                self.lore_search_query.clone(),
                                self.selected_persona.clone(),
                            );
                        }
                    }
                });

                if !vault.notes.is_empty() {
                    egui::ScrollArea::vertical()
                        .id_salt("lore_notes_list_scroll")
                        .max_height(130.0)
                        .show(ui, |ui| {
                            for n in &vault.notes {
                                let is_confirming = self
                                    .lore_delete_confirm
                                    .as_ref()
                                    .map(|(d, f)| d == &n.domain && f == &n.filename)
                                    .unwrap_or(false);
                                ui.horizontal_wrapped(|ui| {
                                    theme::pill(ui, &n.domain, AZURE_SOFT, AZURE);
                                    theme::pill(ui, &n.credibility, GOLD_SOFT, GOLD);
                                    ui.label(RichText::new(&n.title).color(TEXT_MAIN).size(12.0))
                                        .on_hover_text(format!("出处：{}\n{}", n.source, n.snippet));
                                    let snippet_preview = n
                                        .snippet
                                        .char_indices()
                                        .nth(48)
                                        .map(|(i, _)| &n.snippet[..i])
                                        .unwrap_or(n.snippet.as_str());
                                    ui.label(
                                        RichText::new(snippet_preview)
                                            .color(TEXT_MUTED)
                                            .size(11.0),
                                    );
                                    if ui.small_button("📖 全文").clicked() {
                                        self.trigger_fetch_lore_note(
                                            n.domain.clone(),
                                            n.filename.clone(),
                                        );
                                    }
                                    if is_confirming {
                                        if ui
                                            .add(
                                                egui::Button::new(
                                                    RichText::new("确认删除").size(11.0).color(CRIMSON),
                                                )
                                                .fill(CRIMSON_SOFT),
                                            )
                                            .clicked()
                                        {
                                            let dom = n.domain.clone();
                                            let fname = n.filename.clone();
                                            self.lore_delete_confirm = None;
                                            self.trigger_post(
                                                "删除秘阁笔记",
                                                "/api/v1/immortal/mentor/lore/delete",
                                                json!({ "domain": dom, "filename": fname }),
                                                false,
                                            );
                                        }
                                        if ui.small_button("取消").clicked() {
                                            self.lore_delete_confirm = None;
                                        }
                                    } else if ui
                                        .small_button("🗑")
                                        .on_hover_text("从私藏秘阁安全移除此条笔记")
                                        .clicked()
                                    {
                                        self.lore_delete_confirm =
                                            Some((n.domain.clone(), n.filename.clone()));
                                    }
                                });
                            }
                        });
                }

                let mut lore_close_detail = false;
                let mut lore_start_edit = false;
                let mut lore_copy_body: Option<String> = None;
                let mut lore_ask_question: Option<String> = None;
                let mut lore_spark_entry: Option<(String, String)> = None;
                let mut lore_save_target: Option<(String, String)> = None;
                let mut lore_cancel_edit = false;

                if let Some(detail) = self.lore_selected_note.as_ref() {
                    ui.add_space(6.0);
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.2_f32, GOLD.gamma_multiply(0.65)))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::same(10.0))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                theme::pill(ui, &detail.domain, AZURE_SOFT, AZURE);
                                theme::pill(ui, &detail.credibility, JADE_SOFT, JADE);
                                ui.label(
                                    RichText::new(&detail.title)
                                        .size(13.5)
                                        .color(GOLD_BRIGHT)
                                        .strong(),
                                );
                                if !self.lore_editing && ui.small_button("✏ 编辑").clicked() {
                                    lore_start_edit = true;
                                }
                                if ui.small_button("📋 复制").clicked() {
                                    lore_copy_body = Some(detail.body.clone());
                                }
                                if ui.small_button("⚡ 收入灵光匣").clicked() {
                                    let excerpt: String = detail.body.trim().chars().take(120).collect();
                                    lore_spark_entry = Some((
                                        detail.title.clone(),
                                        format!("【私藏秘阁·{}】{} — {}", detail.title, detail.source, excerpt),
                                    ));
                                }
                                if ui.small_button("🧠 问师尊").clicked() {
                                    lore_ask_question = Some(format!(
                                        "请结合我私藏秘阁中的「{}」（出处：{}）做版本考据与延伸解读：",
                                        detail.title, detail.source
                                    ));
                                }
                                if ui.small_button("✕ 关闭").clicked() {
                                    lore_close_detail = true;
                                }
                            });
                            if self.lore_editing {
                                ui.add_space(6.0);
                                ui.horizontal_wrapped(|ui| {
                                    let fw = (ui.available_width() * 0.32).clamp(130.0, 240.0);
                                    ui.label(RichText::new("标题：").size(11.5).color(TEXT_MAIN));
                                    ui.add(
                                        egui::TextEdit::singleline(&mut self.lore_edit_title)
                                            .desired_width(fw),
                                    );
                                    ui.label(RichText::new("出处：").size(11.5).color(TEXT_MAIN));
                                    ui.add(
                                        egui::TextEdit::singleline(&mut self.lore_edit_source)
                                            .desired_width(fw),
                                    );
                                    ui.label(RichText::new("可信度：").size(11.5).color(TEXT_MAIN));
                                    for t in ["T1", "T2", "T3", "T4", "T5"] {
                                        let active = self.lore_edit_tier == t;
                                        if ui.selectable_label(active, t).clicked() && !active {
                                            self.lore_edit_tier = t.to_string();
                                        }
                                    }
                                });
                                ui.add_space(4.0);
                                ui.add(
                                    egui::TextEdit::multiline(&mut self.lore_edit_body)
                                        .desired_rows(6)
                                        .desired_width(f32::INFINITY),
                                );
                                ui.add_space(4.0);
                                ui.horizontal_wrapped(|ui| {
                                    let valid = self.lore_edit_body.trim().chars().nth(7).is_some();
                                    let ctrl_enter = valid
                                        && ui.input(|i| {
                                            i.modifiers.command && i.key_pressed(egui::Key::Enter)
                                        });
                                    let esc_cancel = ui.input(|i| i.key_pressed(egui::Key::Escape));
                                    if ui
                                        .add_enabled(valid, egui::Button::new("💾 保存修订 (Ctrl+Enter)"))
                                        .clicked()
                                        || ctrl_enter
                                    {
                                        lore_save_target = Some((
                                            detail.domain.clone(),
                                            detail.filename.clone(),
                                        ));
                                    }
                                    if ui.small_button("取消 (Esc)").clicked() || esc_cancel {
                                        lore_cancel_edit = true;
                                    }
                                    if !valid {
                                        ui.label(
                                            RichText::new("正文需至少 8 字")
                                                .size(11.0)
                                                .color(CRIMSON),
                                        );
                                    }
                                });
                            } else {
                                ui.label(
                                    RichText::new(format!(
                                        "出处：{} · {} bytes",
                                        detail.source, detail.bytes
                                    ))
                                    .size(10.5)
                                    .color(TEXT_MUTED),
                                );
                                ui.add_space(4.0);
                                egui::ScrollArea::vertical()
                                    .id_salt("lore_note_detail_scroll")
                                    .max_height(180.0)
                                    .show(ui, |ui| {
                                        theme::render_styled_markdown(ui, &detail.body);
                                    });
                            }
                        });
                }

                if lore_start_edit {
                    if let Some(detail) = self.lore_selected_note.as_ref() {
                        self.lore_edit_title = detail.title.clone();
                        self.lore_edit_source = detail.source.clone();
                        self.lore_edit_tier = detail.credibility.clone();
                        self.lore_edit_body = detail.body.clone();
                        self.lore_editing = true;
                    }
                }
                if let Some(body) = lore_copy_body {
                    ui.ctx().copy_text(body);
                    self.set_status("已复制秘阁笔记全文", ToastKind::Info);
                }
                if let Some((title, spark_txt)) = lore_spark_entry {
                    let _ = self.inspiration.state.add_spark(&spark_txt, "私藏秘阁摘记");
                    self.set_status(
                        format!("⚡ 已将秘阁笔记「{}」收入灵光匣！", title),
                        ToastKind::Success,
                    );
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
                if let Some(q) = lore_ask_question {
                    self.mentor_question = q;
                }
                if let Some((domain, filename)) = lore_save_target {
                    self.trigger_post(
                        "修订秘阁笔记",
                        "/api/v1/immortal/mentor/lore/update",
                        json!({
                            "domain": domain,
                            "filename": filename,
                            "title": self.lore_edit_title.trim(),
                            "source": self.lore_edit_source.trim(),
                            "tier": self.lore_edit_tier,
                            "text": self.lore_edit_body.trim()
                        }),
                        false,
                    );
                }
                if lore_cancel_edit {
                    self.lore_editing = false;
                }
                if lore_close_detail {
                    self.lore_selected_note = None;
                    self.lore_editing = false;
                }
            }

            ui.add_space(6.0);
            ui.separator();
            ui.add_space(4.0);
            ui.label(
                RichText::new("录入新私藏笔记（自动写入 data/immortal_lore/ 并更新 Fascon BM25 索引）")
                    .size(12.0)
                    .color(JADE)
                    .strong(),
            );
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("领域：").size(12.0).color(TEXT_MAIN));
                for (k, lbl) in [
                    ("classics", "古籍"),
                    ("mythology", "神话"),
                    ("remedies", "偏方"),
                    ("divination", "术数"),
                    ("anecdotes", "异闻"),
                ] {
                    let active = self.lore_new_domain == k;
                    if ui.selectable_label(active, lbl).clicked() && !active {
                        self.lore_new_domain = k.to_string();
                    }
                }
                ui.add_space(8.0);
                ui.label(RichText::new("可信度：").size(12.0).color(TEXT_MAIN));
                for t in ["T1", "T2", "T3", "T4", "T5"] {
                    let active = self.lore_new_tier == t;
                    if ui.selectable_label(active, t).clicked() && !active {
                        self.lore_new_tier = t.to_string();
                    }
                }
            });
            ui.horizontal_wrapped(|ui| {
                let lw = ui.available_width();
                ui.label(RichText::new("标题：").size(12.0).color(TEXT_MAIN));
                ui.add(
                    egui::TextEdit::singleline(&mut self.lore_new_title)
                        .desired_width((lw * 0.30).clamp(140.0, 240.0))
                        .hint_text("如：道藏辑佚摘记"),
                );
                ui.label(RichText::new("出处：").size(12.0).color(TEXT_MAIN));
                ui.add(
                    egui::TextEdit::singleline(&mut self.lore_new_source)
                        .desired_width((lw * 0.36).clamp(160.0, 280.0))
                        .hint_text("书名 / 卷次 / 网址"),
                );
            });
            ui.add(
                egui::TextEdit::multiline(&mut self.lore_new_text)
                    .desired_rows(3)
                    .desired_width(f32::INFINITY)
                    .hint_text("输入 8 字以上的古籍原文、民俗考据、偏方史料或异闻摘录…"),
            );
            ui.horizontal_wrapped(|ui| {
                let trimmed_lore = self.lore_new_text.trim();
                let ready = trimmed_lore.chars().nth(7).is_some();
                if ui
                    .add_enabled(ready, egui::Button::new("📥 收入私藏秘阁"))
                    .clicked()
                {
                    let title = if self.lore_new_title.trim().is_empty() {
                        "秘阁摘录".to_string()
                    } else {
                        self.lore_new_title.trim().to_string()
                    };
                    let source = self.lore_new_source.trim().to_string();
                    let text = self.lore_new_text.trim().to_string();
                    let domain = self.lore_new_domain.clone();
                    let tier = self.lore_new_tier.clone();
                    self.lore_new_title.clear();
                    self.lore_new_source.clear();
                    self.lore_new_text.clear();
                    self.trigger_post(
                        "收录私藏秘阁笔记",
                        "/api/v1/immortal/mentor/lore",
                        json!({
                            "profile_id": pid,
                            "domain": domain,
                            "title": title,
                            "source": source,
                            "tier": tier,
                            "text": text
                        }),
                        true,
                    );
                }
                if !ready {
                    ui.label(
                        RichText::new("正文至少 8 字（偏方仅作史料/民俗记录，不作医嘱）")
                            .size(11.0)
                            .color(TEXT_MUTED),
                    );
                }
            });

            ui.add_space(6.0);
            egui::CollapsingHeader::new(
                RichText::new("📦 秘阁知识包分享（带 SHA-256 校验导出 / 导入）")
                    .size(12.0)
                    .color(GOLD_BRIGHT),
            )
            .id_salt("lore_pack_exchange_header")
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    let export_lbl = if self.lore_domain_filter == "all" {
                        "📤 导出全量知识包 JSON"
                    } else {
                        "📤 导出当前分类知识包 JSON"
                    };
                    if ui.button(export_lbl).clicked() {
                        let author = snap
                            .profile
                            .as_ref()
                            .map(|p| p.nickname.clone())
                            .unwrap_or_else(|| "道友".to_string());
                        let export_dom = if self.lore_domain_filter == "all" {
                            ""
                        } else {
                            self.lore_domain_filter.as_str()
                        };
                        self.trigger_post(
                            "导出秘阁知识包",
                            "/api/v1/immortal/mentor/lore/export",
                            json!({
                                "domain": export_dom,
                                "pack_title": format!("{author} 的私藏秘阁分享包"),
                                "author": author
                            }),
                            false,
                        );
                    }
                    if !self.lore_pack_json.trim().is_empty() && ui.small_button("📋 复制 JSON").clicked() {
                        ui.ctx().copy_text(self.lore_pack_json.clone());
                        self.set_status("已复制秘阁知识包 JSON 到剪贴板", ToastKind::Info);
                    }
                    let can_import = !self.lore_pack_json.trim().is_empty();
                    if ui
                        .add_enabled(can_import, egui::Button::new("📥 校验并导入知识包"))
                        .clicked()
                    {
                        let pack_str = self.lore_pack_json.trim().to_string();
                        self.trigger_post(
                            "导入秘阁知识包",
                            "/api/v1/immortal/mentor/lore/import",
                            json!({
                                "pack_json": pack_str,
                                "verify_checksum": true
                            }),
                            true,
                        );
                    }
                });
                ui.add(
                    egui::TextEdit::multiline(&mut self.lore_pack_json)
                        .desired_rows(4)
                        .desired_width(f32::INFINITY)
                        .hint_text("点击「导出知识包 JSON」生成分享包，或粘贴道友分享的 Lore Pack JSON 后点击导入（自动验签去重）…"),
                );
            });

            ui.add_space(4.0);
            egui::CollapsingHeader::new(
                RichText::new("📂 本地目录批量导入 (.md / .txt · SHA3 自动去重)")
                    .size(12.0)
                    .color(JADE),
            )
            .id_salt("lore_folder_import_header")
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("目录路径：").size(11.5).color(TEXT_MAIN));
                    let path_w = (ui.available_width() * 0.45).clamp(160.0, 320.0);
                    let path_resp = ui.add(
                        egui::TextEdit::singleline(&mut self.lore_folder_path)
                            .desired_width(path_w)
                            .hint_text("工作区相对路径（如 docs）或本地绝对路径（回车预检）"),
                    );
                    let path_ready = !self.lore_folder_path.trim().is_empty();
                    let enter_scan = path_ready
                        && path_resp.lost_focus()
                        && ui.input(|i| i.key_pressed(egui::Key::Enter));
                    if ui
                        .add_enabled(path_ready, egui::Button::new("🔍 预检扫描"))
                        .clicked()
                        || enter_scan
                    {
                        self.trigger_post(
                            "预检秘阁目录",
                            "/api/v1/immortal/mentor/lore/import_folder",
                            json!({
                                "source_dir": self.lore_folder_path.trim(),
                                "domain": self.lore_new_domain,
                                "tier": self.lore_new_tier,
                                "max_files": 30,
                                "dry_run": true
                            }),
                            false,
                        );
                    }
                    if ui
                        .add_enabled(path_ready, egui::Button::new("📥 批量导入当前领域"))
                        .clicked()
                    {
                        self.trigger_post(
                            "批量导入秘阁目录",
                            "/api/v1/immortal/mentor/lore/import_folder",
                            json!({
                                "source_dir": self.lore_folder_path.trim(),
                                "domain": self.lore_new_domain,
                                "tier": self.lore_new_tier,
                                "max_files": 30,
                                "dry_run": false
                            }),
                            false,
                        );
                    }
                });
                ui.label(
                    RichText::new(format!(
                        "自动过滤隐藏文件/.env/超大文件，归入上方所选领域「{}」与可信度「{}」，重复内容自动跳过。",
                        self.lore_new_domain, self.lore_new_tier
                    ))
                    .size(10.8)
                    .color(TEXT_MUTED),
                );
                if let Some(prev) = &self.lore_folder_preview {
                    let dry = prev.get("dry_run").and_then(|v| v.as_bool()).unwrap_or(false);
                    let scanned = prev.get("scanned_count").and_then(|v| v.as_u64()).unwrap_or(0);
                    let imp = prev.get("imported_count").and_then(|v| v.as_u64()).unwrap_or(0);
                    let skip = prev.get("skipped_duplicates").and_then(|v| v.as_u64()).unwrap_or(0);
                    let rej = prev.get("rejected_count").and_then(|v| v.as_u64()).unwrap_or(0);
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(
                            ui,
                            &format!(
                                "{} · 扫描 {scanned} / {} {imp} / 去重 {skip} / 略过 {rej}",
                                if dry { "预检" } else { "已导入" },
                                if dry { "待导入" } else { "新增" }
                            ),
                            if dry { AZURE_SOFT } else { JADE_SOFT },
                            if dry { AZURE } else { JADE },
                        );
                    });
                    if let Some(titles) = prev.get("preview_titles").and_then(|v| v.as_array()) {
                        let sample: Vec<&str> = titles
                            .iter()
                            .filter_map(|t| t.as_str())
                            .take(6)
                            .collect();
                        if !sample.is_empty() {
                            ui.label(
                                RichText::new(format!("涉及篇目：{}", sample.join(" · ")))
                                    .size(10.8)
                                    .color(TEXT_PARCHMENT),
                            );
                        }
                    }
                }
            });
        });
    }
}

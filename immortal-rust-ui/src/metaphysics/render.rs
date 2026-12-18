use super::*;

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


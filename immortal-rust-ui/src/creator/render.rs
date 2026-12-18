use super::*;

pub struct CreatorOutcome {
    pub celebrate: bool,
    pub ask_llm_prompt: Option<String>,
}

pub fn render_creator_tab(
    ui: &mut egui::Ui,
    rt: &mut CreatorRuntime,
    market: &mut MarketState,
    adventure_posts: &[AdventurePost],
    sparks_count: usize,
    fused_count: usize,
    serendipity_stamps: u32,
) -> CreatorOutcome {
    let mut out = CreatorOutcome {
        celebrate: false,
        ask_llm_prompt: None,
    };
    let total_rmb = rt.state.total_rmb();
    let (mile_title, mile_desc) = rt.state.milestone_badge();

    // Header Banner & Honest Creator Revenue KPIs
    theme::xianxia_card(ui, GOLD, |ui| {
        ui.horizontal(|ui| {
            theme::draw_cinnabar_seal(ui, "造", 34.0);
            ui.vertical(|ui| {
                ui.label(theme::kai_text(
                    "造物坊 · 可售数字作品包与创作者收益看板",
                    20.0,
                    GOLD_BRIGHT,
                ));
                ui.label(
                    RichText::new(
                        "把灵感和经验一键打包成可交付的 Markdown 正文 + 商品卖点文案，支持同步上架坊市并诚实记录你的每一笔真实收益与好评。",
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
                &format!("📦 已打包作品 {} 件", rt.state.packs.len()),
                AZURE_SOFT,
                AZURE,
            );
            theme::pill(
                ui,
                &format!("💰 现实累计实收 ¥{:.2}", total_rmb),
                GOLD_SOFT,
                GOLD_BRIGHT,
            );
            theme::pill(
                ui,
                &format!("🧾 真实成交 {} 笔", rt.state.income_records.len()),
                JADE_SOFT,
                JADE,
            );
            theme::pill(ui, &format!("🏆 {}", mile_title), CRIMSON_SOFT, GOLD);
        });
        ui.add_space(4.0);
        ui.label(RichText::new(mile_desc).size(11.5).color(JADE));
        ui.add_space(6.0);
        let launch_wins = crate::metaphysics::deduce_quick_launch_windows(market);
        let render_win = |ui: &mut egui::Ui, w: &crate::metaphysics::LaunchWindowHint, rt: &mut CreatorRuntime| {
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::symmetric(8.0, 6.0))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(
                            ui,
                            &format!("⏰ 今日吉时 · {}", w.window_label),
                            GOLD_SOFT,
                            GOLD_BRIGHT,
                        );
                        theme::pill(ui, &w.gate_badge, AZURE_SOFT, AZURE);
                        if ui.small_button("📋 复制开篇钩子").clicked() {
                            ui.ctx().copy_text(w.hook_opener.clone());
                            rt.set_ok(format!(
                                "📋 已复制「{}」吉时发布开篇钩子！",
                                w.window_label
                            ));
                        }
                    });
                    ui.label(
                        RichText::new(&w.hook_opener)
                            .size(11.2)
                            .color(TEXT_PARCHMENT),
                    );
                });
        };
        if launch_wins.len() >= 2 {
            crate::responsive_two_cols!(ui, 680.0, |ui| {
                render_win(ui, &launch_wins[0], rt);
            }, |ui| {
                render_win(ui, &launch_wins[1], rt);
            });
        } else {
            for w in &launch_wins {
                render_win(ui, w, rt);
            }
        }
        ui.add_space(4.0);
        let bonus = crate::metaphysics::deduce_quick_creator_bonus_hint(market);
        egui::Frame::none()
            .fill(BG_CARD_ALT)
            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
            .rounding(Rounding::same(8.0))
            .inner_margin(egui::Margin::symmetric(8.0, 5.0))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    theme::pill(ui, bonus.price_nudge, GOLD_SOFT, GOLD_BRIGHT);
                    ui.label(
                        RichText::new(&bonus.buyer_note)
                            .size(11.3)
                            .color(TEXT_PARCHMENT),
                    );
                    if ui.small_button("📋 复制赠品彩蛋文案").clicked() {
                        ui.ctx().copy_text(bonus.buyer_note.clone());
                        rt.set_ok(format!("🎁 已复制「{}」赠品彩蛋文案！", bonus.bonus_title));
                    }
                });
            });
        ui.add_space(6.0);
        // Personal Storefront & Joy Poster Toolbar
        let shop_avail = ui.available_width();
        ui.horizontal_wrapped(|ui| {
            ui.label(RichText::new("小店名：").size(11.5).color(TEXT_MUTED));
            let r1 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_name)
                    .hint_text("如：青云手札铺")
                    .desired_width((shop_avail * 0.18).clamp(120.0, 190.0)),
            );
            ui.label(RichText::new("简介：").size(11.5).color(TEXT_MUTED));
            let r2 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_bio)
                    .hint_text("一句话介绍你能帮同好解决什么")
                    .desired_width((shop_avail * 0.28).clamp(160.0, 280.0)),
            );
            ui.label(RichText::new("联系/收款：").size(11.5).color(TEXT_MUTED));
            let r3 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_contact)
                    .hint_text("微信 / 小红书 / 邮箱")
                    .desired_width((shop_avail * 0.24).clamp(150.0, 250.0)),
            );
            if r1.lost_focus() || r2.lost_focus() || r3.lost_focus() {
                rt.state.save();
            }
            if ui.small_button("📋 复制小店名片").clicked() {
                let name = if rt.state.shop_name.trim().is_empty() {
                    "我的万道创作者小店"
                } else {
                    rt.state.shop_name.trim()
                };
                let mut md = format!("# 🏮 {name}\n\n");
                if !rt.state.shop_bio.trim().is_empty() {
                    md.push_str(&format!("{}\n\n", rt.state.shop_bio.trim()));
                }
                if !rt.state.shop_contact.trim().is_empty() {
                    md.push_str(&format!("- 联系/收款：{}\n", rt.state.shop_contact.trim()));
                }
                if !rt.state.shop_pay_url.trim().is_empty() {
                    md.push_str(&format!("- 直达链接：{}\n", rt.state.shop_pay_url.trim()));
                }
                ui.ctx().copy_text(md);
                rt.set_ok(format!("已复制「{name}」小店名片（Markdown）！"));
            }
        });
        ui.add_space(3.0);
        ui.horizontal_wrapped(|ui| {
            let link_w = (shop_avail * 0.32).clamp(180.0, 320.0);
            ui.label(RichText::new("直达下单/打赏链接：").size(11.5).color(TEXT_MUTED));
            let r4 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_pay_url)
                    .hint_text("https://afdian.com/... 或小报童/闲鱼/Gumroad 链接")
                    .desired_width(link_w),
            );
            ui.label(RichText::new("收款/联系二维码图片：").size(11.5).color(TEXT_MUTED));
            let r5 = ui.add(
                egui::TextEdit::singleline(&mut rt.state.shop_qr_image_path)
                    .hint_text("可选本地 .png/.jpg 路径，导出时自动打包嵌入小店与落地页")
                    .desired_width(link_w),
            );
            if r4.lost_focus() || r5.lost_focus() {
                rt.state.save();
            }
        });
        ui.add_space(4.0);
        ui.horizontal_wrapped(|ui| {
            if ui.button("🏮 生成并预览个人小店聚合页 (SHOP_HOME.html)").clicked() {
                rt.state.save();
                let base = CreatorState::storage_dir();
                match rt.state.export_shop_home_html(&base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "个人小店主页已生成并在浏览器打开：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if ui.button("🎉 生成快乐与生财喜报卡 (JOY_REPORT.html)").clicked() {
                rt.state.save();
                let base = CreatorState::storage_dir();
                match rt.state.export_joy_report_html(
                    &base,
                    sparks_count,
                    fused_count,
                    serendipity_stamps,
                ) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "正能量喜报卡已生成并在浏览器打开：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if ui.button("📂 打开小店部署目录（拖进免费托管即上线）").clicked() {
                let shop_dir = CreatorState::storage_dir().join("creator_shop");
                let _ = std::fs::create_dir_all(&shop_dir);
                open_path_in_os(&shop_dir.display().to_string());
                rt.set_ok("已打开 creator_shop 部署目录（内含 index.html 与 60 秒免费上线指南）！".into());
            }
            if ui.button("🌟 导出真实回音墙 (TESTIMONIAL_WALL.html)").clicked() {
                let base = CreatorState::storage_dir();
                match rt.state.export_testimonial_wall_html(&base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "真实买家回音墙已生成并在浏览器打开（门户将自动收录）：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
            if ui.button("🤝 导出合作价目单 (SERVICES_CARD.html)").clicked() {
                let base = CreatorState::storage_dir();
                match rt.state.export_services_card_html(&base) {
                    Ok(path) => {
                        open_path_in_os(&path.display().to_string());
                        rt.set_ok(format!(
                            "创作者合作与服务价目单已生成并在浏览器打开（门户将自动收录）：{}",
                            path.display()
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
        });

        if !rt.toast.is_empty() {
            ui.add_space(6.0);
            let (bg, fg) = if rt.toast_err {
                (CRIMSON_SOFT, CRIMSON)
            } else {
                (JADE_SOFT, JADE)
            };
            theme::pill(ui, &rt.toast, bg, fg);
        }
    });

    ui.add_space(10.0);

    // Row 1: Pack Builder (Left) + Real Income Logger & Positive Feedback Wall (Right)
    crate::responsive_two_cols!(ui, 760.0, |ui| {
        theme::xianxia_card(ui, JADE, |ui| {
            ui.label(
                RichText::new("🛠 打包可售数字作品包（生成可交付文件 + 卖点文案）")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                if !market.vault.is_empty() && ui.small_button("📚 从藏经阁载入").clicked()
                {
                    let v = &market.vault[0];
                    rt.title_input = format!("{} · 实战分享包", v.title);
                    rt.pitch_input = v.summary.clone();
                    rt.body_input = format!(
                        "### 核心沉淀\n{}\n\n### 参考索引\n{}",
                        v.summary, v.resource_ref
                    );
                    rt.set_ok(format!("已从藏经阁载入「{}」", v.title));
                }
                if !adventure_posts.is_empty() && ui.small_button("🗺 从历练攻略载入").clicked()
                {
                    let g = &adventure_posts[0];
                    rt.title_input = format!("{} · 完整游玩手札", g.title);
                    rt.format_input = ProductFormat::GuidePack;
                    rt.pitch_input = format!("{}｜真实踩点路线与避坑实操", g.location);
                    rt.body_input = format!(
                        "### 地点：{}\n\n#### 亮点推荐\n{}\n\n#### 避坑贴士\n{}",
                        g.location, g.highlights, g.pitfall_tips
                    );
                    rt.set_ok(format!("已从历练攻略茶馆载入「{}」", g.title));
                }
                for fmt in ProductFormat::all() {
                    ui.selectable_value(&mut rt.format_input, fmt, fmt.label());
                }
                if ui.small_button("✨ 一键填入实战模板").clicked() {
                    let fmt = rt.format_input;
                    rt.apply_starter_template(fmt);
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("作品名称：");
                let w = (ui.available_width() - 76.0).clamp(160.0, 460.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.title_input)
                        .hint_text("如：药食同源 7 日舒心茶饮手札 / 本地 AI 剪辑提效脚本包")
                        .desired_width(w),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("适合人群：");
                let w = (ui.available_width() - 76.0).clamp(160.0, 460.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.audience_input)
                        .desired_width(w),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("现实定价 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.price_rmb_input)
                        .speed(1.0)
                        .range(0.0..=9999.0)
                        .fixed_decimals(1),
                );
                ui.add_space(8.0);
                ui.label("坊市灵石价：");
                ui.add(egui::DragValue::new(&mut rt.price_stones_input).range(0..=5000));
            });
            ui.label(RichText::new("一句话卖点（用来发小红书/坊市摊位）：").size(11.5).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::singleline(&mut rt.pitch_input)
                    .hint_text("它能帮对方省什么时间、避什么坑或获得什么快乐？")
                    .desired_width(f32::INFINITY),
            );
            ui.label(RichText::new("买家将获得（交付清单）：").size(11.5).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::multiline(&mut rt.deliverables_input)
                    .desired_rows(2)
                    .desired_width(f32::INFINITY),
            );
            ui.label(RichText::new("核心正文 / 模板 / 攻略内容：").size(11.5).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::multiline(&mut rt.body_input)
                    .desired_rows(3)
                    .hint_text("写下干货步骤、食谱配方、代码用法或避坑清单...")
                    .desired_width(f32::INFINITY),
            );
            let mut submit_pack = false;
            ui.horizontal_wrapped(|ui| {
                ui.label("收款/联系说明：");
                let w = (ui.available_width() - 108.0).clamp(160.0, 460.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut rt.contact_input)
                        .hint_text("如：小报童链接 / 小红书私信 / 爱发电主页（回车生成）")
                        .desired_width(w),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    submit_pack = true;
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if theme::gold_button(ui, "📦 生成并导出 (MD + 文案 + 网页落地页)").clicked()
                    || submit_pack
                {
                    match rt.state.create_pack(
                        &rt.title_input,
                        rt.format_input,
                        &rt.audience_input,
                        rt.price_rmb_input,
                        rt.price_stones_input,
                        &rt.pitch_input,
                        &rt.deliverables_input,
                        &rt.body_input,
                        &rt.contact_input,
                    ) {
                        Ok(pack) => {
                            let base = CreatorState::storage_dir();
                            match rt.state.export_pack_to_dir(&pack.id, &base) {
                                Ok(dir) => {
                                    rt.inc_title_input = pack.title.clone();
                                    rt.title_input.clear();
                                    rt.pitch_input.clear();
                                    rt.body_input.clear();
                                    rt.set_ok(format!(
                                        "作品包「{}」已生成并导出 MD + 文案 + HTML落地页至 {}",
                                        pack.title,
                                        dir.display()
                                    ));
                                    out.celebrate = true;
                                }
                                Err(e) => rt.set_err(e),
                            }
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.button("🧠 唤本地AI润色卖点与定价").clicked() {
                    let t = if rt.title_input.trim().is_empty() {
                        "我的原创轻量数字作品包"
                    } else {
                        rt.title_input.trim()
                    };
                    out.ask_llm_prompt = Some(format!(
                        "请帮我把下面这个数字作品包打磨得更真诚吸引人（给出 3 条不油腻的小红书/朋友圈卖点标题、合理定价梯度建议，以及买家最关心的 3 个交付亮点）：\n作品：{}\n适合人群：{}\n当前卖点：{}\n交付清单：{}",
                        t, rt.audience_input, rt.pitch_input, rt.deliverables_input
                    ));
                    rt.set_ok("已唤醒本地大模型帮你润色卖点与定价...".into());
                }
            });
        });
    }, |ui| {
        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.label(
                RichText::new("💰 创作者真实收益与正能量回音壁")
                    .size(14.5)
                    .color(VIOLET)
                    .strong(),
            );
            ui.label(
                RichText::new(
                    "绝不伪造虚拟销量：你在现实平台或同好私域每成交一单，都可在此记一笔，顺便留住买家的夸赞与好心情。",
                )
                .size(11.5)
                .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("成交作品：");
                let w = (ui.available_width() - 76.0).clamp(160.0, 420.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_title_input)
                        .hint_text("如：7 日舒心茶饮手札")
                        .desired_width(w),
                );
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("渠道：");
                let cw = (ui.available_width() * 0.35).clamp(110.0, 200.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_channel_input)
                        .desired_width(cw),
                );
                ui.label("实收 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.inc_amount_input)
                        .speed(1.0)
                        .range(0.1..=99999.0)
                        .fixed_decimals(2),
                );
            });
            let mut submit_income = false;
            ui.horizontal_wrapped(|ui| {
                ui.label("买家好评/正能量：");
                let jw = (ui.available_width() - 124.0).clamp(160.0, 460.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut rt.inc_joy_input)
                        .hint_text("如：对方说照着做省了两小时，特别开心！（回车记录）")
                        .desired_width(jw),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    submit_income = true;
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                if ui.button("✨ 记一笔真实收益与好评").clicked() || submit_income {
                    match rt.state.record_income(
                        &rt.inc_title_input,
                        &rt.inc_channel_input,
                        rt.inc_amount_input,
                        &rt.inc_joy_input,
                    ) {
                        Ok(rec) => {
                            rt.inc_joy_input.clear();
                            rt.set_ok(format!(
                                "已记录「{}」真实实收 ¥{:.2}！继续稳步生财！",
                                rec.product_title, rec.amount_rmb
                            ));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
                if ui.small_button("📊 导出收益账本 (CSV/Excel)").clicked() {
                    let base = CreatorState::storage_dir();
                    match rt.state.export_income_csv(&base) {
                        Ok(path) => {
                            open_path_in_os(&path.display().to_string());
                            rt.set_ok(format!(
                                "已导出 UTF-8 Excel 兼容收益账本：{}",
                                path.display()
                            ));
                            out.celebrate = true;
                        }
                        Err(e) => rt.set_err(e),
                    }
                }
            });
            ui.add_space(8.0);
            if rt.state.income_records.is_empty() {
                ui.label(
                    RichText::new("尚未记录现实成交——先打包一个 9.9~29.9 元的小作品发给同好试试看吧！")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            } else {
                // Honest per-channel real revenue bar chart
                let breakdown = rt.state.channel_breakdown();
                let max_ch = breakdown
                    .first()
                    .map(|(_, v, _)| *v)
                    .unwrap_or(1.0)
                    .max(0.01);
                if !breakdown.is_empty() {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new("📊 真实收益渠道分布（一眼看出哪条路最顺手）")
                                .size(11.5)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        if ui.small_button("📋 复制收益复盘 (MD)").clicked() {
                            use std::fmt::Write as _;
                            let mut md = String::from("# 造物坊真实收益复盘\n\n## 渠道汇总\n");
                            for (ch, sum, cnt) in &breakdown {
                                let _ = writeln!(md, "- {}：¥{:.2}（{} 笔）", ch, sum, cnt);
                            }
                            md.push_str("\n## 最近入账记录\n");
                            for rec in rt.state.income_records.iter().take(5) {
                                let _ = writeln!(
                                    md,
                                    "- +¥{:.2} · **{}** [{}] — {}",
                                    rec.amount_rmb, rec.product_title, rec.channel, rec.joy_note
                                );
                            }
                            ui.ctx().copy_text(md);
                            rt.set_ok("已复制造物坊收益复盘为 Markdown".into());
                        }
                    });
                    let bar_w = (ui.available_width() * 0.45).clamp(110.0, 220.0);
                    for (ch, sum, cnt) in breakdown.iter().take(4) {
                        let frac = (*sum / max_ch).clamp(0.05, 1.0) as f32;
                        ui.horizontal_wrapped(|ui| {
                            ui.label(
                                RichText::new(format!("{} ({}笔)", ch, cnt))
                                    .size(11.0)
                                    .color(TEXT_PARCHMENT),
                            );
                            ui.add(
                                egui::ProgressBar::new(frac)
                                    .desired_width(bar_w)
                                    .fill(GOLD)
                                    .text(format!("¥{:.1}", sum)),
                            );
                        });
                    }
                    ui.add_space(6.0);
                }
                let mut copied_joy_toast: Option<String> = None;
                for rec in rt.state.income_records.iter().take(5) {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(6.0))
                        .inner_margin(egui::Margin::same(7.0))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                theme::pill(
                                    ui,
                                    &format!("+¥{:.2}", rec.amount_rmb),
                                    GOLD_SOFT,
                                    GOLD_BRIGHT,
                                );
                                ui.label(
                                    RichText::new(&rec.product_title)
                                        .size(12.5)
                                        .color(TEXT_MAIN)
                                        .strong(),
                                );
                                theme::pill(ui, &rec.channel, AZURE_SOFT, AZURE);
                                let joy = rec.joy_note.trim();
                                if !joy.is_empty() && ui.small_button("📋 复制好评").clicked() {
                                    ui.ctx().copy_text(format!(
                                        "「{}」——《{}》真实买家反馈（{}）",
                                        joy, rec.product_title, rec.channel
                                    ));
                                    copied_joy_toast = Some(format!(
                                        "已复制《{}》的买家好评文案，可直接用作晒单素材",
                                        rec.product_title
                                    ));
                                }
                            });
                            if !rec.joy_note.trim().is_empty() {
                                ui.label(
                                    RichText::new(format!("☀ {}", rec.joy_note))
                                        .size(11.5)
                                        .color(TEXT_PARCHMENT),
                                );
                            }
                        });
                    ui.add_space(4.0);
                }
                let total_income_cnt = rt.state.income_records.len();
                if total_income_cnt > 5 {
                    ui.label(
                        RichText::new(format!(
                            "当前展示最近 5 笔入账（累计共 {} 笔）",
                            total_income_cnt
                        ))
                        .size(11.0)
                        .color(TEXT_MUTED),
                    );
                }
                if let Some(msg) = copied_joy_toast {
                    rt.set_ok(msg);
                }
            }
        });
    });

    ui.add_space(10.0);

    // Row 2: My Packaged Digital Products List
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new(format!(
                    "📚 我的可售数字作品架（{} 件 · 支持一键重新导出 / 同步上架坊市）",
                    rt.state.packs.len()
                ))
                .size(14.5)
                .color(AZURE)
                .strong(),
            );
            if rt.state.packs.len() >= 2
                && ui.small_button("🎁 一键合成优惠合集包 (7.5折提客单价)").clicked()
            {
                match rt.state.create_bundle_pack(0.75) {
                    Ok(bundle) => {
                        let base = CreatorState::storage_dir();
                        let _ = rt.state.export_pack_to_dir(&bundle.id, &base);
                        rt.set_ok(format!(
                            "已合成并导出合集包「{}」（¥{:.1}）！快重新导出个人小店上架吧！",
                            bundle.title, bundle.price_rmb
                        ));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            }
        });
        ui.add_space(6.0);
        if rt.state.packs.is_empty() {
            ui.label(
                RichText::new("这里还空着——在上方填写或从 Ctrl+2 天机灵感炉一键送入你的第一个作品包吧。")
                    .size(12.0)
                    .color(TEXT_MUTED),
            );
        } else {
            let mut reexport_pack_id: Option<String> = None;
            let mut toast_ok_pending: Option<String> = None;
            let mut toast_err_pending: Option<String> = None;
            let total_packs = rt.state.packs.len();
            ui.horizontal_wrapped(|ui| {
                let sw = (ui.available_width() * 0.34).clamp(170.0, 300.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.pack_search_query)
                        .desired_width(sw)
                        .hint_text("🔍 搜作品标题 / 卖点 / 形态..."),
                );
                if !rt.pack_search_query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    rt.pack_search_query.clear();
                }
            });
            let pack_q = rt.pack_search_query.trim().to_lowercase();
            let matched_packs: Vec<_> = rt
                .state
                .packs
                .iter()
                .filter(|p| {
                    pack_q.is_empty()
                        || theme::contains_ignore_case(&p.title, &pack_q)
                        || theme::contains_ignore_case(&p.pitch, &pack_q)
                        || theme::contains_ignore_case(p.format.label(), &pack_q)
                })
                .collect();
            let matched_count = matched_packs.len();
            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!("显示 {} / {} 件作品", matched_count, total_packs),
                    AZURE_SOFT,
                    AZURE,
                );
                if matched_count > 0 && ui.small_button("📋 复制作品目录 (MD)").clicked() {
                    use std::fmt::Write as _;
                    let mut md = format!("# 可售数字作品目录（{} 件）\n\n", matched_count);
                    for p in &matched_packs {
                        let _ = writeln!(
                            md,
                            "- **{}** [{}] — ¥{:.1} / {} 灵石\n  - 卖点：{}",
                            p.title,
                            p.format.label(),
                            p.price_rmb,
                            p.price_stones,
                            p.pitch
                        );
                    }
                    ui.ctx().copy_text(md);
                    toast_ok_pending = Some(format!("已复制 {} 件作品目录为 Markdown", matched_count));
                }
            });
            ui.add_space(4.0);
            if matched_count == 0 {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("当前关键词下暂无匹配作品，可清空搜索词查看全部可售作品。")
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                    if !rt.pack_search_query.is_empty() && ui.small_button("🔄 重置筛选").clicked()
                    {
                        rt.pack_search_query.clear();
                    }
                });
            }
            for pack in matched_packs {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            theme::pill(ui, pack.format.label(), AZURE_SOFT, AZURE);
                            ui.label(
                                RichText::new(&pack.title)
                                    .size(14.0)
                                    .color(GOLD_BRIGHT)
                                    .strong(),
                            );
                            theme::pill(
                                ui,
                                &format!("¥{:.1} / {} 灵石", pack.price_rmb, pack.price_stones),
                                GOLD_SOFT,
                                GOLD,
                            );
                        });
                        ui.label(
                            RichText::new(format!("卖点：{}", pack.pitch))
                                .size(12.0)
                                .color(TEXT_MAIN),
                        );
                        if let Some(dir) = &pack.exported_dir {
                            ui.label(
                                RichText::new(format!("📁 已导出目录：{}", dir))
                                    .size(11.0)
                                    .color(JADE),
                            );
                        }
                        ui.add_space(4.0);
                        ui.horizontal_wrapped(|ui| {
                            if ui.small_button("📤 重新导出全套文件").clicked() {
                                reexport_pack_id = Some(pack.id.clone());
                            }
                            if let Some(dir) = &pack.exported_dir {
                                if ui.small_button("🌐 浏览器预览落地页").clicked() {
                                    let html_path = PathBuf::from(dir).join("LANDING_PAGE.html");
                                    if html_path.exists() {
                                        open_path_in_os(&html_path.display().to_string());
                                        toast_ok_pending = Some(
                                            "已在默认浏览器打开作品展示落地页，可直接截图发小红书或部署上线！".into(),
                                        );
                                    } else {
                                        toast_err_pending = Some(
                                            "尚未找到 LANDING_PAGE.html，请先点击「重新导出全套文件」。".into(),
                                        );
                                    }
                                }
                                if ui.small_button("📂 打开导出目录").clicked() {
                                    open_path_in_os(dir);
                                }
                            }
                            if ui.small_button("📋 复制小红书/朋友圈文案").clicked() {
                                let copy_text = build_social_post_copy(
                                    pack,
                                    &rt.state.shop_contact,
                                    &rt.state.shop_pay_url,
                                );
                                ui.ctx().copy_text(copy_text);
                                toast_ok_pending = Some(format!(
                                    "已复制「{}」的小红书/朋友圈发布文案到剪贴板！",
                                    pack.title
                                ));
                                out.celebrate = true;
                            }
                            if ui.small_button("📣 导出4平台宣发包 (LAUNCH_KIT.md)").clicked() {
                                let base = CreatorState::storage_dir();
                                match export_launch_kit_md(
                                    pack,
                                    &rt.state.shop_contact,
                                    &rt.state.shop_pay_url,
                                    &base,
                                ) {
                                    Ok(path) => {
                                        open_path_in_os(&path.display().to_string());
                                        toast_ok_pending = Some(format!(
                                            "4 平台发售宣发包（小红书/朋友圈/知乎B站/闲鱼爱发电）已生成：{}",
                                            path.display()
                                        ));
                                        out.celebrate = true;
                                    }
                                    Err(e) => toast_err_pending = Some(e),
                                }
                            }
                            if ui.small_button("🏮 收入藏经阁并准备上架坊市").clicked() {
                                let res_ref = pack
                                    .exported_dir
                                    .clone()
                                    .unwrap_or_else(|| format!("creator://{}", pack.id));
                                let sum = format!(
                                    "{}｜定价 ¥{:.1}｜包含：{}",
                                    pack.pitch,
                                    pack.price_rmb,
                                    pack.deliverables.replace('\n', " / ")
                                );
                                if market
                                    .add_vault_item(
                                        &pack.title,
                                        pack.format.asset_category(),
                                        &sum,
                                        &res_ref,
                                        "造物坊原创,可售作品",
                                        "造物坊出品",
                                    )
                                    .is_ok()
                                {
                                    toast_ok_pending = Some(format!(
                                        "已将「{}」收入藏经阁，可在「藏经阁」或「下山市集」直接上架！",
                                        pack.title
                                    ));
                                    out.celebrate = true;
                                }
                            }
                        });
                    });
                ui.add_space(6.0);
            }
            if let Some(pid) = reexport_pack_id {
                let base = CreatorState::storage_dir();
                match rt.state.export_pack_to_dir(&pid, &base) {
                    Ok(dir) => {
                        rt.set_ok(format!("已导出至 {}", dir.display()));
                        out.celebrate = true;
                    }
                    Err(e) => rt.set_err(e),
                }
            } else if let Some(ok_msg) = toast_ok_pending {
                rt.set_ok(ok_msg);
            } else if let Some(err_msg) = toast_err_pending {
                rt.set_err(err_msg);
            }
        }
    });

    out
}

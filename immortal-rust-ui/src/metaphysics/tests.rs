    use super::*;
    use crate::models::{DaoHeart, GrowthDimension, GrowthSummary, ImmortalProfile, SpiritRoot};

    fn sample_snapshot(nick: &str, root: &str, linggan: i64, yangqi: i64) -> ImmortalSnapshot {
        let mut snap = ImmortalSnapshot::default();
        snap.profile = Some(ImmortalProfile {
            nickname: nick.into(),
            spirit_root: SpiritRoot {
                primary: root.into(),
                label: root.into(),
                ..Default::default()
            },
            dao_heart: DaoHeart {
                vision: "做有趣又能给人灵感的本地创作工具".into(),
                interests: vec!["玄学".into(), "创作".into()],
                ..Default::default()
            },
            ..Default::default()
        });
        snap.growth_summary = Some(GrowthSummary {
            total_score: linggan + 25 + 18 + 20 + yangqi + 10,
            dimensions: vec![
                GrowthDimension { key: "linggan".into(), score: linggan, ..Default::default() },
                GrowthDimension { key: "lingli".into(), score: 25, ..Default::default() },
                GrowthDimension { key: "tipo".into(), score: 18, ..Default::default() },
                GrowthDimension { key: "liliang".into(), score: 20, ..Default::default() },
                GrowthDimension { key: "yangqi".into(), score: yangqi, ..Default::default() },
                GrowthDimension { key: "xinjing".into(), score: 10, ..Default::default() },
            ],
            ..Default::default()
        });
        snap
    }

    #[test]
    fn personal_metaphysics_reading_is_deterministic_and_responds_to_personal_state() {
        let snap_a = sample_snapshot("青云道友", "青木灵根", 90, 5);
        let mut insp = InspirationState::default();
        insp.add_spark("用周易讲清产品节奏", "创作").unwrap();
        let market = MarketState::default();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile {
            birth_signature: "1995-08-12 卯时".into(),
            focus_question: String::new(),
            readings_count: 0,
            ..Default::default()
        };

        let r1 = deduce_personal_reading_at(&snap_a, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        let r2 = deduce_personal_reading_at(&snap_a, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        // Zero randomness: identical personal inputs + timestamp => identical deduction
        assert_eq!(r1.iching.name, r2.iching.name);
        assert_eq!(r1.qimen.gate_name, r2.qimen.gate_name);
        assert_eq!(r1.east_west.ziwei_star, r2.east_west.ziwei_star);
        assert_eq!(r1.five_elements.dominant, WuXing::Wood);
        assert!(r1.personal_anchor.contains("周易"));

        // Changing personal profile & dominant dimension shifts Five Elements & Alchemy Pill
        let snap_b = sample_snapshot("玄冰道友", "玄水灵根", 5, 110);
        let r3 = deduce_personal_reading_at(&snap_b, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        assert_eq!(r3.five_elements.dominant, WuXing::Water);
        assert_ne!(r1.five_elements.dominant, r3.five_elements.dominant);
    }

    #[test]
    fn deduced_alchemy_pill_and_pet_oracle_note_align_with_personal_reading() {
        let snap = sample_snapshot("灵狐道友", "离火灵根", 20, 10);
        let mut insp = InspirationState::default();
        insp.add_spark("把枯燥科普写成武侠秘籍", "灵光").unwrap();
        let market = MarketState::default();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile::default();

        let reading = deduce_personal_reading_at(&snap, &insp, &market, &fun, &zen, &profile, 1_797_158_400);
        let pill = deduce_alchemy_pill(&reading, &["linggan".into(), "lingli".into()]);
        assert_eq!(pill.target_element, reading.five_elements.lacking);
        assert!(pill.grade.contains(reading.five_elements.lacking.name()));
        assert!(pill.inspiration_hook.contains("武侠秘籍"));

        let note = deduce_pet_oracle_note(PetSpecies::InkFox, "青墨", &reading);
        assert!(note.title.contains("青墨"));
        assert!(note.body.contains("武侠秘籍"));
        assert!(note.spark_text.contains("观象笺"));

        let tmp = std::env::temp_dir().join("muse_oracle_card_html_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let card_path = export_oracle_card_html(&reading, &tmp).unwrap();
        let raw = std::fs::read_to_string(&card_path).unwrap();
        assert!(raw.contains("og:title"));
        assert!(raw.contains("muse_portal_theme"));
        assert!(raw.contains("PORTAL.html"));
        assert!(raw.contains(reading.iching.name));
        assert!(raw.contains("武侠秘籍"));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn shichen_rhythm_oracle_history_patterns_and_synastry_work_deterministically() {
        let snap = sample_snapshot("青云道友", "青木灵根", 80, 10);
        let mut insp = InspirationState::default();
        insp.add_spark("用茶艺比喻写代码重构", "灵感").unwrap();
        let market = MarketState::default();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile::default();

        let reading = deduce_personal_reading_at(&snap, &insp, &market, &fun, &zen, &profile, 1_797_158_400);

        // 1. 12-Shichen rhythm
        let rhythm = build_daily_shichen_rhythm(&reading);
        assert_eq!(rhythm.len(), 12);
        assert_eq!(rhythm.iter().filter(|s| s.is_current).count(), 1);
        assert!(rhythm.iter().all(|s| (1..=5).contains(&s.synergy)));
        assert!(rhythm.iter().any(|s| s.synergy == 5));

        // 2. Oracle History pattern reverse-deduction
        let history = vec![
            OracleHistoryEntry {
                id: 1,
                day_ganzhi: "甲子日".into(),
                shichen_short: "午时".into(),
                hexagram_name: "水火既济".into(),
                gate_name: "景门".into(),
                lacking_element: "水".into(),
                anchor: "写故事".into(),
                resonated: true,
            },
            OracleHistoryEntry {
                id: 2,
                day_ganzhi: "乙丑日".into(),
                shichen_short: "午时".into(),
                hexagram_name: "水火既济".into(),
                gate_name: "景门".into(),
                lacking_element: "水".into(),
                anchor: "做视频".into(),
                resonated: true,
            },
            OracleHistoryEntry {
                id: 3,
                day_ganzhi: "丙寅日".into(),
                shichen_short: "子时".into(),
                hexagram_name: "地天泰".into(),
                gate_name: "休门".into(),
                lacking_element: "金".into(),
                anchor: "复盘".into(),
                resonated: false,
            },
        ];
        let insight = analyze_oracle_patterns(&history).unwrap();
        assert_eq!(insight.total_entries, 3);
        assert_eq!(insight.resonated_count, 2);
        assert_eq!(insight.top_gate, "景门");
        assert_eq!(insight.top_hexagram, "水火既济");
        assert_eq!(insight.top_shichen, "午时");

        // 3. Cross-domain Synastry fusion
        let syn = deduce_synastry_fusion("茶艺比喻", "Rust工具开发", &reading);
        assert!(syn.spark_title.contains("茶艺比喻"));
        assert!(syn.spark_title.contains("Rust工具开发"));
        assert!(!syn.collab_idea.is_empty());

        // 4. Five-elements ambient mapping & deterministic Vent-to-Spark flip
        assert_eq!(recommended_ambient(WuXing::Wood), crate::audio::AmbientScene::NightBreeze);
        assert_eq!(recommended_ambient(WuXing::Water), crate::audio::AmbientScene::MountainStream);
        assert_eq!(recommended_ambient(WuXing::Metal), crate::audio::AmbientScene::TempleDrone);
        let flip1 = deduce_vent_flip("今天完全不想开工", &reading);
        let flip2 = deduce_vent_flip("今天完全不想开工", &reading);
        assert_eq!(flip1.turned_spark, flip2.turned_spark);
        assert!(flip1.turned_spark.contains("今天完全不想开工"));
        assert!(flip1.hexagram_flip.contains("爻动"));

        // 5. Destined Serendipity + ORACLE_JOURNAL.html + SYNASTRY_CARD.html exports
        let ser1 = deduce_destined_serendipity(&reading, &insp, &market, 0);
        let ser2 = deduce_destined_serendipity(&reading, &insp, &market, 0);
        assert_eq!(ser1.title, ser2.title);
        assert!(ser1.title.contains("命盘定向撞灵感"));

        let mut prof_with_hist = MetaphysicsProfile {
            birth_signature: "SECRET-BIRTH-1999".into(),
            history,
            ..Default::default()
        };
        prof_with_hist.readings_count = 3;
        let tmp = std::env::temp_dir().join("muse_oracle_journal_synastry_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let j_path = export_oracle_journal_html(&prof_with_hist, &reading, &tmp).expect("journal html");
        let j_html = std::fs::read_to_string(&j_path).unwrap();
        assert!(j_html.contains("万道玄学历谱手账"));
        assert!(j_html.contains("水火既济"));
        assert!(!j_html.contains("SECRET-BIRTH-1999"));

        let s_path = export_synastry_card_html(&syn, &reading, &tmp).expect("synastry html");
        let s_html = std::fs::read_to_string(&s_path).unwrap();
        assert!(s_html.contains("茶艺比喻"));
        assert!(s_html.contains("copySynastryInvite"));
        assert!(s_html.contains("downloadSynastryPng"));

        let card_path = export_oracle_card_html(&reading, &tmp).expect("oracle card html");
        let card_html = std::fs::read_to_string(&card_path).unwrap();
        assert!(card_html.contains("downloadOraclePng"));
        assert!(card_html.contains("copyPlatformText"));

        let pet_st = crate::pet::PetState::default();
        let rev_path = export_season_review_html(
            &snap,
            &insp,
            &fun,
            &pet_st,
            &zen,
            &prof_with_hist,
            &reading,
            &tmp,
        )
        .expect("season review html");
        let rev_html = std::fs::read_to_string(&rev_path).unwrap();
        assert!(rev_html.contains("本季山海灵感回顾"));
        assert!(!rev_html.contains("SECRET-BIRTH-1999"));

        let starters = build_three_tier_starters(&reading);
        assert_eq!(starters.len(), 3);
        assert!(starters[0].tier_badge.contains("1 分钟"));
        assert!(starters[2].title.contains(&reading.personal_anchor));

        // 6. Multi-platform social copies + Pet oracle nudge + Seasonal WuXing tea
        let copies = build_oracle_social_copies(&reading);
        assert!(copies.wechat.contains(&reading.personal_anchor));
        assert!(copies.xiaohongshu.contains("#万道灵感签"));
        assert!(copies.jike.contains(&reading.ganzhi.day_ganzhi));

        let pet_nudge = deduce_pet_oracle_nudge(PetSpecies::AzureCrane, "青团", &reading);
        assert!(pet_nudge.whisper.contains("青团"));
        assert_eq!(pet_nudge.micro_posts.len(), 3);

        let tea = deduce_seasonal_wuxing_tea(&reading);
        assert!(tea.name.contains(reading.ganzhi.solar_term_name));
        assert!(!tea.ingredients.is_empty());
        assert!(tea.story_note.contains(&reading.personal_anchor));

        // 7. Spark WuXing classifier, cross-element puzzle, and Outing Oracle
        assert_eq!(classify_spark_wuxing("写一段小红书吐槽文案", "随手"), WuXing::Fire);
        assert_eq!(classify_spark_wuxing("用 Rust 做个极简效率工具", "开发"), WuXing::Metal);
        let mut insp_puzzle = InspirationState::default();
        insp_puzzle.add_spark("写一段小红书吐槽文案", "表达").unwrap();
        insp_puzzle.add_spark("用 Rust 做个极简效率工具", "工具").unwrap();
        let (pa, pb, psum) = deduce_wuxing_spark_puzzle(&insp_puzzle.sparks, &reading, 0).unwrap();
        assert_ne!(pa, pb);
        assert!(psum.contains("跨五行拼图"));

        let outing = deduce_outing_oracle(&reading);
        assert!(!outing.direction.is_empty());
        assert!(outing.spot_vibe.contains("推荐去处"));

        // 8. Launch windows + Companion synastry snippet + WuXing pentatonic chord WAV
        let wins = deduce_launch_windows(&reading);
        assert_eq!(wins.len(), 2);
        assert!(wins[0].hook_opener.contains(&reading.personal_anchor));
        let (rel_badge, collab) = deduce_companion_match_snippet("青云道友", "水木灵根", &snap);
        assert!(rel_badge.contains("☯"));
        assert!(!collab.is_empty());
        let w0 = crate::audio::build_wuxing_chord_wav(0);
        let w4 = crate::audio::build_wuxing_chord_wav(4);
        assert_eq!(&w0[0..4], b"RIFF");
        assert_ne!(w0, w4);
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn iteration_17_to_20_vault_breath_palette_theater_and_mentor_helpers_work() {
        let snap = ImmortalSnapshot::default();
        let mut insp = InspirationState::default();
        insp.add_spark("用 Rust 做个治愈小工具", "工具").unwrap();
        insp.add_spark("分享 3 个顺手的小红书封面技巧", "表达").unwrap();
        let mut market = MarketState::default();
        market
            .add_vault_item(
                "《万道效率手札》",
                crate::market::AssetCategory::Code,
                "工具效率与复盘归档",
                "https://example.com/vault",
                "工具 效率",
                "自创",
            )
            .unwrap();
        let fun = FunState::default();
        let zen = ZenFusionState::default();
        let profile = MetaphysicsProfile {
            focus_question: "做个轻量桌面工具".into(),
            ..Default::default()
        };
        let reading = deduce_personal_reading(&snap, &insp, &market, &fun, &zen, &profile);

        // Vault oracle pick
        let pick = deduce_vault_oracle_pick(&reading, &market).expect("vault pick");
        assert_eq!(pick.item_title, "《万道效率手札》");
        assert!(pick.rewrite_spark.contains("应卦旧藏"));

        // Breath ritual
        let ritual = deduce_breath_ritual(&reading, 20);
        assert!(ritual.element_idx < 5);
        assert!(ritual.closing_stamp.contains("20 分钟"));

        // Feed JSON + Embed + Digest MD + Palette Card HTML
        let tmp = std::env::temp_dir().join("muse_iter17_20_helpers_test");
        let _ = std::fs::remove_dir_all(&tmp);
        let feed_path = export_oracle_feed_json(&reading, &tmp).expect("oracle_feed.json");
        let feed_txt = std::fs::read_to_string(&feed_path).unwrap();
        assert!(feed_txt.contains("muse-oracle-feed-v1"));
        assert!(!feed_txt.contains("SECRET"));

        let embed = build_oracle_embed_snippet(&reading);
        assert!(embed.contains("Muse 今日一签"));

        let (digest_path, digest_md) =
            export_wuxing_spark_digest_md(&insp, &reading, &tmp).expect("SPARK_DIGEST.md");
        assert!(digest_path.is_file());
        assert!(digest_md.contains("五行灵感微刊"));

        let pal = deduce_oracle_color_palette(&reading);
        assert!(pal.css_vars.contains("--muse-primary"));
        let pal_path = export_oracle_palette_card_html(&reading, &tmp).expect("PALETTE_CARD.html");
        let pal_html = std::fs::read_to_string(&pal_path).unwrap();
        assert!(pal_html.contains("downloadPalettePng"));

        // Daily 3 easy wins + Pet mini-theater + Mentor prompts + 3-min drink
        let wins = deduce_daily_three_easy_wins(&reading, market.vault.len(), insp.sparks.len());
        assert_eq!(wins.len(), 3);
        let theater = deduce_pet_mini_theater(PetSpecies::InkFox, "墨团", &reading);
        assert!(theater.scene_line.contains("墨团"));
        let prompts = deduce_mentor_oracle_prompts(&reading, &insp);
        assert_eq!(prompts.len(), 3);
        assert!(prompts[0].1.contains(&reading.personal_anchor));
        let drink = deduce_three_min_wuxing_drink(&reading);
        assert!(!drink.drink_name.is_empty());
        assert!(drink.mood_tip.contains(drink.drink_name));

        // Fellowship icebreaker + Monthly highlight MD
        let ice = deduce_fellowship_icebreaker(&reading);
        assert!(ice.copy_card.contains("同修今日破冰签"));
        let (mh_path, mh_md) =
            export_monthly_highlight_md(&profile, &reading, &insp, &market, &zen, &tmp)
                .expect("MONTHLY_HIGHLIGHT.md");
        assert!(mh_path.is_file());
        assert!(mh_md.contains("月度山海高光一页纸"));

        // Walk card HTML + Creator bonus hint
        let walk_path = export_walk_card_html(&reading, &tmp).expect("WALK_CARD.html");
        let walk_html = std::fs::read_to_string(&walk_path).unwrap();
        assert!(walk_html.contains("downloadWalkPng"));
        let bonus = deduce_creator_bonus_hint(&reading);
        assert!(bonus.buyer_note.contains(&reading.personal_anchor));

        // Bio signatures + Postcard share copy
        let bios = deduce_bio_signatures(&reading);
        assert_eq!(bios.len(), 3);
        assert!(bios[0].1.contains(&reading.personal_anchor));
        let share = format_postcard_share_copy("山海归来测试明信片", &reading);
        assert!(share.contains("山海采风明信片"));
        assert!(share.contains("山海归来测试明信片"));

        // Sect morning bell + Goal micro step + 16:9 Desk wallpaper card
        let bell = deduce_sect_morning_bell("青云小宗", "不卷不内耗", &reading);
        assert!(bell.bell_line.contains("青云小宗"));
        assert!(bell.recruit_post.contains("不卷不内耗"));
        let step = deduce_goal_micro_step("上线个人小工具", &reading);
        assert!(step.headline.contains("上线个人小工具"));
        let desk_path = export_desk_card_html(&reading, &tmp).expect("DESK_CARD.html");
        let desk_html = std::fs::read_to_string(&desk_path).unwrap();
        assert!(desk_html.contains("downloadDeskPng"));

        let _ = std::fs::remove_dir_all(&tmp);
    }

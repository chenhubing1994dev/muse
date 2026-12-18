use super::*;

#[test]
fn epoch_month_and_solar_term_resolve_validly() {
    // 2026-12-13 UTC -> December (12)
    assert_eq!(current_month_from_epoch(1_797_158_400), 12);
    // 2026-01-15 UTC -> January (1)
    assert_eq!(current_month_from_epoch(1_768_435_200), 1);
    let term = current_solar_term();
    assert!(!term.name.is_empty());
    assert!(!term.food_tip.is_empty());
    assert!(!term.creator_trend.is_empty());
}

#[test]
fn skill_tree_unlocks_honestly_from_real_activity() {
    let mut insp = InspirationState::default();
    let mut creator = CreatorState::default();
    let fun = FunState::default();
    let adv = AdventureState::default();
    let fel = FellowshipState::default();
    let zen = ZenFusionState::default();

    let before = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
    assert_eq!(before.iter().filter(|n| n.unlocked).count(), 0);

    let _ = insp.add_spark("测试灵光", "测试");
    let _ = creator.record_income("测试小包", "小红书", 19.9, "太棒了");
    let after = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
    assert_eq!(after.iter().filter(|n| n.unlocked).count(), 2);
    assert!(after.iter().any(|n| n.name == "灵光捕手" && n.unlocked));
    assert!(after.iter().any(|n| n.name == "破冰掌柜" && n.unlocked));
}

#[test]
fn weekly_ritual_adapts_honestly_and_exports_scroll_html() {
    let mut insp = InspirationState::default();
    let creator = CreatorState::default();
    let fun = FunState::default();
    let adv = AdventureState::default();
    let fel = FellowshipState::default();
    let zen = ZenFusionState::default();
    let term = current_solar_term();

    // Fresh user falls back to current solar term monetization trend
    let fresh_plan = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &zen, term);
    assert!(fresh_plan.next_project_title.contains(term.name));

    // User with a fused idea gets a concrete packaging recommendation
    let _ = insp.add_spark("周末手冲咖啡路线", "生活");
    let _ = insp.add_spark("极简手账排版", "效率");
    let _ = insp.fuse_idea("周末手冲咖啡路线", "极简手账排版");
    let active_plan = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &zen, term);
    assert!(active_plan.next_project_title.contains("打包成 19.9 元轻量作品包"));

    let tmp = std::env::temp_dir().join("muse_weekly_scroll_test");
    let scroll = export_weekly_dao_scroll_html(&active_plan, term, 2, 9, &tmp)
        .expect("scroll exported");
    let html = std::fs::read_to_string(&scroll).unwrap();
    assert!(html.contains("天机周报"));
    assert!(html.contains(&active_plan.next_project_title));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn value_loop_and_daily_spark_prompts_work() {
    assert!(!daily_spark_prompt(0).is_empty());
    assert_ne!(daily_spark_prompt(0), daily_spark_prompt(1));

    let mut insp = InspirationState::default();
    let mut creator = CreatorState::default();
    let s0 = evaluate_value_loop(&insp, &creator, false);
    assert_eq!(s0.len(), 5);
    assert_eq!(s0.iter().filter(|s| s.done).count(), 0);

    let _ = insp.add_spark("记一条", "灵感");
    let _ = insp.fuse_idea("灵感A", "灵感B");
    let _ = creator.record_income("小作品", "私域", 19.9, "开心");
    let s1 = evaluate_value_loop(&insp, &creator, true);
    assert_eq!(s1.iter().filter(|s| s.done).count(), 4);
}

#[test]
fn universe_portal_links_existing_pages_and_hides_private_rmb() {
    let mut creator = CreatorState::default();
    creator.shop_name = "青云山海门户".into();
    creator.record_income("私密收益测试", "私域", 888.88, "棒").unwrap();
    let tmp = std::env::temp_dir().join("muse_portal_test");
    let _ = std::fs::remove_dir_all(&tmp);
    let shop_dir = tmp.join("creator_shop");
    std::fs::create_dir_all(&shop_dir).unwrap();
    std::fs::write(shop_dir.join("index.html"), "<html>shop</html>").unwrap();
    std::fs::write(shop_dir.join("FELLOWSHIP_CARD.html"), "<html>fellow</html>").unwrap();
    std::fs::write(shop_dir.join("ADVENTURE_demo.html"), "<html>adv</html>").unwrap();
    std::fs::write(shop_dir.join("RECIPE_CARD.html"), "<html>recipe</html>").unwrap();
    std::fs::write(shop_dir.join("PET_CARD.html"), "<html>pet</html>").unwrap();
    std::fs::write(shop_dir.join("INSPIRATION_GALLERY.html"), "<html>gallery</html>").unwrap();

    let term = current_solar_term();
    let portal = export_universe_portal_html(&creator, term, 5, 9, &tmp)
        .expect("portal exported");
    let html = std::fs::read_to_string(&portal).unwrap();
    assert!(html.contains("青云山海门户"));
    assert!(html.contains("index.html"));
    assert!(html.contains("FELLOWSHIP_CARD.html"));
    assert!(html.contains("ADVENTURE_demo.html"));
    assert!(html.contains("RECIPE_CARD.html"));
    assert!(html.contains("药食同源食疗茶饮卡"));
    assert!(html.contains("PET_CARD.html"));
    assert!(html.contains("我的伴生灵宠图鉴名片"));
    assert!(html.contains("INSPIRATION_GALLERY.html"));
    assert!(html.contains("灵感与创意精选画廊"));
    assert!(!html.contains("888.88"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn weekly_ritual_includes_real_flow_sprints() {
    let insp = InspirationState::default();
    let creator = CreatorState::default();
    let fun = FunState::default();
    let adv = AdventureState::default();
    let fel = FellowshipState::default();
    let term = current_solar_term();

    let empty_zen = ZenFusionState::default();
    let plan0 = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &empty_zen, term);
    assert!(!plan0.positive_highlights.iter().any(|h| h.contains("心流创作冲刺")));

    let mut active_zen = ZenFusionState::default();
    active_zen.record_flow_sprint(20);
    let plan1 = build_weekly_ritual(&insp, &creator, &fun, &adv, &fel, &active_zen, term);
    assert!(plan1
        .positive_highlights
        .iter()
        .any(|h| h.contains("心流创作冲刺") && h.contains("20 分钟")));
}

#[test]
fn publish_full_universe_suite_generates_complete_interlinked_site() {
    let snap = crate::models::ImmortalSnapshot::default();
    let mut insp = InspirationState::default();
    insp.add_spark("做个治愈小工具", "产品").unwrap();
    let mut creator = CreatorState::default();
    creator.shop_name = "万道星辰铺".into();
    creator.record_income("测试作品", "小红书", 39.9, "太好用了！").unwrap();
    let mut fun = FunState::default();
    fun.record_pill("桂花莲子清心羹", "玄品 · 养神甜汤", "晚间温热一小碗，甜润舒缓。");
    let mut adv = AdventureState::default();
    adv.publish_post(
        "西湖慢走",
        crate::adventure::GuideCategory::Travel,
        "杭州",
        "清晨很美",
        "早起",
        5,
        "青云",
    )
    .unwrap();
    let fel = FellowshipState::default();
    let zen = ZenFusionState::default();
    let pet = crate::pet::PetState::default();
    let mut market = crate::market::MarketState::default();
    market
        .add_vault_item(
            "《万道效率手札》",
            crate::market::AssetCategory::Code,
            "公开笔记归档",
            "https://example.com/notes",
            "效率",
            "自创",
        )
        .unwrap();

    let tmp = std::env::temp_dir().join("muse_full_suite_test");
    let _ = std::fs::remove_dir_all(&tmp);
    let rep = publish_full_universe_suite(
        &snap, &insp, &creator, &fun, &adv, &fel, &zen, &pet, &market, &tmp,
    )
        .expect("full suite published");

    let shop_dir = tmp.join("creator_shop");
    assert!(rep.portal_path.exists());
    assert!(shop_dir.join("index.html").exists());
    assert!(shop_dir.join("SHOP_HOME.html").exists());
    assert!(shop_dir.join("DEPLOY_GUIDE.txt").exists());
    assert!(shop_dir.join("JOY_REPORT.html").exists());
    assert!(shop_dir.join("WEEKLY_DAO_SCROLL.html").exists());
    assert!(shop_dir.join("FELLOWSHIP_CARD.html").exists());
    assert!(shop_dir.join("INSPIRATION_BOOK.md").exists());
    assert!(shop_dir.join("INSPIRATION_GALLERY.html").exists());
    assert!(shop_dir.join("CREATOR_INCOME_LEDGER.csv").exists());
    assert!(shop_dir.join("RECIPE_CARD.html").exists());
    assert!(shop_dir.join("PET_CARD.html").exists());
    assert!(shop_dir.join("VAULT_INDEX.html").exists());
    assert!(shop_dir.join("TESTIMONIAL_WALL.html").exists());
    assert!(shop_dir.join("SERVICES_CARD.html").exists());
    assert!(shop_dir.join("SKILL_TREE.html").exists());
    assert!(shop_dir.join("ABOUT.html").exists());
    assert!(shop_dir.join("SECT_CARD.html").exists());
    assert!(shop_dir.join("SEARCH_INDEX.json").exists());
    assert!(shop_dir.join("feed.xml").exists());
    assert!(shop_dir.join("SITE_MANIFEST.json").exists());
    assert!(shop_dir.join("PORTAL_README.md").exists());
    assert!(shop_dir.join("404.html").exists());
    assert!(shop_dir.join("robots.txt").exists());
    assert!(shop_dir.join("sitemap.xml").exists());
    assert!(rep.generated_files.len() >= 24);

    let search_idx_raw = std::fs::read_to_string(shop_dir.join("SEARCH_INDEX.json")).unwrap();
    assert!(search_idx_raw.contains("做个治愈小工具"));
    assert!(search_idx_raw.contains("《万道效率手札》"));
    assert!(search_idx_raw.contains("VAULT_INDEX.html"));
    assert!(!search_idx_raw.contains("39.90"));

    let sitemap_raw = std::fs::read_to_string(shop_dir.join("sitemap.xml")).unwrap();
    assert!(sitemap_raw.contains("PORTAL.html"));
    assert!(sitemap_raw.contains("index.html"));
    assert!(sitemap_raw.contains("ORACLE_CARD.html"));
    assert!(sitemap_raw.contains("ORACLE_JOURNAL.html"));
    assert!(sitemap_raw.contains("SEASON_REVIEW.html"));
    assert!(sitemap_raw.contains("VAULT_INDEX.html"));
    assert!(sitemap_raw.contains("SERVICES_CARD.html"));
    assert!(sitemap_raw.contains("SKILL_TREE.html"));
    assert!(sitemap_raw.contains("ABOUT.html"));
    assert!(sitemap_raw.contains("SECT_CARD.html"));
    assert!(!sitemap_raw.contains("404.html"));
    let robots_raw = std::fs::read_to_string(shop_dir.join("robots.txt")).unwrap();
    assert!(robots_raw.contains("Sitemap: ./sitemap.xml"));

    let feed_raw = std::fs::read_to_string(shop_dir.join("feed.xml")).unwrap();
    assert!(feed_raw.contains("<rss version=\"2.0\">"));
    assert!(feed_raw.contains("PORTAL.html"));
    assert!(feed_raw.contains("SKILL_TREE.html"));
    assert!(feed_raw.contains("ABOUT.html"));
    assert!(feed_raw.contains("SECT_CARD.html"));
    assert!(feed_raw.contains("SERVICES_CARD.html"));
    assert!(!feed_raw.contains("404.html"));
    assert!(!feed_raw.contains("39.90"));

    let skill_html = std::fs::read_to_string(shop_dir.join("SKILL_TREE.html")).unwrap();
    assert!(skill_html.contains("万道现实技能树"));
    assert!(skill_html.contains("灵光捕手"));
    assert!(skill_html.contains("独立造物主"));
    assert!(skill_html.contains("toggleSkillTheme"));
    assert!(skill_html.contains("og:title"));
    assert!(!skill_html.contains("39.90"));

    let about_html = std::fs::read_to_string(shop_dir.join("ABOUT.html")).unwrap();
    assert!(about_html.contains("关于我"));
    assert!(about_html.contains("og:title"));
    assert!(about_html.contains("twitter:card"));
    assert!(about_html.contains("data:image/svg+xml"));
    assert!(about_html.contains("copyAboutIntro"));
    assert!(!about_html.contains("39.90"));

    let portal_search_check = std::fs::read_to_string(&rep.portal_path).unwrap();
    assert!(portal_search_check.contains("portal-search"));
    assert!(portal_search_check.contains("filterPortalCards"));
    assert!(portal_search_check.contains("setPortalCategory"));
    assert!(portal_search_check.contains("data-cat=\"creator\""));
    assert!(portal_search_check.contains("togglePortalTheme"));
    assert!(portal_search_check.contains("strollRandomPage"));
    assert!(portal_search_check.contains("og:title"));
    assert!(portal_search_check.contains("data:image/svg+xml"));
    assert!(portal_search_check.contains("VAULT_INDEX.html"));
    assert!(portal_search_check.contains("SKILL_TREE.html"));
    assert!(portal_search_check.contains("ABOUT.html"));
    assert!(portal_search_check.contains("SECT_CARD.html"));
    assert!(portal_search_check.contains("ORACLE_CARD.html"));
    assert!(portal_search_check.contains("ORACLE_JOURNAL.html"));
    assert!(portal_search_check.contains("SEASON_REVIEW.html"));
    assert!(portal_search_check.contains("portal-deep-index"));
    assert!(portal_search_check.contains("《万道效率手札》"));
    assert!(portal_search_check.contains("feed.xml"));

    let wall_raw = std::fs::read_to_string(shop_dir.join("TESTIMONIAL_WALL.html")).unwrap();
    assert!(wall_raw.contains("太好用了！"));
    assert!(!wall_raw.contains("39.90"));

    let manifest_raw = std::fs::read_to_string(shop_dir.join("SITE_MANIFEST.json")).unwrap();
    assert!(manifest_raw.contains("万道星辰铺"));
    assert!(!manifest_raw.contains("39.90"));

    let readme_raw = std::fs::read_to_string(shop_dir.join("PORTAL_README.md")).unwrap();
    assert!(readme_raw.contains("Cloudflare Pages"));
    assert!(readme_raw.contains("PORTAL.html"));

    let portal_html = std::fs::read_to_string(&rep.portal_path).unwrap();
    assert!(portal_html.contains("万道星辰铺"));
    assert!(portal_html.contains("index.html"));
    assert!(portal_html.contains("WEEKLY_DAO_SCROLL.html"));
    assert!(portal_html.contains("FELLOWSHIP_CARD.html"));
    assert!(portal_html.contains("RECIPE_CARD.html"));
    assert!(portal_html.contains("PET_CARD.html"));
    assert!(portal_html.contains("INSPIRATION_GALLERY.html"));
    assert!(!portal_html.contains("39.90"));
    assert!(rep.audit.html_pages_checked >= 12);
    assert!(rep.audit.broken_links.is_empty(), "broken: {:?}", rep.audit.broken_links);
    assert!(rep.audit.privacy_clean, "leaked: {:?}", rep.audit.leaked_files);
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn export_skill_tree_html_writes_branches_progress_and_hides_rmb() {
    let mut insp = InspirationState::default();
    insp.add_spark("把经验沉淀为静态个人站", "造物").unwrap();
    let mut creator = CreatorState {
        shop_name: "星辰万道馆".into(),
        ..Default::default()
    };
    creator
        .record_income("测试包", "小红书", 88.88, "很实用")
        .unwrap();
    let fun = FunState::default();
    let adv = AdventureState::default();
    let fel = FellowshipState::default();
    let zen = ZenFusionState::default();

    let nodes = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
    let term = current_solar_term();
    let tmp = std::env::temp_dir().join("muse_skill_tree_html_test");
    let _ = std::fs::remove_dir_all(&tmp);
    let path = export_skill_tree_html(&creator, &nodes, term, &tmp).unwrap();
    let raw = std::fs::read_to_string(&path).unwrap();
    assert!(raw.contains("星辰万道馆"));
    assert!(raw.contains("💎 造物生财脉"));
    assert!(raw.contains("🌿 药食身心脉"));
    assert!(raw.contains("🌌 山海探索脉"));
    assert!(raw.contains("已点亮"));
    assert!(raw.contains("PORTAL.html"));
    assert!(!raw.contains("88.88"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn export_about_page_html_writes_now_stats_og_meta_and_hides_rmb() {
    let mut insp = InspirationState::default();
    insp.add_spark("记录一段真诚的成长手札", "生活").unwrap();
    let mut creator = CreatorState {
        shop_name: "青云山房".into(),
        shop_bio: "专注效率工具与治愈手札的独立创作者".into(),
        shop_contact: "微信号 qingyun_dao".into(),
        ..Default::default()
    };
    creator
        .record_income("手札", "小红书", 123.45, "非常棒")
        .unwrap();
    let fun = FunState::default();
    let adv = AdventureState::default();
    let fel = FellowshipState::default();
    let zen = ZenFusionState::default();
    let nodes = evaluate_skill_tree(&insp, &creator, &fun, &adv, &fel, &zen);
    let term = current_solar_term();

    let tmp = std::env::temp_dir().join("muse_about_page_html_test");
    let _ = std::fs::remove_dir_all(&tmp);
    let path = export_about_page_html(&creator, &insp, &adv, &fel, &zen, &nodes, term, &tmp)
        .unwrap();
    let raw = std::fs::read_to_string(&path).unwrap();
    assert!(raw.contains("青云山房"));
    assert!(raw.contains("专注效率工具与治愈手札的独立创作者"));
    assert!(raw.contains("og:title"));
    assert!(raw.contains("twitter:card"));
    assert!(raw.contains("data:image/svg+xml"));
    assert!(raw.contains("灵光捕手"));
    assert!(raw.contains("PORTAL.html"));
    assert!(!raw.contains("123.45"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn export_sect_card_html_renders_custom_sects_invite_copy_and_hides_rmb() {
    let mut snap = crate::models::ImmortalSnapshot::default();
    snap.custom_sects.push(crate::models::CustomSect {
        sect_id: "sect_secret_id".into(),
        name: "青云炼丹阁".into(),
        dao_path: "yangsheng_dao".into(),
        dimension: "yangqi".into(),
        creed: "采本草精华，稳守作息与心神。".into(),
        challenge_title: "7 日温润早睡挑战".into(),
        invite_code: "QY-DAN-2026".into(),
        created_at: "2026-12-13".into(),
        disciples: vec![crate::models::SectDisciple {
            disciple_id: "d1".into(),
            sect_id: "sect_secret_id".into(),
            disciple_name: "青囊护法".into(),
            disciple_kind: "ai_avatar".into(),
            role_title: "护法长老".into(),
            bound_agent_id: "".into(),
            note: "".into(),
            joined_at: "2026-12-13".into(),
        }],
    });
    let mut creator = CreatorState {
        shop_name: "青云山房".into(),
        shop_contact: "微信号 qingyun_dao".into(),
        ..Default::default()
    };
    creator
        .record_income("秘传笔记", "私域", 666.66, "超赞")
        .unwrap();
    let term = current_solar_term();
    let tmp = std::env::temp_dir().join("muse_sect_card_html_test");
    let _ = std::fs::remove_dir_all(&tmp);
    let path = export_sect_card_html(&snap, &creator, term, &tmp).unwrap();
    let raw = std::fs::read_to_string(&path).unwrap();
    assert!(raw.contains("青云炼丹阁"));
    assert!(raw.contains("QY-DAN-2026"));
    assert!(raw.contains("青囊护法"));
    assert!(raw.contains("护法长老"));
    assert!(raw.contains("copySectPitch"));
    assert!(raw.contains("og:title"));
    assert!(raw.contains("PORTAL.html"));
    assert!(!raw.contains("666.66"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn cached_cosmos_view_reuses_arc_when_unchanged() {
    let mut insp = InspirationState::default();
    let creator = CreatorState::default();
    let fun = FunState::default();
    let adv = AdventureState::default();
    let fel = FellowshipState::default();
    let zen = ZenFusionState::default();
    let term = current_solar_term();

    let (n1, _, w1) = cached_cosmos_view(&insp, &creator, &fun, &adv, &fel, &zen, term);
    let (n2, _, w2) = cached_cosmos_view(&insp, &creator, &fun, &adv, &fel, &zen, term);
    assert!(std::sync::Arc::ptr_eq(&n1, &n2));
    assert!(std::sync::Arc::ptr_eq(&w1, &w2));

    let _ = insp.add_spark("测试缓存失效灵光", "缓存验证");
    let (n3, _, w3) = cached_cosmos_view(&insp, &creator, &fun, &adv, &fel, &zen, term);
    assert!(!std::sync::Arc::ptr_eq(&n1, &n3));
    assert!(!std::sync::Arc::ptr_eq(&w1, &w3));
}

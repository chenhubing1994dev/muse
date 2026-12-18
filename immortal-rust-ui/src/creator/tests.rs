use super::*;

#[test]
fn create_and_export_pack_writes_deliverable_and_sales_copy() {
    let mut st = CreatorState::default();
    let pack = st
        .create_pack(
            "药食同源舒心茶饮手札",
            ProductFormat::StoryZine,
            "加班后想喝口热饮放松的上班族",
            19.9,
            30,
            "7 款不苦口的中式养生甜饮，5 分钟就能泡好",
            "1. 7 日配方卡\n2. 食材选购清单",
            "陈皮配红枣温水冲泡，解腻安神。",
            "私信小红书 @青云食客 获取",
        )
        .expect("pack created");
    let tmp = std::env::temp_dir().join(format!("muse_creator_test_{}", now_epoch()));
    let dir = st
        .export_pack_to_dir(&pack.id, &tmp)
        .expect("pack exported");
    assert!(dir.join("DELIVERABLE.md").exists());
    assert!(dir.join("SALES_COPY.md").exists());
    assert!(dir.join("LANDING_PAGE.html").exists());
    assert!(dir.join("pack_manifest.json").exists());
    let sales = std::fs::read_to_string(dir.join("SALES_COPY.md")).unwrap();
    assert!(sales.contains("药食同源舒心茶饮手札"));
    assert!(sales.contains("¥19.90"));
    let html = std::fs::read_to_string(dir.join("LANDING_PAGE.html")).unwrap();
    assert!(html.contains("药食同源舒心茶饮手札"));
    assert!(html.contains("copyShare()"));
    assert!(html.contains("私信小红书 @青云食客 获取"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn record_real_income_updates_totals_and_milestone() {
    let mut st = CreatorState::default();
    assert_eq!(st.total_rmb(), 0.0);
    st.record_income("效率脚本包", "小红书", 29.9, "买家说省了半天活！")
        .expect("first sale");
    assert!((st.total_rmb() - 29.9).abs() < 0.01);
    assert!(st.milestone_badge().0.contains("破冰第一单"));

    st.record_income("定制自动化", "道友私域", 99.0, "开心收款")
        .expect("second sale");
    assert!((st.total_rmb() - 128.9).abs() < 0.01);
    assert!(st.milestone_badge().0.contains("奶茶自由"));
}

#[test]
fn export_shop_home_includes_products_and_hides_private_total_rmb() {
    let mut st = CreatorState::default();
    st.shop_name = "青云自在造物铺".into();
    st.create_pack(
        "周末冷门城市漫步图鉴",
        ProductFormat::GuidePack,
        "喜欢慢节奏逛街的朋友",
        12.8,
        20,
        "6 条不挤人的小巷与糖水店路线",
        "1. 步行路线图\n2. 糖水店清单",
        "从老街口出发...",
        "小红书私信 @青云漫游",
    )
    .expect("pack created");
    st.record_income("周末冷门城市漫步图鉴", "小红书", 777.77, "照着逛太治愈了！")
        .expect("income");

    let tmp = std::env::temp_dir().join(format!("muse_shop_test_{}", now_epoch()));
    let shop_path = st.export_shop_home_html(&tmp).expect("shop exported");
    let html = std::fs::read_to_string(&shop_path).unwrap();
    assert!(html.contains("青云自在造物铺"));
    assert!(html.contains("周末冷门城市漫步图鉴"));
    assert!(html.contains("照着逛太治愈了！"));
    assert!(!html.contains("777.77"));
    assert!(tmp.join("creator_shop").join("index.html").exists());
    assert!(tmp.join("creator_shop").join("DEPLOY_GUIDE.txt").exists());

    let joy_path = st
        .export_joy_report_html(&tmp, 18, 6, 4)
        .expect("joy exported");
    let joy_html = std::fs::read_to_string(&joy_path).unwrap();
    assert!(joy_html.contains("奶茶自由"));
    assert!(joy_html.contains("照着逛太治愈了！"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn storefront_and_landing_page_embed_safe_pay_url_and_qr_image() {
    let tmp = std::env::temp_dir().join(format!("muse_qr_pay_test_{}", now_epoch()));
    let _ = std::fs::create_dir_all(&tmp);
    let qr_src = tmp.join("my_wechat_qr.png");
    // Write minimal valid PNG header bytes for copy test
    std::fs::write(&qr_src, b"\x89PNG\r\n\x1a\nfakeqr").expect("qr written");

    let mut st = CreatorState::default();
    st.shop_pay_url = "https://afdian.com/a/muse_creator".into();
    st.shop_qr_image_path = qr_src.display().to_string();
    let pack = st
        .create_pack(
            "AI 极简效率脚本包",
            ProductFormat::CodeTool,
            "想省时间的创作者",
            29.9,
            40,
            "一键自动整理素材",
            "1. 脚本源码\n2. 使用说明",
            "双击即可运行",
            "微信直联",
        )
        .expect("pack created");

    let pack_dir = st.export_pack_to_dir(&pack.id, &tmp).expect("pack exported");
    assert!(pack_dir.join("creator_qr.png").exists());
    let landing_html = std::fs::read_to_string(pack_dir.join("LANDING_PAGE.html")).unwrap();
    assert!(landing_html.contains("https://afdian.com/a/muse_creator"));
    assert!(landing_html.contains("creator_qr.png"));

    let shop_path = st.export_shop_home_html(&tmp).expect("shop exported");
    assert!(tmp.join("creator_shop").join("creator_qr.png").exists());
    let shop_html = std::fs::read_to_string(&shop_path).unwrap();
    assert!(shop_html.contains("https://afdian.com/a/muse_creator"));
    assert!(shop_html.contains("creator_qr.png"));

    // Verify unsafe URL schemes are rejected
    assert!(sanitize_http_url("javascript:alert(1)").is_none());
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn social_post_copy_and_starter_templates_work() {
    let mut rt = CreatorRuntime::new();
    rt.apply_starter_template(ProductFormat::StoryZine);
    assert!(rt.title_input.contains("四季舒心饮"));
    assert!(rt.price_rmb_input > 0.0);

    let mut st = CreatorState::default();
    let pack = st
        .create_pack(
            &rt.title_input,
            rt.format_input,
            &rt.audience_input,
            rt.price_rmb_input,
            rt.price_stones_input,
            &rt.pitch_input,
            &rt.deliverables_input,
            &rt.body_input,
            "微信私信获取",
        )
        .expect("pack created");
    let copy = build_social_post_copy(&pack, "默认联系", "https://afdian.com/a/test");
    assert!(copy.contains("四季舒心饮"));
    assert!(copy.contains("https://afdian.com/a/test"));
    assert!(copy.contains("#灵感变现"));
}

#[test]
fn channel_breakdown_aggregates_and_sorts_honestly() {
    let mut st = CreatorState::default();
    st.record_income("A", "小红书", 19.9, "棒").unwrap();
    st.record_income("B", "爱发电", 99.0, "赞").unwrap();
    st.record_income("C", "小红书", 29.9, "好").unwrap();
    let bd = st.channel_breakdown();
    assert_eq!(bd.len(), 2);
    assert_eq!(bd[0].0, "爱发电");
    assert!((bd[0].1 - 99.0).abs() < 0.01);
    assert_eq!(bd[0].2, 1);
    assert_eq!(bd[1].0, "小红书");
    assert!((bd[1].1 - 49.8).abs() < 0.01);
    assert_eq!(bd[1].2, 2);
}

#[test]
fn export_income_csv_writes_bom_and_escaped_rows() {
    let mut st = CreatorState::default();
    st.record_income("攻略,精华版", "小红书", 29.9, "买家说\"太实用了\"")
        .unwrap();
    let tmp = std::env::temp_dir().join(format!("muse_csv_test_{}", now_epoch()));
    let path = st.export_income_csv(&tmp).expect("csv exported");
    let raw = std::fs::read_to_string(&path).unwrap();
    assert!(raw.starts_with('\u{FEFF}'));
    assert!(raw.contains("\"攻略,精华版\""));
    assert!(raw.contains("\"买家说\"\"太实用了\"\"\""));
    assert!(raw.contains("29.90"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn create_bundle_pack_merges_and_discounts_honestly() {
    let mut st = CreatorState::default();
    assert!(st.create_bundle_pack(0.75).is_err());
    st.create_pack("作品A", ProductFormat::GuidePack, "同好", 20.0, 20, "卖点A", "1. A", "正文A", "微信").unwrap();
    st.create_pack("作品B", ProductFormat::TemplateKit, "同好", 40.0, 40, "卖点B", "1. B", "正文B", "微信").unwrap();
    let bundle = st.create_bundle_pack(0.75).expect("bundle created");
    assert!(bundle.title.contains("2合1"));
    assert!((bundle.price_rmb - 45.0).abs() < 0.01);
    assert!(bundle.deliverables.contains("作品A"));
    assert!(bundle.deliverables.contains("作品B"));
}

#[test]
fn multi_platform_launch_kit_covers_four_channels_and_exports_md() {
    let mut st = CreatorState::default();
    st.shop_contact = "微信号 muse_demo".into();
    st.shop_pay_url = "https://afdian.com/a/muse_demo".into();
    let pack = st
        .create_pack(
            "30天极简副业启动清单",
            ProductFormat::TemplateKit,
            "想利用下班时间做轻资产产品的上班族",
            19.9,
            30,
            "不熬夜不内卷，每天 20 分钟跑通第一单",
            "1. 选题模板\n2. 交付SOP",
            "正文详情",
            "爱发电直拍",
        )
        .unwrap();
    let tmp = std::env::temp_dir().join(format!("muse_launch_kit_{}", now_epoch()));
    let path = export_launch_kit_md(&pack, &st.shop_contact, &st.shop_pay_url, &tmp)
        .expect("launch kit exported");
    assert!(path.exists());
    let md = std::fs::read_to_string(&path).unwrap();
    assert!(md.contains("小红书图文笔记版"));
    assert!(md.contains("微信朋友圈"));
    assert!(md.contains("知乎 / B站简介"));
    assert!(md.contains("闲鱼 / 爱发电"));
    assert!(md.contains("https://afdian.com/a/muse_demo"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn export_testimonial_wall_html_hides_rmb_and_shows_feedback() {
    let mut st = CreatorState::default();
    st.shop_name = "清风回音铺".into();
    st.record_income("效率清单包", "小红书", 123.45, "省了我整整两小时，超赞！")
        .unwrap();
    let tmp = std::env::temp_dir().join(format!("muse_testimonial_test_{}", now_epoch()));
    let path = st.export_testimonial_wall_html(&tmp).expect("wall exported");
    assert!(path.exists());
    let html = std::fs::read_to_string(&path).unwrap();
    assert!(html.contains("清风回音铺"));
    assert!(html.contains("效率清单包"));
    assert!(html.contains("省了我整整两小时，超赞！"));
    assert!(!html.contains("123.45"));
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn export_services_card_html_writes_tiers_and_hides_private_rmb() {
    let mut st = CreatorState::default();
    st.shop_name = "星河创作者工坊".into();
    st.shop_contact = "微信号 star_creator".into();
    st.shop_pay_url = "https://afdian.com/a/star_creator".into();
    st.record_income("私密收益", "私域", 999.99, "棒").unwrap();
    let tmp = std::env::temp_dir().join(format!("muse_services_card_{}", now_epoch()));
    let path = st.export_services_card_html(&tmp).expect("services card exported");
    assert!(path.exists());
    let html = std::fs::read_to_string(&path).unwrap();
    assert!(html.contains("星河创作者工坊"));
    assert!(html.contains("https://afdian.com/a/star_creator"));
    assert!(html.contains("copyIntro"));
    assert!(!html.contains("999.99"));
    let _ = std::fs::remove_dir_all(&tmp);
}

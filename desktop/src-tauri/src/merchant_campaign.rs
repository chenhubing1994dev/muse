//! Offline-first merchant campaign page renderer for the small-business starter studio.
use crate::magic_studios::MagicStudioPayload;

#[tauri::command]
pub fn render_merchant_campaign() -> Result<MagicStudioPayload, String> {
    let html = include_str!("../assets/studios/merchant_campaign_studio.html");
    Ok(MagicStudioPayload {
        slug: "merchant_campaign_studio".to_string(),
        title: "小商家一键活动页".to_string(),
        theme: "social_pop".to_string(),
        copy_text: "店铺活动上线啦！点开活动页参与互动，领取到店优惠。具体规则以门店说明为准。"
            .to_string(),
        html: html.to_string(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn merchant_campaign_contains_editable_offer_scratch_and_poster_export() {
        let page = render_merchant_campaign().expect("campaign page should render");
        assert_eq!(page.slug, "merchant_campaign_studio");
        assert!(page.html.contains("mc-store"));
        assert!(page.html.contains("mc-prize"));
        assert!(page.html.contains("scratchCanvas"));
        assert!(page.html.contains("下载门店海报 PNG"));
        assert!(page.html.contains("导出可分享活动页 HTML"));
        assert!(page.html.contains("function exportPage()"));
        assert!(page.html.contains("navigator.clipboard"));
        assert!(page.html.contains("localStorage"));
        assert!(page.html.contains("不收集顾客个人资料"));
        assert!(page.html.contains("订单工作台"));
        assert!(page.html.contains("magic-buttons:merchant-orders:v1"));
        assert!(page.html.contains("已付款"));
        assert!(page.html.contains("导出订单 CSV"));
        assert!(page.html.contains("下载顾客需求表单"));
        assert!(page.html.contains("导入顾客订单 JSON"));
        assert!(page.html.contains("magic-buttons.customer-inquiry.v1"));
        assert!(page.html.contains("备份订单 JSON"));
        assert!(page.html.contains("恢复订单备份 JSON"));
        assert!(page.html.contains("复制报价回复"));
        assert!(page
            .html
            .contains("clone.querySelector(\"#order-desk\")?.remove()"));
    }
}

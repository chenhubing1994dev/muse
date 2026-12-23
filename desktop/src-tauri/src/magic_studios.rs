//! Pure-Rust embedded renderer for the 4 神奇的按钮 offline interactive studios.
//!
//! Serves HTML/Canvas/SVG studios directly from the compiled Tauri binary via
//! `include_str!` — zero Python process, zero HTTP round-trip, instant offline launch.

use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct MagicStudioPayload {
    pub slug: String,
    pub title: String,
    pub theme: String,
    pub copy_text: String,
    pub html: String,
}

fn theme_vars(theme: &str) -> &'static str {
    match theme {
        "calm_warm" => ":root{--bg:#f7f2e8;--card:#fffdf8;--panel:#efe7d8;--hair:#e2d7c3;--accent:#c26a3d;--accent-hi:#9f5129;--accent-soft:#f8ebe2;--ink:#342a21;--ivory:#342a21;--muted:#6e6052;--gold:#b45e33;--gold-hi:#8f441f;--ok:#2f855a;--shadow:0 8px 26px rgba(52,42,33,.07)}",
        "social_pop" => ":root{--bg:#fff4ec;--card:#ffffff;--panel:#ffe9df;--hair:#f7cfc0;--accent:#ef5b47;--accent-hi:#d6412d;--accent-soft:#fff0eb;--ink:#1f1b2e;--ivory:#1f1b2e;--muted:#615a72;--gold:#ef5b47;--gold-hi:#c83420;--ok:#10b981;--shadow:0 12px 32px rgba(239,91,71,.12)}",
        "night_soft" => ":root{--bg:#121722;--card:#1a2130;--panel:#151b28;--hair:#2a3447;--accent:#6aa9ff;--accent-hi:#93c1ff;--accent-soft:rgba(106,169,255,.14);--ink:#e6edf5;--ivory:#e6edf5;--muted:#9aa7b8;--gold:#6aa9ff;--gold-hi:#93c1ff;--ok:#4ec992;--shadow:0 14px 36px rgba(0,0,0,.32)}",
        _ => ":root{--bg:#f6f8fb;--card:#ffffff;--panel:#f0f3f8;--hair:#e2e8f0;--accent:#2563eb;--accent-hi:#1d4ed8;--accent-soft:#eff6ff;--ink:#0f172a;--ivory:#0f172a;--muted:#526071;--gold:#2563eb;--gold-hi:#1e40af;--ok:#059669;--shadow:0 8px 28px rgba(15,23,42,.06)}",
    }
}

fn inject_theme(html: &str, theme: &str) -> String {
    let vars = theme_vars(theme);
    let override_tag = format!("<style id=\"rust-theme-override\">{vars}</style></head>");
    html.replacen("</head>", &override_tag, 1)
}

fn inject_order_desk(html: &str) -> String {
    const DESK: &str = r###"
<section id="mb-order-desk">
  <h2>把这份作品变成你的订单</h2>
  <p>设置品牌、微信和报价，生成带水印的展示版与无水印客户交付版。</p>
  <label>工作室名称 <input id="mb-brand" maxlength="32" value="我的定制工作室"></label>
  <label>微信号 <input id="mb-wechat" maxlength="64" placeholder="填写微信号"></label>
  <label>参考报价（元） <input id="mb-price" type="number" min="0.1" max="1000000" step="0.1" value="19.9"></label>
  <label>收款说明 <input id="mb-payment" maxlength="120" value="微信沟通确认需求，收款到账后开始制作。"></label>
  <button id="mb-save" type="button">保存设置</button>
  <button id="mb-copy" type="button">复制接单文案</button>
  <button id="mb-png-show" type="button">PNG 展示模式</button>
  <button id="mb-png-deliver" type="button">PNG 交付模式</button>
  <button id="mb-show" type="button">下载带水印展示版</button>
  <button id="mb-deliver" type="button">下载无水印交付版</button>
  <p id="mb-status">收款请手动核实到账，本工具不代收款。</p>
</section>
<style id="mb-order-desk-style">
#mb-order-desk{margin:0 auto 18px;max-width:880px;padding:16px;background:#142033;color:#f8fafc;border-radius:14px;font:14px/1.5 sans-serif}
#mb-order-desk h2{margin:0 0 6px;color:white}#mb-order-desk p{color:#cbd5e1}
#mb-order-desk label{display:inline-flex;flex-direction:column;gap:4px;margin:5px;color:#cbd5e1}
#mb-order-desk input{padding:8px;border:1px solid #64748b;border-radius:8px;background:#0b1220;color:white}
#mb-order-desk button{margin:5px;padding:9px 12px;border:0;border-radius:8px;background:#f59e0b;color:#201508;font-weight:700;cursor:pointer}
</style>
<script id="mb-order-desk-script">
(function(){
 const $=id=>document.getElementById(id.replace(/^#/,"")),key="magic-buttons:seller-profile:v1";
 const defaults={brand:"我的定制工作室",wechat:"",price:19.9,payment:"微信沟通确认需求，收款到账后开始制作。"};
 let mode="showcase";
 function read(){try{return {...defaults,...JSON.parse(localStorage.getItem(key)||"{}")}}catch{return defaults}}
 function values(){return {brand:$("#mb-brand").value.trim().slice(0,32)||defaults.brand,wechat:$("#mb-wechat").value.trim().slice(0,64),price:Math.max(.1,Math.min(1000000,Number($("#mb-price").value)||19.9)),payment:$("#mb-payment").value.trim().slice(0,120)||defaults.payment}}
 function save(){const v=values();try{localStorage.setItem(key,JSON.stringify(v));$("#mb-status").textContent="设置已保存在本机。"}catch{$("#mb-status").textContent="本机存储不可用，请手动保存设置。"}return v}
 const v=read();$("#mb-brand").value=v.brand;$("#mb-wechat").value=v.wechat;$("#mb-price").value=v.price;$("#mb-payment").value=v.payment;
 $("#mb-save").onclick=save;
 $("#mb-copy").onclick=async()=>{const x=values();const text="【"+x.brand+"】"+document.title+" 定制\n参考价：¥"+x.price.toFixed(1)+"\n微信："+(x.wechat||"请填写微信号")+"\n"+x.payment+"\n价格以最终沟通确认为准。";try{await navigator.clipboard.writeText(text);$("#mb-status").textContent="接单文案已复制，可粘贴到小红书、闲鱼或朋友圈。"}catch{const field=document.createElement("textarea");field.value=text;document.body.appendChild(field);field.select();const ok=document.execCommand("copy");field.remove();$("#mb-status").textContent=ok?"接单文案已复制。":"复制失败，请手动复制。"}};
 const originalToDataURL=HTMLCanvasElement.prototype.toDataURL;
 HTMLCanvasElement.prototype.toDataURL=function(){if(mode!=="showcase")return originalToDataURL.apply(this,arguments);const v=values(),out=document.createElement("canvas");out.width=this.width;out.height=this.height;const ctx=out.getContext("2d");if(!ctx)return originalToDataURL.apply(this,arguments);ctx.drawImage(this,0,0);ctx.save();ctx.translate(out.width/2,out.height/2);ctx.rotate(-Math.PI/7);ctx.fillStyle="rgba(15,23,42,.22)";ctx.font="900 "+Math.max(18,Math.round(out.width/30))+"px sans-serif";ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillText(v.brand+" · 作品展示",0,0);ctx.restore();return originalToDataURL.apply(out,arguments)};
 function syncState(clone){const a=document.querySelectorAll("input"),b=clone.querySelectorAll("input");a.forEach((node,i)=>{if(!b[i])return;b[i].setAttribute("value",node.value);if(node.checked)b[i].setAttribute("checked","");else b[i].removeAttribute("checked")});const ta=document.querySelectorAll("textarea"),tb=clone.querySelectorAll("textarea");ta.forEach((node,i)=>{if(tb[i])tb[i].textContent=node.value});const sa=document.querySelectorAll("select"),sb=clone.querySelectorAll("select");sa.forEach((node,i)=>{if(sb[i])Array.from(sb[i].options).forEach((o,j)=>j===node.selectedIndex?o.setAttribute("selected",""):o.removeAttribute("selected"))})}
 function exportPage(kind){const v=save(),clone=document.documentElement.cloneNode(true);syncState(clone);clone.querySelector("#mb-order-desk")?.remove();clone.querySelector("#mb-order-desk-style")?.remove();clone.querySelector("#mb-order-desk-script")?.remove();if(kind==="showcase"){const mark=document.createElement("div");mark.textContent=v.brand+" · 作品展示";mark.style.cssText="position:fixed;inset:45% 0;z-index:99998;text-align:center;transform:rotate(-22deg);font:900 42px sans-serif;color:rgba(15,23,42,.2);pointer-events:none";clone.body.appendChild(mark);const card=document.createElement("aside");card.style.cssText="position:fixed;right:14px;bottom:14px;z-index:99997;max-width:320px;padding:12px 15px;border:1px solid #cbd5e1;border-radius:12px;background:rgba(255,255,255,.96);color:#0f172a;font:13px/1.5 sans-serif";const brand=document.createElement("strong");brand.textContent=v.brand;const info=document.createElement("div");info.textContent="定制参考价：¥"+v.price.toFixed(1);const contact=document.createElement("div");contact.textContent="微信："+(v.wechat||"请填写微信号");const payment=document.createElement("div");payment.textContent=v.payment;card.append(brand,info,contact,payment);clone.body.appendChild(card)}const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["<!doctype html>\n"+clone.outerHTML],{type:"text/html;charset=utf-8"}));a.download=kind==="showcase"?"作品展示版-带水印.html":"客户交付版-无水印.html";document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1500);$("#mb-status").textContent=kind==="showcase"?"已生成带品牌水印展示版。":"已生成无水印客户交付版。"}
 $("#mb-show").onclick=()=>exportPage("showcase");$("#mb-deliver").onclick=()=>exportPage("delivery");
 $("#mb-png-show").onclick=()=>{mode="showcase";$("#mb-status").textContent="PNG 展示模式：原有画布导出会加品牌水印。"};
 $("#mb-png-deliver").onclick=()=>{mode="delivery";$("#mb-status").textContent="PNG 交付模式：原有画布导出不加水印。"};
})();
</script>"###;
    html.replacen("<body>", &format!("<body>{DESK}"), 1)
}

#[tauri::command]
pub fn render_magic_studio(
    slug: String,
    theme: Option<String>,
) -> Result<MagicStudioPayload, String> {
    let (title, default_theme, copy_text, raw_html) = match slug.as_str() {
        "gift_card_studio" => (
            "一键送礼神卡",
            "social_pop",
            "给你准备了一张专属惊喜卡，点开就能拆信封看隐藏彩蛋。",
            include_str!("../assets/studios/gift_card_studio.html"),
        ),
        "date_night_wheel" => (
            "一键约会神策",
            "social_pop",
            "今晚安排好了，别再纠结吃啥去哪，直接按这张路线卡走！",
            include_str!("../assets/studios/date_night_wheel.html"),
        ),
        "fest_redpacket_game" => (
            "一键节日炸场",
            "social_pop",
            "来刮一张节日幸运卡，看看今晚谁手气最旺！",
            include_str!("../assets/studios/fest_redpacket_game.html"),
        ),
        "destiny_soul_card" => (
            "一键人格高光卡",
            "calm_warm",
            "刚测出我的灵魂高光卡，五维雷达图和签诗太准了。",
            include_str!("../assets/studios/destiny_soul_card.html"),
        ),
        _ => return Err(format!("unknown magic studio: {slug}")),
    };

    let eff_theme = match theme.as_deref() {
        Some(t @ ("trust_light" | "calm_warm" | "social_pop" | "night_soft")) => t,
        _ => default_theme,
    };

    Ok(MagicStudioPayload {
        slug,
        title: title.to_string(),
        theme: eff_theme.to_string(),
        copy_text: copy_text.to_string(),
        html: inject_order_desk(&inject_theme(raw_html, eff_theme)),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_four_studios_render_with_theme_override() {
        for slug in [
            "gift_card_studio",
            "date_night_wheel",
            "fest_redpacket_game",
            "destiny_soul_card",
        ] {
            let payload = render_magic_studio(slug.to_string(), Some("night_soft".to_string()))
                .expect("studio should render");
            assert!(payload.html.len() > 4000);
            assert!(payload.html.contains("rust-theme-override"));
            assert!(payload.html.contains("mb-order-desk"));
            assert!(payload.html.contains("作品展示版-带水印.html"));
            assert!(payload.html.contains("客户交付版-无水印.html"));
            assert!(payload.html.contains("localStorage"));
            assert!(payload
                .html
                .contains("HTMLCanvasElement.prototype.toDataURL"));
            assert!(payload.html.contains("收款请手动核实到账"));
            assert_eq!(payload.theme, "night_soft");
        }
    }
}

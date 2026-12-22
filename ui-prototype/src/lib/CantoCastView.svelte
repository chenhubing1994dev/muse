
<script lang="ts">
  type PackageKey = "trial" | "standard" | "monthly";
  const packages: Array<{key:PackageKey;name:string;price:number;detail:string;includes:string}> = [
    {key:"trial",name:"首次体验",price:680,detail:"适合第一次合作",includes:"1 集节目 · 3 条短片"},
    {key:"standard",name:"单集标准",price:980,detail:"适合稳定更新的节目",includes:"1 集节目 · 3 条短片 · 1 次修改"},
    {key:"monthly",name:"月度合作",price:3680,detail:"适合每周更新",includes:"4 集节目 · 12 条短片 · 品牌模板"}
  ];
  let selectedPackage:PackageKey="trial";
  let episodeTitle="粤语科技播客第 12 集";
  let episodeTopic="AI Agent 如何改变香港中小企业";
  let platform="YouTube Shorts";
  let fileName="";
  let fileSize=0;
  let rightsConfirmed=false;
  let feedback="";
  let submitted=false;
  let projectNumber="";
  $: selectedPlan=packages.find((item)=>item.key===selectedPackage)??packages[0];
  $: estimatedHumanCost=selectedPackage==="monthly"?1120:280;
  $: estimatedToolCost=selectedPackage==="monthly"?120:30;
  $: estimatedCost=estimatedHumanCost+estimatedToolCost;
  $: estimatedMargin=Math.round(((selectedPlan.price-estimatedCost)/selectedPlan.price)*100);
  function handleFileChange(event:Event):void {
    const file=(event.currentTarget as HTMLInputElement).files?.[0];
    if(!file)return;
    fileName=file.name;fileSize=file.size;submitted=false;feedback="";
  }
  function submitDemo():void {
    if(!fileName){feedback="请先选择一份本地视频文件。演示页面不会上传文件。";return;}
    if(!rightsConfirmed){feedback="请确认你拥有素材使用权，或已获得节目授权。";return;}
    projectNumber="CC-DEMO-"+String(Date.now()).slice(-6);
    submitted=true;
    feedback="演示项目已在当前页面创建。没有上传文件，也没有创建真实 Commander 任务。";
  }
  function formatBytes(bytes:number):string {
    return bytes<1024*1024?Math.max(1,Math.round(bytes/1024))+" KB":(bytes/1024/1024).toFixed(1)+" MB";
  }
</script>
<svelte:head><title>CantoCast · 粤语播客内容增长工作台</title><meta name="description" content="把一集粤语播客变成一周可发布的短视频内容。" /></svelte:head>
<div class="cc-page">
  <header class="cc-masthead">
    <a class="cc-brand" href="#cantocast"><span class="cc-mark">C</span><span><strong>CantoCast</strong><small>BY MUSE · CREATOR WORKFLOW</small></span></a>
    <nav><a href="#workflow">制作流程</a><a href="#deliverables">交付样例</a><a href="#pricing">套餐价格</a></nav>
    <span class="cc-local">本地演示</span>
  </header>
  <section class="cc-hero" id="cantocast">
    <div><p class="cc-overline">CANTONESE PODCAST → SHORT-FORM CONTENT</p><h1>让每一集粤语节目，<em>持续被看见。</em></h1>
      <p class="cc-lead">把一集长播客，整理成三条有重点、有字幕、有品牌感的短视频。让创作者专注表达，把繁琐制作交给 Muse。</p>
      <div class="cc-actions"><a class="cc-primary" href="#intake">创建演示项目 <b>↗</b></a><span>标准交付目标：72 小时</span></div>
      <div class="cc-proof"><b>3</b> 条竖屏短片 <i></i> 粤语字幕 <i></i> 封面与发布文案</div>
    </div>
    <div class="cc-art"><div class="cc-orbit o1"></div><div class="cc-orbit o2"></div><div class="cc-wave">{#each Array.from({length:34},(_,i)=>i) as n}<span style={"height:"+(18+((n*17+11)%55))+"px"}></span>{/each}</div><div class="cc-art-caption"><small>01 / LONG-FORM</small><b>60:00</b><span>一集完整节目</span></div><div class="cc-output"><b>03</b><span>SHORTS</span><small>一周内容素材</small></div></div>
  </section>
  <div class="cc-demo"><b>原型演示模式</b><span>你可以体验套餐选择和素材表单。当前不会上传文件、保存客户资料或创建真实 Commander 任务；真实生产接线将在下一阶段完成。</span></div>
  <section class="cc-section" id="intake">
    <div class="cc-heading"><div><h2>开始一个内容项目</h2><p>选择套餐，填写节目资料，预览客户提交体验。</p></div><small>项目接收 · 演示</small></div>
    <div class="cc-grid">
      <form class="cc-form" onsubmit={(event)=>{event.preventDefault();submitDemo();}}>
        <label>节目名称<input bind:value={episodeTitle} maxlength="100" /></label>
        <label>本集主题 / 希望突出的内容<textarea bind:value={episodeTopic} rows="3" maxlength="500"></textarea></label>
        <label>主要发布平台<select bind:value={platform}><option>YouTube Shorts</option><option>Instagram Reels</option><option>Facebook Reels</option><option>多个平台</option></select></label>
        <div class="cc-field"><label for="cc-file">上传节目视频</label>
          <label class="cc-upload" for="cc-file"><b>↑</b><span><strong>{fileName||"选择本地视频文件"}</strong><small>{fileName?formatBytes(fileSize)+" · 仅记录文件名，不会上传":"MP4 / MOV · 建议不超过 60 分钟"}</small></span><em>浏览文件</em></label>
          <input id="cc-file" class="cc-hidden" type="file" accept="video/*" onchange={handleFileChange} />
        </div>
        <label class="cc-consent"><input type="checkbox" bind:checked={rightsConfirmed}/><span>我确认拥有该素材的使用权，或已取得节目及出镜者的必要授权。</span></label>
        <button class="cc-submit" type="submit">生成演示项目 <b>→</b></button>
        {#if feedback}<p class:success={submitted} class="cc-feedback" role="status">{feedback}</p>{/if}
      </form>
      <aside class="cc-order"><div class="cc-order-head"><b>选择合作方案</b><small>HKD · 测试报价</small></div>
        {#each packages as item}<label class:chosen={selectedPackage===item.key} class="cc-plan"><input type="radio" name="cc-plan" value={item.key} bind:group={selectedPackage}/><i></i><span><b>{item.name}</b><small>{item.includes}</small></span><strong>HK$ {item.price.toLocaleString("en-HK")}</strong></label>{/each}
        <div class="cc-total"><small>当前选择</small><b>{selectedPlan.name}</b><strong>HK$ {selectedPlan.price.toLocaleString("en-HK")}</strong><p>{selectedPlan.detail}。价格为测试报价，最终以素材长度和实际工作量确认为准。</p></div>
        {#if submitted}<div class="cc-ticket"><small>演示项目编号</small><b>{projectNumber}</b><span>{episodeTitle} · {platform}</span><span>{episodeTopic}</span><span>{fileName}</span><span>当前页面状态 · 待人工选段</span></div>{/if}
      </aside>
    </div>
  </section>
  <section class="cc-section" id="deliverables">
    <div class="cc-heading"><div><h2>客户最终会收到什么</h2><p>以下是内容结构示意，不是真实节目成片。</p></div><small>示例内容 · 非真实素材</small></div>
    <div class="cc-clips">
      <article><div class="cc-thumb a"><small>00:08:42 — 00:09:28</small><b>AI 真正帮到<br/>中小企的地方</b><i>字幕 · 重点句 · 9:16</i></div><b>短片 01 · 观点切入</b><small>标题 + 封面 + 发布文案</small></article>
      <article><div class="cc-thumb b"><small>00:23:10 — 00:24:02</small><b>老板最容易忽略<br/>的自动化成本</b><i>字幕 · 重点句 · 9:16</i></div><b>短片 02 · 痛点共鸣</b><small>标题 + 封面 + 发布文案</small></article>
      <article><div class="cc-thumb c"><small>00:41:05 — 00:41:51</small><b>未来三年<br/>值得投资的能力</b><i>字幕 · 重点句 · 9:16</i></div><b>短片 03 · 观点总结</b><small>标题 + 封面 + 发布文案</small></article>
    </div>
    <div class="cc-bundle"><b>完整交付包</b><span>3 条 MP4 · SRT 字幕 · 3 张封面 · 3 组标题与文案 · 原片时间戳 · QA 报告</span></div>
  </section>
  <section class="cc-section" id="workflow">
    <div class="cc-heading"><div><h2>从素材到交付，每一步都有记录</h2><p>AI 提效，人工把关；未审核的内容不会被标记为可发布。</p></div></div>
    <div class="cc-flow">{#each [{n:"01",t:"提交素材",d:"节目视频、主题与品牌资料",s:"客户输入"},{n:"02",t:"粤语转录",d:"ASR 生成文本与时间戳",s:"能力待接线"},{n:"03",t:"候选选段",d:"AI 辅助分析，人工确认",s:"人工审核"},{n:"04",t:"剪辑包装",d:"竖屏、字幕、封面与文案",s:"生产阶段"},{n:"05",t:"质量验收",d:"检查字幕、音画与授权",s:"QA 阶段"},{n:"06",t:"客户交付",d:"下载成品与修改记录",s:"客户验收"}] as step}
      <div><small>{step.n}</small><b>{step.t}</b><p>{step.d}</p><em>{step.s}</em></div>{/each}</div>
    <p class="cc-boundary">能力边界：本页面是交互原型。粤语 ASR、自动片段推荐、渲染、QA 与 ZIP 交付尚未在此页面形成端到端真实链路；首版生产采用人工选段与人工终审，不承诺自动爆款或播放量。</p>
  </section>
  <section class="cc-pricing" id="pricing"><div><h2>从一次体验，开始长期内容合作。</h2><p>先用一集节目验证风格和交付质量，再决定是否进入月度合作。</p></div>
    <aside><small>内部单位经济示例 · 非实测</small><b>HK$ {selectedPlan.price.toLocaleString("en-HK")}</b><span>当前选择：{selectedPlan.name}</span><dl><div><dt>人工制作估算</dt><dd>HK$ {estimatedHumanCost.toLocaleString("en-HK")}</dd></div><div><dt>工具与存储估算</dt><dd>HK$ {estimatedToolCost.toLocaleString("en-HK")}</dd></div><div><dt>估算毛利率</dt><dd>{estimatedMargin}%</dd></div></dl><p>按每集约 140 分钟人工 × HK$120/小时，加每集 HK$30 工具与存储假设估算；月度套餐按 4 集计算。未包含获客、沟通、返工、税费；实际数据须由订单记录校准。</p></aside>
  </section>
  <footer class="cc-footer"><b>CantoCast</b><span>Powered by Muse · 粤语内容生产工作流</span><span>不保证播放量 · 发布前由客户最终确认</span></footer>
</div>
<style>
.cc-page{--p:var(--panel);--line:var(--hair);--text:var(--ivory);--mint:var(--jade);color:var(--text);font-family:var(--font-ui,Inter,"Noto Sans SC",sans-serif);padding:18px 26px 38px;max-width:1500px;margin:auto}
.cc-masthead{height:58px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);gap:20px}.cc-brand{display:flex;align-items:center;gap:11px;color:inherit;text-decoration:none}.cc-brand strong{display:block;font-size:19px}.cc-brand small{display:block;color:var(--muted);font-size:10px;letter-spacing:.12em}.cc-mark{width:34px;height:34px;display:grid;place-items:center;border:1px solid var(--gold);color:var(--gold);font:23px Georgia}.cc-masthead nav{display:flex;gap:28px}.cc-masthead nav a{color:var(--muted);font-size:13px;text-decoration:none}.cc-local{border:1px solid rgba(79,183,154,.45);color:var(--mint);padding:7px 11px;font-size:12px}
.cc-hero{display:grid;grid-template-columns:1.1fr .9fr;gap:34px;align-items:center;padding:58px 2px 48px}.cc-overline{color:var(--gold);font-size:11px;letter-spacing:.17em}.cc-hero h1{font-size:clamp(38px,5vw,68px);line-height:1.12;letter-spacing:-.055em;margin:0}.cc-hero h1 em{font-style:normal;color:var(--gold)}.cc-lead{max-width:600px;color:var(--ivory-2);font-size:15px;line-height:1.9;margin:22px 0}.cc-actions{display:flex;align-items:center;gap:20px}.cc-primary{display:inline-flex;gap:20px;padding:13px 18px;background:var(--gold);color:var(--void);text-decoration:none;font-weight:700;font-size:13px}.cc-actions span{font-size:12px;color:var(--muted)}.cc-proof{margin-top:30px;color:var(--muted);font-size:12px}.cc-proof b{font-size:18px;color:var(--gold)}.cc-proof i{display:inline-block;width:3px;height:3px;background:var(--muted);border-radius:50%;margin:0 12px}
.cc-art{height:275px;position:relative;overflow:hidden;background:radial-gradient(ellipse,rgba(200,162,74,.14),var(--panel-2) 48%,var(--ink));border:1px solid var(--hair)}.cc-orbit{position:absolute;border:1px solid rgba(200,162,74,.22);border-radius:50%}.o1{width:440px;height:170px;left:50%;top:50%;transform:translate(-50%,-50%) rotate(-18deg)}.o2{width:330px;height:230px;left:50%;top:50%;transform:translate(-50%,-50%) rotate(42deg)}.cc-wave{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:4px}.cc-wave span{width:4px;background:linear-gradient(var(--gold-hi),var(--jade));border-radius:5px;opacity:.75}.cc-art-caption{position:absolute;left:22px;top:20px;display:grid;gap:5px}.cc-art-caption small{color:var(--gold);font-size:10px;letter-spacing:.14em}.cc-art-caption b{font-size:30px}.cc-art-caption span{color:var(--muted);font-size:11px}.cc-output{position:absolute;right:18px;bottom:16px;background:rgba(16,19,28,.92);border:1px solid rgba(79,183,154,.45);padding:12px 15px;display:grid}.cc-output b{font-size:29px;color:var(--gold)}.cc-output span,.cc-output small{font-size:10px;color:var(--muted)}
.cc-demo{display:flex;gap:12px;align-items:center;border-block:1px solid var(--hair);background:var(--panel);padding:13px 16px;color:var(--ivory-2);font-size:12px;line-height:1.7}.cc-demo b{color:var(--gold);white-space:nowrap}
.cc-section{padding:48px 2px 0}.cc-heading{display:flex;justify-content:space-between;align-items:end;gap:20px;margin-bottom:22px}.cc-heading h2,.cc-pricing h2{font-size:26px;letter-spacing:-.04em;margin:0 0 8px}.cc-heading p,.cc-pricing>div p{font-size:13px;color:var(--muted);margin:0}.cc-heading>small{color:var(--gold);font-size:11px;border-bottom:1px solid var(--gold-dim);padding-bottom:7px}
.cc-grid{display:grid;grid-template-columns:1.1fr .9fr;gap:22px}.cc-form,.cc-order{background:var(--p);border:1px solid var(--line);padding:22px}.cc-form{display:grid;gap:15px}.cc-form>label,.cc-field{display:grid;gap:7px;font-size:12px;color:var(--ivory-2)}.cc-form input:not([type=checkbox]):not([type=file]),.cc-form textarea,.cc-form select{width:100%;box-sizing:border-box;background:var(--ink);border:1px solid var(--hair);color:var(--text);padding:12px;font:inherit;font-size:13px}.cc-form textarea{resize:vertical}.cc-upload{display:flex;align-items:center;gap:12px;padding:13px;border:1px dashed var(--hair);background:var(--ink-2);cursor:pointer}.cc-upload>b{width:34px;height:34px;display:grid;place-items:center;border:1px solid rgba(79,183,154,.45);color:var(--mint);font-size:20px}.cc-upload span{display:grid;gap:4px;min-width:0}.cc-upload strong{font-size:12px;overflow:hidden;text-overflow:ellipsis}.cc-upload small{font-size:11px;color:var(--muted)}.cc-upload em{margin-left:auto;color:var(--gold);font-size:12px;font-style:normal}.cc-hidden{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}.cc-consent{display:flex!important;align-items:flex-start;gap:9px;color:var(--muted)!important;font-size:11px!important;line-height:1.6}.cc-consent input{accent-color:var(--gold);margin-top:2px}.cc-submit{display:flex;justify-content:space-between;background:var(--gold);color:var(--void);border:0;padding:14px 16px;font:inherit;font-weight:700;cursor:pointer}.cc-submit b{font-size:18px}.cc-feedback{color:var(--amber);font-size:12px;line-height:1.6;margin:0}.cc-feedback.success{color:var(--mint)}
.cc-order-head{display:flex;justify-content:space-between;border-bottom:1px solid var(--line);padding-bottom:14px;font-size:14px}.cc-order-head small{font-size:11px;color:var(--muted)}.cc-plan{display:flex;align-items:center;gap:11px;padding:16px 4px;border-bottom:1px solid var(--line);cursor:pointer}.cc-plan input{position:absolute;opacity:0}.cc-plan i{width:14px;height:14px;border:1px solid var(--muted);border-radius:50%;flex:none}.cc-plan.chosen i{border:5px solid var(--gold)}.cc-plan span{display:grid;gap:4px;flex:1}.cc-plan span b{font-size:13px}.cc-plan span small{font-size:11px;color:var(--muted)}.cc-plan>strong{font-size:14px;color:var(--gold)}.cc-total{padding-top:18px;display:grid;gap:6px}.cc-total small{color:var(--muted);font-size:11px}.cc-total>b{font-size:16px}.cc-total>strong{font-size:28px;color:var(--gold)}.cc-total p{font-size:11px;line-height:1.7;color:var(--muted);margin:0}.cc-ticket{display:grid;gap:5px;margin-top:16px;padding:12px;background:rgba(79,183,154,.08);border-left:2px solid var(--mint)}.cc-ticket small,.cc-ticket span{font-size:10px;color:var(--muted)}.cc-ticket b{color:var(--mint)}
.cc-clips{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}.cc-clips article{display:grid;gap:7px}.cc-clips article>b{font-size:12px}.cc-clips article>small{font-size:11px;color:var(--muted)}.cc-thumb{aspect-ratio:9/11;position:relative;display:flex;flex-direction:column;justify-content:flex-end;padding:20px;overflow:hidden;border:1px solid var(--hair)}.cc-thumb:before{content:"";position:absolute;inset:0;background:linear-gradient(160deg,transparent 10%,rgba(5,6,10,.91))}.cc-thumb small,.cc-thumb b,.cc-thumb i{position:relative;z-index:1}.cc-thumb small{font-size:10px;color:var(--gold-hi);margin-bottom:12px}.cc-thumb b{font-size:clamp(19px,2.2vw,27px);line-height:1.3}.cc-thumb i{font-style:normal;font-size:10px;color:var(--ivory-2);margin-top:14px}.a{background:radial-gradient(circle at 70% 25%,var(--gold-dim),rgba(200,162,74,.20) 40%,var(--ink-2) 78%)}.b{background:radial-gradient(circle at 35% 30%,var(--cyan),rgba(94,200,216,.24) 45%,var(--ink-2) 82%)}.c{background:radial-gradient(circle at 60% 25%,var(--violet),rgba(142,123,214,.28) 42%,var(--ink-2) 82%)}.cc-bundle{display:flex;justify-content:space-between;gap:20px;border-block:1px solid var(--line);padding:18px 2px;margin-top:16px}.cc-bundle b{font-size:13px}.cc-bundle span{font-size:11px;color:var(--muted)}
.cc-flow{display:grid;grid-template-columns:repeat(6,1fr);border-block:1px solid var(--line)}.cc-flow>div{padding:18px 12px 18px 0;border-right:1px solid var(--line);margin-right:12px}.cc-flow>div:last-child{border:0}.cc-flow small{color:var(--gold);font-size:11px}.cc-flow b{display:block;font-size:13px;margin:12px 0 6px}.cc-flow p{font-size:11px;color:var(--muted);line-height:1.6;min-height:34px;margin:0}.cc-flow em{display:block;margin-top:12px;color:var(--mint);font-size:10px;font-style:normal}.cc-boundary{font-size:11px;color:var(--gold-dim);line-height:1.7;margin-top:14px}
.cc-pricing{display:grid;grid-template-columns:1fr 1fr;gap:30px;align-items:center;padding:54px 2px}.cc-pricing h2{font-size:30px;max-width:420px;line-height:1.25}.cc-pricing aside{border:1px solid var(--hair);background:linear-gradient(140deg,var(--panel-2),var(--panel));padding:20px 22px;display:grid;gap:7px}.cc-pricing aside>small{font-size:10px;color:var(--muted)}.cc-pricing aside>b{font-size:32px;color:var(--gold)}.cc-pricing aside>span{font-size:11px;color:var(--muted)}.cc-pricing dl{margin:12px 0;border-top:1px solid var(--line)}.cc-pricing dl div{display:flex;justify-content:space-between;padding:9px 0;border-bottom:1px solid var(--line);font-size:12px}.cc-pricing dt{color:var(--muted)}.cc-pricing dd{margin:0}.cc-pricing aside p{font-size:10px;line-height:1.7;color:var(--muted);margin:0}.cc-footer{display:flex;justify-content:space-between;gap:15px;border-top:1px solid var(--line);padding-top:17px;color:var(--muted);font-size:10px}.cc-footer b{color:var(--gold);font-size:12px}
@media(max-width:900px){.cc-hero,.cc-grid,.cc-pricing{grid-template-columns:1fr}.cc-art{height:230px}.cc-flow{grid-template-columns:repeat(3,1fr);row-gap:10px}.cc-flow>div:nth-child(3){border-right:0}.cc-clips{gap:10px}}
@media(max-width:600px){.cc-page{padding:10px 13px 28px}.cc-masthead nav{display:none}.cc-hero h1{font-size:39px}.cc-heading{align-items:flex-start;flex-direction:column}.cc-form,.cc-order{padding:16px}.cc-clips{grid-template-columns:1fr}.cc-thumb{aspect-ratio:16/9}.cc-thumb b{font-size:22px}.cc-bundle,.cc-footer{align-items:flex-start;flex-direction:column}.cc-flow{grid-template-columns:repeat(2,1fr)}.cc-flow>div:nth-child(3){border-right:1px solid var(--line)}.cc-flow>div:nth-child(2n){border-right:0}.cc-pricing h2{font-size:25px}}
@media(prefers-reduced-motion:reduce){.cc-page *{scroll-behavior:auto!important;animation:none!important;transition:none!important}}
.cc-page button:focus-visible,.cc-page input:focus-visible,.cc-page select:focus-visible,.cc-page textarea:focus-visible,.cc-page a:focus-visible{outline:1.5px solid var(--gold-hi);outline-offset:2px;box-shadow:var(--glow-gold)}
</style>

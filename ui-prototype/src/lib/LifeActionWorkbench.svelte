<script lang="ts">
  import { onDestroy } from "svelte";
  import OneButtonVideoLine from "./OneButtonVideoLine.svelte";
  import type { ApiClient, ProductRecord } from "./api";

  export let onOpenFullSuite: () => void = () => {};
  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let products: ProductRecord[] = [];
  export let onRefresh: () => Promise<void> = async () => {};

  type TaskMode = "smart" | "reply" | "post" | "quote" | "promo" | "lead" | "sell" | "job" | "complaint" | "split" | "meal" | "worth" | "invite" | "surprise" | "reset" | "spark";
  type ReplyIntent = "decline" | "followup" | "confirm" | "apologize" | "thanks";
  let mode: TaskMode = "smart";
  let replyIntent: ReplyIntent = "decline";
  let tone: "warm" | "professional" | "firm" = "warm";
  let audience = "";
  let subject = "";
  let detail = "";
  let price = "";
  let cost = "";
  let uses = "";
  let output = "收到，我看到了。我先确认一下具体情况，再给你明确答复。";
  let notice = "通用回复已准备好；贴入对方消息，可得到更贴近语境的回复。";
  let videoRequest: { id: number; goal: string; mode: "video_only" } | null = null;
  let showVideoStudio = false;
  type StoryShot = { id: number; label: string; visual: string; voice: string; subtitle: string; seconds: number; framing: string; movement: string; transition: string; assetDataUrl: string; assetName: string };
  function framingPreviewScale(framing: string): number {
    return ({ "特写": 1.42, "近景": 1.3, "中近景": 1.18, "中景": 1.1, "全景": 1.03, "远景": 1 } as Record<string, number>)[framing] ?? 1.1;
  }
  let storyShots: StoryShot[] = [];
  let activeStoryShot = 0;
  let uploadedImageDataUrl = "";
  let uploadedImageName = "";
  let posterTitle = "";
  let posterFooter = "";
  let posterTheme: "original" | "sunrise" | "ocean" = "original";
  let photoFocus: "center" | "top" | "bottom" = "center";
  let posterTitleScale = 1;
  let posterBodyScale = 1;
  let posterMotionPlaying = false;
  let posterMotionBusy = false;
  let posterMotionUrl = "";
  type PosterFormatId = "portrait" | "square" | "story";
  type PosterFormat = { id: PosterFormatId; name: string; ratio: string; label: string; width: number; height: number };
  const POSTER_FORMATS: PosterFormat[] = [
    { id: "portrait", name: "社交图文", ratio: "4:5", label: "4:5", width: 1080, height: 1350 },
    { id: "square", name: "方形贴文", ratio: "1:1", label: "1:1", width: 1080, height: 1080 },
    { id: "story", name: "短视频封面", ratio: "9:16", label: "9:16", width: 1080, height: 1920 },
  ];
  let posterFormat: PosterFormatId = "portrait";
  type PublishPlatform = "moments" | "rednote" | "douyin";
  let publishPlatform: PublishPlatform = "moments";
  $: posterSize = POSTER_FORMATS.find((format) => format.id === posterFormat) ?? POSTER_FORMATS[0];
  type MessageAction = { text: string; owner: string; deadline: string; done: boolean };
  type CommitmentSignal = { evidence: string; owner: string; kind: string; amount: string; deadline: string };
  type MessageReadout = { requests: string[]; dates: string[]; amounts: string[]; cautions: string[]; nextSteps: string[]; actions: MessageAction[]; commitments: CommitmentSignal[] };
  let smartReadout: MessageReadout | null = null;
  $: completedActions = smartReadout?.actions.filter((item) => item.done).length ?? 0;

  function actionListText(): string {
    if (!smartReadout?.actions.length) return "这段消息没有识别到明确待办，请人工确认。";
    return "【从对话整理的行动清单】\n" + smartReadout.actions.map((item, index) => `${item.done ? "[已完成]" : "[待处理]"} ${index + 1}. ${item.text}\n负责人：${item.owner}${item.deadline ? `；时间：${item.deadline}` : "；时间：待确认"}`).join("\n\n") + "\n\n注：这是对原消息的辅助提取，请核对后再执行。";
  }

  async function copyActionList(): Promise<void> {
    if (!smartReadout) return;
    try { await navigator.clipboard.writeText(actionListText()); notice = "行动清单已复制，可以贴进备忘录或工作群。"; }
    catch { notice = "复制权限不可用，请手动选中行动清单内容。"; }
  }

  function inspectIncomingMessage(message: string): MessageReadout {
    const sentences = message.split(/(?<=[。！？!?；;\n])/).map((part) => part.trim()).filter(Boolean);
    const unique = (values: string[]) => [...new Set(values)].slice(0, 4);
    const requests = unique(sentences.filter((part) => /(请|麻烦|需要|能否|可以|是否|请问|帮我|确认|发给|提供|安排|处理|回复|完成|提交|付款|转账|寄出|预约|补充|告诉我)/.test(part)));
    const datePattern = /今天|明天|后天|本周[一二三四五六日天]|下周[一二三四五六日天]|月底|月初|\d{1,2}月\d{1,2}[日号]|\d{4}[年/-]\d{1,2}[月/-]\d{1,2}日?/g;
    const amountPattern = /(?:¥|￥|人民币|RMB|USD|\$)\s?\d[\d,]*(?:\.\d{1,2})?\s?(?:元|块)?|\d[\d,]*(?:\.\d{1,2})?\s?(?:元|块钱)/gi;
    const dates = unique(message.match(datePattern) ?? []);
    const amounts = unique(message.match(amountPattern) ?? []);
    const cautions = unique(sentences.filter((part) => /(尽快|马上|立即|截止|逾期|最后期限|违约|退款|投诉|付款|转账|定金|尾款|押金|合同|赔偿)/.test(part)));
    const actions: MessageAction[] = requests.map((text) => {
      const owner = /^(我|我们|本人)/.test(text) ? "对方" : /^(你|请你|麻烦你|帮我)/.test(text) ? "你" : "待确认";
      const deadline = (text.match(datePattern) ?? [])[0] ?? "";
      return { text, owner, deadline, done: false };
    });
    const commitmentPattern = /(我会|我来|我负责|我们会|我们负责|会在|预计|安排在|已经付|已付|付了|转账|尾款|定金|交付|发货|寄出|退款|到账|完成|提交|提供|确认)/;
    const commitments: CommitmentSignal[] = unique(sentences.filter((part) => commitmentPattern.test(part))).slice(0, 6).map((evidence) => {
      const owner = /^(我|我们|本人)/.test(evidence) ? "对方" : /^(你|请你|麻烦你|帮我)/.test(evidence) ? "你" : "待确认";
      const amount = (evidence.match(amountPattern) ?? [])[0] ?? "";
      const deadline = (evidence.match(datePattern) ?? [])[0] ?? "";
      const kind = /(付款|转账|尾款|定金|退款|到账|金额|费用)/.test(evidence) ? "款项" : /(交付|发货|寄出|提供|提交|完成)/.test(evidence) ? "交付" : "承诺 / 安排";
      return { evidence, owner, kind, amount, deadline };
    });
    const nextSteps: string[] = [];
    if (actions.length) nextSteps.push("把下面的行动清单逐项核对；负责人不明确的先问清楚，不要默认自己承担。");
    if (dates.length) nextSteps.push("先确认时间点和截止日期，避免只回复“尽快”。");
    if (amounts.length) nextSteps.push("核对金额、币种和收款对象，不要只凭消息直接付款。");
    if (requests.length) nextSteps.push("逐项回应对方明确提出的事项；暂时做不到的，给出真实可行的时间。");
    if (!nextSteps.length) nextSteps.push("先确认对方最希望你回答的一件事，再决定是否承诺。");
    if (commitments.length) nextSteps.push("重点核对下面的承诺与款项线索；它们只是原文摘录，不代表已经履行或形成欠款。");
    return { requests, dates, amounts, cautions, nextSteps, actions, commitments };
  }

  function useFollowupDraft(): void {
    if (!smartReadout?.commitments.length) return;
    const lines = smartReadout.commitments.map((item, index) => `${index + 1}. ${item.kind}：${item.evidence}`);
    output = "你好，想跟进一下我们之前沟通的事项，避免双方遗漏：\n\n" + lines.join("\n") + "\n\n麻烦你帮忙确认一下目前进度、对应负责人，以及预计完成 / 到账时间。如果实际安排有变化，也请直接告诉我，我们好同步调整。涉及金额和交付内容请以双方确认的记录为准。谢谢！";
    notice = "已根据原文线索生成跟进草稿；发送前请核对双方承诺和金额。";
  }

  const MODES: Array<{ id: TaskMode; label: string; description: string }> = [
    { id: "smart", label: "智能回", description: "粘贴对方发来的内容，本地识别常见意图，先给你一条稳妥回复。" },
    { id: "reply", label: "回消息", description: "委婉拒绝、催款、确认、道歉、感谢，按意图和语气生成。" },
    { id: "post", label: "发动态", description: "把一件事整理成朋友圈或社交平台文案。" },
    { id: "quote", label: "做报价", description: "把服务范围、价格和边界整理成清楚的报价。" },
    { id: "promo", label: "店铺宣", description: "给产品或服务生成真实、不夸大的推广文案。" },
    { id: "lead", label: "找客户", description: "把你的服务写成一条自然的客户私信，附带低压力的下一步。" },
    { id: "sell", label: "卖闲置", description: "把闲置物品整理成清楚可信、能直接发布的商品描述。" },
    { id: "job", label: "求职", description: "把真实经历整理成求职自我介绍和面试回答。" },
    { id: "complaint", label: "维权", description: "按时间、事实、诉求整理一份冷静清楚的沟通文本。" },
    { id: "split", label: "AA分账", description: "输入总金额和人数，算出每人应付金额及可发送提醒。" },
    { id: "meal", label: "吃什么", description: "不再纠结吃什么，直接给你一份简单菜单和备料清单。" },
    { id: "worth", label: "值不值", description: "把总价换算成每次使用成本，少一点冲动消费。" },
    { id: "invite", label: "约朋友", description: "把邀约说得自然，不尴尬，也给对方留余地。" },
    { id: "surprise", label: "造惊喜", description: "生日、纪念日、节日、约会、道歉或犒劳自己：生成能马上执行的安排、心意和话术。" },
    { id: "reset", label: "缓一缓", description: "把乱糟糟的状态拆成一个现在就能做的小动作。" },
    { id: "spark", label: "灵感", description: "从八类人类需求中随机抽取一个小惊喜，立即生成专属图片和行动点子。" },
  ];
  const REPLY_INTENTS: Array<{ id: ReplyIntent; label: string }> = [
    { id: "decline", label: "委婉拒绝" }, { id: "followup", label: "催款 / 跟进" },
    { id: "confirm", label: "确认安排" }, { id: "apologize", label: "道歉补救" }, { id: "thanks", label: "感谢回应" },
  ];
  function clean(value: string): string {
    return value.trim().replace(/[\u0000-\u001f]/g, " ").replace(/\s+/g, " ");
  }
  function invalidateOutput(): void {
    stopExperience();
    output = "";
    notice = "";
    smartReadout = null;
  }
  function resetForMode(): void {
    invalidateOutput();
    subject = "";
    detail = "";
    price = "";
    cost = "";
    uses = "";
    audience = "";
    tone = "warm";
    replyIntent = "decline";
  }
  const LIFE_SPARKS = [
    { category: "爱情与亲密关系", title: "把喜欢说得刚刚好", body: "挑一件对方最近认真做过的小事，告诉TA你记住了。具体的欣赏，比夸张的情话更容易让人心动。", action: "发出一句真诚、不索取回应的感谢。" },
    { category: "个人状态与自信", title: "给今天换一个主角感", body: "从衣柜里选一件让你站直、走路更有底气的单品，围绕它搭配。舒服、合身、像自己，就是好看。", action: "穿上那套让自己感觉最好的衣服。" },
    { category: "节日与仪式感", title: "提前制造一个小小纪念", body: "找一张旧照片，写下当时你最珍惜的一个细节。把平凡日子变成值得保存的记忆。", action: "做一张专属纪念卡，发给那个重要的人。" },
    { category: "日常生活", title: "把一个小麻烦清零", body: "选一个总让你分心的小问题，只花十分钟处理它。生活的轻松感，常常来自这些微小的清理。", action: "现在就完成一件十分钟内能结束的小事。" },
    { category: "社交与人际关系", title: "重新连接一个老朋友", body: "不用寒暄很久，发一张你们共同经历的照片，或者提起一件你还记得的小事。", action: "给一个想念的人发一句自然的问候。" },
    { category: "成长与成就", title: "完成一个看得见的小胜利", body: "把一个大目标缩小到二十五分钟能完成的第一步。先获得一次真实的完成感，再决定下一步。", action: "开一个二十五分钟计时，只做这一件事。" },
    { category: "情绪与自我照顾", title: "给自己一个温柔的暂停", body: "离开屏幕，喝点水，听一首熟悉的歌。此刻不需要证明什么，先把自己照顾好。", action: "暂停十分钟，不处理任何非紧急消息。" },
    { category: "娱乐与新鲜感", title: "来一场三分钟脑洞挑战", body: "随便选一个身边物品，想出它三种完全意想不到的新用途。越离谱越好，先让大脑玩起来。", action: "把最有趣的答案发给朋友，看看谁更有创意。" },
  ];

  function buildSpark(): void {
    mode = "spark";
    subject = "";
    detail = "";
    audience = "";
    price = "";
    cost = "";
    uses = "";
    const spark = LIFE_SPARKS[Math.floor(Math.random() * LIFE_SPARKS.length)];
    subject = spark.title;
    output = "【" + spark.category + "】\n\n" + spark.title + "\n\n" + spark.body + "\n\n现在就做： " + spark.action + "\n\n不需要准备完美，先开始就很好。";
    notice = "为你抽到一个现在就能开始的小惊喜。";
  }

  function build(): void {
    const what = clean(subject);
    const extra = clean(detail);
    const amount = Number(price);
    const expense = Number(cost);
    const polite = tone === "professional" ? "您好" : tone === "firm" ? "你好" : "嗨";
    let result = "";
    if (mode === "smart") {
      if (!what) { notice = "粘贴对方发来的消息；不方便粘贴时，也可以直接使用下方通用回复。"; return; }
      smartReadout = inspectIncomingMessage(what);
      const incoming = what.toLowerCase();
      if (/谢谢|感谢|辛苦了|多谢/.test(incoming)) result = tone === "professional" ? "不客气，这是我应该做的。后续如有需要，欢迎随时沟通。" : "不客气啦，能帮上忙就好！有需要再叫我～";
      else if (/抱歉|对不起|不好意思|失误|弄错/.test(incoming)) result = "谢谢你愿意说明情况，我收到你的信息了。我们先把问题和接下来怎么处理说清楚，一起把事情解决好。";
      else if (/付款|转账|款项|账单|结算|发票/.test(incoming)) result = "收到，我跟进一下这件事。麻烦你方便时确认目前进度和预计处理时间；如果还需要我补充资料，也请告诉我，谢谢。";
      else if (/多少钱|报价|价格|费用|预算/.test(incoming)) result = "谢谢咨询。我先把具体需求、交付范围和时间确认清楚，再给你一份明确报价，避免遗漏或产生误会。";
      else if (/有空|一起|邀请|周末|吃饭|喝咖啡|见面/.test(incoming)) result = "谢谢你邀请我呀！我先确认一下时间安排，确定后尽快回复你。";
      else if (/什么时候|几时|时间|进度|安排|确认/.test(incoming)) result = "收到，我看到了。我先核对一下时间和安排，再给你一个明确答复。";
      else result = tone === "firm" ? "收到你的消息。我会先核实相关情况，再回复明确的处理意见。" : tone === "professional" ? "您好，信息已收到。我先确认相关情况，核实后尽快向您回复。" : "收到，我理解你的意思了。我先确认一下具体情况，再给你明确答复。";
      if (extra) result += "\n\n补充说明：" + extra;
    } else if (mode === "reply") {
      const tail = extra ? "\n\n补充说明：" + extra : "";
      const drafts: Record<ReplyIntent, string> = {
        decline: tone === "firm" ? "谢谢你想到我。这件事我这次无法接下，为了不耽误你的安排，建议你尽快找更合适的人选。也请理解。" : tone === "professional" ? "感谢邀请。考虑到我目前的时间安排，这次暂时无法承接。为避免影响你的进度，建议尽早安排其他人选。感谢理解。" : "谢谢你想到我呀。我这次时间确实排不开，怕答应了又做不好耽误你，所以这次先不接啦。希望你顺顺利利找到合适的人！",
        followup: tone === "firm" ? "你好，跟进一下之前的款项 / 事项。目前还没有收到确认，请告知具体处理时间，便于我安排后续工作。谢谢。" : tone === "professional" ? "您好，想跟进一下此前沟通的款项 / 事项。麻烦您确认当前进度及预计处理时间；如需我补充资料，请直接告知。谢谢。" : "嗨，轻轻跟进一下之前那笔款项 / 事项，想确认下目前进度和大概安排时间。要是需要我补资料，随时跟我说哈，谢谢！",
        confirm: tone === "firm" ? "收到，按刚才确认的安排执行。如有变更，请提前告知。" : tone === "professional" ? "收到，安排已确认。我会按约定推进；如有调整，请及时同步。" : "收到啦，这样安排没问题。我这边按这个节奏准备，有变化我们再及时沟通～",
        apologize: tone === "firm" ? "这次是我处理不周，给你造成了影响，我向你道歉。我会先把问题处理好，并在确认后同步结果。" : tone === "professional" ? "很抱歉此次给您带来不便。问题由我负责跟进，我会优先处理，并在核实后向您反馈具体结果。" : "这次确实是我没处理好，给你添麻烦了，真的抱歉。我先把问题解决好，处理到哪一步也会及时告诉你。",
        thanks: tone === "professional" ? "感谢你的支持与提醒，这对我很有帮助。我会认真跟进，有进展再向你同步。" : "真的谢谢你愿意帮我 / 想到我，这份心意我收到了。也希望之后有机会好好回馈你！",
      };
      result = drafts[replyIntent] + tail;
    } else if (mode === "post") {
      if (!what && !extra) { notice = "先写下你想分享的事情或一个关键词。"; return; }
      result = tone === "professional" ? "最近在推进一件事：" + (what || extra) + "。把过程记录下来，也把真实经验分享出来。每一步都算数。" : tone === "firm" ? (what || extra) + "。不追求一步到位，先做出来，再持续打磨。" : "最近有个小小的进展，想记录一下：" + (what || extra) + "。慢慢来，但没有停下来。把真实的过程分享出来，也给同样在努力的人一点参考。";
      if (extra && what) result += "\n\n" + extra;
      result += "\n\n#认真生活 #持续创造";
    } else if (mode === "quote") {
      if (!what || !Number.isFinite(amount) || amount <= 0) { notice = "填写服务内容和有效报价金额，才能生成准确报价。"; return; }
      const margin = Number.isFinite(expense) && cost.trim() !== "" && expense >= 0 ? amount - expense : null;
      const marginLine = margin === null ? "" : "\n预估直接成本：" + expense.toFixed(2) + "；预估毛利：" + margin.toFixed(2) + "（未计税费及其他间接成本）。";
      result = polite + "，关于「" + what + "」，本次报价为 " + amount.toFixed(2) + "。\n\n交付范围：" + (extra || "以双方最终确认的需求清单为准") + "。\n\n报价说明：超出已确认范围的新增需求，先沟通工作量与费用，再安排执行。付款节点、交付日期及修改次数请在确认前补充约定。" + marginLine + "\n\n如果你确认这个范围，我可以再整理正式的项目清单和合作安排。";
    } else if (mode === "promo") {
      if (!what) { notice = "填写产品或服务名称，再生成推广文案。"; return; }
      result = "最近想把「" + what + "」认真介绍给大家。\n\n" + (extra || "如果你正好有相关需求，可以先来了解一下适不适合自己。") + "\n\n不夸大效果，也不催你下单。想了解具体内容、价格或适用情况，欢迎私信我，我把真实信息发给你。";
      if (price.trim() && Number.isFinite(amount) && amount >= 0) result += "\n\n参考价格：" + amount.toFixed(2) + "。";
    } else if (mode === "lead") {
      const target = clean(audience);
      if (!what || !target) { notice = "填写你提供的服务，以及你想帮助哪类人。"; return; }
      result = "你好，打扰了。我提供「" + what + "」，主要面向「" + target + "」。\n\n" + (extra || "我希望先了解你目前遇到的实际问题，再判断是否能帮上忙。") + "\n\n如果你最近正好需要这类帮助，我可以先发你一份具体方案或样例，你觉得合适我们再继续聊；暂时不需要也完全没关系。\n\n—— 发出前记得补上你的真实姓名、作品链接或案例（如有），没有的不要编造。";
    } else if (mode === "sell") {
      if (!what) { notice = "写下要出售的物品名称。"; return; }
      result = "【转让】" + what + "\n\n物品情况：" + (extra || "请补充真实使用情况、瑕疵和配件。") + "\n\n转让价格：" + (price.trim() && Number.isFinite(amount) && amount >= 0 ? amount.toFixed(2) + "（请补充币种）" : "可沟通（请按实际情况填写）") + "\n\n交易说明：支持当面验货 / 请按实际交易方式修改。欢迎先沟通细节，确认合适再交易。\n\n发布前请补充实物照片、所在地区、取货/邮寄方式；如有瑕疵请如实展示。"
    } else if (mode === "job") {
      if (!what || !extra) { notice = "填写目标岗位和一段真实经历或技能。"; return; }
      result = "您好，我想应聘「" + what + "」。\n\n我具备的相关经验 / 技能：" + extra + "。\n\n我希望把这些经验用于解决岗位中的实际问题，也愿意进一步介绍具体项目、承担的工作和结果。若方便，希望有机会沟通岗位要求及团队期待。\n\n面试准备提醒：准备一个真实案例，按“当时的问题—你负责的行动—实际结果—复盘”讲清楚；没有的数据不要编造。"
    } else if (mode === "complaint") {
      if (!what || !extra) { notice = "填写商家/服务对象，以及发生了什么事实。"; return; }
      result = "主题：关于「" + what + "」的情况反馈与处理请求\n\n您好，我需要就以下情况进行反馈：\n" + extra + "\n\n我的诉求：" + (audience || "请核实情况，并提出明确、可执行的处理方案。") + "\n\n如需核对，我可以提供订单、付款记录、沟通记录及相关照片。请告知负责人员和预计回复时间。谢谢。\n\n发送前请核对日期、订单信息和证据；保留原始记录。涉及法律时效或重大金额争议，请向当地消费者保护机构或专业人士核实。"
      if (price.trim() && Number.isFinite(amount) && amount >= 0) result += "\n\n涉及金额：" + amount.toFixed(2) + "（请补充币种）"
    } else if (mode === "split") {
      const people = Number(uses);
      if (!Number.isFinite(amount) || amount < 0 || !Number.isInteger(people) || people < 1) { notice = "填写有效总金额和至少 1 位参与人数。"; return; }
      const totalCents = Math.round(amount * 100);
      const baseCents = Math.floor(totalCents / people);
      const remainderCents = totalCents - baseCents * people;
      const baseShare = (baseCents / 100).toFixed(2);
      const finalShare = ((baseCents + remainderCents) / 100).toFixed(2);
      const splitNote = remainderCents ? "\n前 " + (people - 1) + " 人各付 " + baseShare + "，最后 1 人付 " + finalShare + "，确保总额完全对上。" : "\n每人支付金额相同。"
      result = "【聚会AA账单】\n总金额：" + amount.toFixed(2) + "\n参与人数：" + people + "\n每人约：" + (totalCents / people / 100).toFixed(2) + splitNote + "\n\n可直接发送：这次合计 " + amount.toFixed(2) + "，共 " + people + " 人。" + (remainderCents ? "前 " + (people - 1) + " 人各付 " + baseShare + "，最后 1 人付 " + finalShare + "。" : "每人 " + baseShare + "。") + "大家核对一下，有特殊消费我们再单独调整～"
    } else if (mode === "meal") {
      result = what
        ? "今天就用你手头的食材先做一顿简单饭：「" + what + "」。建议做法：先处理最难熟的食材，再加入易熟食材调味；主食搭配米饭或面条即可。\n\n备料提醒：先检查食材是否新鲜、是否有忌口或过敏；缺少的东西只补最必要的 1-2 样。"
        : "今日省心菜单：番茄炒蛋盖饭 + 清炒时蔬。\n\n备料：鸡蛋 2 个、番茄 2 个、当季青菜 1 把、大米适量。\n\n做法：先煮饭；番茄炒软后加入蛋液炒熟；青菜快速清炒。\n\n省钱提示：优先用家里已有食材，按个人忌口和过敏情况替换。";
    } else if (mode === "worth") {
      const count = Number(uses);
      if (!Number.isFinite(amount) || amount <= 0 || !Number.isFinite(count) || count <= 0) { notice = "填写总价和预计使用次数，才能计算每次成本。"; return; }
      const each = amount / count;
      result = "购买成本拆解\n\n总价：" + amount.toFixed(2) + "\n预计使用次数：" + count + "\n每次使用成本：" + each.toFixed(2) + "（与总价同币种）\n\n下单前再确认三件事：\n1. 这个使用次数是否现实？\n2. 家里是否已有能替代的东西？\n3. 如果 48 小时后仍觉得需要，是否仍在预算内？";
    } else if (mode === "invite") {
      if (!what) { notice = "写下想约对方做什么，例如喝咖啡、散步或看展。"; return; }
      result = (clean(audience) ? clean(audience) + "，" : "") + "最近想" + what + "，感觉你可能也会喜欢。你这周有空一起吗？时间可以按你方便的来；如果最近忙也完全没关系，下次再约～";
    } else if (mode === "surprise") {
      const occasion = what || "今天给重要的人一个小惊喜";
      const recipient = clean(audience) || "重要的人";
      const budgetText = price.trim() && Number.isFinite(amount) && amount >= 0 ? `预算上限：${amount.toFixed(2)}（按你填写的币种；不强迫花完）。` : "预算：默认零花费优先，不假设你需要购买东西。";
      const preferences = extra || "暂时不了解对方偏好，先选低压力、可撤回、不涉及隐私的方案。";
      const holiday = /(圣诞|Christmas)/i.test(occasion) ? "节日氛围：用一段专属回忆、一张手写卡片或共同播放的歌，避免临时购买不确定的商品。" : /(生日|纪念日|情人节|母亲节|父亲节|新年|春节|七夕|感恩节)/.test(occasion) ? "仪式感：把重点放在“我记得这一天”和具体细节，而不是礼物价格。" : "核心：让对方感到被认真想到，而不是被安排或被消费。";
      result = `【${occasion}｜一键惊喜方案】\n对象：${recipient}\n${budgetText}\n偏好 / 禁忌：${preferences}\n\n✨ 现在就能做（15分钟内）\n1. 找一张你们共同经历的照片，或回想一个只有你们懂的小细节。\n2. 写下一句具体感谢 / 欣赏，不用夸张，例如“我一直记得你当时……”。\n3. 发出下面这条邀请或心意；如果对方今天不方便，就把安排改到双方都舒服的时间。\n\n🎁 心意建议\nA. 零花费：语音留言 + 一段共同回忆 + 帮对方完成一件小事。\nB. 小预算：对方喜欢的饮品 / 点心 + 手写卡片；先确认忌口、过敏和偏好。\nC. 体验型：散步、一起做饭、看日落、在家电影夜；把选择权留给对方。\n\n🗓️ 简单安排\n先发消息确认对方时间 → 准备一个小细节 → 留出不赶时间的相处空间 → 结束时问问对方是否喜欢，下次按反馈调整。\n\n💬 可直接发送\n“${recipient}，${occasion}我想认真陪你过一下。不一定要很隆重，我更想安排一件你会喜欢、也让你舒服的事。你最近更想轻松休息、出去走走，还是吃点喜欢的？我来准备。\n\n${holiday}\n\n提醒：不按性别套模板，不假设对方喜欢鲜花、酒精、昂贵礼物或公开惊喜；先尊重对方偏好、预算、健康和时间。”`;
    } else if (mode === "spark") {
      const spark = LIFE_SPARKS[Math.floor(Math.random() * LIFE_SPARKS.length)];
      subject = spark.title;
      result = "【" + spark.category + "】\n\n" + spark.title + "\n\n" + spark.body + "\n\n现在就做：" + spark.action + "\n\n不需要准备完美，先开始就很好。";
    } else {
      const action = what || "喝一杯水，然后离开屏幕走两分钟";
      result = "先不用一次解决所有问题。现在只做一件很小的事：" + action + "。\n\n接下来：\n1. 把脑子里最吵的事情写成一句话。\n2. 选一个 5 分钟内能完成的动作。\n3. 做完就停一下，不要求今天把全部事情搞定。\n\n你不是必须马上变得很厉害，先让自己重新动起来就很好。";
    }
    output = result;
    notice = "成品已生成。检查事实和金额后，直接复制或分享。";
  }
  function handlePosterImage(event: Event): void {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp", "image/avif", "image/gif"].includes(file.type)) { notice = "请选择 JPG、PNG、WebP、AVIF 或 GIF 图片。"; input.value = ""; return; }
    if (file.size > 12 * 1024 * 1024) { notice = "图片不能超过 12 MB，请先压缩后再添加。"; input.value = ""; return; }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string") { notice = "图片读取失败，请换一张图片。"; return; }
      uploadedImageDataUrl = reader.result;
      uploadedImageName = file.name;
      notice = "照片已放进成品画布，下面的预览会即时更新。";
    };
    reader.onerror = () => { notice = "图片读取失败，请换一张图片。"; };
    reader.readAsDataURL(file);
  }

  function clearPosterImage(): void {
    uploadedImageDataUrl = "";
    uploadedImageName = "";
    notice = "已恢复原创渐变画布。";
  }

  function escapeSvg(value: string): string {
    return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&apos;");
  }

  function wrapPosterText(value: string, width: number, maxLines: number): string[] {
    const lines: string[] = [];
    let line = "";
    for (const char of Array.from(value.replace(/\s+/g, " ").trim())) {
      if (line.length >= width && char !== "，" && char !== "。" && char !== "！" && char !== "？") {
        lines.push(line);
        line = "";
        if (lines.length >= maxLines) break;
      }
      line += char;
    }
    if (line && lines.length < maxLines) lines.push(line);
    return lines;
  }

  const BRAND_POSTER_PALETTE = { start: "#203b35", end: "#101b1a", accent: "#d8c49a", glow: "#789b88" };
  const POSTER_PALETTES = Object.fromEntries(
    MODES.map(({ id }) => [id, BRAND_POSTER_PALETTE]),
  ) as Record<TaskMode, typeof BRAND_POSTER_PALETTE>;

  function makePosterSvg(content: string, titleOverride: string, footerOverride: string, theme: "original" | "sunrise" | "ocean", focus: "center" | "top" | "bottom", width: number, height: number): string {
    const basePalette = POSTER_PALETTES[mode];
    const palette = theme === "sunrise"
      ? { ...basePalette, start: "#493a30", end: "#1c1a18", accent: "#e2c49b", glow: "#a88968" }
      : theme === "ocean"
        ? { ...basePalette, start: "#263e43", end: "#111c20", accent: "#c5d7cc", glow: "#6f9993" }
        : basePalette;
    const modeLabel = MODES.find((item) => item.id === mode)?.label ?? "生活灵感";
    const titleLines = wrapPosterText(clean(titleOverride) || clean(subject) || modeLabel, Math.max(7, Math.round(10 / posterTitleScale)), 2);
    const bodyLines = wrapPosterText(content.replace(/【[^】]*】/g, "").replace(/\s+/g, " "), Math.max(16, Math.round(24 / posterBodyScale)), 7);
    const title = titleLines.map((line, index) => '<tspan x="92" dy="' + (index === 0 ? 0 : 78) + '">' + escapeSvg(line) + "</tspan>").join("");
    const body = bodyLines.map((line, index) => '<tspan x="96" dy="' + (index === 0 ? 0 : 48) + '">' + escapeSvg(line) + "</tspan>").join("");
    const photoAspect = focus === "top" ? "xMidYMin slice" : focus === "bottom" ? "xMidYMax slice" : "xMidYMid slice";
    const logoY = Math.round(height * 0.11);
    const titleY = Math.round(height * 0.245);
    const dividerY = Math.round(height * 0.37);
    const bodyY = Math.round(height * 0.437);
    const footerY = Math.round(height * 0.893);
    const bottomRuleY = height - 92;
    const backdrop = uploadedImageDataUrl
      ? '<image href="' + uploadedImageDataUrl + '" x="0" y="0" width="' + width + '" height="' + height + '" preserveAspectRatio="' + photoAspect + '"/><defs><linearGradient id="photoShade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#07111d" stop-opacity=".18"/><stop offset=".42" stop-color="#07111d" stop-opacity=".58"/><stop offset="1" stop-color="#07111d" stop-opacity=".94"/></linearGradient></defs><rect width="' + width + '" height="' + height + '" fill="url(#photoShade)"/>'
      : '<rect width="' + width + '" height="' + height + '" fill="url(#bg)"/><circle cx="' + Math.round(width * 0.83) + '" cy="' + Math.round(height * 0.16) + '" r="420" fill="url(#orb)"/><circle cx="130" cy="' + Math.round(height * 0.82) + '" r="360" fill="url(#orb)" opacity=".55"/>';
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + width + '" height="' + height + '" viewBox="0 0 ' + width + ' ' + height + '"><defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="' + palette.start + '"/><stop offset="1" stop-color="' + palette.end + '"/></linearGradient><radialGradient id="orb"><stop stop-color="' + palette.glow + '" stop-opacity=".8"/><stop offset="1" stop-color="' + palette.glow + '" stop-opacity="0"/></radialGradient></defs>' + backdrop + '<path d="M72 92H1008M72 ' + bottomRuleY + 'H1008" stroke="' + palette.accent + '" stroke-opacity=".48" stroke-width="2"/><text x="92" y="' + logoY + '" fill="' + palette.accent + '" font-family="Arial,sans-serif" font-size="28" letter-spacing="7">MAGIC BUTTON · YOUR MOMENT</text><text x="92" y="' + titleY + '" fill="#fff8ef" font-family="Arial, sans-serif" font-size="' + Math.round(76 * posterTitleScale) + '" font-weight="700" letter-spacing="-2">' + title + '</text><path d="M96 ' + dividerY + 'H250" stroke="' + palette.accent + '" stroke-width="8" stroke-linecap="round"/><text x="96" y="' + bodyY + '" fill="#f8f1e8" font-family="Arial, sans-serif" font-size="' + Math.round(35 * posterBodyScale) + '">' + body + '</text><text x="92" y="' + footerY + '" fill="' + palette.accent + '" font-family="Arial, sans-serif" font-size="27">' + escapeSvg(clean(footerOverride) || "把念头，变成美好的事情。") + '</text><text x="988" y="' + (height - 48) + '" text-anchor="end" fill="#ffffff" fill-opacity=".72" font-family="Arial,sans-serif" font-size="20" letter-spacing="3">MAGIC BUTTON</text></svg>';
  }

  const POSTER_THEMES: Array<{ id: "original" | "sunrise" | "ocean"; name: string; mood: string }> = [
    { id: "original", name: "原色", mood: "沉静" },
    { id: "sunrise", name: "暖调", mood: "温暖" },
    { id: "ocean", name: "青调", mood: "清爽" },
  ];
  $: posterVariants = output
    ? POSTER_FORMATS.map((format) => ({
        ...format,
        dataUrl: "data:image/svg+xml;charset=utf-8," + encodeURIComponent(makePosterSvg(output, posterTitle, posterFooter, posterTheme, photoFocus, format.width, format.height)),
      }))
    : [];
  $: posterStyleVariants = output
    ? POSTER_THEMES.map((theme) => ({
        ...theme,
        dataUrl: "data:image/svg+xml;charset=utf-8," + encodeURIComponent(makePosterSvg(output, posterTitle, posterFooter, theme.id, photoFocus, posterSize.width, posterSize.height)),
      }))
    : [];
  $: posterDataUrl = posterVariants.find((variant) => variant.id === posterFormat)?.dataUrl ?? "";

  async function createPosterPng(formatId: PosterFormatId = posterFormat): Promise<Blob | null> {
    const format = POSTER_FORMATS.find((item) => item.id === formatId);
    const variant = posterVariants.find((item) => item.id === formatId);
    if (!format || !variant?.dataUrl) return null;
    return await new Promise((resolve) => {
      const image = new Image();
      image.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = format.width;
        canvas.height = format.height;
        const context = canvas.getContext("2d");
        if (!context) { resolve(null); return; }
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(resolve, "image/png");
      };
      image.onerror = () => resolve(null);
      image.src = variant.dataUrl;
    });
  }

  async function downloadPoster(formatId: PosterFormatId = posterFormat): Promise<void> {
    const format = POSTER_FORMATS.find((item) => item.id === formatId);
    if (!format) return;
    const blob = await createPosterPng(formatId);
    if (!blob) { notice = "图片生成失败，请稍后重试。"; return; }
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "神奇的按钮-" + format.ratio + "-" + format.name + ".png";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    notice = format.name + " " + format.ratio + " 成品已保存为 PNG（" + format.width + " × " + format.height + "）。";
  }

  async function savePosterMotion(): Promise<void> {
    if (posterMotionBusy || !posterDataUrl) return;
    if (typeof MediaRecorder === "undefined" || !HTMLCanvasElement.prototype.captureStream) {
      notice = "当前浏览器不支持动态视频录制；仍可播放动态预览，也可保存高清 PNG。";
      return;
    }
    posterMotionBusy = true;
    notice = "正在制作 5 秒轻镜头动态短片…";
    try {
      const image = new Image();
      image.src = posterDataUrl;
      await new Promise<void>((resolve, reject) => {
        image.onload = () => resolve();
        image.onerror = () => reject(new Error("poster_image_load_failed"));
      });
      const canvas = document.createElement("canvas");
      canvas.width = posterSize.width;
      canvas.height = posterSize.height;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("canvas_context_unavailable");
      const stream = canvas.captureStream(30);
      const mimeType = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].find((type) => MediaRecorder.isTypeSupported(type));
      if (!mimeType) { stream.getTracks().forEach((track) => track.stop()); throw new Error("webm_codec_unavailable"); }
      const recorder = new MediaRecorder(stream, { mimeType });
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      const recorded = new Promise<Blob>((resolve, reject) => {
        recorder.onerror = () => reject(new Error("media_recorder_failed"));
        recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType }));
      });
      const startedAt = performance.now();
      let frame = 0;
      const draw = (now: number) => {
        const progress = Math.min(1, (now - startedAt) / 5000);
        const scale = 1.015 + Math.sin(progress * Math.PI * 2) * 0.018;
        const drift = Math.sin(progress * Math.PI * 2) * canvas.width * 0.006;
        context!.setTransform(1, 0, 0, 1, 0, 0);
        context!.fillStyle = "#080d14";
        context!.fillRect(0, 0, canvas.width, canvas.height);
        context!.translate(canvas.width / 2 + drift, canvas.height / 2);
        context!.scale(scale, scale);
        context!.drawImage(image, -canvas.width / 2, -canvas.height / 2, canvas.width, canvas.height);
        context!.setTransform(1, 0, 0, 1, 0, 0);
        if (progress < 1) frame = requestAnimationFrame(draw);
        else recorder.stop();
      };
      recorder.start(200);
      frame = requestAnimationFrame(draw);
      const blob = await recorded;
      cancelAnimationFrame(frame);
      stream.getTracks().forEach((track) => track.stop());
      if (!blob.size) throw new Error("empty_video_blob");
      if (posterMotionUrl) URL.revokeObjectURL(posterMotionUrl);
      posterMotionUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = posterMotionUrl;
      link.download = "神奇的按钮-动态海报.webm";
      link.click();
      notice = "动态短片已保存为 WebM，可直接播放或发送。";
    } catch (error) {
      notice = error instanceof Error && error.message === "webm_codec_unavailable"
        ? "当前浏览器没有可用的 WebM 编码器；动态预览和 PNG 保存仍可使用。"
        : "动态短片制作失败，请使用高清 PNG 成品；没有生成空文件。";
    } finally {
      posterMotionBusy = false;
    }
  }

  function buildStoryShots(): void {
    const source = output.trim();
    const sentences = source.split(/(?<=[。！？!?；;])\s*|\n+/).map((part) => part.trim()).filter((part) => part.length > 5);
    const chunks = sentences.length ? sentences : [source || "把一个真实的小想法，变成今天就能完成的行动。"];
    const stages = [
      { label: "开场钩子", framing: "特写", movement: "快速推近", transition: "直接切", visual: "从最有冲击力的细节切入，快速推近主体，第一秒就让观众知道这条视频和自己有关。" },
      { label: "痛点现场", framing: "中景", movement: "轻微横移", transition: "动作匹配", visual: "用生活化近景呈现问题发生的瞬间，保留真实环境细节。" },
      { label: "关键发现", framing: "近景", movement: "缓慢推近", transition: "叠化", visual: "切到主体或关键物件的特写，画面留白给字幕，让核心观点清晰出现。" },
      { label: "行动方法", framing: "中近景", movement: "跟随拍摄", transition: "节奏切", visual: "用连续动作或前后对比展示具体做法，节奏明快，每个动作对应一句短字幕。" },
      { label: "收尾记忆点", framing: "全景", movement: "缓慢拉远", transition: "淡出", visual: "镜头缓慢拉远或定格在完成后的结果，留下一个自然、不强迫的行动邀请。" },
    ];
    storyShots = stages.map((stage, index) => {
      const sourceLine = chunks[Math.min(index, chunks.length - 1)] || chunks[chunks.length - 1];
      const voice = index === 0 && sourceLine.length > 58 ? sourceLine.slice(0, 58) + "…" : sourceLine;
      return { id: index + 1, label: stage.label, visual: stage.visual, voice, subtitle: voice.replace(/[。！？!?；;]+$/g, "").slice(0, 28), seconds: index === 0 ? 3 : index === 4 ? 4 : 5, framing: stage.framing, movement: stage.movement, transition: stage.transition, assetDataUrl: "", assetName: "" };
    });
    activeStoryShot = 0;
  }

  function moveStoryShot(index: number, offset: number): void {
    const target = index + offset;
    if (target < 0 || target >= storyShots.length) return;
    const next = [...storyShots];
    const [shot] = next.splice(index, 1);
    next.splice(target, 0, shot);
    storyShots = next;
    activeStoryShot = target;
    notice = "镜头顺序已更新，导出时会按新时间线剪辑。";
  }

  function handleStoryShotDragStart(event: DragEvent, shotId: number): void {
    draggedStoryShotId = shotId;
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", String(shotId));
    }
  }

  function handleStoryShotDrop(event: DragEvent, targetId: number): void {
    event.preventDefault();
    const sourceId = Number(event.dataTransfer?.getData("text/plain") || draggedStoryShotId);
    draggedStoryShotId = null;
    if (!Number.isFinite(sourceId) || sourceId === targetId) return;
    const sourceIndex = storyShots.findIndex((shot) => shot.id === sourceId);
    const targetIndex = storyShots.findIndex((shot) => shot.id === targetId);
    if (sourceIndex < 0 || targetIndex < 0) return;
    const next = [...storyShots];
    const [shot] = next.splice(sourceIndex, 1);
    next.splice(targetIndex, 0, shot);
    storyShots = next;
    activeStoryShot = targetIndex;
    notice = "已拖动重排故事镜头，最终 MP4 会按新顺序剪辑。";
  }

  function stopStoryboardPreview(): void {
    storyboardAutoPlaying = false;
    if (storyboardAutoPlayTimer !== null) {
      window.clearTimeout(storyboardAutoPlayTimer);
      storyboardAutoPlayTimer = null;
    }
  }

  function scheduleStoryboardPreview(): void {
    if (!storyboardAutoPlaying || storyShots.length < 2) return;
    const current = storyShots[activeStoryShot];
    const duration = Math.max(2, Math.min(15, Number(current?.seconds) || 3)) * 1000;
    storyboardAutoPlayTimer = window.setTimeout(() => {
      activeStoryShot = (activeStoryShot + 1) % storyShots.length;
      scheduleStoryboardPreview();
    }, duration);
  }

  function toggleStoryboardPreview(): void {
    if (storyboardAutoPlaying) {
      stopStoryboardPreview();
      return;
    }
    if (storyShots.length < 2) return;
    storyboardAutoPlaying = true;
    scheduleStoryboardPreview();
  }

  function duplicateStoryShot(index: number): void {
    const source = storyShots[index];
    if (!source || storyShots.length >= 24) return;
    const duplicate = { ...source, id: Math.max(0, ...storyShots.map((shot) => shot.id)) + 1, label: source.label + " 副本" };
    const next = [...storyShots];
    next.splice(index + 1, 0, duplicate);
    storyShots = next;
    activeStoryShot = index + 1;
    notice = "已复制镜头，可独立修改画面、旁白和时长。";
  }

  function removeStoryShot(index: number): void {
    if (storyShots.length <= 1 || !storyShots[index]) return;
    storyShots = storyShots.filter((_, shotIndex) => shotIndex !== index);
    activeStoryShot = Math.min(index, storyShots.length - 1);
    notice = "镜头已从时间线移除，后续镜头自动前移。";
  }

  function handleShotImage(event: Event, index: number): void {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file || !storyShots[index]) return;
    if (!["image/jpeg", "image/png", "image/webp", "image/avif", "image/gif"].includes(file.type)) { notice = "分镜素材请选择 JPG、PNG、WebP、AVIF 或 GIF。"; input.value = ""; return; }
    if (file.size > 12 * 1024 * 1024) { notice = "单张分镜图片不能超过 12 MB。"; input.value = ""; return; }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string") { notice = "素材读取失败，请换一张图片。"; return; }
      storyShots[index].assetDataUrl = reader.result;
      storyShots[index].assetName = file.name;
      storyShots = [...storyShots];
      notice = "镜头 " + storyShots[index].id + " 已加入专属素材，预览已更新。";
    };
    reader.onerror = () => { notice = "素材读取失败，请换一张图片。"; };
    reader.readAsDataURL(file);
  }

  function clearShotImage(index: number): void {
    if (!storyShots[index]) return;
    storyShots[index].assetDataUrl = "";
    storyShots[index].assetName = "";
    storyShots = [...storyShots];
    notice = "已移除该镜头素材，恢复通用画面预览。";
  }

  $: storyboardCoveredAssets = storyShots.filter((shot) => Boolean(shot.assetDataUrl || uploadedImageDataUrl)).length;
  $: storyboardDedicatedAssets = storyShots.filter((shot) => Boolean(shot.assetDataUrl)).length;
  $: storyboardMissingAssets = storyShots.length - storyboardCoveredAssets;
  $: storyboardDuration = storyShots.reduce((sum, shot) => sum + Math.max(2, Math.min(15, Number(shot.seconds) || 0)), 0);

  function storyScriptText(): string {
    const title = clean(subject) || MODES.find((item) => item.id === mode)?.label || "生活灵感";
    return [
      "《" + title + "》竖屏短视频分镜脚本",
      "画幅：9:16｜预计时长：" + storyboardDuration + " 秒｜镜头数：" + storyShots.length,
      ...storyShots.map((shot) => [
        "镜头 " + shot.id + " · " + shot.label + " · " + shot.seconds + " 秒",
        "景别：" + shot.framing + "｜运镜：" + shot.movement + "｜转场：" + shot.transition,
        "画面：" + shot.visual, "旁白：" + shot.voice, "字幕：" + shot.subtitle,
        "素材：" + (shot.assetName || (uploadedImageDataUrl ? "通用照片：" + (uploadedImageName || "用户照片") : "待拍摄/待补素材")),
      ].join("\n")),
      "制作要求：真实克制，不虚构数据或经历；普通话/粤语按工坊设置合成，字幕与旁白逐镜对应。逐镜图片将直接写入本机素材目录；缺图镜头使用本工作台生成的文字视觉卡。",
    ].join("\n\n");
  }

  async function copyStoryScript(): Promise<void> {
    if (!storyShots.length) return;
    try { await navigator.clipboard.writeText(storyScriptText()); notice = "完整分镜脚本已复制，可交给剪辑或配音使用。"; }
    catch { notice = "复制权限不可用，请选中分镜内容手动复制。"; }
  }

  async function copyStoryShot(shot: StoryShot): Promise<void> {
    const text = "镜头 " + shot.id + " · " + shot.label + "（" + shot.seconds + " 秒）\n画面：" + shot.visual + "\n旁白：" + shot.voice + "\n字幕：" + shot.subtitle;
    try { await navigator.clipboard.writeText(text); notice = "镜头 " + shot.id + " 已复制。"; }
    catch { notice = "复制权限不可用，请手动复制当前镜头。"; }
  }

  function makeVideoFromResult(): void {
    if (!output.trim()) { notice = "先生成或写入一段内容，再制作分镜。"; return; }
    buildStoryShots();
    showVideoStudio = false;
    videoRequest = null;
    notice = "已拆成 5 个可编辑镜头。先检查画面、旁白和字幕，再决定是否生成 MP4。";
  }

  let storyboardRenderBusy = false;
  let storyboardRenderMessage = "";
  let storyboardVideoUrl = "";
  let storyboardCaptionsUrl = "";
  let storyboardVideoTitle = "神奇的按钮-分镜成片.mp4";
  let storyboardSourceKey = "";
  let storyboardAutoPlaying = false;
  let storyboardAutoPlayTimer: number | null = null;
  let draggedStoryShotId: number | null = null;

  type LocalWritableFile = {
    createWritable: () => Promise<{ write: (data: Blob | string) => Promise<void>; close: () => Promise<void> }>;
  };
  type LocalDirectory = {
    getDirectoryHandle: (name: string, options?: { create?: boolean }) => Promise<LocalDirectory>;
    getFileHandle: (name: string, options?: { create?: boolean }) => Promise<LocalWritableFile>;
  };

  async function imageAsJpeg(
    dataUrl: string,
    framingScale = 1,
    focus: "center" | "top" | "bottom" = "center",
  ): Promise<Blob> {
    const response = await fetch(dataUrl);
    if (!response.ok) throw new Error("读取镜头图片失败");
    const source = await response.blob();
    const bitmap = await createImageBitmap(source);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = 1080;
      canvas.height = 1920;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("浏览器无法处理这张图片");
      const targetAspect = canvas.width / canvas.height;
      const sourceAspect = bitmap.width / bitmap.height;
      let cropWidth = bitmap.width;
      let cropHeight = bitmap.height;
      if (sourceAspect > targetAspect) cropWidth = bitmap.height * targetAspect;
      else cropHeight = bitmap.width / targetAspect;
      const zoom = Math.max(1, Math.min(1.6, framingScale));
      cropWidth /= zoom;
      cropHeight /= zoom;
      const cropX = (bitmap.width - cropWidth) / 2;
      const focusPoint = focus === "top" ? 0 : focus === "bottom" ? 1 : 0.5;
      const cropY = (bitmap.height - cropHeight) * focusPoint;
      context.drawImage(bitmap, cropX, cropY, cropWidth, cropHeight, 0, 0, canvas.width, canvas.height);
      return await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("图片转换失败")), "image/jpeg", 0.92);
      });
    } finally {
      bitmap.close();
    }
  }

  async function shotFrameAsJpeg(shot: StoryShot, index: number): Promise<Blob> {
    const image = shot.assetDataUrl || uploadedImageDataUrl;
    if (image) return imageAsJpeg(image, framingPreviewScale(shot.framing), shot.assetDataUrl ? "center" : photoFocus);
    const canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 1920;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("浏览器无法绘制镜头视觉卡");
    const palette = ["#203b35", "#101b1a", "#789b88"] as const;
    const glowX = [760, 850, 940][index % 3];
    const gradient = context.createLinearGradient(0, 0, 1080, 1920);
    gradient.addColorStop(0, palette[0]);
    gradient.addColorStop(1, palette[1]);
    context.fillStyle = gradient;
    context.fillRect(0, 0, 1080, 1920);
    const glow = context.createRadialGradient(glowX, 340, 20, glowX, 340, 760);
    glow.addColorStop(0, palette[2] + "66");
    glow.addColorStop(1, palette[2] + "00");
    context.fillStyle = glow;
    context.fillRect(0, 0, 1080, 1920);
    context.fillStyle = palette[2];
    context.font = "600 26px Arial, sans-serif";
    context.fillText("MAGIC BUTTON  /  FILM", 92, 132);
    context.fillRect(92, 178, 150, 7);
    context.fillStyle = "#fff8ef";
    context.font = "700 76px Arial, sans-serif";
    context.fillText("0" + shot.id + "  " + shot.label, 92, 390, 890);
    context.font = "700 62px Arial, sans-serif";
    const headline = Array.from(shot.subtitle || shot.visual || "把想法变成行动");
    for (let line = 0; line < Math.min(4, Math.ceil(headline.length / 12)); line += 1) {
      context.fillText(headline.slice(line * 12, (line + 1) * 12).join(""), 92, 660 + line * 92, 890);
    }
    context.fillStyle = "#f4f0e8";
    context.globalAlpha = 0.78;
    context.font = "32px Arial, sans-serif";
    const detail = Array.from(shot.visual || "");
    for (let line = 0; line < Math.min(5, Math.ceil(detail.length / 24)); line += 1) {
      context.fillText(detail.slice(line * 24, (line + 1) * 24).join(""), 96, 1190 + line * 58, 880);
    }
    context.globalAlpha = 1;
    context.fillStyle = palette[2];
    context.font = "600 26px Arial, sans-serif";
    context.fillText(shot.framing + "  ·  " + shot.movement, 96, 1740);
    context.fillStyle = "#ffffff";
    context.globalAlpha = 0.7;
    context.font = "24px Arial, sans-serif";
    context.fillText("VISUAL CARD · 本镜头尚未添加照片", 96, 1810);
    context.globalAlpha = 1;
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("镜头视觉卡生成失败")), "image/jpeg", 0.92);
    });
  }

  async function launchStoryboardVideo(): Promise<void> {
    if (storyboardRenderBusy) return;
    if (!connected || !client) { storyboardRenderMessage = "请先连接本机视频工坊；素材不会上传到云端。"; return; }
    const narrationScript = storyShots.map((shot) => shot.voice.trim() || shot.subtitle.trim()).filter(Boolean).join(String.fromCharCode(10));
    if (narrationScript.length > 20000) { storyboardRenderMessage = "旁白内容过长，请精简至 20,000 字以内再制作。"; return; }
    const picker = (window as unknown as { showDirectoryPicker?: (options?: { mode?: "readwrite" }) => Promise<LocalDirectory> }).showDirectoryPicker;
    if (!picker) {
      storyboardRenderMessage = "当前浏览器不支持直接写入本机文件夹；请使用最新版 Edge 或 Chrome 打开本地工作台。";
      return;
    }
    storyboardRenderBusy = true;
    storyboardRenderMessage = narrationScript ? "请选择项目中的 data/video_sources 文件夹；将按镜头旁白合成声音。" : "请选择项目中的 data/video_sources 文件夹；当前没有旁白或字幕，本次将生成无语音画面。";
    try {
      const sourceKey = "magic_story_" + Date.now().toString(36);
      const rootHandle = await picker({ mode: "readwrite" });
      const sourceHandle = await rootHandle.getDirectoryHandle(sourceKey, { create: true });
      const manifestScenes: Array<Record<string, unknown>> = [];
      let exportedCount = 0;
      for (const [index, shot] of storyShots.entries()) {
        const jpeg = await shotFrameAsJpeg(shot, index);
        const filename = String(index + 1).padStart(2, "0") + "_shot.jpg";
        const fileHandle = await sourceHandle.getFileHandle(filename, { create: true });
        const writable = await fileHandle.createWritable();
        await writable.write(jpeg);
        await writable.close();
        manifestScenes.push({
          id: shot.id, label: shot.label, file: filename, seconds: Math.max(2, Math.min(15, Number(shot.seconds) || 2)),
          framing: shot.framing, movement: shot.movement, transition: shot.transition,
          visual: shot.visual, voice: shot.voice, subtitle: shot.subtitle, asset_source: shot.assetDataUrl || uploadedImageDataUrl ? "user_image" : "designed_story_card",
        });
        exportedCount += 1;
      }
      const manifest = {
        schema: "magic-button.storyboard.v1",
        title: clean(subject) || "神奇的按钮分镜成片",
        aspect_ratio: "9:16",
        planned_duration_seconds: storyboardDuration,
        scenes: manifestScenes,
      };
      const manifestHandle = await sourceHandle.getFileHandle("storyboard.json", { create: true });
      const manifestWriter = await manifestHandle.createWritable();
      await manifestWriter.write(JSON.stringify(manifest, null, 2));
      await manifestWriter.close();
      storyboardSourceKey = sourceKey;
      storyboardRenderMessage = exportedCount + " 张镜头图片已直接写入 data/video_sources/" + sourceKey + "；正在提交本地 FFmpeg / Remotion 成片任务…";
      const created = await client.createVideoProduct({
        mode: "local_assets",
        source: sourceKey,
        title: clean(subject) || "神奇的按钮分镜成片",
        aspect_ratio: "9:16",
        fps: 30,
        image_seconds: Math.max(0.5, Math.min(60, storyboardDuration / exportedCount)),
        audio_mode: "music",
        ...(narrationScript ? { narration_script: narrationScript } : {}),
        motion_profile: "brand_scene_transitions",
      });
      storyboardRenderMessage = "本地视频任务已提交（" + created.job.id.slice(0, 8) + "）；等待 Commander 与本地渲染器完成…";
      for (let attempt = 0; attempt < 1800; attempt += 1) {
        await new Promise<void>((resolve) => window.setTimeout(resolve, 2000));
        const snapshot = await client.videoJob(created.job.id);
        if (snapshot.job.worker_available === false && (snapshot.job.status === "queued" || snapshot.job.status === "running")) {
          throw new Error("任务记录已保存，但视频 Worker 当前不可用；素材仍保存在 " + sourceKey + "。");
        }
        if (snapshot.job.status === "failed" || snapshot.job.status === "cancelled") {
          throw new Error(snapshot.job.error || "本地视频制作失败；素材仍保存在 " + sourceKey + "。");
        }
        if (snapshot.job.status === "succeeded") {
          const product = snapshot.job.product;
          if (!product?.initiative_id || !product?.version_id) {
            throw new Error("渲染任务已结束，但没有返回可下载的成品版本编号。");
          }
          const videoBlob = await client.downloadVideo(product.initiative_id, product.version_id);
          if (storyboardVideoUrl) URL.revokeObjectURL(storyboardVideoUrl);
          storyboardVideoUrl = URL.createObjectURL(videoBlob);
          if (storyboardCaptionsUrl) URL.revokeObjectURL(storyboardCaptionsUrl);
          let captionCursor = 0;
          const captionCues = storyShots.map((shot, index) => {
            const start = captionCursor;
            const end = start + Math.max(2, Math.min(15, Number(shot.seconds) || 2));
            captionCursor = end - (index < storyShots.length - 1 && shot.transition !== "直接切" ? 0.45 : 0);
            return { start, end, text: shot.subtitle || shot.voice };
          });
          const vttTime = (seconds: number) => {
            const totalMs = Math.max(0, Math.round(seconds * 1000));
            const hours = Math.floor(totalMs / 3600000);
            const minutes = Math.floor((totalMs % 3600000) / 60000);
            const wholeSeconds = Math.floor((totalMs % 60000) / 1000);
            const millis = totalMs % 1000;
            return [hours, minutes, wholeSeconds].map((value) => String(value).padStart(2, "0")).join(":") + "." + String(millis).padStart(3, "0");
          };
          const vtt = ["WEBVTT", "", ...captionCues.flatMap((cue, index) => [
            String(index + 1),
            vttTime(cue.start) + " --> " + vttTime(cue.end),
            cue.text,
            "",
          ])].join(String.fromCharCode(10));
          storyboardCaptionsUrl = URL.createObjectURL(new Blob([vtt], { type: "text/vtt" }));
          storyboardVideoTitle = (product.title || clean(subject) || "神奇的按钮分镜成片") + ".mp4";
          storyboardRenderMessage = narrationScript ? "真实 MP4 与旁白已生成，可立即播放和保存。" : "真实 MP4 已生成，可立即播放和保存；本次没有语音轨。";
          await onRefresh();
          return;
        }
        storyboardRenderMessage = snapshot.job.status === "queued"
          ? "任务已进入 Commander 队列，素材已落盘；等待本地 Worker…"
          : "本地正在剪辑 " + exportedCount + " 个镜头，并进行动效与成片检查…";
      }
      throw new Error("视频任务等待超时；素材仍保存在 " + sourceKey + "，可在完整视频工坊继续处理。");
    } catch (error) {
      storyboardRenderMessage = error instanceof Error ? error.message : "分镜成片失败";
    } finally {
      storyboardRenderBusy = false;
    }
  }

  let audioPlaying = false;
  let activeAudioContext: AudioContext | null = null;

  function stopExperience(): void {
    if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
    if (activeAudioContext) {
      void activeAudioContext.close().catch(() => undefined);
      activeAudioContext = null;
    }
    audioPlaying = false;
  }

  async function playExperience(): Promise<void> {
    if (audioPlaying) { stopExperience(); return; }
    if (!output || typeof window === "undefined") return;
    audioPlaying = true;
    const AudioContextCtor = window.AudioContext;
    if (AudioContextCtor) {
      try {
        const context = new AudioContextCtor();
        activeAudioContext = context;
        await context.resume();
        const root = 220 + (MODES.findIndex((item) => item.id === mode) % 8) * 13;
        const notes = [1, 1.25, 1.5, 1.25, 1.875, 1.5, 1.25, 1];
        const start = context.currentTime + 0.04;
        notes.forEach((ratio, index) => {
          const at = start + index * 0.22;
          const oscillator = context.createOscillator();
          const envelope = context.createGain();
          oscillator.type = index % 3 === 0 ? "sine" : "triangle";
          oscillator.frequency.setValueAtTime(root * ratio, at);
          envelope.gain.setValueAtTime(0.0001, at);
          envelope.gain.exponentialRampToValueAtTime(0.11, at + 0.025);
          envelope.gain.exponentialRampToValueAtTime(0.0001, at + 0.42);
          oscillator.connect(envelope);
          envelope.connect(context.destination);
          oscillator.start(at);
          oscillator.stop(at + 0.44);
        });
      } catch {
        activeAudioContext = null;
      }
    }
    if ("speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined") {
      window.setTimeout(() => {
        if (!audioPlaying) return;
        const utterance = new SpeechSynthesisUtterance(output.slice(0, 420));
        utterance.lang = "zh-CN";
        utterance.rate = 0.94;
        utterance.pitch = mode === "surprise" || mode === "invite" ? 1.08 : 1;
        const chineseVoice = window.speechSynthesis.getVoices().find((voice) => voice.lang.toLowerCase().startsWith("zh"));
        if (chineseVoice) utterance.voice = chineseVoice;
        utterance.onend = () => stopExperience();
        utterance.onerror = () => stopExperience();
        window.speechSynthesis.speak(utterance);
      }, 1050);
    } else {
      window.setTimeout(() => stopExperience(), 2600);
    }
  }

  onDestroy(() => {
    stopExperience();
    stopStoryboardPreview();
    if (posterMotionUrl) URL.revokeObjectURL(posterMotionUrl);
    if (storyboardVideoUrl) URL.revokeObjectURL(storyboardVideoUrl);
    if (storyboardCaptionsUrl) URL.revokeObjectURL(storyboardCaptionsUrl);
  });

  type PublishDraft = { title: string; body: string; tags: string[]; hint: string };
  const PUBLISH_CHANNELS: Array<{ id: PublishPlatform; label: string; format: string }> = [
    { id: "moments", label: "朋友圈", format: "真实分享 · 简洁自然" },
    { id: "rednote", label: "小红书", format: "经验笔记 · 重点清晰" },
    { id: "douyin", label: "抖音", format: "短句开场 · 方便口播" },
  ];
  function makePublishDraft(content: string, heading: string, platform: PublishPlatform): PublishDraft {
    const plain = content.trim();
    const title = clean(heading) || plain.split(/[。！？!?\n]/).map((part) => part.trim()).find(Boolean)?.slice(0, 26) || "记录一个真实的小瞬间";
    const tags = platform === "rednote" ? ["真实分享", "生活记录", "实用经验"] : platform === "douyin" ? ["日常分享", "生活灵感", "真实记录"] : ["生活记录", "一点小进步"];
    if (platform === "moments") return { title, body: plain, tags, hint: "像和朋友分享近况一样，保留真实细节；发布前可补充时间、地点或照片。" };
    if (platform === "rednote") return { title: title.length > 20 ? title.slice(0, 20) : title, body: plain + "\n\n这次的关键点：\n· 过程和感受以自己的真实经历为准\n· 有条件的话补一张现场照片或前后对比\n· 不确定的效果不要写成保证", tags, hint: "标题尽量具体；正文保留真实过程，标签可按实际主题替换。" };
    const firstLine = plain.split(/[。！？\n]/).map((part) => part.trim()).find(Boolean) || title;
    return { title: firstLine.slice(0, 18), body: firstLine + "。\n\n" + plain + "\n\n你也遇到过类似情况吗？欢迎说说你的做法。", tags, hint: "开头适合直接口播；如内容不适合互动提问，可删掉最后一句。" };
  }
  $: publishDraft = makePublishDraft(output, subject, publishPlatform);
  function makePublishCardSvg(): string {
    const width = posterSize.width;
    const height = posterSize.height;
    const titleLines = wrapPosterText(publishDraft.title, 16, 2);
    const bodyLines = wrapPosterText(publishDraft.body.replace(/\s+/g, " "), 27, 5);    const titleSvg = titleLines.map((line, index) => `<tspan x="88" dy="${index ? 78 : 0}">${escapeSvg(line)}</tspan>`).join("");
    const bodySvg = bodyLines.map((line, index) => `<tspan x="92" dy="${index ? 52 : 0}">${escapeSvg(line)}</tspan>`).join("");
    const tagsSvg = `<text x="92" y="${Math.round(height * .83)}" fill="#a9e2c1" font-family="Arial,sans-serif" font-size="25">${publishDraft.tags.map((tag) => "#" + escapeSvg(tag)).join("   ")}</text>`;    const backdrop = uploadedImageDataUrl
      ? `<image href="${uploadedImageDataUrl}" x="0" y="0" width="${width}" height="${height}" preserveAspectRatio="${photoFocus === "top" ? "xMidYMin slice" : photoFocus === "bottom" ? "xMidYMax slice" : "xMidYMid slice"}"/><rect width="${width}" height="${height}" fill="#07111d" opacity=".78"/>`
      : `<rect width="${width}" height="${height}" fill="url(#publishBg)"/><circle cx="${Math.round(width * .82)}" cy="${Math.round(height * .15)}" r="420" fill="#8fd7b0" opacity=".13"/>`;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><defs><linearGradient id="publishBg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#21483d"/><stop offset="1" stop-color="#101923"/></linearGradient></defs>${backdrop}<path d="M68 88H1012M68 ${height - 78}H1012" stroke="#9be2bd" stroke-opacity=".55" stroke-width="2"/><text x="92" y="${Math.round(height * .12)}" fill="#9be2bd" font-family="Arial,sans-serif" font-size="25" letter-spacing="6">MAGIC BUTTON · ${escapeSvg(publishPlatform.toUpperCase())}</text><text x="92" y="${Math.round(height * .27)}" fill="#fff8ef" font-family="Arial,sans-serif" font-size="68" font-weight="700">${titleSvg}</text><path d="M92 ${Math.round(height * .35)}H250" stroke="#9be2bd" stroke-width="7" stroke-linecap="round"/><text x="92" y="${Math.round(height * .43)}" fill="#f4f2eb" font-family="Arial,sans-serif" font-size="34">${bodySvg}</text>${tagsSvg}<text x="92" y="${height - 112}" fill="#9be2bd" font-family="Arial,sans-serif" font-size="24">真实分享 · 按发布平台整理</text><text x="988" y="${height - 40}" text-anchor="end" fill="#ffffff" fill-opacity=".68" font-family="Arial,sans-serif" font-size="18" letter-spacing="3">MAGIC BUTTON</text></svg>`;
  }
  $: publishCardDataUrl = output ? "data:image/svg+xml;charset=utf-8," + encodeURIComponent(makePublishCardSvg()) : "";
  async function createPublishCardPng(): Promise<Blob | null> {
    if (!publishCardDataUrl) return null;
    return await new Promise((resolve) => {
      const image = new Image();
      image.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = posterSize.width;
        canvas.height = posterSize.height;
        const context = canvas.getContext("2d");
        if (!context) { resolve(null); return; }
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(resolve, "image/png");
      };
      image.onerror = () => resolve(null);
      image.src = publishCardDataUrl;
    });
  }
  async function downloadPublishCard(): Promise<void> {
    const blob = await createPublishCardPng();
    if (!blob) { notice = "平台发布卡生成失败，请稍后重试。"; return; }
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `神奇的按钮-${publishPlatform}-${posterSize.label}-发布卡.png`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    notice = "平台发布卡已保存为 PNG，可直接上传到对应平台。";
  }
  async function sharePublishCard(): Promise<void> {
    const blob = await createPublishCardPng();
    if (!blob) { notice = "平台发布卡生成失败，请先保存图片重试。"; return; }
    const file = new File([blob], `神奇的按钮-${publishPlatform}-发布卡.png`, { type: "image/png" });
    const text = `${publishDraft.title}\n\n${publishDraft.body}\n\n${publishDraft.tags.map((tag) => "#" + tag.replace(/\s+/g, "")).join(" ")}`;    if (typeof navigator.share === "function" && navigator.canShare?.({ files: [file] })) {
      try { await navigator.share({ title: publishDraft.title, text, files: [file] }); notice = "平台图片和配套文案已交给系统分享。"; return; }
      catch (error) { if (error instanceof Error && error.name === "AbortError") return; }
    }
    try { await navigator.clipboard.writeText(text); notice = "当前设备不支持分享图片，已复制配套文案；可点“保存发布卡”上传图片。"; }
    catch { notice = "当前设备不支持图片分享，请先保存发布卡，再复制下方文案。"; }
  }
  async function copyPublishPart(part: "title" | "body" | "all"): Promise<void> {
    if (!output) return;
    const value = part === "title" ? publishDraft.title : part === "body" ? publishDraft.body : `${publishDraft.title}\n\n${publishDraft.body}\n\n${publishDraft.tags.map((tag) => "#" + tag.replace(/\s+/g, "")).join(" ")}`;
    try { await navigator.clipboard.writeText(value); notice = part === "all" ? "整套发布内容已复制：标题、正文和话题标签都在里面。" : part === "title" ? "发布标题已复制。" : "平台正文已复制。"; }
    catch { notice = "复制权限不可用，请选中预览内容手动复制。"; }
  }
  async function copyOutput(): Promise<void> {
    if (!output) return;
    try { await navigator.clipboard.writeText(output); notice = "已复制，可以直接粘贴发送。"; }
    catch { notice = "复制权限不可用，请选中下方内容手动复制。"; }
  }
  async function shareOutput(): Promise<void> {
    if (!output) return;
    if (typeof navigator.share === "function") {
      try {
        const blob = await createPosterPng();
        if (blob && typeof File !== "undefined") {
          const file = new File([blob], "神奇的按钮-专属成品.png", { type: "image/png" });
          if (navigator.canShare?.({ files: [file] })) {
            await navigator.share({ title: "神奇的按钮 · 专属成品", text: output, files: [file] });
            notice = "图片和文案已交给系统分享。";
            return;
          }
        }
        await navigator.share({ title: "神奇的按钮 · 专属成品", text: output });
        notice = "已打开系统分享。";
        return;
      }
      catch (error) { if (error instanceof Error && error.name === "AbortError") return; }
    }
    await copyOutput();
  }
</script>

<section id="life-action-workbench" class="life-workbench" aria-label="一键解决日常事情">
  <div class="workbench-intro">
    <h2>把心里的想法，变成看得见的作品。</h2>
    <p>先看见画面，再听见声音；满意了，随时分享。</p>
  </div>
  <div class="mode-toolbar">
    <label class="mode-select">你现在想做什么？
      <select bind:value={mode} onchange={resetForMode}>
        {#each MODES as item (item.id)}<option value={item.id}>{item.label}</option>{/each}
      </select>
    </label>
    <button class="spark-button" type="button" onclick={buildSpark}>抽灵感</button>
  </div>
  <p class="mode-description">{MODES.find((item) => item.id === mode)?.description}</p>
  <div class="image-source" aria-label="把自己的照片放进成品图片">
    <label class="image-source-picker">
      <span class="image-source-icon" aria-hidden="true">＋</span>
      <span><strong>{uploadedImageDataUrl ? "更换成品照片" : "加入自己的照片"}</strong><small>自动裁切成海报背景，原图只在本机浏览器处理，最大 12 MB</small></span>
      <input type="file" accept="image/*" onchange={handlePosterImage} />
    </label>
    {#if uploadedImageDataUrl}
      <div class="image-source-current"><img src={uploadedImageDataUrl} alt="当前选用的照片" /><span>{uploadedImageName}</span><button type="button" onclick={clearPosterImage}>移除</button></div>
    {/if}
  </div>
  {#if mode === "smart"}
    <label class="full-field">粘贴对方发来的消息（可留空使用通用回复）<textarea bind:value={subject} oninput={invalidateOutput} rows="4" placeholder="把微信、短信或邮件里的内容粘贴到这里……"></textarea></label>
    <label class="full-field">想补充的回复重点（可选）<input bind:value={detail} oninput={invalidateOutput} placeholder="例如：我周五前回复；这次暂时不能答应；希望先确认金额" /></label>
    <label class="full-field">回复语气<select bind:value={tone} onchange={invalidateOutput}><option value="warm">自然亲切</option><option value="professional">专业得体</option><option value="firm">坚定有边界</option></select></label>
  {:else if mode === "reply"}
    <div class="field-row">
      <label>你要怎么回应<select bind:value={replyIntent} onchange={invalidateOutput}>{#each REPLY_INTENTS as item (item.id)}<option value={item.id}>{item.label}</option>{/each}</select></label>
      <label>语气<select bind:value={tone} onchange={invalidateOutput}><option value="warm">自然亲切</option><option value="professional">专业得体</option><option value="firm">坚定有边界</option></select></label>
    </div>
    <label class="full-field">补充事实（可留空）<textarea bind:value={detail} oninput={invalidateOutput} rows="3" placeholder="例如：这周排满了；对方上周已付款一半；我可以周五交初稿。"></textarea></label>
  {:else if mode === "post"}
    <label class="full-field">你想分享什么<textarea bind:value={subject} oninput={invalidateOutput} rows="3" placeholder="例如：我把一个拖了很久的小项目做出了第一版，终于能给朋友试用了。"></textarea></label>
    <label class="full-field">想补充的细节（可选）<input bind:value={detail} oninput={invalidateOutput} placeholder="真实经历、成果、感受或希望别人知道的重点" /></label>
    <label class="full-field">表达风格<select bind:value={tone} onchange={invalidateOutput}><option value="warm">真诚自然</option><option value="professional">专业可信</option><option value="firm">简短有力</option></select></label>
  {:else if mode === "quote"}
    <label class="full-field">你提供什么服务 / 成品<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：门店短视频拍摄剪辑、网站制作、设计服务" /></label>
    <div class="field-row">
      <label>报价金额<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="例如 1200" /></label>
      <label>直接成本（可选）<input bind:value={cost} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="例如 300" /></label>
    </div>
    <label class="full-field">交付内容 / 合作边界<textarea bind:value={detail} oninput={invalidateOutput} rows="3" placeholder="例如：3条视频、含字幕和封面；不含演员和广告投放。"></textarea></label>
  {:else if mode === "promo"}
    <label class="full-field">产品 / 服务名称<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：社区咖啡店、宠物洗护、简历优化服务" /></label>
    <div class="field-row">
      <label>价格（可选）<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="不填就不显示价格" /></label>
      <label>主要卖点 / 真实信息<input bind:value={detail} oninput={invalidateOutput} placeholder="例如：离地铁口近、支持预约、当日可取" /></label>
    </div>
  {:else if mode === "lead"}
    <label class="full-field">你提供什么服务<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：短视频剪辑、家政保洁、简历优化、摄影" /></label>
    <label class="full-field">你想帮助哪类人<input bind:value={audience} oninput={invalidateOutput} placeholder="例如：附近的餐饮小店、正在找工作的应届生" /></label>
    <label class="full-field">你能解决什么具体问题（可选）<textarea bind:value={detail} oninput={invalidateOutput} rows="3" placeholder="只写你确实能做到的事；例如：把已有素材剪成竖屏短视频并加字幕。"></textarea></label>
  {:else if mode === "sell"}
    <label class="full-field">物品名称<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：九成新显示器、婴儿推车、闲置相机" /></label>
    <label class="full-field">成色、使用情况、配件和瑕疵<input bind:value={detail} oninput={invalidateOutput} placeholder="只写真实情况，例如：自用一年、功能正常、边角有轻微划痕" /></label>
    <label class="full-field">期望价格（可选）<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="不填则显示可沟通" /></label>
  {:else if mode === "job"}
    <label class="full-field">目标岗位<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：客户成功、前端开发、门店运营" /></label>
    <label class="full-field">真实经验、技能或项目<input bind:value={detail} oninput={invalidateOutput} placeholder="例如：负责过什么、使用什么工具、解决过什么问题；没有的数据不要编" /></label>
  {:else if mode === "complaint"}
    <label class="full-field">商家 / 服务对象<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：某电商店铺、物业、快递公司" /></label>
    <label class="full-field">事情经过（按时间写事实）<textarea bind:value={detail} oninput={invalidateOutput} rows="3" placeholder="例如：某日购买什么，出现什么问题，联系过谁，对方如何回复。"></textarea></label>
    <label class="full-field">你的具体诉求<input bind:value={audience} oninput={invalidateOutput} placeholder="例如：退款、补发、维修、书面说明" /></label>
    <label class="full-field">涉及金额（可选）<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="例如 299" /></label>
  {:else if mode === "split"}
    <div class="field-row">
      <label>总金额<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="例如 368.50" /></label>
      <label>参与人数<input bind:value={uses} oninput={invalidateOutput} type="number" min="1" step="1" placeholder="例如 4" /></label>
    </div>
  {:else if mode === "meal"}
    <label class="full-field">手头有哪些食材（可留空）<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：鸡蛋、番茄、米饭、青菜" /></label>
  {:else if mode === "worth"}
    <div class="field-row">
      <label>总价<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="0.01" placeholder="例如 599" /></label>
      <label>预计使用次数<input bind:value={uses} oninput={invalidateOutput} type="number" min="1" step="1" placeholder="例如 30" /></label>
    </div>
  {:else if mode === "invite"}
    <label class="full-field">你想约对方做什么<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：周末喝咖啡、散步、看展、一起打球" /></label>
    <label class="full-field">对方称呼（可选）<input bind:value={audience} oninput={invalidateOutput} placeholder="例如：小林" /></label>
  {:else if mode === "surprise"}
    <label class="full-field">这次是什么场合？<select bind:value={subject} onchange={invalidateOutput}><option value="今晚给TA一个小惊喜">今晚给TA一个小惊喜</option><option value="生日">生日</option><option value="恋爱 / 结婚纪念日">恋爱 / 结婚纪念日</option><option value="约会">约会</option><option value="情人节">情人节</option><option value="圣诞 / 新年">圣诞 / 新年</option><option value="春节 / 家庭团聚">春节 / 家庭团聚</option><option value="母亲节 / 父亲节">母亲节 / 父亲节</option><option value="七夕 / 传统节日">七夕 / 传统节日</option><option value="道歉和好">道歉和好</option><option value="朋友聚会">朋友聚会</option><option value="犒劳自己">犒劳自己</option></select></label>
    <div class="field-row">
      <label>为谁准备？<select bind:value={audience} onchange={invalidateOutput}><option value="伴侣 / 喜欢的人">伴侣 / 喜欢的人</option><option value="家人">家人</option><option value="朋友">朋友</option><option value="孩子">孩子</option><option value="自己">自己</option><option value="同事 / 搭档">同事 / 搭档</option></select></label>
      <label>预算上限（可不填）<input bind:value={price} oninput={invalidateOutput} type="number" min="0" step="1" placeholder="不花钱也可以" /></label>
    </div>
    <label class="full-field">对方 / 自己喜欢什么？有什么禁忌？（可选）<textarea bind:value={detail} oninput={invalidateOutput} rows="3" placeholder="例如：喜欢猫和安静的地方，不喜欢公开庆祝；不吃辣；今晚只有一小时。"></textarea></label>
  {:else}
    <label class="full-field">现在最想先处理哪件小事<input bind:value={subject} oninput={invalidateOutput} placeholder="例如：先把报价发出去、整理桌面、回复一条消息" /></label>
  {/if}
  <button class="generate-button" type="button" onclick={build}>{mode === "smart" ? "看重点" : mode === "surprise" ? "出惊喜" : "生成"}</button>
  {#if output}
    <section class="result-panel" aria-label="生成结果">
      <div class="result-heading"><h3>你的成品</h3><span>可编辑后发送</span></div>
      {#if mode === "smart" && smartReadout}
        <div class="message-map" aria-label="消息重点拆解">
          <h4>先看懂这条消息</h4>
          <div class="message-map-grid">
            <div><strong>对方明确提出</strong>{#each smartReadout.requests as item (item)}<p>{item}</p>{:else}<p>没有识别到明确任务句，建议先确认对方最想解决的问题。</p>{/each}</div>
            <div><strong>时间与金额</strong>{#if smartReadout.dates.length || smartReadout.amounts.length}{#each smartReadout.dates as item (item)}<p>时间：{item}</p>{/each}{#each smartReadout.amounts as item (item)}<p>金额：{item}</p>{/each}{:else}<p>没有识别到明确日期或金额。</p>{/if}</div>
            <div><strong>需要留意</strong>{#each smartReadout.cautions as item (item)}<p>{item}</p>{:else}<p>没有识别到明显的催促、付款或争议字眼。</p>{/each}</div>
          </div>
          <div class="message-next"><strong>下一步</strong>{#each smartReadout.nextSteps as item (item)}<p>{item}</p>{/each}</div>
          {#if smartReadout.commitments.length}
            <div class="commitment-card">
              <div class="action-plan-heading"><strong>承诺与款项雷达</strong><span>{smartReadout.commitments.length} 条原文线索</span></div>
              {#each smartReadout.commitments as item, index (index)}
                <article class="commitment-row"><div><strong>{item.kind}</strong><small>责任方：{item.owner}{item.amount ? ` · 金额：${item.amount}` : ""}{item.deadline ? ` · 时间：${item.deadline}` : ""}</small></div><p>“{item.evidence}”</p></article>
              {/each}
              <button class="action-copy" type="button" onclick={useFollowupDraft}>生成跟进</button>
              <small>只展示原文中的承诺、款项和交付线索；不判断是否欠款、违约或已经完成。</small>
            </div>
          {/if}
          <div class="action-plan">
            <div class="action-plan-heading"><strong>对话行动清单</strong><span>{completedActions}/{smartReadout.actions.length} 已完成</span></div>
            {#each smartReadout.actions as item, index (index)}
              <label class="action-item"><input type="checkbox" bind:checked={item.done} /><span><strong>{item.text}</strong><small>负责人：{item.owner} · {item.deadline ? `时间：${item.deadline}` : "时间待确认"}</small></span></label>
            {:else}
              <p>暂未识别到明确待办。可根据上面的原文重点手动确认下一步。</p>
            {/each}
            {#if smartReadout.actions.length}<button class="action-copy" type="button" onclick={copyActionList}>复制清单</button>{/if}
          </div>
          <small>仅提取原文线索，不代表事实核验；负责人和日期可能需要你确认，重要金额请回看原文。</small>
        </div>
      {/if}
      <div class="poster-editor" aria-label="海报即时编辑"><label>海报标题<input bind:value={posterTitle} maxlength="24" placeholder={clean(subject) || "输入你的标题"} /></label><label>底部短句<input bind:value={posterFooter} maxlength="36" placeholder="把念头，变成美好的事情。" /></label><div class="poster-theme-control"><strong>视觉风格</strong><small>三种协调配色，选最适合这张照片的气质。</small><div class="poster-theme-grid">{#each posterStyleVariants as theme (theme.id)}<button type="button" class:active={posterTheme === theme.id} aria-pressed={posterTheme === theme.id} onclick={() => posterTheme = theme.id}><img src={theme.dataUrl} alt={theme.name + "风格预览"} /><span><b>{theme.name}</b><small>{theme.mood}</small></span></button>{/each}</div></div><label>照片取景<select bind:value={photoFocus}><option value="center">居中</option><option value="top">突出上方</option><option value="bottom">突出下方</option></select></label><label>发布尺寸<select bind:value={posterFormat}><option value="portrait">社交图文 4:5</option><option value="square">方形贴文 1:1</option><option value="story">故事/短视频 9:16</option></select></label><label class="poster-scale-control">标题大小 <output>{Math.round(posterTitleScale * 100)}%</output><input type="range" min="0.8" max="1.25" step="0.05" bind:value={posterTitleScale} /></label><label class="poster-scale-control">正文大小 <output>{Math.round(posterBodyScale * 100)}%</output><input type="range" min="0.8" max="1.25" step="0.05" bind:value={posterBodyScale} /></label><small class="poster-size-note">导出尺寸：{posterSize.width} × {posterSize.height} px · PNG；字号调整同步影响三种尺寸</small></div>
      <section class="poster-variants" aria-label="同一内容的多尺寸视觉成品">
        <div class="poster-variants-heading">
          <div><strong>一份内容，三种尺寸同时看见</strong><span>照片、标题和配色同步更新。点选任一画面切换主尺寸，每张都能独立保存。</span></div>
          <small>所见即所得 · 无需 ZIP</small>
        </div>
        <div class="poster-variant-grid" class:motion-preview={posterMotionPlaying}>
          {#each posterVariants as variant (variant.id)}
            <article class="poster-variant" class:active={posterFormat === variant.id}>
              <button type="button" class="poster-variant-select" aria-pressed={posterFormat === variant.id} onclick={() => posterFormat = variant.id}>
                <span class="poster-variant-art"><img src={variant.dataUrl} alt={variant.name + " " + variant.ratio + " 成品预览"} /></span>
                <span class="poster-variant-copy"><b>{variant.name}</b><small>{variant.ratio} · {variant.width} × {variant.height} px</small></span>
              </button>
              <button type="button" class="poster-variant-save" onclick={() => downloadPoster(variant.id)}>保存 PNG</button>
            </article>
          {/each}
        </div>
        <div class="poster-actions">
          <button type="button" class="listen-button" onclick={playExperience}>{audioPlaying ? "停止" : "试听"}</button>
          <button type="button" class="share-button" aria-pressed={posterMotionPlaying} onclick={() => posterMotionPlaying = !posterMotionPlaying}>{posterMotionPlaying ? "暂停" : "预览"}</button>
          <button type="button" class="share-button" onclick={savePosterMotion} disabled={posterMotionBusy}>{posterMotionBusy ? "制作中…" : "保存动态"}</button>
          <button type="button" class="share-button" onclick={makeVideoFromResult}>做成短片</button>
        </div>
      </section>
      <textarea class="result-text" bind:value={output} rows="8" aria-label="可编辑的生成结果"></textarea>
      {#if storyShots.length}
        <section class="storyboard-workbench" aria-label="短视频分镜工作台">
          <div class="storyboard-heading">
            <div><h4>你的内容，已经拆成可拍的镜头</h4><p>逐镜修改画面、旁白和字幕；预览随选择即时变化，确认后直接交给本地视频工坊。</p></div>
            <strong>{storyShots.reduce((sum, shot) => sum + Number(shot.seconds || 0), 0)} 秒 · 9:16</strong>
          </div>
          <div class="storyboard-layout">
            <div class="storyboard-timeline-wrap">
              <div class="storyboard-timeline-toolbar">
                <span>拖动卡片即可重排 · 点击卡片可编辑</span>
                <button type="button" class="storyboard-preview-toggle" aria-pressed={storyboardAutoPlaying} onclick={toggleStoryboardPreview}>{storyboardAutoPlaying ? "暂停" : "预览"}</button>
              </div>
              <div class="storyboard-timeline" aria-label="可拖动排序的镜头时间线">
              {#each storyShots as shot, index (shot.id)}
                <button type="button" draggable="true" ondragstart={(event) => handleStoryShotDragStart(event, shot.id)} ondragover={(event) => event.preventDefault()} ondrop={(event) => handleStoryShotDrop(event, shot.id)} ondragend={() => draggedStoryShotId = null} class:dragging={draggedStoryShotId === shot.id} class:active={activeStoryShot === index} class="storyboard-clip" aria-pressed={activeStoryShot === index} style={"--clip-width:" + Math.max(112, Number(shot.seconds || 2) * 18) + "px"} onclick={() => activeStoryShot = index}>
                  <span class="storyboard-clip-art" style={shot.assetDataUrl ? "background-image:linear-gradient(180deg,rgba(8,12,20,.04),rgba(8,12,20,.78)),url(" + shot.assetDataUrl + ")" : uploadedImageDataUrl ? "background-image:linear-gradient(180deg,rgba(8,12,20,.04),rgba(8,12,20,.78)),url(" + uploadedImageDataUrl + ")" : "background:linear-gradient(145deg," + ["#203b35","#345247","#789b88"][index % 3] + ",#101b1a)"}>
                    <strong>{index + 1}</strong><small>{Math.max(2, Math.min(15, Number(shot.seconds) || 2))}s</small>
                  </span>
                  <span class="storyboard-clip-label">{shot.label}</span>
                  <span class="storyboard-clip-meta">{shot.framing} · {shot.movement}</span>
                </button>
              {/each}
              </div>
            </div>
            {#if storyShots[activeStoryShot]}
              <article class="storyboard-editor">
                <div class="storyboard-preview">
                  {#if storyShots[activeStoryShot].assetDataUrl}<img src={storyShots[activeStoryShot].assetDataUrl} alt="当前镜头专属素材" style={"transform:scale(" + framingPreviewScale(storyShots[activeStoryShot].framing) + ");"} />{:else if uploadedImageDataUrl}<img src={uploadedImageDataUrl} alt="当前分镜使用的通用用户照片" style={"object-position:" + (photoFocus === "top" ? "top" : photoFocus === "bottom" ? "bottom" : "center") + ";transform:scale(" + framingPreviewScale(storyShots[activeStoryShot].framing) + ");"} />{/if}
                  <div class="storyboard-preview-shade"></div>
                  <span class="storyboard-preview-label">镜头 {storyShots[activeStoryShot].id} · {storyShots[activeStoryShot].label}</span>
                  <strong>{storyShots[activeStoryShot].subtitle || "字幕将在这里显示"}</strong>
                  <small>MAGIC BUTTON FILM · 9:16</small>
                </div>
                <div class="storyboard-fields">
                  <div class="storyboard-clip-actions" aria-label="镜头编辑操作">
                    <button type="button" class="storyboard-copy-shot" onclick={() => moveStoryShot(activeStoryShot, -1)} disabled={activeStoryShot === 0}>前移</button>
                    <button type="button" class="storyboard-copy-shot" onclick={() => moveStoryShot(activeStoryShot, 1)} disabled={activeStoryShot === storyShots.length - 1}>后移</button>
                    <button type="button" class="storyboard-copy-shot" onclick={() => duplicateStoryShot(activeStoryShot)} disabled={storyShots.length >= 24}>复制</button>
                    <button type="button" class="storyboard-remove-shot" onclick={() => removeStoryShot(activeStoryShot)} disabled={storyShots.length <= 1}>删除</button>
                  </div>
                  <label>景别<select bind:value={storyShots[activeStoryShot].framing}><option>特写</option><option>近景</option><option>中近景</option><option>中景</option><option>全景</option><option>远景</option></select></label>
                  <label>运镜<select bind:value={storyShots[activeStoryShot].movement}><option>固定镜头</option><option>快速推近</option><option>缓慢推近</option><option>缓慢拉远</option><option>轻微横移</option><option>跟随拍摄</option><option>环绕主体</option><option>俯拍</option></select></label>
                  <label>转场<select bind:value={storyShots[activeStoryShot].transition}><option>直接切</option><option>动作匹配</option><option>叠化</option><option>节奏切</option><option>淡出</option><option>闪白</option></select></label>
                  <label>画面描述<textarea rows="2" bind:value={storyShots[activeStoryShot].visual}></textarea></label>
                  <label>旁白<textarea rows="2" bind:value={storyShots[activeStoryShot].voice}></textarea></label>
                  <label>屏幕字幕<input bind:value={storyShots[activeStoryShot].subtitle} maxlength="42" /></label>
                  <label>镜头时长（秒）<input type="number" min="2" max="15" bind:value={storyShots[activeStoryShot].seconds} /></label>
                  <label class="storyboard-asset">本镜头专属素材<input type="file" accept="image/jpeg,image/png,image/webp,image/avif,image/gif" onchange={(event) => handleShotImage(event, activeStoryShot)} /><small>{storyShots[activeStoryShot].assetName || "未添加：将使用通用照片或设计背景"}</small></label>
                  {#if storyShots[activeStoryShot].assetDataUrl}<button type="button" class="storyboard-copy-shot" onclick={() => clearShotImage(activeStoryShot)}>移除素材</button>{/if}
                  <button type="button" class="storyboard-copy-shot" onclick={() => copyStoryShot(storyShots[activeStoryShot])}>复制镜头</button>
                </div>
              </article>
            {/if}
          </div>
          <div class="storyboard-readiness"><span>素材完整度</span><strong>{storyboardCoveredAssets}/{storyShots.length} 镜头已有画面</strong><div class="storyboard-progress"><i style={"width:" + (storyShots.length ? (storyboardCoveredAssets / storyShots.length) * 100 : 0) + "%"}></i></div><small>{storyboardMissingAssets ? storyboardMissingAssets + " 个镜头将使用品牌视觉卡。" : storyboardDedicatedAssets === storyShots.length ? "每个镜头都有独立照片。" : storyboardDedicatedAssets ? "独立照片 " + storyboardDedicatedAssets + " 张，其余镜头使用通用照片。" : "所有镜头共用当前照片；可为重点镜头添加独立图片。"}</small></div>
          <div class="storyboard-footer"><span>图片直接写入本机 data/video_sources，由 Commander 调用 FFmpeg / Remotion 合成；不上传云端、不生成 ZIP。每镜时长、景别构图、运镜与转场均进入真实渲染；中文字幕仅作为播放器辅助轨道提供，当前下载的 MP4 不烧录字幕。</span><div><button type="button" class="storyboard-copy-all" onclick={copyStoryScript}>复制脚本</button><button type="button" class="storyboard-render" onclick={launchStoryboardVideo} disabled={!connected || !client || storyboardRenderBusy}>{storyboardRenderBusy ? "制作中…" : "制作 MP4"}</button></div></div>
          {#if storyboardRenderMessage}<p class="storyboard-render-message" aria-live="polite">{storyboardRenderMessage}</p>{/if}
          {#if storyboardVideoUrl}
            <div class="storyboard-final-video">
              <div><strong>成片已就绪</strong><small>{storyboardVideoTitle} · 来源素材目录：{storyboardSourceKey}</small></div>
              <video controls playsinline preload="metadata" src={storyboardVideoUrl}><track kind="captions" src={storyboardCaptionsUrl} srclang="zh" label="中文字幕（可选辅助轨道）" /></video>
              <a href={storyboardVideoUrl} download={storyboardVideoTitle}>保存 MP4</a>
            </div>
          {/if}
        </section>
      {/if}
      <section class="publish-desk" aria-label="多平台发布成品台">
        <div class="publish-desk-heading"><div><h4>一份内容，多平台直接发布</h4><p>切换平台自动整理标题、正文和话题；不会改动上面的原始成品。</p></div><span>发布前检查事实</span></div>
        <div class="publish-tabs" role="group" aria-label="选择发布平台">
          {#each PUBLISH_CHANNELS as channel (channel.id)}<button type="button" class:active={publishPlatform === channel.id} aria-pressed={publishPlatform === channel.id} onclick={() => publishPlatform = channel.id}><strong>{channel.label}</strong><small>{channel.format}</small></button>{/each}
        </div>
        <div class="publish-preview">
          <div class="publish-preview-top"><span>{PUBLISH_CHANNELS.find((item) => item.id === publishPlatform)?.label} · 发布预览</span><span>可继续编辑上方原文</span></div>
          <img class="publish-card-image" src={publishCardDataUrl} alt={`${publishDraft.title} 的平台发布图片预览`} />
          <h5>{publishDraft.title}</h5>
          <p>{publishDraft.body}</p>
          <div class="publish-tags">{#each publishDraft.tags as tag (tag)}<span>#{tag}</span>{/each}</div>
          <small>{publishDraft.hint}</small>
        </div>
        <div class="publish-actions"><button type="button" class="copy-button" onclick={downloadPublishCard}>保存图片</button><button type="button" class="share-button" onclick={sharePublishCard}>分享</button><button type="button" class="share-button" onclick={() => copyPublishPart("all")}>复制全部</button><button type="button" class="share-button" onclick={() => copyPublishPart("title")}>复制标题</button><button type="button" class="share-button" onclick={() => copyPublishPart("body")}>复制正文</button></div>
      </section>
      <div class="result-actions"><button type="button" class="copy-button" onclick={copyOutput}>复制文案</button><button type="button" class="share-button" onclick={shareOutput}>分享</button></div>
    </section>
  {/if}
  {#if showVideoStudio && videoRequest}
    <OneButtonVideoLine {client} {baseUrl} {token} {connected} {products} quickLaunchRequest={videoRequest} {onRefresh} />
  {/if}
  {#if notice}<p class="notice" role="status">{notice}</p>{/if}
  <p class="privacy-note">图片在本机浏览器即时排版，可加入自己的照片并直接保存 PNG；短视频通过本机视频工坊真实合成。不会自动发送，分享前可自行检查。</p>
  <div class="suite-entry">
    <div><strong>还要更多工具？</strong><span>完整离线工具箱包含吃饭、预算、日程、文件、健康、家庭等 20 项。</span></div>
    <button type="button" onclick={onOpenFullSuite}>更多工具</button>
  </div>
</section>

<style>
  .life-workbench { display:grid; gap:18px; max-width:1120px; margin:0 auto 26px; color:var(--ivory,#f5f0e6); }
  .workbench-intro h2 { margin:0; font-size:clamp(25px,3vw,38px); letter-spacing:-.035em; line-height:1.12; }
  .workbench-intro p,.mode-description { margin:8px 0 0; color:var(--muted,#9da5b2); line-height:1.65; }
  .mode-toolbar { display:flex; align-items:end; gap:12px; flex-wrap:wrap; }
  .mode-select { display:grid; gap:7px; width:min(100%,420px); color:var(--ivory-dim,#d5d0c6); font-size:14px; }
  .spark-button { min-height:42px; padding:9px 16px; border:1px solid rgba(143,215,176,.32); border-radius:10px; color:#d8eee1; background:rgba(92,137,113,.12); font-weight:650; cursor:pointer; }
  .life-workbench button { min-height:38px; padding:8px 13px; border:1px solid rgba(143,215,176,.24); border-radius:9px; color:#dce9e0; background:rgba(75,111,91,.13); font:inherit; font-size:13px; font-weight:600; letter-spacing:0; cursor:pointer; transition:background-color 160ms ease-out,border-color 160ms ease-out,transform 160ms ease-out; }
  .life-workbench button:hover:not(:disabled) { border-color:rgba(143,215,176,.48); background:rgba(75,111,91,.24); }
  .life-workbench button:active:not(:disabled) { transform:translateY(1px); }
  .life-workbench button:disabled { opacity:.4; cursor:not-allowed; }
  .life-workbench button:focus-visible,.life-workbench input:focus-visible,.life-workbench textarea:focus-visible,.life-workbench select:focus-visible { outline:2px solid #a8d8b9; outline-offset:2px; }
  .field-row { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
  .image-source { display:grid; gap:9px; padding:12px; border:1px dashed rgba(143,215,176,.28); border-radius:13px; background:rgba(75,111,91,.055); }
  .image-source-picker { display:flex; align-items:center; gap:12px; min-height:54px; cursor:pointer; }
  .image-source-picker > span:nth-child(2) { display:grid; gap:4px; }
  .image-source-picker strong { color:var(--ivory,#f5f0e6); font-size:14px; }
  .image-source-picker small,.image-source-current span { color:var(--muted,#9da5b2); font-size:12px; line-height:1.5; }
  .image-source-icon { display:grid; place-items:center; width:42px; height:42px; flex:0 0 auto; border-radius:11px; color:#17211c; background:#d8c49a; font-size:26px; }
  .image-source-picker input { width:min(100%,240px); padding:7px; margin-left:auto; font-size:12px; }
  .image-source-current { display:flex; align-items:center; gap:10px; min-width:0; padding-top:9px; border-top:1px solid var(--hair-soft,#343a46); }
  .image-source-current img { width:48px; height:48px; flex:0 0 auto; object-fit:cover; border-radius:8px; }
  .image-source-current span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .image-source-current button { flex:0 0 auto; margin-left:auto; border:1px solid var(--hair-soft,#454b55); border-radius:8px; padding:7px 10px; color:var(--ivory,#f5f0e6); background:#202733; cursor:pointer; }
  .full-field,.field-row label { display:grid; gap:7px; color:var(--ivory-dim,#d5d0c6); font-size:14px; }
  .life-workbench input,.life-workbench textarea,.life-workbench select { width:100%; box-sizing:border-box; border:1px solid var(--hair-soft,#343a46); border-radius:10px; padding:12px 13px; color:var(--ivory,#f5f0e6); background:#0c1119; font:inherit; line-height:1.5; }
  .life-workbench textarea { resize:vertical; }
  .life-workbench input::placeholder,.life-workbench textarea::placeholder { color:#737d8c; }
  .generate-button,.copy-button { min-height:44px; border:1px solid rgba(169,211,184,.62)!important; border-radius:10px!important; padding:10px 20px!important; background:linear-gradient(135deg,#c8dfcf,#91bba0)!important; color:#17251d!important; font-weight:750!important; font-size:14px!important; cursor:pointer; box-shadow:0 8px 22px rgba(73,116,89,.12); }
  .result-panel { display:grid; gap:14px; padding:18px; border:1px solid rgba(143,215,176,.18); border-radius:16px; background:linear-gradient(145deg,#19231f,#111720); }
  .result-heading,.result-actions,.suite-entry { display:flex; align-items:center; justify-content:space-between; gap:12px; }
  .result-heading h3 { margin:0; font-size:19px; }
  .result-heading span,.privacy-note,.notice { color:var(--muted,#9da5b2); font-size:13px; }
  .poster-editor { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:13px 16px; padding:16px; border:1px solid rgba(143,215,176,.18); border-radius:14px; background:rgba(75,111,91,.055); }
  .poster-editor label { display:grid; gap:7px; color:var(--ivory-dim,#d5d0c6); font-size:13px; }
  .poster-size-note { grid-column:1 / -1; color:var(--muted,#9da5b2); font-size:12px; }
  .poster-scale-control { align-content:start; }
  .poster-scale-control output { color:#d8c49a; font-variant-numeric:tabular-nums; }
  .poster-scale-control input[type=range] { padding:0; accent-color:#9ac4a8; cursor:ew-resize; }
  .poster-theme-control { display:grid; gap:8px; grid-column:1 / -1; min-width:0; }
  .poster-theme-control > strong { color:var(--ivory-dim,#d5d0c6); font-size:13px; }
  .poster-theme-control > small { color:var(--muted,#9da5b2); font-size:11px; }
  .poster-theme-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }
  .poster-theme-grid button { display:grid; gap:7px; min-width:0; padding:8px; border:1px solid var(--hair-soft,#343a46); border-radius:10px; color:var(--ivory,#f5f0e6); background:#0c121a; text-align:left; cursor:pointer; }
  .poster-theme-grid button.active { border-color:rgba(216,196,154,.72); background:rgba(143,215,176,.08); box-shadow:inset 0 0 0 1px rgba(216,196,154,.14); }
  .poster-theme-grid img { display:block; width:100%; aspect-ratio:4/5; object-fit:cover; object-position:top; border-radius:6px; }
  .poster-theme-grid button span { display:grid; gap:3px; }
  .poster-theme-grid button b { font-size:13px; }
  .poster-theme-grid button small { color:var(--muted,#9da5b2); font-size:12px; }
  .poster-variants { display:grid; gap:12px; padding:14px; border:1px solid rgba(143,215,176,.18); border-radius:14px; background:linear-gradient(145deg,rgba(28,43,39,.62),rgba(12,17,25,.96)); }
  .poster-variants-heading { display:flex; align-items:flex-start; justify-content:space-between; gap:14px; }
  .poster-variants-heading > div { display:grid; gap:5px; min-width:0; }
  .poster-variants-heading strong { color:var(--ivory,#f5f0e6); font-size:16px; }
  .poster-variants-heading span,.poster-variants-heading > small { color:var(--muted,#9da5b2); font-size:12px; line-height:1.55; }
  .poster-variants-heading > small { flex:0 0 auto; color:#d8c49a; }
  .poster-variant-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; align-items:stretch; }
  .poster-variant { display:grid; align-content:start; gap:9px; min-width:0; padding:10px; border:1px solid var(--hair-soft,#343a46); border-radius:12px; background:rgba(7,12,18,.72); transition:border-color 180ms ease-out,background-color 180ms ease-out; }
  .poster-variant.active { border-color:rgba(216,196,154,.72); background:rgba(143,215,176,.07); box-shadow:inset 0 0 0 1px rgba(216,196,154,.14); }
  .poster-variant-select { display:grid; gap:9px; width:100%; min-width:0; padding:0; border:0; color:inherit; background:transparent; text-align:left; cursor:pointer; }
  .poster-variant-art { display:grid; place-items:center; height:clamp(190px,25vw,280px); padding:8px; overflow:hidden; border-radius:8px; background:radial-gradient(ellipse at center,rgba(77,94,108,.2),rgba(4,8,13,.8)); }
  .poster-variant-art img { display:block; max-width:100%; max-height:100%; width:auto; height:auto; object-fit:contain; box-shadow:0 12px 28px rgba(0,0,0,.42); }
  .poster-variant-grid.motion-preview .poster-variant-art img { animation:poster-cinematic-drift 5s ease-in-out infinite alternate; will-change:transform; }
  @keyframes poster-cinematic-drift { from { transform:scale(1) translate3d(-.4%,0,0); } to { transform:scale(1.055) translate3d(.4%,-.35%,0); } }
  @media(prefers-reduced-motion:reduce) { .poster-variant-grid.motion-preview .poster-variant-art img { animation:none; } }
  .poster-variant-copy { display:grid; gap:4px; }
  .poster-variant-copy b { color:var(--ivory,#f5f0e6); font-size:14px; }
  .poster-variant-copy small { color:var(--muted,#9da5b2); font-size:12px; }
  .poster-variant-save { min-height:38px; padding:8px 11px; border:1px solid rgba(143,215,176,.28); border-radius:9px; color:#dce9e0; background:rgba(75,111,91,.12); font:inherit; font-size:12px; font-weight:650; cursor:pointer; }
  .poster-variant-save:hover { background:rgba(75,111,91,.22); }
  .poster-actions { display:flex; flex-wrap:wrap; gap:10px; }
  .poster-actions button { min-height:40px; }
  .listen-button { color:#dce9e0!important; background:rgba(75,111,91,.13)!important; }
  .poster-actions .share-button:disabled { opacity:.45; cursor:not-allowed; }
  .result-text { min-height:170px; white-space:pre-wrap; }

  .storyboard-readiness { display:grid; grid-template-columns:auto auto; gap:7px 12px; align-items:center; padding:11px 12px; border-radius:10px; background:rgba(8,14,20,.52); }
  .storyboard-readiness span,.storyboard-readiness small { color:var(--muted,#9da5b2); font-size:12px; }
  .storyboard-readiness strong { justify-self:end; color:#bdebd0; font-size:12px; }
  .storyboard-progress { grid-column:1 / -1; height:6px; overflow:hidden; border-radius:99px; background:#26333b; }
  .storyboard-progress i { display:block; height:100%; border-radius:99px; background:linear-gradient(90deg,#5d8b72,#a8cbb4); transition:width .2s ease; }
  .storyboard-readiness small { grid-column:1 / -1; }
  .storyboard-asset input { padding:7px!important; font-size:11px!important; }
  .storyboard-asset small { color:#9be2bd; overflow-wrap:anywhere; }
  .storyboard-workbench { display:grid; gap:14px; padding:16px; border:1px solid rgba(143,215,176,.32); border-radius:15px; background:linear-gradient(145deg,rgba(23,47,44,.72),rgba(12,19,28,.96)); }
  .storyboard-heading,.storyboard-footer { display:flex; align-items:center; justify-content:space-between; gap:12px; }
  .storyboard-heading h4 { margin:0; font-size:17px; }
  .storyboard-heading p,.storyboard-footer span { margin:5px 0 0; color:var(--muted,#9da5b2); font-size:12px; line-height:1.55; }
  .storyboard-heading > strong { flex:0 0 auto; color:#9be2bd; font-size:13px; }
  .storyboard-layout { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,2fr); gap:14px; align-items:start; }
  .storyboard-timeline-wrap { display:grid; gap:8px; min-width:0; }
  .storyboard-timeline-toolbar { display:flex; align-items:center; justify-content:space-between; gap:10px; color:var(--muted,#9da5b2); font-size:11px; }
  .storyboard-preview-toggle { flex:0 0 auto; min-height:34px!important; padding:7px 12px!important; border-color:rgba(143,215,176,.38)!important; color:#d9f5e4!important; background:rgba(65,126,99,.18)!important; font-weight:650!important; }
  .storyboard-timeline { display:flex; gap:8px; overflow-x:auto; padding:4px 2px 10px; scrollbar-color:#527b6b #111923; }
  .storyboard-clip { display:grid; flex:0 0 var(--clip-width); gap:5px; min-width:0; padding:6px; border:1px solid var(--hair-soft,#343a46); border-radius:9px; color:var(--ivory,#f5f0e6); background:#0c121a; text-align:left; cursor:pointer; }
  .storyboard-clip.active { border-color:#9be2bd; background:rgba(65,126,99,.18); box-shadow:inset 0 0 0 1px rgba(143,215,176,.16); }
  .storyboard-clip[draggable=true] { cursor:grab; }
  .storyboard-clip.dragging { opacity:.42; border-style:dashed; }
  .storyboard-clip-art { display:flex; align-items:flex-end; justify-content:space-between; aspect-ratio:16/9; padding:8px; border-radius:5px; background-size:cover; background-position:center; color:#fff; box-shadow:inset 0 0 0 1px rgba(216,238,225,.08); }
  .storyboard-clip-art strong { font-size:16px; color:#f5f0e6; }
  .storyboard-clip-art small,.storyboard-clip-meta { color:#bdebd0; font-size:12px; }
  .storyboard-clip-label { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:12px; }
  .storyboard-clip-meta { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--muted,#9da5b2); font-size:10px; }
  .storyboard-editor { display:grid; grid-template-columns:minmax(110px,.7fr) minmax(0,1.3fr); gap:12px; align-items:start; }
  .storyboard-preview { position:relative; display:flex; flex-direction:column; justify-content:flex-end; gap:10px; overflow:hidden; min-height:300px; aspect-ratio:9/16; padding:15px 10px; border-radius:12px; background:radial-gradient(circle at 70% 18%,#557d78,#14212d 65%,#090e16); }
  .storyboard-preview img,.storyboard-preview-shade { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
  .storyboard-preview-shade { background:linear-gradient(180deg,rgba(4,9,15,.08),rgba(4,9,15,.2) 35%,rgba(4,9,15,.9)); }
  .storyboard-preview-label,.storyboard-preview strong,.storyboard-preview small { position:relative; z-index:1; text-shadow:0 2px 8px #000; }
  .storyboard-preview-label,.storyboard-preview small { color:#bdebd0; font-size:10px; }
  .storyboard-preview strong { color:#fff; font-size:clamp(14px,2vw,22px); line-height:1.35; }
  .storyboard-fields { display:grid; gap:9px; min-width:0; }
  .storyboard-fields label { display:grid; gap:5px; color:var(--ivory-dim,#d5d0c6); font-size:12px; }
  .storyboard-fields textarea,.storyboard-fields input { padding:9px 10px; font-size:13px; }
  .storyboard-footer > div { display:flex; flex-wrap:wrap; gap:8px; }
  .storyboard-render-message { margin:0; padding:10px 12px; border-left:3px solid #8fd7b0; border-radius:0 8px 8px 0; color:#d9f5e4; background:rgba(65,126,99,.13); font-size:12px; line-height:1.6; overflow-wrap:anywhere; }
  .storyboard-final-video { display:grid; gap:10px; padding:14px; border:1px solid rgba(143,215,176,.35); border-radius:12px; background:#0d151d; }
  .storyboard-final-video > div { display:grid; gap:4px; }
  .storyboard-final-video strong { color:#a9e2c1; }
  .storyboard-final-video small { color:var(--muted,#9da5b2); overflow-wrap:anywhere; }
  .storyboard-final-video video { display:block; width:min(100%,360px); max-height:640px; aspect-ratio:9 / 16; object-fit:contain; margin:0 auto; background:#05080d; border-radius:10px; }
  .storyboard-final-video a { justify-self:start; padding:10px 14px; border-radius:8px; color:#17130c; background:#e7c27a; text-decoration:none; font-weight:700; }
  .storyboard-render { min-height:40px!important; padding:8px 14px!important; border:1px solid #d9bd82!important; border-radius:9px!important; color:#242117!important; background:linear-gradient(135deg,#e8d3a5,#d5b879)!important; font-weight:750!important; }
  .storyboard-render:disabled { opacity:.42; cursor:not-allowed; }
  .storyboard-copy-shot,.storyboard-copy-all,.storyboard-remove-shot { min-height:36px!important; padding:7px 10px!important; border-color:rgba(143,215,176,.25)!important; color:#d9e8de!important; background:rgba(65,126,99,.12)!important; }
  .storyboard-remove-shot { border-color:rgba(210,145,137,.28)!important; color:#e6bcb5!important; background:rgba(126,70,64,.12)!important; }
  .storyboard-clip-actions { display:flex; flex-wrap:wrap; gap:6px; }
  .storyboard-clip-actions button:disabled,.storyboard-remove-shot:disabled { opacity:.35; cursor:not-allowed; }
  .storyboard-footer { padding-top:10px; border-top:1px solid var(--hair-soft,#343a46); }
  .storyboard-footer span { margin:0; }
  @media(max-width:640px) { .poster-editor { grid-template-columns:1fr; } .poster-theme-grid { gap:7px; } .poster-theme-grid button { padding:6px; } .storyboard-layout,.storyboard-editor { grid-template-columns:1fr; } .storyboard-clip { flex-basis:124px; } .storyboard-preview { width:min(100%,230px); min-height:0; justify-self:center; } .storyboard-heading,.storyboard-footer { align-items:flex-start; flex-direction:column; } }
  .publish-desk { display:grid; gap:12px; padding:15px; border:1px solid rgba(143,215,176,.25); border-radius:14px; background:linear-gradient(145deg,rgba(24,48,43,.55),rgba(15,23,31,.94)); }
  .publish-desk-heading { display:flex; align-items:flex-start; justify-content:space-between; gap:12px; }
  .publish-desk-heading h4 { margin:0; font-size:17px; }
  .publish-desk-heading p { margin:5px 0 0; color:var(--muted,#9da5b2); font-size:12px; line-height:1.5; }
  .publish-desk-heading > span { flex:0 0 auto; color:#8fd7b0; font-size:11px; }
  .publish-tabs { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; }
  .publish-tabs button { display:grid; gap:4px; min-width:0; padding:10px; text-align:left; border:1px solid var(--hair-soft,#343a46); border-radius:10px; color:var(--ivory,#f5f0e6); background:#111923; cursor:pointer; }
  .publish-tabs button.active { border-color:#8fd7b0; background:rgba(65,126,99,.2); box-shadow:inset 0 0 0 1px rgba(143,215,176,.22); }
  .publish-tabs small { color:var(--muted,#9da5b2); font-size:11px; }
  .publish-preview { display:grid; gap:9px; padding:14px; border:1px solid var(--hair-soft,#343a46); border-radius:11px; background:#0c121a; }
  .publish-card-image { display:block; width:min(100%,360px); max-height:560px; aspect-ratio:4 / 5; object-fit:contain; margin:0 auto; border-radius:10px; box-shadow:0 14px 36px rgba(0,0,0,.3); }
  .publish-preview-top { display:flex; justify-content:space-between; gap:8px; color:#8fd7b0; font-size:11px; }
  .publish-preview-top span:last-child { color:var(--muted,#9da5b2); }
  .publish-preview h5 { margin:0; color:#f5f0e6; font-size:18px; line-height:1.4; }
  .publish-preview p { margin:0; color:var(--ivory-dim,#d5d0c6); font-size:13px; line-height:1.7; white-space:pre-wrap; overflow-wrap:anywhere; }
  .publish-tags { display:flex; flex-wrap:wrap; gap:7px; }
  .publish-tags span { padding:5px 8px; border-radius:20px; color:#a9e2c1; background:rgba(86,151,116,.13); font-size:11px; }
  .publish-preview > small { color:var(--muted,#9da5b2); font-size:11px; line-height:1.5; }
  .publish-actions { display:flex; flex-wrap:wrap; gap:8px; }
  .publish-actions button { flex:1 1 145px; min-height:42px; }
  .message-map { display:grid; gap:12px; padding:14px; border-left:3px solid #e7c27a; background:#111923; border-radius:0 12px 12px 0; }
  .message-map h4 { margin:0; font-size:16px; }
  .message-map-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; }
  .message-map-grid > div,.message-next { display:grid; align-content:start; gap:5px; }
  .message-map strong { color:#e7c27a; font-size:13px; }
  .message-map p { margin:0; color:var(--ivory-dim,#d5d0c6); font-size:13px; line-height:1.55; overflow-wrap:anywhere; }
  .message-map small { color:var(--muted,#9da5b2); line-height:1.5; }
  .message-next { padding-top:10px; border-top:1px solid var(--hair-soft,#343a46); }
  .commitment-card { display:grid; gap:10px; padding:13px; border:1px solid #625338; border-radius:12px; background:linear-gradient(135deg,#201d18,#141a22); }
  .commitment-row { display:grid; gap:5px; padding:10px; border-radius:9px; background:#0d141d; }
  .commitment-row > div { display:flex; justify-content:space-between; gap:10px; align-items:baseline; }
  .commitment-row small { color:var(--muted,#9da5b2); font-size:12px; }
  .commitment-row p { margin:0; color:var(--ivory-dim,#d5d0c6); font-size:13px; line-height:1.55; overflow-wrap:anywhere; }
  .action-plan { display:grid; gap:10px; padding-top:12px; border-top:1px solid var(--hair-soft,#343a46); }
  .action-plan-heading { display:flex; align-items:center; justify-content:space-between; gap:10px; }
  .action-plan-heading span { color:#8fd7b0; font-size:12px; }
  .action-item { display:flex; align-items:flex-start; gap:10px; padding:10px; border:1px solid var(--hair-soft,#343a46); border-radius:10px; cursor:pointer; }
  .action-item input { width:18px; height:18px; flex:0 0 auto; accent-color:#8fd7b0; }
  .action-item span { display:grid; gap:4px; min-width:0; }
  .action-item strong { font-size:13px; font-weight:600; overflow-wrap:anywhere; }
  .action-item small { color:var(--muted,#9da5b2); font-size:12px; }
  .action-copy { justify-self:start; border:1px solid #625338; border-radius:9px; padding:9px 12px; color:#f5f0e6; background:#202733; cursor:pointer; }
  .share-button,.suite-entry button { border:1px solid var(--hair-soft,#454b55); border-radius:10px; padding:12px 16px; color:var(--ivory,#f5f0e6); background:#202733; cursor:pointer; font:inherit; }
  .notice { margin:0; color:#8fd7b0; }
  .privacy-note { margin:0; line-height:1.6; }
  .suite-entry { padding:16px 0 0; border-top:1px solid var(--hair-soft,#343a46); }
  .suite-entry div { display:grid; gap:4px; }
  .suite-entry strong { color:var(--ivory,#f5f0e6); }
  .suite-entry span { color:var(--muted,#9da5b2); font-size:13px; }
  @media(max-width:640px) { .field-row,.message-map-grid,.poster-editor { grid-template-columns:1fr; } .poster-theme-control { grid-column:auto; } .poster-theme-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } .poster-variants-heading { flex-direction:column; } .poster-variant-grid { grid-template-columns:repeat(3,minmax(124px,1fr)); overflow-x:auto; padding-bottom:4px; } .poster-variant { padding:8px; } .poster-variant-art { height:178px; } .poster-actions { display:grid; grid-template-columns:1fr; } .result-actions,.suite-entry { align-items:stretch; flex-direction:column; } .result-actions button,.suite-entry button { width:100%; } .publish-tabs { grid-template-columns:1fr; } .publish-desk-heading { flex-direction:column; } .publish-actions { display:grid; grid-template-columns:1fr; } }
  @media(prefers-reduced-motion:reduce) { .life-workbench * { scroll-behavior:auto; } }
</style>
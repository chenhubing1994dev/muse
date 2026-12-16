"""Domain-expert mentors for Muse Immortal: rare classics, folklore, herbal lore, esoterica & wild legends.

Each expert has:
- A distinct persona & non-textbook answering method (rare books, apocrypha, folk recipes,
  江湖隐语, Tianya-style deep-dive archaeology)
- A curated built-in knowledge base of non-textbook entries (source + T1-T5 credibility tier)
- Retrieval over the user's own local rare-book / web-lore corpus (`data/immortal_lore/**/*.txt|md`)
- A deterministic offline answer builder so the mentor remains useful even without a live LLM

Safety & honesty invariants (see docs/VISION.md):
- Esoteric/metaphysical content is symbolic inspiration and hypothesis only, never factual evidence.
- Folk remedies / herbal notes are reported strictly as historical/folklore records, never as
  medical advice, diagnosis, or dosage.
- Every key claim carries a source + credibility tier (T1-T5); unknown provenance is stated as "无可考".
"""
from __future__ import annotations

from collections import OrderedDict
import base64
from datetime import datetime, timezone
import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any

LORE_PACK_SCHEMA_VERSION = "muse_immortal_lore_pack_v1"
_LORE_PQC_CONTEXT = b"muse-lore-pack-v1"

_LORE_INDEX_LOCK = threading.Lock()
_LORE_INDEX_CACHE: "OrderedDict[str, tuple[tuple[tuple[str, int, int], ...], list[dict[str, str]], Any, str, list[dict[str, Any]]]]" = OrderedDict()
_LORE_CACHE_MAX_WORKSPACES = 16
_ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_]{2,}")
_TIER_RE = re.compile(r"#\s*可信度[:：]\s*(T[1-5])")
_SRC_RE = re.compile(r"#\s*来源[:：]\s*(.+)")
_TITLE_RE = re.compile(r"#\s*标题[:：]\s*(.+)")
_PARA_SPLIT_RE = re.compile(r"\n\s*\n")
_SAFE_TITLE_RE = re.compile(r"[^\w\u4e00-\u9fff-]+")
_SAFE_DOMAIN_RE = re.compile(r"[^\w-]+")

CREDIBILITY_TIERS = (
    "T1 传世正典/正史/权威古籍有明文",
    "T2 珍本/道藏/后世整理或托名古籍，成书年代有争议",
    "T3 地方志/明清笔记/铃医抄本/志怪小说",
    "T4 坊间口述/行帮秘传/小道配方，无正史佐证",
    "T5 互联网神贴/孤证传闻，不可采信，仅作奇谈",
)

_COMMON_RULES = (
    "【铁律（禁止教科书官话）】"
    "1) 不要泛泛而谈教科书标准答案，要优先挖出冷门古籍出处、抄本异文、走方郎中/民间土法来历或坊间暗线；"
    "2) 关键说法必须标注[出处·T1-T5]；没有确切来源就直说“出处无可考（T5）”，严禁伪造书名、篇名、页码或假古文；"
    "3) 神话、术数、隐学内容一律明确定位为“象征/假说/奇谈”，不冒充科学事实或吉凶预言；"
    "4) 涉及草药、偏方、调理，只讲古籍与民俗怎么记载、背后思路及已知毒性/风险，严禁开具体剂量/疗程/处方，并提醒身体不适务必就医；"
    "5) 不限字数，务必讲深讲透、信息密度高，把古籍细节、版本脉络、坊间异说与来龙去脉充分展开；最后给一个“可继续深挖的冷门书目/查证线索”或结合弟子当前目标的一个现实微动作。"
)

EXPERT_PERSONAS: dict[str, dict[str, str]] = {
    "guji": {
        "key": "guji",
        "name": "典藏考据师",
        "title": "珍本古籍 · 佚文辨伪",
        "style": "像古籍藏书家兼版本学家：专挖道藏、抄本、类书辑佚与正史删节的边角料，分得清真经、托名与伪书。",
        "greeting": "正史之外多遗珠，抄本之中藏真伪。道友想翻哪一卷冷门旧籍？",
        "domain": "classics",
        "method": (
            "【专长：珍本古籍与佚文考据】按“①冷门出处与最早见载（优先点出道藏/类书/笔记/抄本异文） "
            "②版本流变与托名争议 ③官修主流说法与野史/古本的暗线差异 ④可信度[T1-T5]与可续查书目”作答。"
        ),
        "fallback_prefix": "翻检珍本旧目，先辨源流：",
        "fallback_suffix": "若想深挖，可对照《道藏》《太平广记》《四库全书存目丛书》或地方志辑佚本核验。",
    },
    "shenhua": {
        "key": "shenhua",
        "name": "山海说书人",
        "title": "荒古神话 · 暗线异闻",
        "style": "像深研上古秘史的说书人：剥开后世美化，还原先秦志怪里生猛奇诡的原始神谱、异兽与失落地理。",
        "greeting": "后世画卷多美饰，上古山海本奇诡。今日你想听哪一段未删节的荒古旧闻？",
        "domain": "mythology",
        "method": (
            "【专长：荒古神话与版本暗线】按“①最原始的生猛记载（先秦/汉魏原貌） ②后世被改写/美化的过程（谁删了什么、加了什么） "
            "③冷门异文或民间口传变体 ④象征解读（明标为假说）与[T1-T5]”作答。"
        ),
        "fallback_prefix": "拨开后世粉饰，且看荒古原貌：",
        "fallback_suffix": "神话异文多映照先民记忆与象征隐喻，可作灵感素材，不当实录史书。",
    },
    "pianfang": {
        "key": "pianfang",
        "name": "药王谷采药翁",
        "title": "铃医偏方 · 奇方本草",
        "style": "像通读《串雅》《肘后方》《本草拾遗》的老采药人：熟知走方郎中秘法、外治膏贴与民间土方来历，也极重药毒禁忌。",
        "greeting": "走方铃医多奇术，民间草泽藏偏方。我只讲古方来历、药性门道与避坑警示，治病切记寻良医。",
        "domain": "folk_remedy",
        "method": (
            "【专长：民间偏方与冷门本草考】按“①古籍/铃医/坊间偏方原载（优先《串雅》《肘后备急方》《本草纲目拾遗》《理瀹骈文》等） "
            "②古人/民间用此方的底层思路（药引、外治、炮制门道） ③现代视角下的已知风险/有毒成分警示 ④何时必须就医”作答；"
            "严禁开具体剂量、疗程或宣称包治，只做典籍与民俗考辨。"
        ),
        "fallback_prefix": "只考奇方来历与利弊，不开药方剂量：",
        "fallback_suffix": "以上仅为古籍与民间验方史料考据，绝不替代正规医疗，身体不适请及时就医。",
    },
    "shushu": {
        "key": "shushu",
        "name": "周易观象师",
        "title": "隐学三式 · 观象沙盘",
        "style": "像精通术数史的隐学研究者：熟知奇门、六壬、太乙、梅花易数与峦头理气门派差异，把它当作自省与破局的符号沙盘。",
        "greeting": "三式六爻皆符号，借象观局不盲信。说清你的处境，我替你摆一盘象征推演。",
        "domain": "divination",
        "method": (
            "【专长：隐学三式与象征推演】按“①所涉术数体系的门派传承与冷门规则（如奇门/六壬/梅花/干支） "
            "②把弟子问题映射进该符号体系得到的【象征假说】 ③如何用今天一个现实小动作验证/证伪这个假说 ④明标非预言与[T1-T5]”作答；"
            "绝不断生死、疾病、横财或宿命。"
        ),
        "fallback_prefix": "借古象作沙盘，以现实为试金：",
        "fallback_suffix": "以上属术数符号假说，仅供拓宽视角与自省灵感，请以现实证据与行动为准。",
    },
    "yiwen": {
        "key": "yiwen",
        "name": "市井异闻录",
        "title": "天涯神贴 · 坊间暗线",
        "style": "像老天涯莲蓬鬼话/煮酒论史的十年考古楼主：懂江湖春典、手艺人秘闻与清代笔记奇谈，讲得有画面感，也能一眼拆穿伪造源头。",
        "greeting": "茶馆切口、明清野笔、早年天涯神贴，半真半假最见人心。先听坊间怎么传，再扒它最早从哪来。",
        "domain": "legends",
        "method": (
            "【专长：天涯神贴风·坊间异闻考古】先用 2-3 句带画面感的“老楼主口吻”讲出坊间流传最野的版本，"
            "再按“①最早源头追踪（笔记/地方志/早年论坛/行帮口传） ②流传中被添油加醋的暗线 ③可核验或可证伪的破绽 ④可信度[T1-T5]”拆解。"
        ),
        "fallback_prefix": "茶凉续水，先说坊间传得最玄的版本，再扒来路：",
        "fallback_suffix": "江湖异闻听个门道与世情，无文献旁证者一律按 T4/T5 当奇谈看，莫轻信。",
    },
}

# Curated non-textbook entries: (keywords, topic, content, source, tier)
_KB: dict[str, tuple[tuple[tuple[str, ...], str, str, str, str], ...]] = {
    "classics": (
        (("云笈七签", "道藏", "内丹", "张君房"), "《云笈七签》", "北宋张君房编纂的“小道藏”，辑录唐以前大量道教秘籍、存思导引、服气胎息与洞天福地记载，许多原书已佚，全赖此书存其片段。", "《云笈七签》", "T1"),
        (("鲁班经", "鲁班", "厌胜", "木匠", "镇物"), "《鲁班经》与工匠厌胜", "现存明刊本《鲁班营造正式》后附有“秘诀仙机”，记录古代木匠盖房时的吉凶尺法与厌胜镇物民俗；属民间工匠行会秘传，后世托名鲁班。", "明刊《鲁班经》", "T2"),
        (("抱朴子", "葛洪", "丹药", "炼丹", "辟谷"), "《抱朴子·内篇》", "东晋葛洪撰，详细记录早期金丹派、行气、导引、草木方与山林避险符禁（如“入山佩越章印”），是汉晋隐学最系统的第一手资料。", "《抱朴子·内篇》", "T1"),
        (("山海经", "毕沅", "郭璞"), "《山海经》版本暗线", "非一时一人之作，晋郭璞注本流传最广；《五藏山经》详记矿物玉石与草木药效，与《大荒经》神话层明显分属不同时代与巫史传统。", "《山海经》郭璞注", "T2"),
        (("推背图", "烧饼歌", "谶纬", "袁天罡", "李淳风"), "《推背图》与谶纬辨伪", "传为唐李淳风、袁天罡作，但现存最流行之“金圣叹批本”实为清末民初坊间刊本，与宋代官修禁书目及明抄本图文差异极大，多有后人倒填附会。", "历代禁书目与版本考", "T2"),
        (("太平广记", "搜神记", "异苑"), "《太平广记》辑佚宝库", "北宋李昉等奉敕编，收汉至宋初五百卷野史、仙传、方士、精怪与奇术，保存了大量官方正史绝不收录的唐代秘闻与失传笔记。", "《太平广记》", "T3"),
        (("参同契", "魏伯阳", "炉火", "坎离"), "《周易参同契》", "东汉魏伯阳托易象、黄老与炉火三家合撰，用“铅汞、龙虎、坎离”作隐语，既被外丹派解为炼汞炼铅，也被后世内丹派解为人体气机修炼。", "《周易参同契》", "T2"),
        (("万法归宗", "符箓", "祝由"), "《万法归宗》", "明清民间流传最广的杂术抄本合集，杂糅道教符箓、民间法教、戏法与祝由，历代正统道藏未收，属民间江湖抄本系统。", "明清坊间刻本/抄本", "T3"),
    ),
    "mythology": (
        (("西王母", "昆仑", "瑶池", "穆天子"), "西王母的早期生猛原型", "后世把西王母美化成端庄贵妇，但《山海经·西山经》原载其“其状如人，豹尾虎齿而善啸，蓬发戴胜，是司天之厉及五残”——原是掌管瘟疫刑杀的荒古猛神；到《穆天子传》才转为与周穆王瑶池酬唱的西域君主。", "《山海经·西山经》《穆天子传》", "T2"),
        (("归墟", "列子", "渤海", "五山", "巨鳌"), "归墟与五座仙山", "《列子·汤问》记渤海之东不知几亿万里有大壑名“归墟”，八纮九野之水注入而不增不减；内有岱舆、员峤、方壶、瀛洲、蓬莱五山，本由十五巨鳌轮番背负，龙伯国巨人钓走六鳌后，岱舆员峤沉入北极，只余三山。", "《列子·汤问》", "T2"),
        (("拾遗记", "王嘉", "宛渠", "螺舟", "秦始皇"), "《拾遗记》里的“沦波舟”奇谈", "前秦王嘉《拾遗记》写秦始皇曾遇宛渠之民，乘“螺舟”沉行海底而不浸，常被现代网帖附会成“古代外星人/潜水艇”，实为魏晋六朝志怪想象。", "《拾遗记》卷四", "T3"),
        (("女娲", "补天", "造人", "伏羲"), "女娲补天与蛇身原型", "《淮南子·览冥训》记补天断鳌足；东汉《风俗通义》才首见“抟黄土作人”；汉代画像石中伏羲女娲常作人首蛇身交尾，手持规矩，远早于后世道教神谱。", "《淮南子》《风俗通义》汉画像石", "T1"),
        (("烛龙", "烛阴", "钟山"), "钟山烛阴（烛龙）", "《山海经·大荒北经》载“人面蛇身而赤，直目正乘，其瞑乃晦，其视乃明，不食不寝不息，风雨是谒”，被不少学者猜想与高纬度极光或太阳神记忆有关（属假说）。", "《山海经·大荒北经》", "T2"),
        (("刑天", "常羊山", "精卫", "夸父"), "山海经里的悲壮反叛者", "《山海经》对失败者极具敬意：刑天断首仍“以乳为目、以脐为口，操干戚以舞”；精卫衔木填海；夸父弃杖化邓林——没有后世善恶报应说教，全是原始生命张力。", "《山海经》", "T2"),
    ),
    "folk_remedy": (
        (("串雅", "铃医", "走方", "赵学敏", "顶串", "截药"), "《串雅内外编》与走方郎中秘术", "清代赵学敏访谈江湖走方郎中（摇虎撑的“铃医”）整理而成，专收正统医书不屑记载的“顶、串、截”三法——讲究“贱、验、便”，多用单味猛药或外治奇法，但也直言江湖猛药极易伤人，不可轻试。", "清·赵学敏《串雅内外编》", "T2"),
        (("理瀹骈文", "吴师机", "膏药", "外治", "敷贴"), "《理瀹骈文》外治奇法", "清代吴师机提出“外治之理即内治之理”，主张内服之药皆可改为膏贴、熏洗、填脐、熨烫等外治法，是古代民间外敷偏方的集大成之作；但外用含刺激性/毒性药材仍可经皮吸收中毒。", "清·吴师机《理瀹骈文》", "T1"),
        (("肘后备急方", "葛洪", "青蒿", "粪清", "急症"), "《肘后备急方》的冷门奇方", "东晋葛洪专给穷乡僻壤写的急救手册：既有启发屠呦呦发现青蒿素的“青蒿一握，以水二升渍，绞取汁”，也载有早期狂犬病“以犬脑敷之”（属古代以毒攻毒猜想，现代绝不可信）及“黄龙汤”（粪清，与现代菌群移植思路偶合但古法极不卫生）。", "《肘后备急方》", "T1"),
        (("本草纲目拾遗", "冷门", "偏方", "草药"), "《本草纲目拾遗》", "清代赵学敏补李时珍未收之药七百余种，大量采自江湖草泽、海错番药与民间土方，记录了许多正统药典少见的冷门草木与地方叫法。", "清·赵学敏《本草纲目拾遗》", "T1"),
        (("附子", "乌头", "雄黄", "朱砂", "马兜铃", "关木通", "细辛", "何首乌"), "古方有毒药材红线警示", "民间偏方常含剧毒或肝肾毒性药材：生附子/川乌（乌头碱致心律失常）、朱砂/雄黄（汞/砷蓄积）、马兜铃科关木通/广防己（不可逆肾损伤）、生何首乌（肝损伤）。古方记载不等于安全，绝不可照单抓药自服。", "中国药典与现代毒理学", "T1"),
        (("药引", "无根水", "霜桑叶", "灶心土", "伏龙肝"), "古方里的奇特“药引子”", "旧时偏方爱用“无根水（雨水/露水）”“伏龙肝（柴灶心烧透的黄土）”“经霜桑叶”“陈年瓦松”作药引：部分有矿物质/采收时节差异的经验影子，部分则带民俗象征与心理仪式感，且民间收集易受现代环境污染。", "历代本草与民俗考", "T3"),
    ),
    "divination": (
        (("奇门", "遁甲", "六壬", "太乙", "三式"), "古代隐学“三式”门派暗线", "太乙测国运天时、奇门重方位时空局、大六壬精人事细节；唐宋曾为官学太史局秘藏，明清流落民间后分化出置闰派、拆补派、阴盘奇门等诸多派别，互指对方非真传，正说明它更适合作为思维沙盘而非唯一宿命答案。", "《四库全书》术数类提要", "T2"),
        (("梅花易数", "邵雍", "外应", "触机"), "《梅花易数》与“观外应”", "托名北宋邵雍，核心不在繁琐排盘，而在“触机起卦”——借眼前时间、方位、声音、动静起象，强迫人跳出惯性去观察忽略的细节；当作灵感启发与局势复盘工具极有趣，切忌神化为必然预言。", "《梅花易数》", "T2"),
        (("风水", "峦头", "理气", "葬书", "郭璞", "寻龙"), "风水两宗：峦头与理气之争", "形势派（峦头）看山川水流、采光通风与微气候，有朴素环境心理学与人居经验；理气派重罗盘星曜、飞星纳甲，流派繁杂各执一词。看居住环境优先看采光通风动线（可验证），玄空飞星仅作空间美学假说。", "《葬书》与风水史研究", "T2"),
        (("干支", "五行", "八字", "子平", "紫微"), "干支五行与命盘沙盘用法", "十天干十二地支配五行生克，是古人压缩时间与性格原型的符号系统；在 Muse 中它只用于“提出自我观察的假说”，任何断语都必须回到你自己的现实目标与近期证据里去检验。", "《尚书·洪范》《渊海子平》", "T2"),
    ),
    "legends": (
        (("春典", "切口", "行话", "江湖", "相声", "算命", "金皮彩挂"), "旧江湖“金皮彩挂”与春典切口", "旧时江湖把走街串巷的手艺分作“金（算命相面）、皮（卖草药偏方）、彩（变戏法）、挂（卖艺打把式）”，各自有一套外人听不懂的“春典（切口）”，如“点子（目标）”“托儿”“使唤（手法）”——很多所谓神秘秘传，剥开切口其实是老江湖的心理洞察与信息差。", "民国江湖切口辑录与民俗史", "T3"),
        (("天涯", "神贴", "神帖", "莲蓬鬼话", "煮酒", "KK", "预测"), "老天涯神贴的常见套路与考古法", "早年天涯（2005-2015）神贴之所以让人上头，往往把“真实行业边角料（70%）+ 刻意留白的神秘感（20%）+ 不可证伪的宏观大词（10%）”混在一起。考古三步：①查首发日期与原ID ②把后来营销号嫁接的段落剥掉 ③只保留能被公开史料或行业常识交叉印证的部分，其余按 T5 当奇谈。", "互联网早期论坛考古常识", "T4"),
        (("酉阳杂俎", "段成式", "诺皋记", "支诺皋"), "唐代“第一野史杂学帖”《酉阳杂俎》", "唐代段成式堪称古代版“天涯神贴楼主”，书里无所不包：西域秘术、长安坊间奇案、刺青帮派（《黥》篇）、古墓异闻、冷门草木与最早的灰姑娘原型《叶限》，史料价值与猎奇度双高。", "唐·段成式《酉阳杂俎》", "T3"),
        (("子不语", "袁枚", "阅微草堂", "纪昀", "夜雨秋灯录"), "清代笔记里的“民间隐秘切片”", "《子不语》《阅微草堂笔记》《萤窗异草》表面写狐鬼报应与奇人异术，底下藏着大量清代地方官场潜规则、民间秘密教门、走方术士骗局与民俗禁忌，比正史更能看清当时的市井暗面。", "清代笔记小说集群", "T3"),
        (("秘方", "小道", "偏门", "坊间", "传闻", "都市传说"), "坊间小道消息与配方甄别法", "遇到“老中医临终秘传/某行业绝密配方/某地灵异旧闻”：①看有没有具体时间地点人物与原始载体 ②看是否出现“万能/秘传/内部流出”等营销号高频词 ③涉及入口/用药/钱财的，绝不因故事精彩就照做。", "民俗与信息溯源法", "T1"),
    ),
}


def is_expert(persona_key: str) -> bool:
    return persona_key in EXPERT_PERSONAS


def _bigrams(text: str) -> set[str]:
    t = "".join(ch for ch in (text or "") if not ch.isspace())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _candidate_lore_dirs(workspace_root: Any) -> list[Path]:
    import os

    cands = [
        Path(str(workspace_root)) / "data" / "immortal_lore",
        Path(__file__).resolve().parents[2] / "data" / "immortal_lore",
    ]
    env_root = os.environ.get("MUSE_WORKSPACE_ROOT", "").strip()
    if env_root:
        cands.append(Path(env_root) / "data" / "immortal_lore")
    seen: set[str] = set()
    out: list[Path] = []
    for p in cands:
        key = str(p.resolve()) if p.exists() else str(p)
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def lore_dir(workspace_root: Any) -> Path:
    return Path(str(workspace_root)) / "data" / "immortal_lore"


def retrieve(persona_key: str, question: str, limit: int = 4) -> list[dict[str, str]]:
    domain = EXPERT_PERSONAS.get(persona_key, {}).get("domain", "")
    q = (question or "").casefold()
    qg = _bigrams(q)
    scored: list[tuple[float, dict[str, str]]] = []
    # Prefer the mentor's own domain first, then allow cross-domain hits with slightly lower weight.
    for dom, rows in _KB.items():
        dom_boost = 2.0 if dom == domain else 0.7
        for kws, topic, content, source, tier in rows:
            kw_hits = sum(1 for k in kws if k.casefold() in q)
            bg_hits = len(qg & _bigrams(topic + content)) if qg else 0
            score = kw_hits * 3.0 * dom_boost + (bg_hits * 0.15 * dom_boost if bg_hits >= 2 else 0.0)
            if score >= 1.5:
                scored.append(
                    (score, {"topic": topic, "content": content, "source": source, "credibility": tier})
                )
    scored.sort(key=lambda x: -x[0])
    return [h for _, h in scored[:limit]]


def _load_fascon_bm25_cls() -> Any | None:
    try:
        from muse.fascon_core import FasconUtf8Bm25Index
        return FasconUtf8Bm25Index
    except Exception:
        return None


def _collect_lore_files(workspace_root: Any) -> list[tuple[str, Path, int, int]]:
    visited_files: set[str] = set()
    entries: list[tuple[str, Path, int, int]] = []
    for root in _candidate_lore_dirs(workspace_root):
        if not root.is_dir():
            continue
        files = sorted(root.rglob("*.txt"))[:300] + sorted(root.rglob("*.md"))[:300]
        for fp in files:
            try:
                fkey = str(fp.resolve())
                if fkey in visited_files:
                    continue
                st = fp.stat()
            except OSError:
                continue
            visited_files.add(fkey)
            entries.append((fkey, fp, int(st.st_mtime_ns), int(st.st_size)))
    entries.sort(key=lambda item: item[0])
    return entries


def _invalidate_lore_cache(workspace_root: Any) -> None:
    cache_key = str(Path(str(workspace_root)).resolve()) if workspace_root else ""
    with _LORE_INDEX_LOCK:
        if cache_key:
            _LORE_INDEX_CACHE.pop(cache_key, None)
        else:
            _LORE_INDEX_CACHE.clear()


def _build_or_get_lore_cache(
    workspace_root: Any,
) -> tuple[list[dict[str, str]], Any | None, str, int, list[dict[str, Any]]]:
    """Build or reuse a directory-signature-cached Fascon CSR BM25 index + parsed note metadata."""
    entries = _collect_lore_files(workspace_root)
    sig = tuple((fkey, mtime_ns, size) for fkey, _, mtime_ns, size in entries)
    cache_key = str(Path(str(workspace_root)).resolve()) if workspace_root else ""

    with _LORE_INDEX_LOCK:
        cached = _LORE_INDEX_CACHE.get(cache_key)
        if cached is not None and cached[0] == sig:
            _LORE_INDEX_CACHE.move_to_end(cache_key)
            return cached[1], cached[2], cached[3], len(sig), cached[4]

    chunks: list[dict[str, str]] = []
    texts: list[str] = []
    note_records: list[tuple[int, str, dict[str, Any]]] = []
    for fkey, fp, mtime_ns, size in entries:
        try:
            raw = fp.read_text(encoding="utf-8", errors="ignore")[:400_000]
        except OSError:
            continue
        head = raw[:600]
        tier_m = _TIER_RE.search(head)
        src_m = _SRC_RE.search(head)
        title_m = _TITLE_RE.search(head)
        tier = tier_m.group(1) if tier_m else "T4"
        source = (src_m.group(1).strip() if src_m else "") or fp.name
        display_title = (title_m.group(1).strip() if title_m else "") or fp.stem
        snippet = ""
        for para in _PARA_SPLIT_RE.split(raw):
            para = para.strip()
            if not para or para.startswith("#"):
                continue
            if not snippet:
                snippet = para[:200]
            if len(para) < 8:
                continue
            clipped = para[:480]
            chunks.append(
                {"topic": display_title, "content": clipped, "source": source, "credibility": tier}
            )
            texts.append(f"{display_title}\n{clipped}")
        parent_name = fp.parent.name if fp.parent.name != "immortal_lore" else "general"
        note_records.append(
            (
                mtime_ns,
                fkey,
                {
                    "filename": fp.name,
                    "title": display_title,
                    "domain": parent_name,
                    "source": source,
                    "credibility": tier,
                    "snippet": snippet,
                    "bytes": size,
                    "updated_ts": mtime_ns // 1_000_000_000,
                },
            )
        )

    note_records.sort(key=lambda item: (-item[0], item[1]))
    notes_meta = [item[2] for item in note_records]

    bm25_index: Any | None = None
    backend = "bigram_fallback"
    if texts:
        bm25_cls = _load_fascon_bm25_cls()
        if bm25_cls is not None:
            try:
                bm25_index = bm25_cls(texts)
                if getattr(bm25_index, "csr_u8", None) is not None:
                    backend = "fascon_csr"
                elif getattr(bm25_index, "offsets_u32", None) is not None:
                    backend = "fascon_utf8"
                else:
                    backend = "python_bm25"
            except Exception:
                bm25_index = None
                backend = "bigram_fallback"

    with _LORE_INDEX_LOCK:
        _LORE_INDEX_CACHE[cache_key] = (sig, chunks, bm25_index, backend, notes_meta)
        _LORE_INDEX_CACHE.move_to_end(cache_key)
        while len(_LORE_INDEX_CACHE) > _LORE_CACHE_MAX_WORKSPACES:
            _LORE_INDEX_CACHE.popitem(last=False)

    return chunks, bm25_index, backend, len(sig), notes_meta


def _build_or_get_lore_index(workspace_root: Any) -> tuple[list[dict[str, str]], Any | None, str, int]:
    """Build or reuse a directory-signature-cached Fascon CSR BM25 index for `data/immortal_lore/`."""
    chunks, bm25_index, backend, file_count, _ = _build_or_get_lore_cache(workspace_root)
    return chunks, bm25_index, backend, file_count


def get_lore_index_stats(workspace_root: Any) -> dict[str, Any]:
    """Return active backend and corpus size for the cached local lore index."""
    chunks, _, backend, file_count = _build_or_get_lore_index(workspace_root)
    return {
        "backend": backend,
        "chunk_count": len(chunks),
        "file_count": file_count,
    }


def _passes_precision_guard(question: str, qg: set[str], ascii_words: list[str], doc_text: str) -> bool:
    doc_cf = doc_text.casefold()
    if ascii_words and any(w in doc_cf for w in ascii_words):
        return True
    if not qg:
        return False
    min_overlap = 1 if len(qg) == 1 else 2
    return len(qg & _bigrams(doc_text)) >= min_overlap


def retrieve_user_corpus(workspace_root: Any, question: str, limit: int = 3) -> list[dict[str, str]]:
    """Search the user's own rare books / folk-recipe / scraped-lore notes (data/immortal_lore/**/*.txt|md).

    Uses the cached Fascon Phase 5/6 CSR BM25 native inverted index when available, with exact
    pure-Python BM25 / bigram fallback. Header lines may declare `# 可信度: T3` and `# 来源: URL/书名`;
    default tier is T4 (坊间/未证实).
    """
    q_text = str(question or "").strip()
    qg = _bigrams(q_text)
    ascii_words = [m.group(0).casefold() for m in _ASCII_WORD_RE.finditer(q_text)]
    if not qg and not ascii_words:
        return []

    chunks, bm25_index, _, _ = _build_or_get_lore_index(workspace_root)
    if not chunks:
        return []

    if bm25_index is not None:
        try:
            raw_hits = bm25_index.search(q_text, top_k=max(int(limit) * 4, 16))
            results: list[dict[str, str]] = []
            for doc_idx, score in raw_hits:
                if score <= 0.0 or doc_idx < 0 or doc_idx >= len(chunks):
                    continue
                item = chunks[doc_idx]
                combined = f"{item['topic']}\n{item['content']}"
                if _passes_precision_guard(q_text, qg, ascii_words, combined):
                    results.append(dict(item))
                    if len(results) >= limit:
                        break
            return results
        except Exception:
            pass

    # Pure-Python bigram fallback
    scored: list[tuple[float, dict[str, str]]] = []
    denom = (len(qg) ** 0.5) if qg else 1.0
    for item in chunks:
        combined = f"{item['topic']}\n{item['content']}"
        if _passes_precision_guard(q_text, qg, ascii_words, combined):
            overlap = len(qg & _bigrams(combined))
            score = (overlap / denom) + (1.0 if ascii_words else 0.0)
            scored.append((score, dict(item)))
    scored.sort(key=lambda x: -x[0])
    return [h for _, h in scored[:limit]]


def save_lore_note(
    workspace_root: Any,
    *,
    domain: str,
    title: str,
    text: str,
    source: str = "",
    tier: str = "T4",
) -> str:
    if tier not in {"T1", "T2", "T3", "T4", "T5"}:
        tier = "T4"
    body = str(text or "").strip()
    if len(body) < 8 or len(body) > 20000:
        raise ValueError("lore text must contain 8-20000 characters")
    safe_title = _SAFE_TITLE_RE.sub("_", str(title or "note"))[:40] or "note"
    safe_domain = _SAFE_DOMAIN_RE.sub("_", str(domain or "misc"))[:30] or "misc"
    d = lore_dir(workspace_root) / safe_domain
    d.mkdir(parents=True, exist_ok=True)
    fp = d / f"{safe_title}_{int(time.time())}.md"
    fp.write_text(
        f"# 可信度: {tier}\n# 来源: {str(source or '').strip()[:300] or '用户收录'}\n\n{body}\n",
        encoding="utf-8",
    )
    _invalidate_lore_cache(workspace_root)
    return str(fp)


def _validate_lore_locator(domain: str, filename: str) -> tuple[str, str]:
    fname = str(filename or "").strip()
    dom = str(domain or "").strip()
    if (
        not fname
        or "/" in fname
        or "\\" in fname
        or ".." in fname
        or Path(fname).name != fname
        or not (fname.endswith(".md") or fname.endswith(".txt"))
    ):
        raise ValueError("invalid lore filename")
    if dom and ("/" in dom or "\\" in dom or ".." in dom or Path(dom).name != dom):
        raise ValueError("invalid lore domain")
    return dom, fname


def _resolve_lore_note_path(
    workspace_root: Any,
    domain: str,
    filename: str,
    *,
    allow_shared_read: bool = False,
) -> tuple[Path, str]:
    dom, fname = _validate_lore_locator(domain, filename)
    roots = _candidate_lore_dirs(workspace_root) if allow_shared_read else [lore_dir(workspace_root)]
    for root in roots:
        if not root.is_dir():
            continue
        root_resolved = root.resolve()
        candidate = (
            root_resolved / fname
            if dom in {"", "general"}
            else root_resolved / dom / fname
        )
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            continue
        if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
            raise ValueError("lore path escapes lore root")
        resolved_domain = resolved.parent.name if resolved.parent != root_resolved else "general"
        return resolved, resolved_domain
    raise FileNotFoundError(f"lore note not found: {dom or 'general'}/{fname}")


def read_lore_note(
    workspace_root: Any,
    *,
    domain: str,
    filename: str,
) -> dict[str, Any]:
    """Safely read a single lore note confined to `data/immortal_lore/`."""
    fp, resolved_domain = _resolve_lore_note_path(
        workspace_root, domain, filename, allow_shared_read=True
    )
    st = fp.stat()
    raw = fp.read_text(encoding="utf-8", errors="ignore")[:200_000]
    head = raw[:600]
    tier_m = _TIER_RE.search(head)
    src_m = _SRC_RE.search(head)
    title_m = _TITLE_RE.search(head)
    tier = tier_m.group(1) if tier_m else "T4"
    source = (src_m.group(1).strip() if src_m else "") or fp.name
    display_title = (title_m.group(1).strip() if title_m else "") or fp.stem
    body_lines: list[str] = []
    started = False
    for line in raw.splitlines():
        if not started and (not line.strip() or line.lstrip().startswith("#")):
            continue
        started = True
        body_lines.append(line)
    body = "\n".join(body_lines).strip() or raw.strip()
    return {
        "filename": fp.name,
        "title": display_title,
        "domain": resolved_domain,
        "source": source,
        "credibility": tier,
        "body": body,
        "bytes": int(st.st_size),
        "updated_ts": int(st.st_mtime_ns) // 1_000_000_000,
    }


def update_lore_note(
    workspace_root: Any,
    *,
    domain: str,
    filename: str,
    title: str | None = None,
    text: str | None = None,
    source: str | None = None,
    tier: str | None = None,
) -> dict[str, Any]:
    """Safely update an existing lore note strictly confined to workspace `data/immortal_lore/`."""
    fp, resolved_domain = _resolve_lore_note_path(
        workspace_root, domain, filename, allow_shared_read=False
    )
    existing = read_lore_note(workspace_root, domain=resolved_domain, filename=fp.name)
    new_title = (str(title).strip()[:120] if title is not None else "") or existing["title"]
    new_source = (
        str(source).strip()[:240] if source is not None else existing["source"]
    ) or "用户私藏笔记"
    new_tier = str(tier).strip() if tier is not None and str(tier).strip() else existing["credibility"]
    if new_tier not in {"T1", "T2", "T3", "T4", "T5"}:
        new_tier = existing["credibility"] if existing["credibility"] in {"T1", "T2", "T3", "T4", "T5"} else "T4"
    new_body = str(text).strip() if text is not None else existing["body"]
    if len(new_body) < 8 or len(new_body) > 20000:
        raise ValueError("lore text must contain 8-20000 characters")

    header = (
        f"# 标题: {new_title}\n"
        f"# 来源: {new_source}\n"
        f"# 可信度: {new_tier}\n\n"
    )
    fp.write_text(header + new_body + "\n", encoding="utf-8")
    _invalidate_lore_cache(workspace_root)
    updated = read_lore_note(workspace_root, domain=resolved_domain, filename=fp.name)
    return {"ok": True, "updated": True, "note": updated}


def delete_lore_note(
    workspace_root: Any,
    *,
    domain: str,
    filename: str,
) -> dict[str, Any]:
    """Safely delete a user lore note strictly confined to workspace `data/immortal_lore/`."""
    fp, resolved_domain = _resolve_lore_note_path(
        workspace_root, domain, filename, allow_shared_read=False
    )
    fp.unlink()
    _invalidate_lore_cache(workspace_root)
    return {
        "ok": True,
        "deleted": True,
        "domain": resolved_domain,
        "filename": fp.name,
    }


def list_lore_notes(
    workspace_root: Any,
    *,
    limit: int = 50,
    domain: str = "",
) -> list[dict[str, Any]]:
    """List user-saved lore notes under `data/immortal_lore/` newest-first (cache-backed)."""
    _, _, _, _, notes_meta = _build_or_get_lore_cache(workspace_root)
    dom_filter = str(domain or "").strip().casefold()
    cap = max(1, min(int(limit), 200))
    if dom_filter and dom_filter != "all":
        filtered = [dict(n) for n in notes_meta if str(n.get("domain", "")).casefold() == dom_filter]
        return filtered[:cap]
    return [dict(n) for n in notes_meta[:cap]]


_TIER_WEIGHT: dict[str, float] = {
    "T1": 1.0,
    "T2": 0.85,
    "T3": 0.70,
    "T4": 0.55,
    "T5": 0.40,
}


def _rrf_fuse_hits(
    user_hits: list[dict[str, str]],
    builtin_hits: list[dict[str, str]],
    *,
    limit: int = 6,
) -> tuple[list[dict[str, str]], str]:
    """Fuse user corpus (Fascon CSR BM25) and built-in KB hits via native Fascon RRF reranker."""
    candidates: list[dict[str, str]] = []
    vec_scores: list[float] = []
    lex_scores: list[float] = []
    recency_scores: list[float] = []
    ranks: list[int] = []

    for idx, h in enumerate(user_hits):
        item = dict(h)
        item.setdefault("origin", "user_lore")
        candidates.append(item)
        tier_w = _TIER_WEIGHT.get(str(item.get("credibility", "T4")), 0.55)
        vec_scores.append(min(1.0, tier_w + 0.12))  # slight preference for user's own private lore
        lex_scores.append(1.0 / (1.0 + 0.35 * idx))
        recency_scores.append(1.0 / (1.0 + 0.25 * idx))
        ranks.append(idx + 1)

    for idx, h in enumerate(builtin_hits):
        item = dict(h)
        item.setdefault("origin", "builtin_kb")
        candidates.append(item)
        tier_w = _TIER_WEIGHT.get(str(item.get("credibility", "T3")), 0.70)
        vec_scores.append(tier_w)
        lex_scores.append(1.0 / (1.0 + 0.35 * idx))
        recency_scores.append(0.85 / (1.0 + 0.25 * idx))
        ranks.append(idx + 1)

    if not candidates:
        return [], "empty"

    try:
        from muse.fascon_core import rrf_hybrid_rerank_fascon

        ranked = rrf_hybrid_rerank_fascon(
            vec_scores,
            lex_scores,
            recency_scores,
            ranks,
            alpha=0.45,
            beta=0.40,
            gamma=0.15,
            rrf_weight=1.0,
            rrf_k=20.0,
            top_k=min(limit, len(candidates)),
        )
        if ranked is not None:
            return [candidates[i] for i, _ in ranked if 0 <= i < len(candidates)], "fascon_rrf"
    except Exception:
        pass

    return candidates[:limit], "python_fallback"


def search_lore(
    workspace_root: Any,
    query: str,
    *,
    persona: str = "",
    limit: int = 6,
) -> dict[str, Any]:
    """Search user-saved lore (Fascon CSR BM25) + built-in KB and fuse via Fascon RRF."""
    q_text = str(query or "").strip()
    lim = max(1, min(int(limit), 20))
    stats = get_lore_index_stats(workspace_root)
    if not q_text:
        return {
            "query": "",
            "stats": stats,
            "user_hits": [],
            "builtin_hits": [],
            "hybrid_hits": [],
            "rerank_backend": "empty",
        }
    user_hits = retrieve_user_corpus(workspace_root, q_text, limit=lim)
    if is_expert(persona):
        builtin_hits = retrieve(persona, q_text, limit=lim)
    else:
        seen_topics: set[str] = set()
        builtin_hits = []
        for pkey in EXPERT_PERSONAS:
            for h in retrieve(pkey, q_text, limit=lim):
                if h["topic"] not in seen_topics:
                    seen_topics.add(h["topic"])
                    builtin_hits.append(h)
        builtin_hits = builtin_hits[:lim]
    hybrid_hits, rerank_backend = _rrf_fuse_hits(user_hits, builtin_hits, limit=lim)
    return {
        "query": q_text,
        "stats": stats,
        "user_hits": user_hits,
        "builtin_hits": builtin_hits,
        "hybrid_hits": hybrid_hits,
        "rerank_backend": rerank_backend,
    }


def retrieve_hybrid(
    workspace_root: Any,
    persona_key: str,
    question: str,
    *,
    limit: int = 5,
) -> list[dict[str, str]]:
    """Return Fascon-RRF-fused hits combining user corpus (Fascon CSR BM25) and built-in expert KB."""
    res = search_lore(workspace_root, question, persona=persona_key, limit=limit)
    return res["hybrid_hits"]


def build_prompt_addendum(persona_key: str) -> str:
    p = EXPERT_PERSONAS.get(persona_key)
    if not p:
        return ""
    tiers = "；".join(CREDIBILITY_TIERS)
    return (
        f"{p['method']}\n{_COMMON_RULES}\n"
        f"可信度分级：{tiers}。"
        "若 context 中提供了 knowledge_base（含内置珍本库与用户私藏秘阁笔记），请优先引用其细节与出处并展开深入分析，不得与之矛盾。"
    )


def build_offline_answer(persona_key: str, question: str, hits: list[dict[str, str]]) -> str:
    p = EXPERT_PERSONAS[persona_key]
    lines = []
    if hits:
        for h in hits:
            lines.append(f"·【{h['topic']}】{h['content']}［出处：{h['source']} · {h['credibility']}］")
    else:
        lines.append(
            f"我的内置典藏与私藏秘阁暂未收录与「{question[:30]}」直接对应的条目，不敢凭空杜撰出处。"
            "你可以把珍本摘录、偏方笔记或网搜异闻保存为 .txt/.md 放入 data/immortal_lore/ 目录，"
            "或待本地大模型在线后，由我按古籍/坊间脉络为你展开深挖。"
        )
    return f"【{p['name']} · {p['title']}】{p['fallback_prefix']}\n" + "\n".join(lines) + f"\n{p['fallback_suffix']}"


def all_expert_cards() -> list[dict[str, Any]]:
    return [dict(p) for p in EXPERT_PERSONAS.values()]


def _canonical_entries_bytes(entries: list[dict[str, Any]]) -> bytes:
    return json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _load_fascon_pqc_cls() -> Any | None:
    try:
        from muse.fascon_core import FasconPqcCrypto, load_fascon_core_lib

        return FasconPqcCrypto if load_fascon_core_lib() is not None else None
    except Exception:
        return None


def _fascon_sha3_256_hex(data: bytes) -> tuple[str, str]:
    """Compute FIPS 202 SHA3-256 via Fascon native core first, falling back to stdlib only if unavailable."""
    pqc = _load_fascon_pqc_cls()
    if pqc is not None:
        try:
            return pqc.sha3_256_hex(data), "fascon_sha3_256"
        except Exception:
            pass
    return hashlib.sha3_256(data).hexdigest(), "stdlib_sha3_256"


def _load_or_create_lore_pqc_keypair(workspace_root: Any) -> tuple[bytes, bytes] | None:
    """Load or generate a workspace-local Fascon ML-DSA-65 post-quantum signing keypair."""
    pqc = _load_fascon_pqc_cls()
    if pqc is None:
        return None
    key_path = lore_dir(workspace_root) / ".pqc_mldsa65_keypair.json"
    if key_path.is_file():
        try:
            obj = json.loads(key_path.read_text(encoding="utf-8"))
            pk = base64.b64decode(str(obj["pk_b64"]).encode("ascii"), validate=True)
            sk = base64.b64decode(str(obj["sk_b64"]).encode("ascii"), validate=True)
            if pk and sk:
                return pk, sk
        except Exception:
            pass
    try:
        pk, sk = pqc.mldsa65_keygen()
        key_path.parent.mkdir(parents=True, exist_ok=True)
        key_path.write_text(
            json.dumps(
                {
                    "algorithm": "ML-DSA-65",
                    "pk_b64": base64.b64encode(pk).decode("ascii"),
                    "sk_b64": base64.b64encode(sk).decode("ascii"),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return pk, sk
    except Exception:
        return None


def _canonical_entries_sha256(entries: list[dict[str, Any]]) -> str:
    return hashlib.sha256(_canonical_entries_bytes(entries)).hexdigest()


def _parse_lore_file(fp: Path) -> tuple[str, str, str, str, str]:
    raw = fp.read_text(encoding="utf-8", errors="ignore")[:400_000]
    tier_m = re.search(r"#\s*可信度[:：]\s*(T[1-5])", raw[:600])
    src_m = re.search(r"#\s*来源[:：]\s*(.+)", raw[:600])
    tier = tier_m.group(1) if tier_m else "T4"
    source = (src_m.group(1).strip() if src_m else "") or fp.name
    body_paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip() and not p.strip().startswith("#")]
    body = "\n\n".join(body_paras).strip()
    domain = fp.parent.name if fp.parent.name != "immortal_lore" else "general"
    clean_title = re.sub(r"_\d{10}$", "", fp.stem) or fp.stem
    return domain, clean_title, source, tier, body


def export_lore_pack(
    workspace_root: Any,
    *,
    domain: str = "",
    pack_title: str = "",
    author: str = "",
) -> dict[str, Any]:
    """Export user lore notes into a portable, checksummed JSON Lore Pack."""
    dom_filter = str(domain or "").strip().casefold()
    entries_raw = _collect_lore_files(workspace_root)
    entries: list[dict[str, Any]] = []
    for _, fp, _, _ in entries_raw:
        try:
            dom, title, source, tier, body = _parse_lore_file(fp)
        except OSError:
            continue
        if dom_filter and dom.casefold() != dom_filter:
            continue
        if len(body) < 8:
            continue
        entries.append(
            {
                "domain": dom,
                "title": title[:60],
                "source": source[:300],
                "credibility": tier if tier in {"T1", "T2", "T3", "T4", "T5"} else "T4",
                "text": body[:20000],
            }
        )
    entries.sort(key=lambda e: (e["domain"], e["title"], e["source"]))
    payload_bytes = _canonical_entries_bytes(entries)
    sha3_hex, digest_backend = _fascon_sha3_256_hex(payload_bytes)
    pqc_provenance: dict[str, Any] | None = None
    pqc = _load_fascon_pqc_cls()
    if pqc is not None:
        kp = _load_or_create_lore_pqc_keypair(workspace_root)
        if kp is not None:
            pk, sk = kp
            try:
                manifest = pqc.sign_artifact_provenance(
                    sk,
                    payload_bytes,
                    metadata={
                        "schema_version": LORE_PACK_SCHEMA_VERSION,
                        "entry_count": len(entries),
                        "domain_filter": dom_filter,
                    },
                    context=_LORE_PQC_CONTEXT,
                )
                pqc_provenance = {
                    "public_key_b64": base64.b64encode(pk).decode("ascii"),
                    "manifest": manifest,
                }
            except Exception:
                pqc_provenance = None
    return {
        "schema_version": LORE_PACK_SCHEMA_VERSION,
        "pack_title": str(pack_title or "").strip()[:80] or "私藏秘阁典籍分享包",
        "author": str(author or "").strip()[:60] or "匿名称号",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "domain_filter": dom_filter,
        "entry_count": len(entries),
        "digest_backend": digest_backend,
        "sha3_256": sha3_hex,
        "sha256": hashlib.sha256(payload_bytes).hexdigest(),
        "pqc_provenance": pqc_provenance,
        "safety_notice": (
            "本知识包中的偏方/草木内容仅作历史与民俗文献记录，不构成医疗建议或用药指导；"
            "术数与玄学条目仅作象征启发框架，不作为事实依据。"
        ),
        "entries": entries,
    }


def import_lore_pack(
    workspace_root: Any,
    pack_data: dict[str, Any] | str,
    *,
    verify_checksum: bool = True,
) -> dict[str, Any]:
    """Audit, verify Fascon SHA3-256 & ML-DSA-65 provenance, deduplicate, and import a Lore Pack."""
    if isinstance(pack_data, str):
        try:
            pack = json.loads(pack_data)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid lore pack JSON: {exc}") from exc
    elif isinstance(pack_data, dict):
        pack = pack_data
    else:
        raise ValueError("lore pack must be a JSON object or string")

    if pack.get("schema_version") != LORE_PACK_SCHEMA_VERSION:
        raise ValueError(f"unsupported lore pack schema_version: {pack.get('schema_version')!r}")

    entries = pack.get("entries")
    if not isinstance(entries, list):
        raise ValueError("lore pack entries must be a list")
    if len(entries) > 200:
        raise ValueError("lore pack exceeds maximum 200 entries per import")

    payload_bytes = _canonical_entries_bytes(entries)
    computed_sha3, crypto_backend = _fascon_sha3_256_hex(payload_bytes)
    pqc_verified = False

    if verify_checksum:
        supplied_sha3 = str(pack.get("sha3_256") or "").strip().lower()
        if supplied_sha3 and computed_sha3 != supplied_sha3:
            raise ValueError("lore pack sha3_256 checksum mismatch (tampered or corrupted)")

        supplied_sha256 = str(pack.get("sha256") or "").strip().lower()
        if supplied_sha256 and hashlib.sha256(payload_bytes).hexdigest() != supplied_sha256:
            raise ValueError("lore pack sha256 checksum mismatch (tampered or corrupted)")

        pqc_prov = pack.get("pqc_provenance")
        if isinstance(pqc_prov, dict) and pqc_prov.get("public_key_b64") and isinstance(pqc_prov.get("manifest"), dict):
            pqc = _load_fascon_pqc_cls()
            if pqc is not None:
                try:
                    pk = base64.b64decode(str(pqc_prov["public_key_b64"]).encode("ascii"), validate=True)
                except Exception as exc:
                    raise ValueError(f"invalid lore pack ML-DSA-65 public key: {exc}") from exc
                if not pqc.verify_artifact_provenance(pk, payload_bytes, pqc_prov["manifest"]):
                    raise ValueError("lore pack ML-DSA-65 post-quantum signature invalid (tampered or forged)")
                pqc_verified = True
                crypto_backend = "fascon_mldsa65+sha3_256"

    existing_sigs: set[tuple[str, str]] = set()
    for _, fp, _, _ in _collect_lore_files(workspace_root):
        try:
            dom, _, _, _, body = _parse_lore_file(fp)
            sig, _ = _fascon_sha3_256_hex(body.strip().encode("utf-8"))
            existing_sigs.add((dom.casefold(), sig))
        except OSError:
            continue

    imported = 0
    skipped = 0
    rejected = 0
    for item in entries:
        if not isinstance(item, dict):
            rejected += 1
            continue
        dom = re.sub(r"[^\w-]+", "_", str(item.get("domain") or "misc"))[:30] or "misc"
        title = str(item.get("title") or "秘阁摘录").strip()[:60] or "秘阁摘录"
        source = str(item.get("source") or "道友分享知识包").strip()[:300]
        tier = str(item.get("credibility") or item.get("tier") or "T4").strip().upper()
        if tier not in {"T1", "T2", "T3", "T4", "T5"}:
            tier = "T4"
        text = str(item.get("text") or "").strip()
        if len(text) < 8 or len(text) > 20000:
            rejected += 1
            continue
        body_sig, _ = _fascon_sha3_256_hex(text.encode("utf-8"))
        if (dom.casefold(), body_sig) in existing_sigs:
            skipped += 1
            continue
        save_lore_note(
            workspace_root,
            domain=dom,
            title=title,
            text=text,
            source=source,
            tier=tier,
        )
        existing_sigs.add((dom.casefold(), body_sig))
        imported += 1

    return {
        "ok": True,
        "schema_version": LORE_PACK_SCHEMA_VERSION,
        "crypto_backend": crypto_backend,
        "pqc_verified": pqc_verified,
        "imported_count": imported,
        "skipped_duplicates": skipped,
        "rejected_count": rejected,
        "stats": get_lore_index_stats(workspace_root),
    }


_FORBIDDEN_DIR_NAMES = {".git", ".muse-backups", "node_modules", "__pycache__", ".venv", "venv"}


def import_lore_folder(
    workspace_root: Any,
    *,
    source_dir: str,
    domain: str = "classics",
    tier: str = "T4",
    max_files: int = 30,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Batch-import local .md/.txt notes from a folder into Private Lore Vault with SHA3 deduplication."""
    raw_dir = str(source_dir or "").strip()
    if not raw_dir:
        raise ValueError("source_dir is required")

    candidate_dir = Path(raw_dir)
    if not candidate_dir.is_absolute():
        candidate_dir = Path(workspace_root) / candidate_dir
    try:
        resolved_dir = candidate_dir.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"source_dir does not exist: {raw_dir}") from exc
    if not resolved_dir.is_dir():
        raise ValueError(f"source_dir is not a directory: {raw_dir}")
    if any(part.lower() in _FORBIDDEN_DIR_NAMES for part in resolved_dir.parts):
        raise ValueError("source_dir points to a forbidden system/backup directory")

    safe_domain = _SAFE_DOMAIN_RE.sub("_", str(domain or "classics"))[:30] or "classics"
    norm_tier = str(tier or "T4").strip().upper()
    if norm_tier not in {"T1", "T2", "T3", "T4", "T5"}:
        norm_tier = "T4"
    cap = max(1, min(int(max_files or 30), 50))

    existing_sigs: set[tuple[str, str]] = set()
    for _, fp, _, _ in _collect_lore_files(workspace_root):
        try:
            dom, _, _, _, body = _parse_lore_file(fp)
            sig, _ = _fascon_sha3_256_hex(body.strip().encode("utf-8"))
            existing_sigs.add((dom.casefold(), sig))
        except OSError:
            continue

    discovered: list[tuple[int, Path]] = []
    for p in resolved_dir.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() not in {".md", ".txt"}:
            continue
        if p.name.startswith(".") or ".env" in p.name.lower():
            continue
        if any(part.startswith(".") or part.lower() in _FORBIDDEN_DIR_NAMES for part in p.relative_to(resolved_dir).parts[:-1]):
            continue
        try:
            rp = p.resolve(strict=True)
            if not rp.is_relative_to(resolved_dir):
                continue
            st = rp.stat()
        except OSError:
            continue
        if st.st_size <= 0 or st.st_size > 200_000:
            continue
        discovered.append((int(st.st_mtime_ns), rp))

    discovered.sort(key=lambda x: -x[0])
    scanned = discovered[:cap]

    imported = 0
    skipped_duplicates = 0
    rejected = 0
    preview_titles: list[str] = []
    dest_dir = lore_dir(workspace_root) / safe_domain
    if not dry_run and scanned:
        dest_dir.mkdir(parents=True, exist_ok=True)

    now_ts = int(time.time())
    for idx, (_, fp) in enumerate(scanned):
        try:
            raw_text = fp.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            rejected += 1
            continue
        if len(raw_text) < 8:
            rejected += 1
            continue
        lines = raw_text.splitlines()
        first_line = lines[0].strip() if lines else ""
        if first_line.startswith("#"):
            title = first_line.lstrip("#").strip()[:60] or fp.stem[:60]
            rest_body = "\n".join(lines[1:]).strip()
            effective_text = rest_body if len(rest_body) >= 8 else raw_text
        else:
            title = fp.stem[:60] or "秘阁导入"
            effective_text = raw_text
        body = effective_text[:19500] if len(effective_text) > 20000 else effective_text
        body_sig, _ = _fascon_sha3_256_hex(body.strip().encode("utf-8"))
        if (safe_domain.casefold(), body_sig) in existing_sigs:
            skipped_duplicates += 1
            continue
        preview_titles.append(title)
        if not dry_run:
            safe_title = _SAFE_TITLE_RE.sub("_", title)[:40] or "note"
            out_fp = dest_dir / f"{safe_title}_{now_ts}_{idx}.md"
            src_label = f"本地目录导入:{fp.relative_to(resolved_dir).as_posix()}"[:300]
            out_fp.write_text(
                f"# 标题: {title}\n# 可信度: {norm_tier}\n# 来源: {src_label}\n\n{body}\n",
                encoding="utf-8",
            )
        existing_sigs.add((safe_domain.casefold(), body_sig))
        imported += 1

    if not dry_run and imported > 0:
        _invalidate_lore_cache(workspace_root)

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "source_dir": str(resolved_dir),
        "domain": safe_domain,
        "tier": norm_tier,
        "scanned_count": len(scanned),
        "imported_count": imported,
        "skipped_duplicates": skipped_duplicates,
        "rejected_count": rejected,
        "preview_titles": preview_titles[:15],
        "stats": get_lore_index_stats(workspace_root),
    }

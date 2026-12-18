"""CLI entrypoint extracted from ``muse.soul_72_transformations``."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def _core() -> Any:
    from muse import soul_72_transformations

    return soul_72_transformations


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul-72",
        description="Muse 七十二变技能矩阵 × 自由合体进化 × 四维创作蜂群 × 自然语言多步技能链编排器",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    p_list = sub.add_parser("list", help="列出全部 72 变神通技能、流派与修为进度")
    p_list.add_argument("--realm", default="", help="按八大流派筛选（swarm/insight/visual/sonic/narrative/publish/evolution/sovereign）")

    p_cast = sub.add_parser("cast", help="通过 MuseCommander 施展任意一变神通或合体变")
    p_cast.add_argument("skill", help="技能编号（如 T01 / T23 / T31）或中文名称（如 火眼金睛 / 点石成金）或合体变 ID")
    p_cast.add_argument("--intent", default="", help="施法创作意图")
    p_cast.add_argument("--language", default="zh-HK")

    p_fuse = sub.add_parser("fuse", help="融合 2–3 变进化出全新永久「合体神通 Combo」")
    p_fuse.add_argument("codes", nargs="+", help="2–3 个技能编号，例如 T01 T22 T31")
    p_fuse.add_argument("--name", default="", help="自定义合体神通名称")
    p_fuse.add_argument("--intent", default="", help="合体意图")

    p_swarm = sub.add_parser("swarm", help="一键召唤四维创作蜂群协同导演 + 合成专属立体声原声 WAV")
    p_swarm.add_argument("--topic", default="", help="创作主题火种")
    p_swarm.add_argument("--skills", default="T01,T22,T31", help="逗号分隔的技能编号")
    p_swarm.add_argument("--language", default="zh-HK")

    p_plan = sub.add_parser("plan", help="根据自然语言目标、预设或模板只读预览多步 72 变技能链方案")
    p_plan.add_argument("goal", nargs="?", default="", help="自然语言创作或体检目标")
    p_plan.add_argument("--preset", default="", help="内置预设名（viral_short_pipeline / aesthetic_upgrade_loop / podcast_and_publish / sovereign_health_check / rocm_wan21_one_click）")
    p_plan.add_argument("--template", default="", help="自定义已保存模板 ID")
    p_plan.add_argument("--skills", default="", help="可选：逗号分隔的显式技能编号")
    p_plan.add_argument("--max-steps", type=int, default=4, help="最多编排步数（2..6）")

    p_chain = sub.add_parser("chain", help="通过 MuseCommander 执行多步 72 变技能链并输出 SHA-256 报告")
    p_chain.add_argument("goal", nargs="?", default="", help="自然语言创作或体检目标")
    p_chain.add_argument("--preset", default="", help="内置预设名")
    p_chain.add_argument("--template", default="", help="自定义已保存模板 ID")
    p_chain.add_argument("--skills", default="", help="可选：逗号分隔的显式技能编号")
    p_chain.add_argument("--max-steps", type=int, default=4, help="最多编排步数（2..6）")
    p_chain.add_argument("--language", default="zh-HK")
    p_chain.add_argument("--wan21-stage", action="store_true", help="同时联动 12GB 显存水位自动准备 Wan 2.1 工作流 JSON")

    p_tpl_save = sub.add_parser("template-save", help="将当前多步技能链保存为永久可复用自定义模板")
    p_tpl_save.add_argument("name", help="自定义模板名称")
    p_tpl_save.add_argument("--skills", default="", help="逗号分隔的技能编号（留空则按目标自动路由）")
    p_tpl_save.add_argument("--goal", default="", help="默认创作或体检目标")
    p_tpl_save.add_argument("--preset", default="", help="可选基础预设名")
    p_tpl_save.add_argument("--wan21-stage", action="store_true", help="默认联动 Wan 2.1 工作流准备")

    sub.add_parser("templates", help="列出全部已保存的自定义 72 变技能链模板")
    sub.add_parser("evolve", help="查看八大流派修为雷达与自主进化推荐方案")

    p_arena = sub.add_parser("arena", help="同题双链路 A/B 赛马评审并输出量化裁决报告")
    p_arena.add_argument("goal", nargs="?", default="", help="共同创作目标")
    p_arena.add_argument("--preset-a", default="viral_short_pipeline", help="Arm A 预设名")
    p_arena.add_argument("--preset-b", default="podcast_and_publish", help="Arm B 预设名")
    p_arena.add_argument("--language", default="zh-HK")

    p_pexp = sub.add_parser("pack-export", help="导出无密文便携 72 变合体与模板分享包 (.json + .zip)")
    p_pexp.add_argument("--label", default="muse-72-pack", help="技能包标签名")

    p_pimp = sub.add_parser("pack-import", help="导入外部无密文 72 变便携技能包 (.json 或 .zip)")
    p_pimp.add_argument("pack_path", help="技能包文件路径")

    p_grim = sub.add_parser("grimoire", help="一键生成零外网离线交互式 72 变总谱图鉴与统一创作展厅 (.html)")
    p_grim.add_argument("--title", default="", help="自定义图鉴展厅标题")

    sub.add_parser("spirit", help="查看当前修仙幻境境界、总灵力、活跃灵潮与 16 大世间罕有珍稀灵材")

    p_tide = sub.add_parser("tide", help="汇聚当前灵潮与珍稀灵材，合成 22050Hz 立体声生机音轨并提升灵境修为")
    p_tide.add_argument("--material", default="", help="灵材编号（M01..M16，留空默认跟随当前活跃灵潮）")
    p_tide.add_argument("--focus", default="", help="本次灵潮采气聚焦的创作意图")
    p_tide.add_argument("--language", default="zh-HK")

    p_series = sub.add_parser("series", help="一键编排 2–6 集连贯 72 变跨集系列正传（自动注入珍稀灵材与伏笔衔接）")
    p_series.add_argument("--title", default="", help="系列正传名称")
    p_series.add_argument("--episodes", type=int, default=3, help="连贯集数（2..6）")
    p_series.add_argument("--material", default="", help="首集主导珍稀灵材编号（M01..M16）")
    p_series.add_argument("--language", default="zh-HK")

    p_elixir = sub.add_parser("elixir", help="融合 2–3 味珍稀灵材与 72 变开炉炼制专属生机灵丹（可选直出 9:16 实片包）")
    p_elixir.add_argument("--materials", default="M01,M02,M05", help="逗号分隔的 2–3 味灵材编号（M01..M16）")
    p_elixir.add_argument("--name", default="", help="自定义灵丹名称")
    p_elixir.add_argument("--skill", default="T20", help="绑定共振的 72 变编号（T01..T72）")
    p_elixir.add_argument("--intent", default="", help="炼丹创作意图")
    p_elixir.add_argument("--render-film", action="store_true", help="炼成后同步一键直出 9:16 本地灵境实片包")
    p_elixir.add_argument("--language", default="zh-HK")

    sub.add_parser("milestones", help="查看灵境十重里程碑成就殿堂完成度与下一项冲刺目标")

    p_wex = sub.add_parser("wan21-elixir", help="将炼丹融合配方一键直推 12GB 显存安全档位 Wan 2.1 视频工作流")
    p_wex.add_argument("--elixir-id", default="", help="目标灵丹 ID（留空默认取最新成丹，无丹时自动启炉炼制）")
    p_wex.add_argument("--tier", default="", help="可选显存安全档位（S0/S1/S2/S3，留空自动探测）")
    p_wex.add_argument("--live", action="store_true", help="尝试实时提交至本机 ComfyUI :8188（默认仅生成安全工作流 JSON）")
    p_wex.add_argument("--prompt", default="", help="可选附加导演运镜提示词")

    p_oracle = sub.add_parser("oracle", help="摇取每日珍稀灵材 × 72 变灵机创意签筒")
    p_oracle.add_argument("--seed", default="", help="可选自定义灵感种子词")

    p_sym = sub.add_parser("symphony", help="一键执行七阶『九宫灵境交响大成』（灵签+合体+灵潮WAV+炼丹实片+12GB Wan2.1+四平台待签批宣发包+离线典籍）")
    p_sym.add_argument("topic", nargs="?", default="", help="创作主题意图（留空自动采用当日灵签主题）")
    p_sym.add_argument("--materials", default="", help="可选逗号分隔 2–3 味灵材编号（M01..M16）")
    p_sym.add_argument("--skills", default="", help="可选逗号分隔 2–3 门 72 变编号（T01..T72）")
    p_sym.add_argument("--no-film", action="store_true", help="跳过 9:16 实片渲染以加速轻量化跑通")
    p_sym.add_argument("--live-wan21", action="store_true", help="同时实时提交 Wan 2.1 工作流至本机 :8188")
    p_sym.add_argument("--language", default="zh-HK")

    p_rzip = sub.add_parser("release-zip", help="将指定或最新一场九宫灵境交响打包为无密文离线主权成品 ZIP")
    p_rzip.add_argument("--symphony-id", default="", help="目标交响 ID（留空默认取最新一场）")
    p_rzip.add_argument("--label", default="", help="可选成品包标签名")

    p_sbat = sub.add_parser("series-symphony", help="一键批产 2–6 集九宫灵境连载正传（含分集灵丹/WAV/Wan2.1/四平台待签批宣发包与离线 ZIP）")
    p_sbat.add_argument("--title", default="", help="连载名称")
    p_sbat.add_argument("--episodes", type=int, default=3, help="连载集数（2..6）")
    p_sbat.add_argument("--render-film", action="store_true", help="每集同时渲染 9:16 本地实片包")
    p_sbat.add_argument("--no-zip", action="store_true", help="不自动打包整套离线主权 ZIP")
    p_sbat.add_argument("--language", default="zh-HK")

    p_mforge = sub.add_parser("material-forge", help="自炼全新世间罕有珍稀灵材（M17+），永久入库并联动炼丹/灵潮/典籍")
    p_mforge.add_argument("name", help="新灵材名称（如：蓬莱星海翠露）")
    p_mforge.add_argument("--grade", default="仙品", help="灵材品阶（灵品/圣品/神品/仙品）")
    p_mforge.add_argument("--element", default="木", help="五行元素（光/木/水/火/土/金/风/雷）")
    p_mforge.add_argument("--realm", default="visual", help="绑定流派（swarm/insight/visual/sonic/narrative/publish/evolution/sovereign）")
    p_mforge.add_argument("--aura", type=int, default=185, help="灵力值（110..240）")
    p_mforge.add_argument("--freq", type=float, default=528.0, help="声景基频 Hz（220..880）")
    p_mforge.add_argument("--palette", default="", help="视觉色板描述")
    p_mforge.add_argument("--note", default="", help="生机意象与世界观描述")
    p_mforge.add_argument("--hook", default="", help="3 秒画面创意钩子")

    p_mprev = sub.add_parser("material-preview", help="为任意内置或自炼灵材（M01..M17+）合成 22050Hz 立体声试听 WAV")
    p_mprev.add_argument("code", nargs="?", default="M01", help="灵材编号（如 M01 / M17）")

    p_zinsp = sub.add_parser("zip-inspect", help="逐文件展开核验离线无密文主权成品 ZIP 内所有条目与 SHA-256 指纹")
    p_zinsp.add_argument("zip_id", help="成品 ZIP ID（如 relzip_... 或 serzip_...）")

    p_mmix = sub.add_parser("material-mix", help="自由混合 2–5 味珍稀灵材（含 M17+）炼制多声部共鸣音景 WAV 与 SVG 波形")
    p_mmix.add_argument("codes", nargs="+", help="2–5 个灵材编号（如 M01 M05 M12）")
    p_mmix.add_argument("--title", default="", help="混音音景名称")
    p_mmix.add_argument("--style", default="vitality_chord", choices=["vitality_chord", "tide_ripple", "astral_drone"], help="共鸣和声风格")
    p_mmix.add_argument("--duration", type=float, default=6.0, help="时长秒数（3.0..9.5）")

    sub.add_parser("signoff-ledger", help="查看四平台人工签发历史台账（严格 manual_by_human_only 审计记录）")

    p_mfilm = sub.add_parser("mix-film", help="将多灵材共鸣混音（mix72_...）一键直出 9:16 本地灵境实片包")
    p_mfilm.add_argument("--mix-id", default="", help="源混音 ID（留空默认取最新混音，无混音时自动合成）")
    p_mfilm.add_argument("--title", default="", help="9:16 实片标题")
    p_mfilm.add_argument("--skill", default="T20", help="绑定共振 72 变编号（T01..T72）")
    p_mfilm.add_argument("--language", default="zh-HK")

    p_sbr = sub.add_parser("series-branch", help="对既有九宫连载开启 2–4 集平行分支续写新季（继承母系伏笔 + 人工签批四平台包 + 离线 ZIP）")
    p_sbr.add_argument("--parent-id", default="", help="母系连载批次 ID（留空自动承接最新一期连载）")
    p_sbr.add_argument("--title", default="", help="分支新季名称")
    p_sbr.add_argument("--twist", default="", help="平行分岔转折点设定")
    p_sbr.add_argument("--episodes", type=int, default=2, help="分支集数（2..4）")
    p_sbr.add_argument("--no-zip", action="store_true", help="跳过分支离线主权 ZIP 打包")
    p_sbr.add_argument("--language", default="zh-HK")

    p_bw21 = sub.add_parser("branch-wan21", help="将九宫平行分支所有分集一键批量导出 12GB 安全档位 Wan 2.1 ComfyUI 工作流 JSON")
    p_bw21.add_argument("--branch-id", default="", help="目标平行分支 ID（留空默认取最新分支）")
    p_bw21.add_argument("--tier", default="", help="可选 12GB 显存档位（S0/S1/S2/S3，留空自动探测）")
    p_bw21.add_argument("--note", default="", help="可选附加运镜与光影提示词")

    p_omni = sub.add_parser("series-omnibus", help="一键打包「母系列 + 全部分支 + 12GB Wan 2.1 队列 + 交互谱系 SVG」跨代离线无密文合集 ZIP 宝库，或下钻检验任意谱系节点")
    p_omni.add_argument("--parent-id", default="", help="目标母系连载批次 ID（留空自动取最新母系）")
    p_omni.add_argument("--label", default="", help="可选跨代合集宝库标签名")
    p_omni.add_argument("--no-audio", action="store_true", help="跳过内嵌 WAV 音轨以生成轻量合集 ZIP")
    p_omni.add_argument("--inspect-node", default="", help="可选：只读下钻检验指定谱系节点 ID（ser9_.../sbr9_.../bwan21_...）")

    p_rx = sub.add_parser("element-rx", help="五行灵材生克自动配伍推荐（M01–M17+ × 72 变，可选一键按方炼制共鸣 WAV）")
    p_rx.add_argument("--goal", default="", help="创作主题意图（留空自动跟随活跃灵潮）")
    p_rx.add_argument("--element", default="", help="可选起手五行元素（木/火/土/金/水/光/风/雷）")
    p_rx.add_argument("--count", type=int, default=3, help="配伍灵材味数（2..5）")
    p_rx.add_argument("--apply", action="store_true", help="通过 MuseCommander 直接按方炼制立体声共鸣 WAV")

    p_oimp = sub.add_parser("omnibus-import", help="验签并幂等导入还原跨代鸿蒙总谱离线合集 ZIP（逐文件 SHA-256 校验 · 零密文）")
    p_oimp.add_argument("--zip-id", default="", help="工作区内既有合集 ZIP ID（如 omni9_...）")
    p_oimp.add_argument("--zip-path", default="", help="外部跨代合集 ZIP 文件路径")

    p_ebr = sub.add_parser("element-bridge", help="五行灵材处方一键双驱：9:16 灵境成片 + 12GB Wan 2.1 ComfyUI 离线工作流")
    p_ebr.add_argument("--prescription-id", default="", help="可选：已有处方 ID（留空则按参数现配现炼）")
    p_ebr.add_argument("--goal", default="", help="创作主题意图（留空自动跟随活跃灵潮）")
    p_ebr.add_argument("--element", default="", help="可选起手五行元素（木/火/土/金/水/光/风/雷）")
    p_ebr.add_argument("--count", type=int, default=3, help="配伍灵材味数（2..5）")
    p_ebr.add_argument("--tier", default="", help="可选 12GB 显存档位标签")

    p_odiff = sub.add_parser("omnibus-diff", help="只读预审跨代鸿蒙总谱合集 ZIP 差异（零写入 · 逐文件 SHA-256 验签与去重预判）")
    p_odiff.add_argument("--zip-id", default="", help="工作区内既有合集 ZIP ID（如 omni9_...）")
    p_odiff.add_argument("--zip-path", default="", help="外部跨代合集 ZIP 文件路径")

    p_bzip = sub.add_parser("bridge-zip", help="将五行双引擎直驱成品（9:16 成片 + 12GB Wan 2.1 + WAV + 星图 SVG）封存为无密文主权 ZIP")
    p_bzip.add_argument("--bridge-id", default="", help="目标双引擎桥接 ID（如 rxbr_...，留空自动取最新或现炼）")
    p_bzip.add_argument("--label", default="", help="可选宝库标签名")
    p_bzip.add_argument("--no-audio", action="store_true", help="跳过内嵌 WAV 音轨以生成轻量宝库 ZIP")

    sub.add_parser("starmap", help="输出五行灵境 8 大元素交互能量星图 SVG 与各脉能量统计（只读零外链）")

    p_bimp = sub.add_parser("bridge-zip-import", help="验签并幂等导入还原五行双引擎主权 ZIP（支持 --dry-run 只读 Diff 预审）")
    p_bimp.add_argument("--zip-id", default="", help="工作区内既有双引擎 ZIP ID（如 rxzip_...）")
    p_bimp.add_argument("--zip-path", default="", help="外部双引擎 ZIP 文件路径")
    p_bimp.add_argument("--dry-run", action="store_true", help="仅做只读 SHA-256 验签与差异预审（零写入）")

    p_alm = sub.add_parser("almanac", help="编纂导出 72 变 × 五行灵材全周期主权创作年鉴（Markdown + SHA-256 清单）")
    p_alm.add_argument("--title", default="", help="可选自定义年鉴标题")

    p_sms = sub.add_parser("starmap-snapshot", help="捕获当前八元灵境星图演化快照并输出历史对比曲线 SVG")
    p_sms.add_argument("--label", default="", help="可选演化里程碑标签名")

    p_ahtml = sub.add_parser("almanac-html", help="导出离线可打印零 CDN 主权年鉴珍藏刊 HTML（可选附带 SHA-256 ZIP）")
    p_ahtml.add_argument("--title", default="", help="可选自定义珍藏刊标题")
    p_ahtml.add_argument("--no-zip", action="store_true", help="仅生成 HTML 与清单，不额外打包 almzip_*.zip")

    p_w21q = sub.add_parser("wan21-queue", help="查看 12GB Wan 2.1 批量渲染优先级队列，或调整优先级 / 登记成片质检反馈")
    p_w21q.add_argument("--promote", default="", help="可选：要调整优先级的队列条目 ID")
    p_w21q.add_argument("--priority", default="high", choices=["high", "normal", "low"], help="目标优先级档位")
    p_w21q.add_argument("--qc-item", default="", help="可选：要登记成片质检反馈的队列条目 ID")
    p_w21q.add_argument("--sharpness", type=int, default=88, help="清晰度评分（0..100）")
    p_w21q.add_argument("--motion", type=int, default=86, help="运动稳定性评分（0..100）")
    p_w21q.add_argument("--resonance", type=int, default=92, help="五行灵材共振评分（0..100）")
    p_w21q.add_argument("--notes", default="", help="质检备注")

    p_w21p = sub.add_parser("wan21-publish", help="将质检达标 12GB Wan 2.1 成片一键直通四平台人工待签宣发包 + 离线主权 ZIP")
    p_w21p.add_argument("--item-id", default="", help="目标 Wan 2.1 队列条目 ID（留空自动取最新质检达标项）")
    p_w21p.add_argument("--language", default="zh-HK", help="宣发文案主语言（默认 zh-HK）")
    p_w21p.add_argument("--no-zip", action="store_true", help="仅生成待签宣发包，不额外封存 qczip_*.zip")

    p_carena = sub.add_parser("combo-arena", help="72 变自定义跨流派合体配方批量对决评分，或导出/导入无密文合体便携 JSON 包")
    p_carena.add_argument("--goal", default="", help="可选对决评审主题")
    p_carena.add_argument("--export-pack", action="store_true", help="将当前合体配方导出为 SHA-256 便携 JSON 包")
    p_carena.add_argument("--label", default="", help="可选便携包标签名")
    p_carena.add_argument("--import-pack", default="", help="可选：要验签并幂等导入的外部合体便携 JSON 文件路径")

    p_pwave = sub.add_parser("publish-wave", help="生成四平台主权宣发多波次排期日历 + Zero-CDN 时间轴 SVG + 离线主权 ZIP")
    p_pwave.add_argument("--title", default="", help="可选多波次排期标题")
    p_pwave.add_argument("--cadence-days", type=int, default=2, help="跨平台错峰间隔天数（1..7，默认 2）")
    p_pwave.add_argument("--no-zip", action="store_true", help="仅生成排期与 SVG，不额外封存 wavzip_*.zip")

    p_mvault = sub.add_parser("migrate-vault", help="导出、只读 Diff 预审或跨机幂等还原 72 变灵材+合体+模板统一迁移金库")
    p_mvault.add_argument("--export", action="store_true", help="导出当前工作区的统一迁移金库 JSON + ZIP")
    p_mvault.add_argument("--label", default="", help="可选导出金库标签名")
    p_mvault.add_argument("--diff-path", default="", help="只读 Diff 预审外部迁移金库 JSON 文件路径")
    p_mvault.add_argument("--apply-path", default="", help="验签并幂等还原外部迁移金库 JSON 文件路径")

    p_wsheet = sub.add_parser("wave-sheet", help="生成零外链可打印四平台主权宣发手账 HTML + 离线 SHA-256 ZIP")
    p_wsheet.add_argument("--wave-id", default="", help="可选目标波次 ID（留空自动取最新波次或自动编排）")
    p_wsheet.add_argument("--title", default="", help="可选手账标题")
    p_wsheet.add_argument("--no-zip", action="store_true", help="仅生成可打印 HTML，不额外封存 sheetzip_*.zip")

    p_haudit = sub.add_parser("health-audit", help="执行全工作区主权健康度与 SHA-256 资产完整性深度巡检")
    p_haudit.add_argument("--max-zips", type=int, default=32, help="最多扫描的近期 Sovereign ZIP 数量（默认 32）")
    p_haudit.add_argument("--no-md", action="store_true", help="不落盘 HEALTH_REPORT.md")

    p_album = sub.add_parser("spirit-album", help="灌录 72 变珍稀灵材声景交响专辑多轨立体声母带 WAV + 零外链音画展映台 HTML/ZIP")
    p_album.add_argument("--title", default="", help="可选专辑标题")
    p_album.add_argument("--tracks", type=int, default=4, help="乐章数量（3..5，默认 4）")
    p_album.add_argument("--style", default="vitality_symphony", help="专辑风格：vitality_symphony|astral_meditation|dawn_awakening")
    p_album.add_argument("--no-zip", action="store_true", help="仅产出 WAV 与展映台 HTML，不额外封存 albzip_*.zip")

    p_ckpt = sub.add_parser("realm-checkpoint", help="封存修仙灵境成长里程碑快照并生成前后增幅对比 SVG")
    p_ckpt.add_argument("--note", default="", help="可选快照备注")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "list"

    if cmd == "list":
        snap = _core().build_72_skills_snapshot(ws)
        realm_filter = str(getattr(args, "realm", "") or "").strip().lower()
        if realm_filter:
            snap["skills"] = [s for s in snap["skills"] if s["realm"] == realm_filter]
        print(json.dumps(snap, ensure_ascii=False, indent=2))
        return 0

    if cmd == "plan":
        explicit_codes = [c.strip() for c in str(args.skills or "").split(",") if c.strip()] or None
        plan = _core().plan_skill_chain(
            ws,
            goal=str(args.goal or ""),
            preset=str(args.preset or ""),
            template_id=str(args.template or ""),
            codes=explicit_codes,
            max_steps=int(args.max_steps or 4),
        )
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if cmd == "templates":
        print(json.dumps({"ok": True, "templates": _core().list_chain_templates(ws)}, ensure_ascii=False, indent=2))
        return 0

    if cmd == "evolve":
        print(json.dumps({"ok": True, "evolution_radar": _core().recommend_72_evolution(ws)}, ensure_ascii=False, indent=2))
        return 0

    if cmd == "spirit":
        print(json.dumps({"ok": True, "cultivation_realm": _core().compute_cultivation_realm_state(ws)}, ensure_ascii=False, indent=2))
        return 0

    if cmd == "milestones":
        print(json.dumps({"ok": True, "milestones": _core().compute_spirit_milestones(ws)}, ensure_ascii=False, indent=2))
        return 0

    from muse.soul_spark_engine import handle_soul_api

    if cmd == "cast":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-cast",
            "",
            json.dumps({"skill": args.skill, "intent": args.intent, "language": args.language}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "fuse":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-fuse",
            "",
            json.dumps({"codes": args.codes, "name": args.name, "intent": args.intent}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "swarm":
        codes = [c.strip() for c in str(args.skills).split(",") if c.strip()]
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-swarm",
            "",
            json.dumps({"topic": args.topic, "skill_codes": codes, "language": args.language, "auto_produce_audio": True}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "chain":
        explicit_codes = [c.strip() for c in str(args.skills or "").split(",") if c.strip()] or None
        req_obj: dict[str, Any] = {
            "goal": str(args.goal or ""),
            "preset": str(args.preset or ""),
            "template_id": str(args.template or ""),
            "max_steps": int(args.max_steps or 4),
            "language": str(args.language or "zh-HK"),
            "auto_wan21_stage": bool(args.wan21_stage),
        }
        if explicit_codes:
            req_obj["codes"] = explicit_codes
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-chain",
            "",
            json.dumps(req_obj, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "template-save":
        explicit_codes = [c.strip() for c in str(args.skills or "").split(",") if c.strip()] or None
        req_tpl: dict[str, Any] = {
            "name": str(args.name or ""),
            "goal": str(args.goal or ""),
            "preset": str(args.preset or ""),
            "auto_wan21_stage": bool(args.wan21_stage),
        }
        if explicit_codes:
            req_tpl["codes"] = explicit_codes
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-template-save",
            "",
            json.dumps(req_tpl, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "arena":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-arena",
            "",
            json.dumps(
                {
                    "goal": str(args.goal or ""),
                    "preset_a": str(args.preset_a or "viral_short_pipeline"),
                    "preset_b": str(args.preset_b or "podcast_and_publish"),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "pack-export":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-pack-export",
            "",
            json.dumps({"label": str(args.label or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "pack-import":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-pack-import",
            "",
            json.dumps({"pack_path": str(args.pack_path or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "grimoire":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-grimoire",
            "",
            json.dumps({"title": str(args.title or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "tide":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-spirit-tide",
            "",
            json.dumps(
                {"material_code": str(args.material or ""), "focus": str(args.focus or ""), "language": str(args.language or "zh-HK")},
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "series":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-series-schedule",
            "",
            json.dumps(
                {
                    "series_title": str(args.title or ""),
                    "episodes": int(args.episodes or 3),
                    "material_code": str(args.material or ""),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "elixir":
        mats = [c.strip() for c in str(args.materials or "M01,M02,M05").split(",") if c.strip()]
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-elixir",
            "",
            json.dumps(
                {
                    "material_codes": mats,
                    "elixir_name": str(args.name or ""),
                    "skill_code": str(args.skill or "T20"),
                    "intent": str(args.intent or ""),
                    "auto_render_film": bool(args.render_film),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "wan21-elixir":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-elixir-wan21",
            "",
            json.dumps(
                {
                    "elixir_id": str(args.elixir_id or ""),
                    "tier": str(args.tier or ""),
                    "execute_live": bool(args.live),
                    "extra_prompt": str(args.prompt or ""),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "oracle":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-oracle-draw",
            "",
            json.dumps({"seed_hint": str(args.seed or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "symphony":
        mats = [c.strip() for c in str(args.materials or "").split(",") if c.strip()] or None
        sks = [c.strip() for c in str(args.skills or "").split(",") if c.strip()] or None
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-grand-symphony",
            "",
            json.dumps(
                {
                    "topic": str(args.topic or ""),
                    "material_codes": mats,
                    "skill_codes": sks,
                    "auto_render_film": not bool(args.no_film),
                    "execute_live_wan21": bool(args.live_wan21),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "release-zip":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-release-zip",
            "",
            json.dumps(
                {"symphony_id": str(args.symphony_id or ""), "label": str(args.label or "")},
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "series-symphony":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-series-symphony",
            "",
            json.dumps(
                {
                    "series_title": str(args.title or ""),
                    "episodes": int(args.episodes or 3),
                    "auto_render_film": bool(args.render_film),
                    "auto_package_zip": not bool(args.no_zip),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "material-forge":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-material-forge",
            "",
            json.dumps(
                {
                    "name": str(args.name or ""),
                    "grade": str(args.grade or "仙品"),
                    "element": str(args.element or "木"),
                    "realm_key": str(args.realm or "visual"),
                    "aura_power": int(args.aura or 185),
                    "sonic_freq_hz": float(args.freq or 528.0),
                    "visual_palette": str(args.palette or ""),
                    "vitality_note": str(args.note or ""),
                    "creative_hook": str(args.hook or ""),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "material-preview":
        res = _core().synthesize_material_preview_wav(ws, material_code=str(args.code or "M01"))
        res_out = {k: v for k, v in res.items() if k != "data_url"}
        print(json.dumps(res_out, ensure_ascii=False, indent=2))
        return 0

    if cmd == "zip-inspect":
        res = _core().inspect_release_zip_manifest(ws, str(args.zip_id or ""))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "material-mix":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-material-mix",
            "",
            json.dumps(
                {
                    "material_codes": list(args.codes or []),
                    "title": str(args.title or ""),
                    "style": str(args.style or "vitality_chord"),
                    "duration_sec": float(args.duration or 6.0),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        if isinstance(body, dict) and isinstance(body.get("result"), dict):
            body = {**body, "result": {k: v for k, v in body["result"].items() if k != "data_url"}}
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "signoff-ledger":
        res = _core().build_four_platform_signoff_ledger(ws)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "mix-film":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-mix-film",
            "",
            json.dumps(
                {
                    "mix_id": str(args.mix_id or ""),
                    "title": str(args.title or ""),
                    "skill_code": str(args.skill or "T20"),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "series-branch":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-series-branch",
            "",
            json.dumps(
                {
                    "parent_batch_id": str(args.parent_id or ""),
                    "branch_title": str(args.title or ""),
                    "branch_twist": str(args.twist or ""),
                    "episodes": int(args.episodes or 2),
                    "auto_package_zip": not bool(args.no_zip),
                    "language": str(args.language or "zh-HK"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "branch-wan21":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-branch-wan21",
            "",
            json.dumps(
                {
                    "branch_id": str(args.branch_id or ""),
                    "tier": str(args.tier or ""),
                    "prompt_note": str(args.note or ""),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "series-omnibus":
        if str(getattr(args, "inspect_node", "") or "").strip():
            from muse.soul_72_phase29_studio import inspect_genealogy_node
            res = inspect_genealogy_node(ws, node_id=str(args.inspect_node).strip())
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-series-omnibus",
            "",
            json.dumps(
                {
                    "parent_batch_id": str(args.parent_id or ""),
                    "label": str(args.label or ""),
                    "include_audio": not bool(args.no_audio),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "element-rx":
        if bool(args.apply):
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-element-apply",
                "",
                json.dumps(
                    {
                        "goal": str(args.goal or ""),
                        "element": str(args.element or ""),
                        "count": int(args.count or 3),
                    },
                    ensure_ascii=False,
                ).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        from muse.soul_72_phase30_studio import recommend_five_element_prescription
        res = recommend_five_element_prescription(
            ws,
            goal=str(args.goal or ""),
            element=str(args.element or ""),
            count=int(args.count or 3),
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "omnibus-import":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-omnibus-import",
            "",
            json.dumps(
                {
                    "zip_id": str(args.zip_id or ""),
                    "zip_path": str(args.zip_path or ""),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "element-bridge":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-element-bridge",
            "",
            json.dumps(
                {
                    "prescription_id": str(args.prescription_id or ""),
                    "goal": str(args.goal or ""),
                    "element": str(args.element or ""),
                    "count": int(args.count or 3),
                    "tier": str(args.tier or ""),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "omnibus-diff":
        from muse.soul_72_phase31_studio import diff_series_omnibus_zip
        res = diff_series_omnibus_zip(
            ws,
            zip_id=str(args.zip_id or ""),
            zip_path=str(args.zip_path or ""),
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("safe_to_import") else 1

    if cmd == "bridge-zip":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-bridge-zip",
            "",
            json.dumps(
                {
                    "bridge_id": str(args.bridge_id or ""),
                    "label": str(args.label or ""),
                    "include_audio": not bool(args.no_audio),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "starmap":
        from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg
        res = build_spirit_realm_starmap_svg(ws)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "bridge-zip-import":
        if bool(args.dry_run):
            from muse.soul_72_phase33_studio import diff_prescription_bridge_zip
            res = diff_prescription_bridge_zip(
                ws,
                zip_id=str(args.zip_id or ""),
                zip_path=str(args.zip_path or ""),
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res.get("safe_to_import") else 1
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-bridge-zip-import",
            "",
            json.dumps(
                {
                    "zip_id": str(args.zip_id or ""),
                    "zip_path": str(args.zip_path or ""),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "almanac":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-almanac-export",
            "",
            json.dumps({"title": str(args.title or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "starmap-snapshot":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-starmap-snapshot",
            "",
            json.dumps({"label": str(args.label or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "almanac-html":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-almanac-html",
            "",
            json.dumps(
                {"title": str(args.title or ""), "pack_zip": not bool(args.no_zip)},
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "wan21-queue":
        if str(args.promote or "").strip():
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-wan21-queue-priority",
                "",
                json.dumps(
                    {"item_id": str(args.promote), "priority": str(args.priority or "high")},
                    ensure_ascii=False,
                ).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        if str(args.qc_item or "").strip():
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-wan21-render-qc",
                "",
                json.dumps(
                    {
                        "item_id": str(args.qc_item),
                        "sharpness": int(args.sharpness),
                        "motion_stability": int(args.motion),
                        "elemental_resonance": int(args.resonance),
                        "notes": str(args.notes or ""),
                    },
                    ensure_ascii=False,
                ).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        from muse.soul_72_phase34_studio import build_wan21_priority_queue
        res = build_wan21_priority_queue(ws)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "wan21-publish":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-wan21-qc-publish",
            "",
            json.dumps(
                {
                    "item_id": str(args.item_id or ""),
                    "language": str(args.language or "zh-HK"),
                    "pack_zip": not bool(args.no_zip),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "combo-arena":
        if bool(args.export_pack):
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-combo-pack-export",
                "",
                json.dumps({"label": str(args.label or "")}, ensure_ascii=False).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        if str(args.import_pack or "").strip():
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-combo-pack-import",
                "",
                json.dumps({"pack_path": str(args.import_pack)}, ensure_ascii=False).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-combo-benchmark",
            "",
            json.dumps({"goal": str(args.goal or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "publish-wave":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-publish-wave-plan",
            "",
            json.dumps(
                {
                    "title": str(args.title or ""),
                    "cadence_days": int(args.cadence_days or 2),
                    "pack_zip": not bool(args.no_zip),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "migrate-vault":
        if str(args.diff_path or "").strip():
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-migration-diff",
                "",
                json.dumps({"bundle_path": str(args.diff_path)}, ensure_ascii=False).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        if str(args.apply_path or "").strip():
            code, body = handle_soul_api(
                "POST",
                "/api/v1/soul/72-migration-apply",
                "",
                json.dumps({"bundle_path": str(args.apply_path)}, ensure_ascii=False).encode("utf-8"),
                ws,
            )
            print(json.dumps(body, ensure_ascii=False, indent=2))
            return 0 if code == 200 else 1
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-migration-export",
            "",
            json.dumps({"label": str(args.label or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "wave-sheet":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-wave-sheet-render",
            "",
            json.dumps(
                {
                    "wave_id": str(args.wave_id or ""),
                    "title": str(args.title or ""),
                    "pack_zip": not bool(args.no_zip),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "health-audit":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-sovereign-health-scan",
            "",
            json.dumps(
                {
                    "max_zips": int(args.max_zips or 32),
                    "write_md": not bool(args.no_md),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "spirit-album":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-spirit-album-master",
            "",
            json.dumps(
                {
                    "title": str(args.title or ""),
                    "tracks_count": int(args.tracks or 4),
                    "style": str(args.style or "vitality_symphony"),
                    "pack_zip": not bool(args.no_zip),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "realm-checkpoint":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/72-realm-checkpoint",
            "",
            json.dumps({"note": str(args.note or "")}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    return 2

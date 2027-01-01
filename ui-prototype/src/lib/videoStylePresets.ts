/**
 * Shared Atelier video color-grade -> recommended style bundle mapping.
 * Mirrors backend `_CINEMA_STYLE_BUNDLES` in `src/muse/video_compose_quality.py`
 * so every creation entry point delivers identical preset linkage.
 */
export type VideoSubtitleStyle = "karaoke" | "editorial";
export type VideoTransitionStyle = "auto" | "cinema";
export type VideoBgmStyle = "classic" | "cinema_warm";

export interface VideoStyleBundle {
  subtitleStyle: VideoSubtitleStyle;
  transitionStyle: VideoTransitionStyle;
  bgmStyle: VideoBgmStyle;
}

export const GRADE_STYLE_BUNDLES: Readonly<Record<string, VideoStyleBundle>> = {
  obsidian_gold: { subtitleStyle: "editorial", transitionStyle: "cinema", bgmStyle: "cinema_warm" },
  midnight_slate: { subtitleStyle: "editorial", transitionStyle: "auto", bgmStyle: "classic" },
  clean_editorial: { subtitleStyle: "editorial", transitionStyle: "auto", bgmStyle: "classic" },
  cinema_teal_orange: { subtitleStyle: "karaoke", transitionStyle: "cinema", bgmStyle: "cinema_warm" },
  hk_neon_cinema: { subtitleStyle: "karaoke", transitionStyle: "cinema", bgmStyle: "cinema_warm" },
  cyber_emerald: { subtitleStyle: "karaoke", transitionStyle: "auto", bgmStyle: "classic" },
  vermilion_ink: { subtitleStyle: "editorial", transitionStyle: "cinema", bgmStyle: "cinema_warm" },
  shanhai_kunlun: { subtitleStyle: "editorial", transitionStyle: "cinema", bgmStyle: "cinema_warm" },
  wuxia_ink_blade: { subtitleStyle: "editorial", transitionStyle: "cinema", bgmStyle: "classic" },
  xianxia_jade_sword: { subtitleStyle: "karaoke", transitionStyle: "cinema", bgmStyle: "cinema_warm" },
};

const DEFAULT_STYLE_BUNDLE: VideoStyleBundle = {
  subtitleStyle: "editorial",
  transitionStyle: "cinema",
  bgmStyle: "cinema_warm",
};

export function resolveGradeStyleBundle(colorGrade: string): VideoStyleBundle {
  return GRADE_STYLE_BUNDLES[colorGrade] ?? DEFAULT_STYLE_BUNDLE;
}

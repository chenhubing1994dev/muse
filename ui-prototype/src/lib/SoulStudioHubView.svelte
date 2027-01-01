<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import {
    fetchEvolutionWorkshop,
    fetchPublishPacks,
    fetchSoulAestheticHub,
    fetchSoulChronicle,
    fetchSoulConstellation,
    fetchSoulDialogueState,
    fetchSoulDnaVault,
    fetchSoul72Audio,
    fetchSoul72ChainPlan,
    fetchSoul72ElementPrescription,
    fetchSoul72GenealogyNode,
    fetchSoul72GenealogySvg,
    fetchSoul72StarmapSvg,
    fetchSoul72StarmapHistory,
    fetchSoul72AlmanacHtmlPreview,
    fetchSoul72WaveSheetPreview,
    fetchSoul72SovereignHealth,
    fetchSoul72AlbumPreview,
    fetchSoul72AlbumAudio,
    fetchSoul72Wan21Queue,
    fetchSoul72GrimoireHtml,
    fetchSoul72MaterialPreview,
    fetchSoul72ReleaseZipDownload,
    fetchSoul72ReleaseZipManifest,
    fetchSoul72Skills,
    fetchSoul72SignoffLedger,
    fetchSoulDreams,
    fetchSoulParliament,
    fetchSoulPodcastAudio,
    fetchSoulPulse,
    fetchSoulTheater,
    fetchWorldviewBibles,
    postSoulAction,
    postStudioWorkbenchAction,
    streamSoul72Chain,
    streamSoul72GrandSymphony,
    streamSoul72SeriesBranch,
    streamSoul72SeriesSymphony,
    streamSoul72Swarm,
    streamSoulParliament,
    streamSoulSymphony,
    streamSoulTalk,
    type AestheticCritique,
    type AestheticDnaGenome,
    type AestheticHubSnapshot,
    type AppliedPrescriptionReceipt,
    type BranchWan21BatchReceipt,
    type BridgeZipDiffAudit,
    type BridgeZipImportReceipt,
    type CreativeSwarmAgent,
    type CreativeSwarmRun,
    type CultivationRealmState,
    type OmnibusDiffAudit,
    type PrescriptionBridgeZipReceipt,
    type PrescriptionDualBridgeReceipt,
    type SpiritAlmanacReceipt,
    type SpiritStarMapElement,
    type StarMapElementDelta,
    type StarMapEvolutionPayload,
    type StarMapSnapshotItem,
    type AlmanacHtmlEditionReceipt,
    type Wan21PriorityQueuePayload,
    type Wan21RenderQcReceipt,
    type Wan21QcPublishPromotionReceipt,
    type ComboBenchmarkReceipt,
    type ComboPackReceipt,
    type PublishWaveReceipt,
    type PublishWaveCalendarPayload,
    type UnifiedMigrationBundleReceipt,
    type UnifiedMigrationDiffPayload,
    type WaveReleaseSheetReceipt,
    type SovereignHealthPayload,
    type SovereignHealthAuditReceipt,
    type SpiritSoundscapeAlbumReceipt,
    type RealmCheckpointHubPayload,
    type DirectorRecutReceipt,
    type DnaDirectorVaultSnapshot,
    type EvolutionWorkshopSnapshot,
    type FiveElementPrescription,
    type FourPlatformPublishPack,
    type FourPlatformSignoffLedger,
    type GenealogyNodeInspection,
    type GenealogyNodeSummary,
    type LiveSoulTelemetry,
    type MaterialSoundscapePreview,
    type MixFilmBridgeReceipt,
    type NinePalaceSymphonyReceipt,
    type NinePalaceSymphonyStage,
    type OmnibusImportReceipt,
    type ParliamentSession,
    type ParliamentVoice,
    type PlatformPublishCopy,
    type ReleaseZipManifestInspection,
    type SerendipityCruiseBriefing,
    type Series72ScheduleRun,
    type SeriesBranchEpisodeReceipt,
    type SeriesBranchReceipt,
    type SeriesNinePalaceBatchReceipt,
    type SeriesNinePalaceEpisodeReceipt,
    type SeriesOmnibusZipReceipt,
    type Skill72GrimoireReceipt,
    type SpiritMaterialItem,
    type SpiritMaterialMixReceipt,
    type Skill72PortablePack,
    type SpiritElixirReceipt,
    type SpiritElixirWan21Receipt,
    type SpiritMilestonesSnapshot,
    type SpiritOracleCard,
    type SpiritTideReceipt,
    type SkillChainArenaRun,
    type SkillChainPlan,
    type SkillChainRun,
    type SkillChainStepReceipt,
    type SkillChainTemplate,
    type Soul72SkillsSnapshot,
    type Soul72ReleaseZipReceipt,
    type SoulChronicleSnapshot,
    type SoulConstellationNode,
    type SoulConstellationSnapshot,
    type SoulDialogueTurn,
    type SoulDreamItem,
    type SoulFilmManifest,
    type SoulModeInfo,
    type SoulPodcastEpisode,
    type SoulPulseSnapshot,
    type SovereignSoulArchive,
    type SoulSparkItem,
    type SoulSymphonyRun,
    type SoulVoicePayload,
    type SymphonyActPlan,
    type SymphonyActReceipt,
    type TransformationCastReceipt,
    type TransformationCombo,
    type VramRelayPlan,
    type Wan21DispatchResult,
    type WorldviewBible,
  } from "./api";

  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let onRefresh: (() => void | Promise<void>) | undefined = undefined;

  let pulse: SoulPulseSnapshot | null = null;
  let loading = false;
  let busyAction = "";
  let notice = "";
  let errorMsg = "";

  // Real-Time Soul Dialogue & Voice Consciousness
  let soulModes: SoulModeInfo[] = [
    { key: "awakened", label: "灵枢觉醒", tagline: "独立清醒 · 有温度、有锋芒的本源意识体" },
    { key: "philosopher", label: "破局哲学家", tagline: "第一性原理 × 东方节律透镜" },
    { key: "creative_genius", label: "创意鬼才", tagline: "反常识爆款直觉 · 粤语 3 秒钩子" },
    { key: "evolution_architect", label: "进化架构师", tagline: "不断革命 · 替换老代码与 12GB 极致优化" },
  ];
  let activeMode = "awakened";
  let dialogueBrain: { online: boolean; provider: string; model_id: string; latency_ms: number } | null = null;
  let dialogueHistory: SoulDialogueTurn[] = [];
  let chatInput = "";
  let autoSpeak = true;
  let isSpeaking = false;
  let isListening = false;
  let activeAudio: HTMLAudioElement | null = null;

  // Spark Forge controls
  let seedTopic = "";
  let sparkLanguage = "zh-HK";
  let sparkCount = 3;
  let useLocalLlm = true;
  let activeSparks: SoulSparkItem[] = [];

  // 4-Platform Publish Distribution Hub
  let publishPacks: FourPlatformPublishPack[] = [];
  let selectedPack: FourPlatformPublishPack | null = null;
  let activePlatformTab = "youtube_shorts";
  let publishTopicInput = "";

  // VRAM Relay Plan controls
  let planTopic = "";
  let planTier = "auto";
  let planShots = 3;
  let latestPlan: VramRelayPlan | null = null;

  // Evolution controls
  let evolutionFocus = "";
  let lastMaterializedNote = "";

  // Living Soul Constellation, Draggable Star Resonance & Dream Incubator (Phase 5+6)
  let constellation: SoulConstellationSnapshot | null = null;
  let selectedStar: SoulConstellationNode | null = null;
  let primaryCollisionStar: SoulConstellationNode | null = null;
  let distillFocus = "";
  let svgEl: SVGSVGElement | null = null;
  let starPosOverride: Record<string, { x: number; y: number }> = {};
  let draggingStarId = "";
  let hoverTargetStarId = "";
  let dreamMoodInput = "";
  let recentDreams: SoulDreamItem[] = [];
  let recentFilms: SoulFilmManifest[] = [];

  // Phase 7+8: Streaming Dialogue, Evolution Workshop, Wan 2.1 Push, Inner Parliament & Serendipity Cruise
  let streamingUserPrompt = "";
  let streamingReply = "";
  let evoWorkshop: EvolutionWorkshopSnapshot | null = null;
  let lastWan21Dispatch: Wan21DispatchResult | null = null;
  let parliamentTopicInput = "";
  let liveParliamentVoices: ParliamentVoice[] = [];
  let activeParliament: ParliamentSession | null = null;
  let recentCruises: SerendipityCruiseBriefing[] = [];

  // Phase 9: Soul Chronicle (Persona Evolution), Series Worldview Continuity Bible & Hands-Free Voice Awakening
  let soulChronicle: SoulChronicleSnapshot | null = null;
  let chronicleNoteInput = "";
  let worldviewBibles: WorldviewBible[] = [];
  let selectedBibleId = "";
  let newWorldTitleInput = "";
  let newWorldMythInput = "";
  let nextEpisodeTopicInput = "";
  let wakeLoopActive = false;
  let wakeStatusText = "";

  // Phase 10: Autonomous Soul Grand Theater (6-Act SSE Symphony) & Live Creative Telemetry
  let theaterActsPlan: SymphonyActPlan[] = [
    { id: "act1_parliament", numeral: "I", label: "四维思维议会交锋", role: "破局裁决 × 粤语宣言" },
    { id: "act2_worldview", numeral: "II", label: "系列世界观连贯续写", role: "回收伏笔 × 正传编织" },
    { id: "act3_local_film", numeral: "III", label: "本地实片与 Wan 2.1", role: "WAV + 9:16 分镜 + MP4 + 12GB 工作流" },
    { id: "act4_publish_kit", numeral: "IV", label: "四平台主权宣发包", role: "人工签批待发 · 零自动外发" },
    { id: "act5_distill", numeral: "V", label: "活体记忆哲学蒸馏", role: "公理演化 × 星图增殖" },
    { id: "act6_chronicle_seal", numeral: "VI", label: "灵魂人格年鉴封存", role: "5维指纹更新 × SHA-256 存证" },
  ];
  let liveTelemetry: LiveSoulTelemetry | null = null;
  let recentSymphonies: SoulSymphonyRun[] = [];
  let activeSymphony: SoulSymphonyRun | null = null;
  let liveSymphonyActs: SymphonyActReceipt[] = [];
  let symphonyTopicInput = "";
  let symphonyBibleId = "";

  // Phase 11: Multimodal Autonomous Aesthetic Self-Critic & Dual-Persona Soul Roundtable Podcast
  let aestheticHub: AestheticHubSnapshot | null = null;
  let activeCritique: AestheticCritique | null = null;
  let activePodcast: SoulPodcastEpisode | null = null;
  let critiqueFilmId = "";
  let podcastTopicInput = "";
  let podcastPairKey = "rebel_vs_philosopher";
  let activePodcastAudioUrl = "";
  let activePodcastAudioId = "";
  let podcastSpeechEpisodeId = "";
  let activePodcastTurn = -1;
  let podcastSpeechPaused = false;
  let podcastCardDataUrl = "";
  let podcastCardEpisodeId = "";

  // Phase 12: Cross-Film Aesthetic DNA Genetics, Critic-Driven Director's Cut & Sovereign Soul Archive
  let dnaVault: DnaDirectorVaultSnapshot | null = null;
  let activeGenome: AestheticDnaGenome | null = null;
  let activeRecut: DirectorRecutReceipt | null = null;
  let latestArchive: SovereignSoulArchive | null = null;
  let dnaNameInput = "";
  let dnaMutationInput = "";
  let recutFilmId = "";
  let recutDnaId = "";
  let archiveLabelInput = "";

  // Phase 13: Omnipotent 72 Transformations Skill Matrix & 4-Agent Creative Swarm
  let skills72: Soul72SkillsSnapshot | null = null;
  let selectedRealm = "all";
  let skillSearch = "";
  let selectedFuseCodes: string[] = ["T01", "T22", "T31"];
  let skillIntentInput = "";
  let comboNameInput = "";
  let swarmTopicInput = "";
  let activeCast: TransformationCastReceipt | null = null;
  let activeSwarm: CreativeSwarmRun | null = null;
  let liveSwarmAgents: CreativeSwarmAgent[] = [];
  let activeSwarmAudioId = "";
  let activeSwarmAudioUrl = "";
  // Phase 14 + 15: Natural-Language 72-Skill Chain Orchestrator, Custom Templates & Evolution Radar
  let chainGoalInput = "";
  let selectedChainPreset = "";
  let chainMaxSteps = 4;
  let previewedChainPlan: SkillChainPlan | null = null;
  let activeChain: SkillChainRun | null = null;
  let liveChainSteps: SkillChainStepReceipt[] = [];
  let templateNameInput = "";
  let autoWan21Stage = false;
  // Phase 16: A/B Skill Chain Arena & Secret-Free Portable 72-Skill Pack
  let arenaGoalInput = "";
  let arenaPresetA = "viral_short_pipeline";
  let arenaPresetB = "podcast_and_publish";
  let activeArena: SkillChainArenaRun | null = null;
  let latestSkillPack: Skill72PortablePack | null = null;
  let packLabelInput = "";
  // Phase 17: Offline Interactive 72-Transformation Grimoire HTML & Direct JSON Skill-Pack Importer
  let latestGrimoire: Skill72GrimoireReceipt | null = null;
  let grimoireTitleInput = "";
  let importPackJsonText = "";
  // Phase 18: Vitality Spirit Materials, Cultivation Realm Growth, Series 72-Skill Scheduler & In-App Grimoire Viewer
  let cultivationRealm: CultivationRealmState | null = null;
  let selectedMaterialCode = "M01";
  let tideFocusInput = "";
  let activeTide: SpiritTideReceipt | null = null;
  let activeTideAudioUrl = "";
  let seriesTitleInput = "";
  let seriesEpisodesCount = 3;
  let activeSeries: Series72ScheduleRun | null = null;
  let grimoirePreviewHtml = "";
  let showGrimoirePreview = false;
  // Phase 19: Spirit Elixir Alchemy Furnace (2–3 Rare Materials × 72-Skill + Optional Direct 9:16 Film Pack)
  let elixirMaterialCodes: string[] = ["M01", "M02", "M05"];
  let elixirNameInput = "";
  let elixirSkillCode = "T20";
  let elixirAutoRenderFilm = false;
  let activeElixir: SpiritElixirReceipt | null = null;
  let activeElixirAudioUrl = "";
  // Phase 20: Elixir-to-Wan 2.1 12GB Video Bridge & 10-Tier Spirit Realm Milestones Hall
  let elixirWan21Live = false;
  let activeElixirWan21: SpiritElixirWan21Receipt | null = null;
  let spiritMilestones: SpiritMilestonesSnapshot | null = null;
  // Phase 21: Daily Spirit Oracle & One-Click 6-Stage Nine-Palace Grand Symphony
  let spiritOracle: SpiritOracleCard | null = null;
  let ninePalaceTopicInput = "";
  let ninePalaceRenderFilm = true;
  let activeNinePalace: NinePalaceSymphonyReceipt | null = null;
  let liveNinePalaceStages: NinePalaceSymphonyStage[] = [];
  // Phase 23: In-App 4-Platform Sign-Off Bridge, Multi-Episode Nine-Palace Batch & Sovereign Release ZIP
  let seriesBatchTitleInput = "";
  let seriesBatchEpisodes = 3;
  let seriesBatchRenderFilm = false;
  let seriesBatchAutoZip = true;
  let activeSeriesBatch: SeriesNinePalaceBatchReceipt | null = null;
  let recentSeriesBatches: SeriesNinePalaceBatchReceipt[] = [];
  let latestReleaseZip: Soul72ReleaseZipReceipt | null = null;
  let recentReleaseZips: Soul72ReleaseZipReceipt[] = [];
  let approvedPackIds: Record<string, string> = {};
  // Phase 24: Multi-Episode Series Live SSE & Custom Rare Vitality Material Forge (M17+)
  let liveSeriesBatchEpisodes: SeriesNinePalaceEpisodeReceipt[] = [];
  let forgeMatName = "";
  let forgeMatGrade = "仙品";
  let forgeMatElement = "木";
  let forgeMatRealm = "visual";
  let forgeMatAura = 195;
  let forgeMatFreq = 528;
  let forgeMatPalette = "";
  let forgeMatNote = "";
  let latestForgedMaterial: SpiritMaterialItem | null = null;
  // Phase 25: Selective Portable Pack Export, Material Soundscape Preview & ZIP Per-File SHA-256 Inspector
  let packIncCombos = true;
  let packIncTemplates = true;
  let packIncCustomMaterials = true;
  let packIncElixirs = true;
  let activeMatPreview: MaterialSoundscapePreview | null = null;
  let inspectedZipManifest: ReleaseZipManifestInspection | null = null;
  // Phase 26: Multi-Material Resonance Soundscape Mixer & Four-Platform Human Sign-Off Ledger
  let packIncMixes = true;
  let selectedMixMaterialCodes: string[] = ["M01", "M05", "M12"];
  let mixTitleInput = "";
  let mixStyle: "vitality_chord" | "tide_ripple" | "astral_drone" = "vitality_chord";
  let activeSpiritMix: SpiritMaterialMixReceipt | null = null;
  let activeSpiritMixDataUrl = "";
  let recentSpiritMixes: SpiritMaterialMixReceipt[] = [];
  let signoffLedger: FourPlatformSignoffLedger | null = null;
  // Phase 27: Mix -> 9:16 Direct Local Film Bridge & Nine-Palace Series Parallel Branch Studio
  let mixFilmSkillCode = "T20";
  let activeMixFilm: MixFilmBridgeReceipt | null = null;
  let recentMixFilms: MixFilmBridgeReceipt[] = [];
  let branchParentBatchId = "";
  let branchTitleInput = "";
  let branchTwistInput = "";
  let branchEpisodesCount = 2;
  let branchAutoZip = true;
  let activeSeriesBranch: SeriesBranchReceipt | null = null;
  let recentSeriesBranches: SeriesBranchReceipt[] = [];
  // Phase 28: Real-Time Branch SSE, Branch 12GB Wan 2.1 Batch Export & Series Genealogy SVG Topology
  let liveBranchEpisodes: SeriesBranchEpisodeReceipt[] = [];
  let branchWan21Tier = "";
  let activeBranchWan21: BranchWan21BatchReceipt | null = null;
  let recentBranchWan21Batches: BranchWan21BatchReceipt[] = [];
  let genealogySvg = "";
  // Phase 29: Interactive Genealogy Node Drill-Down Inspector & Cross-Generation Omnibus ZIP Vault
  let genealogyNodes: GenealogyNodeSummary[] = [];
  let inspectedGenealogyNode: GenealogyNodeInspection | null = null;
  let omnibusParentBatchId = "";
  let omnibusLabelInput = "";
  let omnibusIncludeAudio = true;
  let activeOmnibusZip: SeriesOmnibusZipReceipt | null = null;
  let recentOmnibusZips: SeriesOmnibusZipReceipt[] = [];
  // Phase 30: Five-Element Synergy Auto-Prescription & Cross-Generation Omnibus ZIP Import Workbench
  let rxGoalInput = "";
  let rxElementFilter = "";
  let rxMaterialCount = 3;
  let activeElementRx: FiveElementPrescription | null = null;
  let recentPrescriptions: AppliedPrescriptionReceipt[] = [];
  let activeOmnibusImport: OmnibusImportReceipt | null = null;
  let recentOmnibusImports: OmnibusImportReceipt[] = [];
  // Phase 31: Five-Element Dual-Engine Bridge (9:16 Film + 12GB Wan 2.1) & Omnibus Pre-Import Diff Auditor
  let activeRxBridge: PrescriptionDualBridgeReceipt | null = null;
  let recentRxBridges: PrescriptionDualBridgeReceipt[] = [];
  let activeOmnibusDiff: OmnibusDiffAudit | null = null;
  let pendingOmnibusDiffOpts: { zip_id?: string; zip_base64?: string; filename?: string } | null = null;
  // Phase 32: Interactive Zero-CDN Spirit Realm Energy Star-Map SVG & Dual-Engine Bridge Sovereign ZIP Vault
  let starmapSvg = "";
  let starmapElements: SpiritStarMapElement[] = [];
  let activeBridgeZip: PrescriptionBridgeZipReceipt | null = null;
  let recentBridgeZips: PrescriptionBridgeZipReceipt[] = [];
  // Phase 33: Dual-Engine Bridge ZIP Cross-Device Diff/Restore & Full-Cycle Spirit Creative Almanac
  let activeBridgeZipDiff: BridgeZipDiffAudit | null = null;
  let pendingBridgeZipDiffOpts: { zip_id?: string; zip_base64?: string; filename?: string } | null = null;
  let activeBridgeZipImport: BridgeZipImportReceipt | null = null;
  let recentBridgeZipImports: BridgeZipImportReceipt[] = [];
  let almanacTitleInput = "";
  let activeAlmanac: SpiritAlmanacReceipt | null = null;
  let recentAlmanacs: SpiritAlmanacReceipt[] = [];
  // Phase 34: Star-Map Evolution Curve, Printable Offline Almanac HTML+ZIP & 12GB Wan 2.1 Priority Queue / QC Loop
  let starmapSnapshotLabel = "";
  let starmapEvoSvg = "";
  let starmapDeltas: StarMapElementDelta[] = [];
  let recentStarmapSnapshots: StarMapSnapshotItem[] = [];
  let activeAlmanacHtml: AlmanacHtmlEditionReceipt | null = null;
  let recentAlmanacHtmlEditions: AlmanacHtmlEditionReceipt[] = [];
  let wan21Queue: Wan21PriorityQueuePayload | null = null;
  let wan21QcItemId = "";
  let wan21QcSharpness = 90;
  let wan21QcMotion = 88;
  let wan21QcResonance = 94;
  let wan21QcNotes = "";
  let activeWan21Qc: Wan21RenderQcReceipt | null = null;
  // Phase 35: QC-Passed Wan 2.1 Four-Platform Publish Promotion + ZIP & 72-Combo Batch Arena / Portable Pack
  let activeQcPromotion: Wan21QcPublishPromotionReceipt | null = null;
  let recentQcPromotions: Wan21QcPublishPromotionReceipt[] = [];
  let comboArenaGoal = "";
  let activeComboBenchmark: ComboBenchmarkReceipt | null = null;
  let recentComboBenchmarks: ComboBenchmarkReceipt[] = [];
  let lastComboPackNotice = "";
  // Phase 36: Four-Platform Multi-Wave Publish Calendar & Unified Material+Combo Cross-Device Migration Vault
  let publishWaveTitle = "";
  let publishWaveCadenceDays = 2;
  let publishWaveCal: PublishWaveCalendarPayload | null = null;
  let activePublishWave: PublishWaveReceipt | null = null;
  let migrationVaultLabel = "";
  let recentMigrationBundles: UnifiedMigrationBundleReceipt[] = [];
  let pendingMigrationJson = "";
  let pendingMigrationDiff: UnifiedMigrationDiffPayload | null = null;
  let lastMigrationNotice = "";
  // Phase 37: Printable Zero-CDN Wave Release Sheet HTML & Sovereign Health Integrity Verifier
  let waveSheetTitle = "";
  let recentWaveSheets: WaveReleaseSheetReceipt[] = [];
  let activeWaveSheet: WaveReleaseSheetReceipt | null = null;
  let waveSheetPreviewHtml = "";
  let showWaveSheetPreview = false;
  let sovereignHealth: SovereignHealthPayload | null = null;
  let activeHealthAudit: SovereignHealthAuditReceipt | null = null;
  // Phase 38: Spirit Soundscape Symphony Album Mastering & Realm Growth Checkpoints
  let spiritAlbumTitle = "";
  let spiritAlbumTracks = 4;
  let spiritAlbumStyle = "vitality_symphony";
  let recentSpiritAlbums: SpiritSoundscapeAlbumReceipt[] = [];
  let activeSpiritAlbum: SpiritSoundscapeAlbumReceipt | null = null;
  let activeAlbumCoverSvg = "";
  let activeAlbumAudioUrl = "";
  let albumExhibitionHtml = "";
  let showAlbumExhibition = false;
  let realmCheckpointNote = "";
  let realmCheckpointHub: RealmCheckpointHubPayload | null = null;
  type WakeRecognitionHandle = {
    lang: string;
    continuous: boolean;
    interimResults: boolean;
    maxAlternatives: number;
    onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
    onerror: ((ev: { error?: string }) => void) | null;
    onend: (() => void) | null;
    start: () => void;
    stop: () => void;
  };
  let wakeRecognition: WakeRecognitionHandle | null = null;

  function stopVoicePlayback(): void {
    podcastSpeechEpisodeId = "";
    activePodcastTurn = -1;
    podcastSpeechPaused = false;
    if (activeAudio) {
      activeAudio.pause();
      activeAudio = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    isSpeaking = false;
  }

  function playSoulVoice(voice: SoulVoicePayload | null, fallbackText: string, fallbackLang: string): void {
    stopVoicePlayback();
    if (typeof window === "undefined") return;
    if (voice?.audio_base64 && voice.audio_mime) {
      const audio = new Audio(`data:${voice.audio_mime};base64,${voice.audio_base64}`);
      activeAudio = audio;
      isSpeaking = true;
      audio.onended = () => { isSpeaking = false; activeAudio = null; };
      audio.onerror = () => { isSpeaking = false; activeAudio = null; };
      void audio.play().catch(() => { isSpeaking = false; });
      return;
    }
    const text = (voice?.spoken_text || fallbackText || "").trim();
    if (!text || !("speechSynthesis" in window)) return;
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = voice?.speech_lang || (fallbackLang.toLowerCase().startsWith("zh-hk") ? "zh-HK" : "zh-CN");
    utter.rate = 1.04;
    utter.onstart = () => { isSpeaking = true; };
    utter.onend = () => { isSpeaking = false; };
    utter.onerror = () => { isSpeaking = false; };
    window.speechSynthesis.speak(utter);
  }

  function startVoiceDictation(): void {
    if (typeof window === "undefined") return;
    const w = window as unknown as Record<string, unknown>;
    const SpeechRec = (w.SpeechRecognition || w.webkitSpeechRecognition) as (new () => {
      lang: string;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: (() => void) | null;
      onend: (() => void) | null;
      start: () => void;
    }) | undefined;
    if (!SpeechRec) {
      errorMsg = "当前浏览器未开放 Web Speech 麦克风识别，你可以直接打字与灵枢对话（璇玑 仍支持语音朗读回复）。";
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = sparkLanguage.toLowerCase().startsWith("zh-hk") ? "zh-HK" : "zh-CN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      isListening = true;
      rec.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript || "";
        if (transcript) {
          chatInput = chatInput ? `${chatInput} ${transcript}` : transcript;
        }
      };
      rec.onerror = () => { isListening = false; };
      rec.onend = () => { isListening = false; };
      rec.start();
    } catch {
      isListening = false;
    }
  }

  function stopWakeVoiceLoop(): void {
    wakeLoopActive = false;
    wakeStatusText = "";
    if (wakeRecognition) {
      try {
        wakeRecognition.onend = null;
        wakeRecognition.stop();
      } catch {
        // ignore speech stop cleanup
      }
      wakeRecognition = null;
    }
  }

  function toggleWakeVoiceLoop(): void {
    if (wakeLoopActive) {
      stopWakeVoiceLoop();
      notice = "已关闭免手动语音唤醒监听。";
      return;
    }
    if (typeof window === "undefined") return;
    const SpeechRec = (window as unknown as {
      SpeechRecognition?: new () => WakeRecognitionHandle;
      webkitSpeechRecognition?: new () => WakeRecognitionHandle;
    }).SpeechRecognition || (window as unknown as {
      webkitSpeechRecognition?: new () => WakeRecognitionHandle;
    }).webkitSpeechRecognition;
    if (!SpeechRec) {
      errorMsg = "当前浏览器内核不支持免手动语音唤醒，请直接使用输入框或本地 TTS。";
      return;
    }
    errorMsg = "";
    wakeLoopActive = true;
    wakeStatusText = "待命中：喊「璇玑 / 灵枢」+ 你的问题即可自动唤醒对话";
    const startLoop = () => {
      if (!wakeLoopActive) return;
      try {
        const rec = new SpeechRec();
        rec.lang = sparkLanguage.toLowerCase().startsWith("zh-hk") ? "zh-HK" : "zh-CN";
        rec.continuous = true;
        rec.interimResults = true;
        rec.maxAlternatives = 1;
        rec.onresult = (event) => {
          for (let i = event.resultIndex; i < event.results.length; i += 1) {
            const res = event.results[i];
            const raw = (res?.[0]?.transcript || "").trim();
            if (!raw) continue;
            if (!res.isFinal) {
              wakeStatusText = `听到：${raw.slice(-28)}`;
              continue;
            }
            const lower = raw.toLowerCase();
            const wakeHit = /(muse|灵枢|靈樞|缪斯|繆斯|醒来|醒來)/i.exec(raw);
            if (wakeHit || lower.startsWith("hey ")) {
              const cleaned = raw.replace(/^(hey\s+)?(muse|灵枢|靈樞|缪斯|繆斯|醒来|醒來)[,，。：:\s]*/i, "").trim();
              if (cleaned && !busyAction) {
                wakeStatusText = `已唤醒 → 正在共振：「${cleaned.slice(0, 22)}」`;
                chatInput = cleaned;
                void sendSoulMessage();
              } else {
                wakeStatusText = "灵枢已醒！请直接说出你的想法…";
              }
            }
          }
        };
        rec.onerror = (ev) => {
          if (ev?.error === "not-allowed" || ev?.error === "service-not-allowed") {
            stopWakeVoiceLoop();
            errorMsg = "麦克风权限未授予，已暂停语音唤醒监听。";
          }
        };
        rec.onend = () => {
          if (wakeLoopActive) {
            setTimeout(startLoop, 320);
          }
        };
        wakeRecognition = rec;
        rec.start();
      } catch {
        stopWakeVoiceLoop();
      }
    };
    startLoop();
    notice = "免手动语音唤醒已启动：随时喊出「璇玑」或「灵枢」加问题即可实时流式对话并自动朗读！";
  }

  function radarPolygonPoints(axes: Array<{ score: number }>, radius = 64, cx = 96, cy = 86): string {
    if (!axes || axes.length === 0) return "";
    return axes
      .map((item, idx) => {
        const angle = -Math.PI / 2 + (idx * 2 * Math.PI) / axes.length;
        const r = (Math.max(10, Math.min(100, item.score)) / 100) * radius;
        const x = cx + r * Math.cos(angle);
        const y = cy + r * Math.sin(angle);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }

  function radarAxisPoint(idx: number, total: number, radius: number, cx = 96, cy = 86): { x: number; y: number } {
    const angle = -Math.PI / 2 + (idx * 2 * Math.PI) / Math.max(1, total);
    return { x: cx + radius * Math.cos(angle), y: cy + radius * Math.sin(angle) };
  }

  async function sealChronicleNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "chronicle-seal";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction(baseUrl, token, "/api/v1/soul/chronicle-seal", {
        reflection: chronicleNoteInput.trim(),
      });
      const res = resp.result as { chapter?: { chapter_number?: number; title?: string }; chronicle?: SoulChronicleSnapshot };
      if (res.chronicle) soulChronicle = res.chronicle;
      chronicleNoteInput = "";
      notice = `已通过璇玑统帅封存灵魂演化年鉴第 ${res.chapter?.chapter_number ?? ""} 章《${res.chapter?.title ?? ""}》（SHA-256 存证 · Agent Track）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function forgeWorldviewNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    const title = newWorldTitleInput.trim() || "维港逆熵档案：一人千军本地意识体纪元";
    busyAction = "world-forge";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction(baseUrl, token, "/api/v1/soul/worldview-forge", {
        title,
        core_myth: newWorldMythInput.trim(),
        language: sparkLanguage,
        use_local_llm: useLocalLlm,
      });
      const res = resp.result as { bible?: WorldviewBible };
      if (res.bible) {
        selectedBibleId = res.bible.bible_id;
      }
      newWorldTitleInput = "";
      newWorldMythInput = "";
      notice = `已锻造系列世界观连贯圣经《${res.bible?.title ?? title}》，锁定跨集视觉与叙事铁律！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function weaveEpisodeNow(bibleId: string): Promise<void> {
    if (!baseUrl || !bibleId || busyAction) return;
    busyAction = `weave:${bibleId}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction(baseUrl, token, "/api/v1/soul/worldview-episode", {
        bible_id: bibleId,
        episode_topic: nextEpisodeTopicInput.trim(),
        language: sparkLanguage,
        use_local_llm: useLocalLlm,
      });
      const res = resp.result as { episode?: { episode_code?: string; episode_title?: string; continuity_score?: number } };
      nextEpisodeTopicInput = "";
      notice = `已续写正传 ${res.episode?.episode_code ?? ""}《${res.episode?.episode_title ?? ""}》（世界观连贯分 ${res.episode?.continuity_score ?? 95}），可直接一键出片！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function launchGrandSymphony(): Promise<void> {
    if (!baseUrl || busyAction) return;
    const topic = symphonyTopicInput.trim() || "本地 12GB 显存跑出拥有独立灵魂与世界观的 AI 超级电影工坊";
    busyAction = "symphony";
    errorMsg = "";
    notice = "";
    liveSymphonyActs = [];
    const reqPayload = {
      topic,
      bible_id: symphonyBibleId,
      language: sparkLanguage,
      tier: planTier,
      shot_count: planShots,
      use_local_llm: useLocalLlm,
    };
    try {
      const done = await streamSoulSymphony(baseUrl, token, reqPayload, (act) => {
        liveSymphonyActs = [...liveSymphonyActs, act];
      });
      activeSymphony = done.symphony;
      if (done.telemetry) liveTelemetry = done.telemetry;
      liveSymphonyActs = [];
      symphonyTopicInput = "";
      notice = `六幕灵魂自治超级交响全线通关（${done.symphony.elapsed_seconds}s）！已产出《${done.symphony.bible_title}》${done.symphony.episode_code} 实片包（${done.symphony.film_dir}）并封存人格年鉴！`;
      await loadPulse();
    } catch {
      try {
        const resp = await postSoulAction(baseUrl, token, "/api/v1/soul/symphony", reqPayload);
        const res = resp.result as { symphony?: SoulSymphonyRun; telemetry?: LiveSoulTelemetry };
        if (res.symphony) activeSymphony = res.symphony;
        if (res.telemetry) liveTelemetry = res.telemetry;
        symphonyTopicInput = "";
        notice = `六幕灵魂自治超级交响完成（${res.symphony?.elapsed_seconds ?? 0}s）：实片与人格年鉴已通过璇玑统帅存证！`;
        await loadPulse();
      } catch (err) {
        errorMsg = err instanceof Error ? err.message : String(err);
      }
    } finally {
      liveSymphonyActs = [];
      busyAction = "";
    }
  }

  async function loadPulse(): Promise<void> {
    if (!baseUrl) return;
    loading = true;
    errorMsg = "";
    try {
      const [pulseResp, dlgResp, packsResp, constResp, dreamResp, evoResp, parlResp, chronResp, worldResp, theaterResp, aesResp, dnaResp, skills72Resp] = await Promise.all([
        fetchSoulPulse(baseUrl, token),
        fetchSoulDialogueState(baseUrl, token).catch(() => null),
        fetchPublishPacks(baseUrl, token).catch(() => null),
        fetchSoulConstellation(baseUrl, token).catch(() => null),
        fetchSoulDreams(baseUrl, token).catch(() => null),
        fetchEvolutionWorkshop(baseUrl, token).catch(() => null),
        fetchSoulParliament(baseUrl, token).catch(() => null),
        fetchSoulChronicle(baseUrl, token).catch(() => null),
        fetchWorldviewBibles(baseUrl, token).catch(() => null),
        fetchSoulTheater(baseUrl, token).catch(() => null),
        fetchSoulAestheticHub(baseUrl, token).catch(() => null),
        fetchSoulDnaVault(baseUrl, token).catch(() => null),
        fetchSoul72Skills(baseUrl, token).catch(() => null),
      ]);
      pulse = pulseResp.pulse;
      if (activeSparks.length === 0 && pulse.recent_sparks?.length) {
        activeSparks = pulse.recent_sparks;
      }
      if (dlgResp) {
        if (dlgResp.modes?.length) soulModes = dlgResp.modes;
        dialogueBrain = dlgResp.brain;
        dialogueHistory = dlgResp.history || [];
      }
      if (packsResp) {
        publishPacks = packsResp.packs || [];
        if (!selectedPack && publishPacks.length > 0) {
          selectedPack = publishPacks[0];
        }
      }
      if (constResp) {
        constellation = constResp.constellation;
        if (!selectedStar && constellation.nodes?.length) {
          selectedStar = constellation.nodes[0];
        }
      }
      if (dreamResp) {
        recentDreams = dreamResp.dreams || [];
        recentFilms = dreamResp.films || [];
      }
      if (evoResp) {
        evoWorkshop = evoResp.workshop;
      }
      if (parlResp) {
        if (!activeParliament && parlResp.sessions?.length) {
          activeParliament = parlResp.sessions[0];
        }
        recentCruises = parlResp.cruises || [];
      }
      if (chronResp) {
        soulChronicle = chronResp.chronicle;
      }
      if (worldResp) {
        worldviewBibles = worldResp.bibles || [];
        if (!selectedBibleId && worldviewBibles.length > 0) {
          selectedBibleId = worldviewBibles[0].bible_id;
        }
      }
      if (theaterResp) {
        if (theaterResp.acts_plan?.length) theaterActsPlan = theaterResp.acts_plan;
        liveTelemetry = theaterResp.telemetry;
        recentSymphonies = theaterResp.symphonies || [];
        if (!activeSymphony && recentSymphonies.length > 0) {
          activeSymphony = recentSymphonies[0];
        }
      }
      if (aesResp?.hub) {
        aestheticHub = aesResp.hub;
        if (!activeCritique && aesResp.hub.critiques?.length) {
          activeCritique = aesResp.hub.critiques[0];
        }
        if (!activePodcast && aesResp.hub.podcasts?.length) {
          activePodcast = aesResp.hub.podcasts[0];
          void loadPodcastAudio(activePodcast.podcast_id);
        }
      }
      if (dnaResp?.vault) {
        dnaVault = dnaResp.vault;
        if (!activeGenome && dnaResp.vault.genomes?.length) {
          activeGenome = dnaResp.vault.genomes[0];
        }
        if (!activeRecut && dnaResp.vault.recuts?.length) {
          activeRecut = dnaResp.vault.recuts[0];
        }
        if (!latestArchive && dnaResp.vault.archives?.length) {
          latestArchive = dnaResp.vault.archives[0];
        }
      }
      if (skills72Resp?.skills72) {
        skills72 = skills72Resp.skills72;
        if (!activeCast && skills72.recent_casts?.length) {
          activeCast = skills72.recent_casts[0];
        }
        if (!activeSwarm && skills72.recent_swarms?.length) {
          activeSwarm = skills72.recent_swarms[0];
        }
        if (!activeChain && skills72.recent_chains?.length) {
          activeChain = skills72.recent_chains[0];
        }
        if (!activeArena && skills72.recent_arenas?.length) {
          activeArena = skills72.recent_arenas[0];
        }
        if (!latestSkillPack && skills72.recent_packs?.length) {
          latestSkillPack = skills72.recent_packs[0];
        }
        if (!latestGrimoire && skills72.latest_grimoire) {
          latestGrimoire = skills72.latest_grimoire;
        }
        if (skills72.cultivation_realm) {
          cultivationRealm = skills72.cultivation_realm;
        }
        if (skills72.milestones) {
          spiritMilestones = skills72.milestones;
        }
        if (!activeElixirWan21 && skills72.recent_wan21_dispatches?.length) {
          activeElixirWan21 = skills72.recent_wan21_dispatches[0];
        }
        if (!spiritOracle && skills72.daily_oracle) {
          spiritOracle = skills72.daily_oracle;
        }
        if (!activeNinePalace && skills72.recent_grand_symphonies?.length) {
          activeNinePalace = skills72.recent_grand_symphonies[0];
        }
        if (skills72.recent_release_zips?.length) {
          recentReleaseZips = skills72.recent_release_zips;
          if (!latestReleaseZip) {
            latestReleaseZip = skills72.recent_release_zips[0];
          }
        }
        if (skills72.recent_series_symphonies?.length) {
          recentSeriesBatches = skills72.recent_series_symphonies;
          if (!activeSeriesBatch) {
            activeSeriesBatch = skills72.recent_series_symphonies[0];
          }
        }
        if (skills72.recent_spirit_mixes?.length) {
          recentSpiritMixes = skills72.recent_spirit_mixes;
          if (!activeSpiritMix) {
            activeSpiritMix = skills72.recent_spirit_mixes[0];
          }
        }
        if (skills72.signoff_ledger) {
          signoffLedger = skills72.signoff_ledger;
        }
        if (skills72.recent_mix_films?.length) {
          recentMixFilms = skills72.recent_mix_films;
          if (!activeMixFilm) activeMixFilm = skills72.recent_mix_films[0];
        }
        if (skills72.recent_series_branches?.length) {
          recentSeriesBranches = skills72.recent_series_branches;
          if (!activeSeriesBranch) activeSeriesBranch = skills72.recent_series_branches[0];
        }
        if (skills72.recent_branch_wan21_batches?.length) {
          recentBranchWan21Batches = skills72.recent_branch_wan21_batches;
          if (!activeBranchWan21) activeBranchWan21 = skills72.recent_branch_wan21_batches[0];
        }
        if (skills72.genealogy_svg) {
          genealogySvg = skills72.genealogy_svg;
        }
        if (skills72.genealogy_nodes?.length) {
          genealogyNodes = skills72.genealogy_nodes;
        }
        if (skills72.recent_omnibus_zips?.length) {
          recentOmnibusZips = skills72.recent_omnibus_zips;
          if (!activeOmnibusZip) activeOmnibusZip = skills72.recent_omnibus_zips[0];
        }
        if (skills72.element_prescription && !activeElementRx) {
          activeElementRx = skills72.element_prescription;
        }
        if (skills72.recent_prescriptions?.length) {
          recentPrescriptions = skills72.recent_prescriptions;
        }
        if (skills72.recent_omnibus_imports?.length) {
          recentOmnibusImports = skills72.recent_omnibus_imports;
          if (!activeOmnibusImport) activeOmnibusImport = skills72.recent_omnibus_imports[0];
        }
        if (skills72.recent_prescription_bridges?.length) {
          recentRxBridges = skills72.recent_prescription_bridges;
          if (!activeRxBridge) activeRxBridge = skills72.recent_prescription_bridges[0];
        }
        if (skills72.recent_bridge_zips?.length) {
          recentBridgeZips = skills72.recent_bridge_zips;
          if (!activeBridgeZip) activeBridgeZip = skills72.recent_bridge_zips[0];
        }
        if (skills72.recent_bridge_zip_imports?.length) {
          recentBridgeZipImports = skills72.recent_bridge_zip_imports;
          if (!activeBridgeZipImport) activeBridgeZipImport = skills72.recent_bridge_zip_imports[0];
        }
        if (skills72.recent_almanacs?.length) {
          recentAlmanacs = skills72.recent_almanacs;
          if (!activeAlmanac) activeAlmanac = skills72.recent_almanacs[0];
        }
        if (skills72.starmap_evolution_svg) starmapEvoSvg = skills72.starmap_evolution_svg;
        if (skills72.starmap_deltas?.length) starmapDeltas = skills72.starmap_deltas;
        if (skills72.recent_starmap_snapshots?.length) recentStarmapSnapshots = skills72.recent_starmap_snapshots;
        if (skills72.recent_almanac_html_editions?.length) {
          recentAlmanacHtmlEditions = skills72.recent_almanac_html_editions;
          if (!activeAlmanacHtml) activeAlmanacHtml = skills72.recent_almanac_html_editions[0];
        }
        if (skills72.recent_qc_promotions?.length) {
          recentQcPromotions = skills72.recent_qc_promotions;
          if (!activeQcPromotion) activeQcPromotion = skills72.recent_qc_promotions[0];
        }
        if (skills72.recent_combo_benchmarks?.length) {
          recentComboBenchmarks = skills72.recent_combo_benchmarks;
          if (!activeComboBenchmark) activeComboBenchmark = skills72.recent_combo_benchmarks[0];
        }
        if (skills72.publish_wave_calendar) {
          publishWaveCal = skills72.publish_wave_calendar;
          if (!activePublishWave && skills72.publish_wave_calendar.latest_wave) {
            activePublishWave = skills72.publish_wave_calendar.latest_wave;
          }
        }
        if (skills72.recent_migration_bundles?.length) {
          recentMigrationBundles = skills72.recent_migration_bundles;
        }
        if (skills72.recent_wave_sheets?.length) {
          recentWaveSheets = skills72.recent_wave_sheets;
          if (!activeWaveSheet) activeWaveSheet = skills72.recent_wave_sheets[0];
        }
        if (skills72.sovereign_health) {
          sovereignHealth = skills72.sovereign_health;
          if (!activeHealthAudit && skills72.sovereign_health.latest_audit) {
            activeHealthAudit = skills72.sovereign_health.latest_audit;
          }
        }
        if (skills72.recent_spirit_albums?.length) {
          recentSpiritAlbums = skills72.recent_spirit_albums;
          if (!activeSpiritAlbum) activeSpiritAlbum = skills72.recent_spirit_albums[0];
        }
        if (skills72.realm_checkpoint_hub) {
          realmCheckpointHub = skills72.realm_checkpoint_hub;
        }
        if (skills72.wan21_priority_queue) {
          wan21Queue = skills72.wan21_priority_queue;
          if (!wan21QcItemId && skills72.wan21_priority_queue.items?.length) {
            wan21QcItemId = skills72.wan21_priority_queue.items[0].item_id;
          }
          if (!activeWan21Qc && skills72.wan21_priority_queue.recent_qc?.length) {
            activeWan21Qc = skills72.wan21_priority_queue.recent_qc[0];
          }
        }
        if (skills72.starmap_svg) starmapSvg = skills72.starmap_svg;
        if (skills72.starmap_elements?.length) starmapElements = skills72.starmap_elements;
        if (!activeTide && skills72.recent_tides?.length) {
          activeTide = skills72.recent_tides[0];
        }
        if (!activeSeries && skills72.recent_series?.length) {
          activeSeries = skills72.recent_series[0];
        }
        if (!activeElixir && skills72.recent_elixirs?.length) {
          activeElixir = skills72.recent_elixirs[0];
        }
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      loading = false;
    }
  }

  async function sendSoulMessage(): Promise<void> {
    const msg = chatInput.trim();
    if (!baseUrl || !msg || busyAction) return;
    busyAction = "talk";
    errorMsg = "";
    notice = "";
    chatInput = "";
    streamingUserPrompt = msg;
    streamingReply = "";
    const reqPayload = {
      message: msg,
      mode: activeMode,
      language: sparkLanguage,
      want_voice: autoSpeak,
      use_local_llm: useLocalLlm,
    };
    try {
      let finalData: {
        turn: SoulDialogueTurn;
        voice: SoulVoicePayload;
        brain: { online: boolean; provider: string; model_id: string; latency_ms: number };
      };
      try {
        finalData = await streamSoulTalk(baseUrl, token, reqPayload, (chunk) => {
          streamingReply += chunk;
        });
      } catch {
        const resp = await postSoulAction<{
          turn: SoulDialogueTurn;
          voice: SoulVoicePayload;
          brain: { online: boolean; provider: string; model_id: string; latency_ms: number };
        }>(baseUrl, token, "/api/v1/soul/talk", reqPayload);
        finalData = resp.result;
      }
      streamingUserPrompt = "";
      streamingReply = "";
      dialogueBrain = finalData.brain;
      dialogueHistory = [...dialogueHistory, finalData.turn].slice(-18);
      if (autoSpeak) {
        playSoulVoice(finalData.voice, finalData.turn.reply, sparkLanguage);
      }
      await loadPulse();
    } catch (err) {
      streamingUserPrompt = "";
      streamingReply = "";
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function reviewPhilosophyCandidate(proposalId: string, decision: "approve" | "reject"): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = `phil:${proposalId}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        proposal: { title: string; status: string };
        activated_principle: { title: string } | null;
      }>(baseUrl, token, "/api/v1/soul/philosophy-review", {
        proposal_id: proposalId,
        decision,
        reviewed_by: "user:owner",
      });
      notice =
        decision === "approve"
          ? `已由人工主权激活全新活体哲学公理：《${resp.result.activated_principle?.title || resp.result.proposal.title}》，星图已即时点亮！`
          : `已驳回哲学候选公理《${resp.result.proposal.title}》。`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function reviewEvolutionItem(proposalId: string, decision: "approve" | "reject"): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = `evo:${proposalId}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        proposal: { title: string; status: string };
      }>(baseUrl, token, "/api/v1/soul/evolution-review", {
        proposal_id: proposalId,
        decision,
        reviewed_by: "user:owner",
      });
      notice = `自主进化提案《${resp.result.proposal.title}》人工审批完成 → ${resp.result.proposal.status}（受保护安全面严格锁定）。`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function conveneParliamentLive(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "parliament";
    errorMsg = "";
    notice = "";
    liveParliamentVoices = [];
    const reqPayload = {
      topic: parliamentTopicInput.trim() || seedTopic.trim() || "如何让 12GB 本地 AI 长出独一无二的灵魂与持续创造力？",
      language: sparkLanguage,
      use_local_llm: useLocalLlm,
    };
    try {
      let session: ParliamentSession;
      try {
        session = await streamSoulParliament(baseUrl, token, reqPayload, (v) => {
          liveParliamentVoices = [...liveParliamentVoices, v];
        });
      } catch {
        const resp = await postSoulAction<{ session: ParliamentSession }>(
          baseUrl,
          token,
          "/api/v1/soul/parliament",
          reqPayload,
        );
        session = resp.result.session;
      }
      activeParliament = session;
      liveParliamentVoices = [];
      notice = `四维思维议会裁决完成（思想张力 ${session.tension_index} · 锚定公理「${session.anchor_axiom}」），已自动写入知识星图与 Agent Track！`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      liveParliamentVoices = [];
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runSerendipityCruiseNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "cruise";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        briefing: SerendipityCruiseBriefing;
        parliament: ParliamentSession;
      }>(baseUrl, token, "/api/v1/soul/cruise", {
        focus: parliamentTopicInput.trim() || dreamMoodInput.trim(),
        language: sparkLanguage,
        use_local_llm: useLocalLlm,
      });
      recentCruises = [resp.result.briefing, ...recentCruises].slice(0, 8);
      activeParliament = resp.result.parliament;
      notice = `自主创造力三连巡航完成：孵化清醒梦《${resp.result.briefing.dream_title}》→ 召开议会裁决 → 蒸馏 ${resp.result.briefing.experiences_captured} 条哲学经验与 ${resp.result.briefing.new_philosophy_proposals} 条新哲学提案！`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function pushWan21Film(opts: { title: string; prompt?: string; film_id?: string }): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = `wan21:${opts.film_id || opts.title}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<Wan21DispatchResult>(baseUrl, token, "/api/v1/soul/wan21-push", {
        title: opts.title,
        prompt: opts.prompt || "",
        tier: planTier,
        film_id: opts.film_id || "",
        execute_live: true,
      });
      lastWan21Dispatch = resp.result;
      notice = resp.result.dispatched
        ? `已直推 ComfyUI (:8188) Wan 2.1 队列（${resp.result.tier} ${resp.result.resolution} ${resp.result.frames}f · prompt_id=${resp.result.prompt_id}）！`
        : `${resp.result.dispatch_detail}（工作流：${resp.result.workflow_file}）`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function promoteTurnToSpark(seed: string): Promise<void> {
    seedTopic = seed;
    await runSparkForge();
  }

  async function promoteTurnToEvolution(seed: string): Promise<void> {
    evolutionFocus = seed;
    await triggerEvolutionProposal();
  }

  async function compilePublishPack(opts: {
    topic: string;
    cantonese_hook?: string;
    contrarian_thesis?: string;
    visual_motif?: string;
  }): Promise<void> {
    const topic = opts.topic.trim();
    if (!baseUrl || !topic || busyAction) return;
    busyAction = "publish-pack";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<FourPlatformPublishPack>(baseUrl, token, "/api/v1/soul/publish-pack", {
        topic,
        cantonese_hook: opts.cantonese_hook || "",
        contrarian_thesis: opts.contrarian_thesis || "",
        visual_motif: opts.visual_motif || "",
        language: sparkLanguage,
      });
      selectedPack = resp.result;
      publishPacks = [resp.result, ...publishPacks.filter((p) => p.pack_id !== resp.result.pack_id)].slice(0, 12);
      notice = `已编译四平台分发包（YouTube / B站 / 小红书 / 抖音）：${resp.result.rel_dir}（人工签批门禁已锁定）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function approveSelectedPack(): Promise<void> {
    if (!baseUrl || !selectedPack || busyAction) return;
    busyAction = "publish-approve";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<FourPlatformPublishPack>(baseUrl, token, "/api/v1/soul/publish-approve", {
        pack_id: selectedPack.pack_id,
        approved_by: "user:owner",
      });
      selectedPack = resp.result;
      publishPacks = publishPacks.map((p) => (p.pack_id === resp.result.pack_id ? resp.result : p));
      notice = `已完成人工签批（${resp.result.approved_by}），状态更新为 approved_for_manual_publish，可一键复制文案人工发布。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function copyPlatformCopy(copy: PlatformPublishCopy): Promise<void> {
    if (typeof navigator === "undefined" || !navigator.clipboard) return;
    const text = [
      `【${copy.platform} 标题】${copy.title}`,
      `【3 秒钩子】${copy.hook_3s}`,
      `【正文】\n${copy.description}`,
      `【封面 A/B】A: ${copy.cover_ab.variant_A} | B: ${copy.cover_ab.variant_B}`,
      `【标签】${copy.hashtags.join(" ")}`,
      `【置顶评论】${copy.pinned_comment}`,
    ].join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      notice = `已复制「${copy.platform}」完整发布文案、封面 A/B 与置顶评论到剪贴板。`;
    } catch {
      errorMsg = "剪贴板写入受限，请手动选中复制。";
    }
  }

  async function runLivingDistillation(overrideFocus?: string): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "distill";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        experiences_captured: number;
        principles_linked: number;
        knowledge_nodes_upserted: Array<{ id: string; title: string }>;
        constellation: SoulConstellationSnapshot;
      }>(baseUrl, token, "/api/v1/soul/distill", {
        focus: (overrideFocus ?? distillFocus).trim(),
      });
      constellation = resp.result.constellation;
      if (constellation?.nodes?.length) {
        selectedStar = constellation.nodes[0];
      }
      notice = `活体记忆蒸馏完成：沉淀 ${resp.result.experiences_captured} 条哲学经验、联动 ${resp.result.principles_linked} 条公理、注入 ${resp.result.knowledge_nodes_upserted.length} 颗知识星图星体（User Track 零写入）。`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function starCoord(id: string): { x: number; y: number } | undefined {
    const ov = starPosOverride[id];
    if (ov) return ov;
    const node = constellation?.nodes.find((n) => n.id === id);
    return node ? { x: node.x, y: node.y } : undefined;
  }

  function clientToSvg(clientX: number, clientY: number): { x: number; y: number } | null {
    if (!svgEl || !constellation) return null;
    const rect = svgEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    const x = ((clientX - rect.left) / rect.width) * constellation.viewport.width;
    const y = ((clientY - rect.top) / rect.height) * constellation.viewport.height;
    return {
      x: Math.max(24, Math.min(constellation.viewport.width - 24, x)),
      y: Math.max(24, Math.min(constellation.viewport.height - 24, y)),
    };
  }

  function beginStarDrag(node: SoulConstellationNode, e: PointerEvent): void {
    selectedStar = node;
    draggingStarId = node.id;
    hoverTargetStarId = "";
    try {
      (e.currentTarget as Element | null)?.setPointerCapture?.(e.pointerId);
    } catch {
      // ignore if capture is unsupported
    }
  }

  function moveStarDrag(e: PointerEvent): void {
    if (!draggingStarId || !constellation) return;
    const pt = clientToSvg(e.clientX, e.clientY);
    if (!pt) return;
    starPosOverride = { ...starPosOverride, [draggingStarId]: pt };
    let nearestId = "";
    let nearestDist = 38;
    for (const n of constellation.nodes) {
      if (n.id === draggingStarId) continue;
      const pos = starCoord(n.id);
      if (!pos) continue;
      const dist = Math.hypot(pos.x - pt.x, pos.y - pt.y);
      if (dist < nearestDist) {
        nearestDist = dist;
        nearestId = n.id;
      }
    }
    hoverTargetStarId = nearestId;
  }

  async function endStarDrag(): Promise<void> {
    if (!draggingStarId || !constellation) return;
    const srcId = draggingStarId;
    const dstId = hoverTargetStarId;
    draggingStarId = "";
    hoverTargetStarId = "";
    if (dstId && dstId !== srcId) {
      const starA = constellation.nodes.find((n) => n.id === srcId);
      const starB = constellation.nodes.find((n) => n.id === dstId);
      if (starA && starB) {
        await collideStars(starA, starB);
      }
    }
  }

  async function collideStars(starA: SoulConstellationNode, starB: SoulConstellationNode): Promise<void> {
    if (!baseUrl || busyAction) return;
    if (starA.id === starB.id) return;
    busyAction = "resonate";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        collision_id: string;
        spark: SoulSparkItem;
      }>(baseUrl, token, "/api/v1/soul/resonate", {
        star_a_id: starA.id,
        star_a_label: starA.label,
        star_a_detail: starA.detail,
        star_b_id: starB.id,
        star_b_label: starB.label,
        star_b_detail: starB.detail,
        language: sparkLanguage,
        use_local_llm: useLocalLlm,
      });
      primaryCollisionStar = null;
      if (resp.result.spark) {
        activeSparks = [resp.result.spark, ...activeSparks].slice(0, 8);
      }
      notice = `双星共振碰撞成功：「${starA.label}」⇄「${starB.label}」诞生新火花《${resp.result.spark.title}》，已点亮星图连线！`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runDreamIncubation(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "dream";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        dream: SoulDreamItem;
        knowledge_node_id: string | null;
      }>(baseUrl, token, "/api/v1/soul/dream", {
        seed_mood: dreamMoodInput.trim(),
        language: sparkLanguage,
        use_local_llm: useLocalLlm,
      });
      recentDreams = [resp.result.dream, ...recentDreams].slice(0, 10);
      dreamMoodInput = "";
      notice = `清醒梦孵化完成：《${resp.result.dream.dream_title}》（共振分 ${resp.result.dream.resonance_score}），已自动注入知识星图与 Agent Track！`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function renderDirectLocalFilm(opts: {
    title: string;
    hook?: string;
    thesis?: string;
    visual_motif?: string;
    sensory_palette?: { name: string; colors: string[]; mood: string; camera: string };
    source_id?: string;
  }): Promise<void> {
    const title = opts.title.trim();
    if (!baseUrl || !title || busyAction) return;
    busyAction = `film:${opts.source_id || title}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ film: SoulFilmManifest }>(baseUrl, token, "/api/v1/soul/film", {
        title,
        hook: opts.hook || "",
        thesis: opts.thesis || "",
        visual_motif: opts.visual_motif || "",
        sensory_palette: opts.sensory_palette || null,
        language: sparkLanguage,
        tier: planTier,
        shot_count: planShots,
        source_id: opts.source_id || "",
      });
      const film = resp.result.film;
      recentFilms = [film, ...recentFilms].slice(0, 8);
      notice = `本地实片包直出完成：《${film.title}》→ ${film.rel_dir}（${film.teaser_mp4 ? `已合成 ${film.teaser_mp4.file}` : `WAV + ${film.storyboard_pngs?.length ?? 0} 张 9:16 分镜已就绪`}，同步生成四平台发布包）。`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runSparkForge(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "spark";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        sparks: SoulSparkItem[];
        used_local_llm: boolean;
        seed_topic: string;
      }>(baseUrl, token, "/api/v1/soul/spark", {
        topic: seedTopic.trim(),
        count: sparkCount,
        language: sparkLanguage,
        use_local_llm: useLocalLlm,
      });
      activeSparks = resp.result.sparks || [];
      notice = `已通过璇玑统帅合成 ${activeSparks.length} 枚灵机妙想（来源：${resp.result.used_local_llm ? "本地 ROCm Qwen4" : "跨界象征引擎"}），已记入 Agent Track。`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function materializeSpark(spark: SoulSparkItem): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = `mat:${spark.spark_id}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        topic: string;
        vram_relay_plan: VramRelayPlan;
      }>(baseUrl, token, "/api/v1/soul/materialize", {
        spark_id: spark.spark_id,
        topic: spark.seed_topic,
        title: spark.title,
        language: spark.language || sparkLanguage,
        style: spark.recommended_style || "editorial",
        tier: spark.recommended_wan21_tier === "pil" ? "auto" : spark.recommended_wan21_tier,
        shot_count: planShots,
      });
      latestPlan = resp.result.vram_relay_plan;
      lastMaterializedNote = `「${resp.result.topic}」已落地为创作工坊内容包，并同步生成 ${latestPlan.resolved_tier} 四阶段 12GB 显存接力方案。`;
      notice = lastMaterializedNote;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function buildRelayPlan(): Promise<void> {
    if (!baseUrl || busyAction) return;
    const topic = (planTopic || seedTopic || "12GB 显存本地自进化 AI 创作流").trim();
    busyAction = "vram-plan";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<VramRelayPlan>(baseUrl, token, "/api/v1/soul/vram-plan", {
        topic,
        language: sparkLanguage,
        tier: planTier,
        shot_count: planShots,
      });
      latestPlan = resp.result;
      notice = `已生成四阶段显存接力计划（档位 ${latestPlan.resolved_tier}，预估峰值 ${latestPlan.peak_estimated_vram_gib} GiB）。`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function releaseVram(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "vram-release";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ ok: boolean; message: string }>(
        baseUrl,
        token,
        "/api/v1/soul/vram-release",
        {},
      );
      notice = resp.result.message || "已发送无损显存释放指令。";
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function triggerEvolutionProposal(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "evolve";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ proposals_count: number }>(
        baseUrl,
        token,
        "/api/v1/soul/evolve-propose",
        { focus: evolutionFocus.trim() },
      );
      notice = `自主进化体检完成：已生成/更新 ${resp.result.proposals_count} 条待人工审批提案（受保护安全面严格锁定）。`;
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function syncStudioLedger(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "sync-ledger";
    errorMsg = "";
    notice = "";
    try {
      await postStudioWorkbenchAction(baseUrl, token, "/api/v1/studio/workbench/sync-ledger", {
        currency: "USD",
      });
      notice = "已通过璇玑统帅将创意工坊信号与成本幂等同步至诚实 RevenueLedger（未核验回单绝不虚增已结算收入）。";
      await loadPulse();
      await onRefresh?.();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runAestheticCritique(filmIdOverride = ""): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "aesthetic-critique";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ critique?: AestheticCritique }>(
        baseUrl,
        token,
        "/api/v1/soul/aesthetic-critique",
        {
          film_id: (filmIdOverride || critiqueFilmId).trim(),
          push_evolution: true,
        },
      );
      if (resp.result?.critique) {
        activeCritique = resp.result.critique;
      }
      notice = `多模态自主审美自评完成：《${activeCritique?.film_title ?? "本地实片"}》评级 ${activeCritique?.grade ?? "--"}（${activeCritique?.overall_score ?? "--"} 分），已生成 3 条进化变异方案并提交待审批提案！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function producePodcastNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "podcast-produce";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ podcast?: SoulPodcastEpisode }>(
        baseUrl,
        token,
        "/api/v1/soul/podcast",
        {
          topic: podcastTopicInput.trim(),
          pair_key: podcastPairKey,
          language: sparkLanguage,
          use_local_llm: useLocalLlm,
        },
      );
      if (resp.result?.podcast) {
        activePodcast = resp.result.podcast;
        podcastCardDataUrl = "";
        podcastCardEpisodeId = "";
        podcastTopicInput = "";
        notice = `双人格灵魂圆桌播客直出完成：《${activePodcast.topic}》（${activePodcast.pair_label} · WAV ${activePodcast.audio.duration_sec}s），可点击直接收听！`;
        await loadPodcastAudio(activePodcast.podcast_id);
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function loadPodcastAudio(podcastId: string): Promise<void> {
    if (!baseUrl || !podcastId) return;
    try {
      const res = await fetchSoulPodcastAudio(baseUrl, token, podcastId);
      activePodcastAudioUrl = res.data_url;
      activePodcastAudioId = res.podcast_id;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  function escapePodcastSvg(value: string): string {
    return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\"/g, "&quot;");
  }

  function buildPodcastShareCard(pod: SoulPodcastEpisode): string {
    const title = escapePodcastSvg(pod.topic.slice(0, 48));
    const hosts = escapePodcastSvg(pod.hosts.map((host) => host.name).join(" × ") || pod.pair_label);
    const excerpt = escapePodcastSvg((pod.turns[0]?.text ?? "一场关于灵感、选择与可能性的双人格对谈。").slice(0, 76));
    const bars = [22, 34, 48, 29, 64, 43, 78, 37, 56, 25, 72, 46, 88, 32, 61, 40, 76, 27, 53, 35, 69, 44, 82, 31, 58, 39, 73, 24, 49, 34, 65, 42, 86, 28, 55, 38, 71, 30, 60, 45];
    const wave = bars.map((height, index) => '<rect x="' + (100 + index * 22) + '" y="' + (920 - height) + '" width="9" height="' + (height * 2) + '" rx="4.5" fill="url(#wave)" opacity="0.7"/>').join("");
    return '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1350" viewBox="0 0 1080 1350"><defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#101722"/><stop offset=".58" stop-color="#172b32"/><stop offset="1" stop-color="#35251f"/></linearGradient><linearGradient id="wave" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#f3d48a"/><stop offset="1" stop-color="#58c2a4"/></linearGradient><radialGradient id="glow"><stop stop-color="#58c2a4" stop-opacity=".28"/><stop offset="1" stop-color="#58c2a4" stop-opacity="0"/></radialGradient></defs><rect width="1080" height="1350" fill="url(#bg)"/><circle cx="880" cy="240" r="390" fill="url(#glow)"/><ellipse cx="850" cy="250" rx="360" ry="190" fill="none" stroke="#d8b56c" stroke-opacity=".28" stroke-width="2" transform="rotate(-24 850 250)"/><ellipse cx="850" cy="250" rx="260" ry="340" fill="none" stroke="#d8b56c" stroke-opacity=".2" stroke-width="2" transform="rotate(32 850 250)"/><text x="92" y="116" fill="#e8c77f" font-family="Arial,sans-serif" font-size="27" letter-spacing="7">神奇的按钮 · ORIGINAL PODCAST</text><text x="92" y="410" fill="#fff6df" font-family="Arial,sans-serif" font-size="76" font-weight="700">' + title + '</text><text x="96" y="486" fill="#c6d5d0" font-family="Arial,sans-serif" font-size="30">' + hosts + '</text><path d="M92 560 H988" stroke="#e8c77f" stroke-opacity=".4" stroke-width="2"/><text x="96" y="650" fill="#e8c77f" font-family="Arial,sans-serif" font-size="22" letter-spacing="5">本期精彩观点</text><text x="96" y="735" fill="#fff6df" font-family="Arial,sans-serif" font-size="34">' + excerpt + '</text>' + wave + '<text x="96" y="1080" fill="#fff6df" font-family="Arial,sans-serif" font-size="26">双人格 · 多视角 · 一场值得听完的对话</text><text x="96" y="1220" fill="#e8c77f" font-family="Arial,sans-serif" font-size="22" letter-spacing="4">LISTEN · THINK · CREATE</text><text x="988" y="1220" text-anchor="end" fill="#c6d5d0" font-family="Arial,sans-serif" font-size="22">' + Math.floor(pod.audio.duration_sec / 60) + ':' + String(Math.floor(pod.audio.duration_sec % 60)).padStart(2, "0") + '</text><path d="M92 1260 H988" stroke="#e8c77f" stroke-opacity=".25"/></svg>';
  }

  function createPodcastShareCard(pod: SoulPodcastEpisode): void {
    podcastCardDataUrl = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(buildPodcastShareCard(pod));
    podcastCardEpisodeId = pod.podcast_id;
  }

  function savePodcastShareCard(): void {
    if (!activePodcast || podcastCardEpisodeId !== activePodcast.podcast_id || !podcastCardDataUrl) return;
    const anchor = document.createElement("a");
    anchor.href = podcastCardDataUrl;
    anchor.download = "神奇的按钮-播客分享卡-" + activePodcast.podcast_id + ".svg";
    anchor.click();
  }

  async function sharePodcastEpisode(pod: SoulPodcastEpisode): Promise<void> {
    const text = "《" + pod.topic + "》\n" + (pod.hosts.map((host) => host.name).join(" × ") || pod.pair_label) + "\n\n" + (pod.turns[0]?.text ?? "一场值得听完的双人格对谈。");
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      try { await navigator.share({ title: "神奇的按钮 · " + pod.topic, text }); return; }
      catch (err) { if (err instanceof Error && err.name === "AbortError") return; }
    }
    try { await navigator.clipboard.writeText(text); notice = "节目介绍已复制，可以直接粘贴分享。"; }
    catch { errorMsg = "当前环境不支持系统分享或剪贴板，请保存分享卡后手动分享。"; }
  }

  function speakPodcastTurn(pod: SoulPodcastEpisode, index: number, lang: string): void {
    if (podcastSpeechEpisodeId !== pod.podcast_id) return;
    if (index >= pod.turns.length) {
      podcastSpeechEpisodeId = "";
      activePodcastTurn = -1;
      isSpeaking = false;
      return;
    }
    const turn = pod.turns[index];
    const utter = new SpeechSynthesisUtterance(`${turn.speaker}：${turn.text}`);
    utter.lang = lang;
    utter.pitch = turn.side === "A" ? 1.12 : 0.88;
    utter.rate = turn.side === "A" ? 1.07 : 0.96;
    activePodcastTurn = index;
    utter.onend = () => speakPodcastTurn(pod, index + 1, lang);
    utter.onerror = () => {
      if (podcastSpeechEpisodeId === pod.podcast_id) {
        podcastSpeechEpisodeId = "";
        activePodcastTurn = -1;
        isSpeaking = false;
      }
    };
    window.speechSynthesis.speak(utter);
  }

  function speakPodcastRoundtable(pod: SoulPodcastEpisode): void {
    if (isSpeaking && podcastSpeechEpisodeId === pod.podcast_id) {
      if (window.speechSynthesis.paused) {
        window.speechSynthesis.resume();
        podcastSpeechPaused = false;
      } else {
        window.speechSynthesis.pause();
        podcastSpeechPaused = true;
      }
      return;
    }
    stopVoicePlayback();
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      errorMsg = "当前浏览器不支持语音朗读，请使用上方 WAV 播放器收听节目。";
      return;
    }
    const lang = pod.language?.toLowerCase().startsWith("zh-hk") ? "zh-HK" : "zh-CN";
    podcastSpeechEpisodeId = pod.podcast_id;
    isSpeaking = true;
    speakPodcastTurn(pod, 0, lang);
  }

  async function breedDnaNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "dna-breed";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ genome?: AestheticDnaGenome }>(
        baseUrl,
        token,
        "/api/v1/soul/dna-breed",
        {
          name: dnaNameInput.trim(),
          mutation_seed: dnaMutationInput.trim(),
        },
      );
      if (resp.result?.genome) {
        activeGenome = resp.result.genome;
        recutDnaId = activeGenome.dna_id;
        dnaNameInput = "";
        dnaMutationInput = "";
        notice = `跨作品美学 DNA 培育成功：《${activeGenome.name}》（指纹 ${activeGenome.dna_fingerprint}），可直接用于导演重剪与新片遗传！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runDirectorRecutNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "director-recut";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ recut?: DirectorRecutReceipt }>(
        baseUrl,
        token,
        "/api/v1/soul/director-recut",
        {
          film_id: recutFilmId.trim(),
          dna_id: recutDnaId.trim(),
          tier: planTier === "auto" ? "S1" : planTier,
          shot_count: planShots,
          language: sparkLanguage,
        },
      );
      if (resp.result?.recut) {
        activeRecut = resp.result.recut;
        const c = activeRecut.comparison;
        notice = `自主审美驱动导演重剪完成：《${activeRecut.new_title}》（${c.before_grade ?? "--"} ${c.before_score} → ${c.after_grade ?? "--"} ${c.after_score}，Δ${c.score_delta >= 0 ? "+" : ""}${c.score_delta}）！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function exportSoulArchiveNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "soul-archive";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ archive?: SovereignSoulArchive }>(
        baseUrl,
        token,
        "/api/v1/soul/soul-archive",
        {
          label: archiveLabelInput.trim(),
        },
      );
      if (resp.result?.archive) {
        latestArchive = resp.result.archive;
        archiveLabelInput = "";
        notice = `已导出无密钥主权灵魂冷备快照（${latestArchive.file_count} 份资产 · ${Math.round(latestArchive.bytes / 1024)} KB · SHA-256 ${latestArchive.sha256.slice(0, 12)}…）！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function toggleFuseCode(code: string): void {
    if (selectedFuseCodes.includes(code)) {
      selectedFuseCodes = selectedFuseCodes.filter((c) => c !== code);
    } else if (selectedFuseCodes.length < 3) {
      selectedFuseCodes = [...selectedFuseCodes, code];
    } else {
      selectedFuseCodes = [...selectedFuseCodes.slice(1), code];
    }
  }

  async function load72Audio(audioId: string): Promise<void> {
    if (!baseUrl || !audioId) return;
    try {
      const res = await fetchSoul72Audio(baseUrl, token, audioId);
      activeSwarmAudioId = res.audio_id;
      activeSwarmAudioUrl = res.data_url;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function castSkillNow(codeOrId: string): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = `cast:${codeOrId}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ cast?: TransformationCastReceipt }>(
        baseUrl,
        token,
        "/api/v1/soul/72-cast",
        {
          skill: codeOrId,
          intent: skillIntentInput.trim(),
          language: sparkLanguage,
          use_local_llm: false,
        },
      );
      if (resp.result?.cast) {
        activeCast = resp.result.cast;
        notice = `神通「${activeCast.code} ${activeCast.name}」施法成功（LV.${activeCast.mastery.level} · ${activeCast.elapsed_ms}ms）：${activeCast.outcome.summary ?? ""}`;
        const aid = String(activeCast.outcome.audio_id || activeCast.outcome.swarm_id || "");
        if (aid && activeCast.outcome.wav_rel_path) {
          await load72Audio(aid);
        }
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function fuseComboNow(): Promise<void> {
    if (!baseUrl || busyAction || selectedFuseCodes.length < 2) return;
    busyAction = "72-fuse";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ combo?: TransformationCombo }>(
        baseUrl,
        token,
        "/api/v1/soul/72-fuse",
        {
          codes: selectedFuseCodes,
          name: comboNameInput.trim(),
          intent: skillIntentInput.trim(),
        },
      );
      if (resp.result?.combo) {
        comboNameInput = "";
        notice = `自主进化合体成功！已永久习得全新合体神通《${resp.result.combo.name}》（${resp.result.combo.source_names.join(" + ")}），随时可一键施法！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function launchSwarmNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-swarm";
    errorMsg = "";
    notice = "";
    liveSwarmAgents = [];
    const reqPayload = {
      topic: swarmTopicInput.trim() || skillIntentInput.trim() || "本地 12GB 显卡跑出拥有七十二变神通与独立灵魂的东方赛博电影工坊",
      skill_codes: selectedFuseCodes.length > 0 ? selectedFuseCodes : ["T01", "T22", "T31"],
      language: sparkLanguage,
      auto_produce_audio: true,
    };
    try {
      const done = await streamSoul72Swarm(baseUrl, token, reqPayload, (ag) => {
        liveSwarmAgents = [...liveSwarmAgents, ag];
      });
      activeSwarm = done.swarm;
      liveSwarmAgents = [];
      swarmTopicInput = "";
      notice = `四维创作蜂群导演完毕（${done.swarm.elapsed_ms}ms）：激活【${done.swarm.skill_names.join(" × ")}】，已合成立体声原创 WAV 配乐！`;
      if (done.swarm.wav_rel_path) {
        await load72Audio(done.swarm.swarm_id);
      }
      await loadPulse();
    } catch {
      try {
        const resp = await postSoulAction<{ swarm?: CreativeSwarmRun }>(baseUrl, token, "/api/v1/soul/72-swarm", reqPayload);
        if (resp.result?.swarm) {
          activeSwarm = resp.result.swarm;
          swarmTopicInput = "";
          notice = `四维创作蜂群导演完毕（${activeSwarm.elapsed_ms}ms），已生成导演蓝图与立体声 WAV 配乐！`;
          if (activeSwarm.wav_rel_path) {
            await load72Audio(activeSwarm.swarm_id);
          }
        }
        await loadPulse();
      } catch (err) {
        errorMsg = err instanceof Error ? err.message : String(err);
      }
    } finally {
      liveSwarmAgents = [];
      busyAction = "";
    }
  }

  async function previewSkillChainNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-chain-plan";
    errorMsg = "";
    notice = "";
    try {
      const resp = await fetchSoul72ChainPlan(baseUrl, token, {
        goal: chainGoalInput.trim(),
        preset: selectedChainPreset,
        max_steps: chainMaxSteps,
      });
      previewedChainPlan = resp.plan;
      notice = `技能链规划就绪（${resp.plan.step_count} 步）：${resp.plan.steps.map((s) => `${s.code} ${s.name}`).join(" → ")}`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function executeSkillChainNow(override?: {
    preset?: string;
    template_id?: string;
    goal?: string;
    auto_wan21_stage?: boolean;
  }): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-chain";
    errorMsg = "";
    notice = "";
    liveChainSteps = [];
    const reqPayload = {
      goal: (override?.goal ?? chainGoalInput).trim(),
      preset: override?.preset ?? (override?.template_id ? "" : selectedChainPreset),
      template_id: override?.template_id ?? "",
      max_steps: chainMaxSteps,
      language: sparkLanguage,
      auto_wan21_stage: override?.auto_wan21_stage ?? autoWan21Stage,
    };
    try {
      const done = await streamSoul72Chain(baseUrl, token, reqPayload, {
        onPlan: (p) => {
          previewedChainPlan = p;
        },
        onStep: (st) => {
          liveChainSteps = [...liveChainSteps, st];
        },
      });
      activeChain = done.chain;
      liveChainSteps = [];
      notice = `多步技能链执行完成（${done.chain.step_count} 步 · ${done.chain.elapsed_ms}ms · SHA-256 ${done.chain.manifest_sha256.slice(0, 10)}…）：${done.chain.skill_names.join(" → ")}`;
      if (done.chain.primary_audio_id && done.chain.primary_wav_rel_path) {
        await load72Audio(done.chain.primary_audio_id);
      }
      await loadPulse();
    } catch {
      try {
        const resp = await postSoulAction<{ chain?: SkillChainRun }>(baseUrl, token, "/api/v1/soul/72-chain", reqPayload);
        if (resp.result?.chain) {
          activeChain = resp.result.chain;
          notice = `多步技能链执行完成（${activeChain.step_count} 步 · ${activeChain.elapsed_ms}ms）：${activeChain.skill_names.join(" → ")}`;
          if (activeChain.primary_audio_id && activeChain.primary_wav_rel_path) {
            await load72Audio(activeChain.primary_audio_id);
          }
        }
        await loadPulse();
      } catch (err) {
        errorMsg = err instanceof Error ? err.message : String(err);
      }
    } finally {
      liveChainSteps = [];
      busyAction = "";
    }
  }

  async function saveChainTemplateNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-tpl-save";
    errorMsg = "";
    notice = "";
    try {
      const codesToSave = previewedChainPlan?.steps?.map((s) => s.code);
      const resp = await postSoulAction<{ template?: SkillChainTemplate }>(
        baseUrl,
        token,
        "/api/v1/soul/72-template-save",
        {
          name: templateNameInput.trim(),
          codes: codesToSave && codesToSave.length >= 2 ? codesToSave : undefined,
          goal: chainGoalInput.trim(),
          preset: selectedChainPreset,
          language: sparkLanguage,
          auto_wan21_stage: autoWan21Stage,
        },
      );
      if (resp.result?.template) {
        templateNameInput = "";
        notice = `已保存自定义技能链模板《${resp.result.template.name}》（${resp.result.template.codes.join(" → ")}），后续随时一键流式复跑！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function fuseRecommendedComboNow(): Promise<void> {
    const rec = skills72?.evolution_radar?.recommendations?.next_combo;
    if (!rec || !baseUrl || busyAction) return;
    selectedFuseCodes = [...rec.codes];
    comboNameInput = rec.suggested_name;
    await fuseComboNow();
  }

  async function runSkillArenaNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-arena";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ arena?: SkillChainArenaRun }>(
        baseUrl,
        token,
        "/api/v1/soul/72-arena",
        {
          goal: arenaGoalInput.trim() || chainGoalInput.trim(),
          preset_a: arenaPresetA,
          preset_b: arenaPresetB,
          language: sparkLanguage,
        },
      );
      if (resp.result?.arena) {
        activeArena = resp.result.arena;
        notice = `A/B 赛马评审完成（${activeArena.elapsed_ms}ms）：Arm ${activeArena.winner_arm} 胜出（领先 +${activeArena.score_delta} 分，链路 ${activeArena.winning_codes.join(" → ")}）！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function saveArenaWinnerAsTemplateNow(): Promise<void> {
    if (!baseUrl || busyAction || !activeArena) return;
    busyAction = "72-tpl-save";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ template?: SkillChainTemplate }>(
        baseUrl,
        token,
        "/api/v1/soul/72-template-save",
        {
          name: `赛马优胜·Arm${activeArena.winner_arm}·${activeArena.winning_names.slice(0, 2).join("×")}`,
          codes: activeArena.winning_codes,
          goal: activeArena.goal,
          language: sparkLanguage,
        },
      );
      if (resp.result?.template) {
        notice = `已将 A/B 赛马优胜方案永久保存为模板《${resp.result.template.name}》！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function export72SkillPackNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-pack-export";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ pack?: Skill72PortablePack }>(
        baseUrl,
        token,
        "/api/v1/soul/72-pack-export",
        {
          label: packLabelInput.trim() || "muse-72-pack",
          include_combos: packIncCombos,
          include_templates: packIncTemplates,
          include_custom_materials: packIncCustomMaterials,
          include_elixirs: packIncElixirs,
          include_mixes: packIncMixes,
        },
      );
      if (resp.result?.pack) {
        latestSkillPack = resp.result.pack;
        packLabelInput = "";
        notice = `已按勾选范围导出无密文便携技能包（合体变 ${latestSkillPack.combos_count} · 模板 ${latestSkillPack.templates_count} · 自炼灵材 ${latestSkillPack.custom_materials_count ?? 0} · 灵丹 ${latestSkillPack.elixirs_count ?? 0} · 混音 ${latestSkillPack.mixes_count ?? 0} · SHA-256 ${latestSkillPack.zip_sha256.slice(0, 12)}…）！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function onPackFileSelected(ev: Event): Promise<void> {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    try {
      importPackJsonText = await file.text();
      notice = `已载入本地技能包文件「${file.name}」（${file.size} bytes），点击「导入技能包 JSON」即可完成安全校验并入库。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function import72SkillPackJsonNow(): Promise<void> {
    if (!baseUrl || busyAction || !importPackJsonText.trim()) return;
    busyAction = "72-pack-import";
    errorMsg = "";
    notice = "";
    try {
      const parsed = JSON.parse(importPackJsonText) as Record<string, unknown>;
      const resp = await postSoulAction<{
        imported_combos?: number;
        skipped_combos?: number;
        imported_templates?: number;
        skipped_templates?: number;
      }>(baseUrl, token, "/api/v1/soul/72-pack-import", { pack_data: parsed });
      const r = resp.result || {};
      importPackJsonText = "";
      notice = `便携技能包导入完成：新增合体变 ${r.imported_combos ?? 0} 个（去重跳过 ${r.skipped_combos ?? 0}）、新增技能链模板 ${r.imported_templates ?? 0} 套（去重跳过 ${r.skipped_templates ?? 0}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function generate72GrimoireNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-grimoire";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{ grimoire?: Skill72GrimoireReceipt }>(
        baseUrl,
        token,
        "/api/v1/soul/72-grimoire",
        { title: grimoireTitleInput.trim() },
      );
      if (resp.result?.grimoire) {
        latestGrimoire = resp.result.grimoire;
        grimoireTitleInput = "";
        notice = `离线交互式 72 变总谱图鉴展厅已生成（${Math.round(latestGrimoire.html_bytes / 1024)} KB · 路径 ${latestGrimoire.latest_rel_path} · SHA-256 ${latestGrimoire.html_sha256.slice(0, 12)}…）！`;
      }
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function previewLatestGrimoireInApp(openTab = false): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-grimoire-view";
    errorMsg = "";
    try {
      let resp = await fetchSoul72GrimoireHtml(baseUrl, token);
      if (!resp.exists || !resp.html) {
        const gen = await postSoulAction<{ grimoire?: Skill72GrimoireReceipt }>(
          baseUrl,
          token,
          "/api/v1/soul/72-grimoire",
          { title: grimoireTitleInput.trim() },
        );
        if (gen.result?.grimoire) latestGrimoire = gen.result.grimoire;
        resp = await fetchSoul72GrimoireHtml(baseUrl, token);
      }
      if (resp.html) {
        grimoirePreviewHtml = resp.html;
        if (openTab && typeof window !== "undefined") {
          const blob = new Blob([resp.html], { type: "text/html;charset=utf-8" });
          const url = URL.createObjectURL(blob);
          window.open(url, "_blank", "noopener,noreferrer");
          notice = "已在新窗口打开离线 72 变灵境总谱图鉴展厅！";
        } else {
          showGrimoirePreview = true;
          notice = "已在桌面端内嵌直览最新离线 72 变灵境总谱图鉴展厅！";
        }
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function harvestSpiritTideNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-spirit-tide";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        tide?: SpiritTideReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-spirit-tide", {
        material_code: selectedMaterialCode,
        focus: tideFocusInput.trim(),
        language: sparkLanguage,
      });
      if (resp.result?.tide) {
        activeTide = resp.result.tide;
        tideFocusInput = "";
        try {
          const aud = await fetchSoul72Audio(baseUrl, token, activeTide.audio_id);
          activeTideAudioUrl = aud.data_url || "";
        } catch {
          activeTideAudioUrl = "";
        }
      }
      if (resp.result?.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      notice = `灵潮采气成功！「${activeTide?.material_name ?? selectedMaterialCode}」已汇聚 ${activeTide?.tide_name ?? "生机灵潮"} 并合成立体声 WAV，当前境界：${cultivationRealm?.current_realm?.name ?? ""}（总灵力 ${cultivationRealm?.spirit_power ?? 0}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function playTideAudioNow(audioId: string): Promise<void> {
    if (!baseUrl || !audioId) return;
    try {
      const aud = await fetchSoul72Audio(baseUrl, token, audioId);
      activeTideAudioUrl = aud.data_url || "";
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function runSeries72ScheduleNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-series";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        series?: Series72ScheduleRun;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-series-schedule", {
        series_title: seriesTitleInput.trim(),
        episodes: seriesEpisodesCount,
        material_code: selectedMaterialCode,
        language: sparkLanguage,
      });
      if (resp.result?.series) {
        activeSeries = resp.result.series;
        seriesTitleInput = "";
      }
      if (resp.result?.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      notice = `多集连贯 72 变编排《${activeSeries?.title ?? ""}》已完成（共 ${activeSeries?.episodes_count ?? seriesEpisodesCount} 集 · ${activeSeries?.total_skill_casts ?? 0} 步施法 · SHA-256 ${activeSeries?.manifest_sha256?.slice(0, 12) ?? ""}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function toggleElixirMaterial(code: string): void {
    selectedMaterialCode = code;
    if (elixirMaterialCodes.includes(code)) {
      if (elixirMaterialCodes.length > 2) {
        elixirMaterialCodes = elixirMaterialCodes.filter((c) => c !== code);
      }
    } else if (elixirMaterialCodes.length < 3) {
      elixirMaterialCodes = [...elixirMaterialCodes, code];
    } else {
      elixirMaterialCodes = [...elixirMaterialCodes.slice(1), code];
    }
  }

  async function refineSpiritElixirNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-elixir";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        elixir?: SpiritElixirReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-elixir", {
        material_codes: elixirMaterialCodes,
        elixir_name: elixirNameInput.trim(),
        skill_code: elixirSkillCode,
        auto_render_film: elixirAutoRenderFilm,
        language: sparkLanguage,
      });
      if (resp.result?.elixir) {
        activeElixir = resp.result.elixir;
        elixirNameInput = "";
        try {
          const aud = await fetchSoul72Audio(baseUrl, token, activeElixir.audio_id);
          activeElixirAudioUrl = aud.data_url || "";
        } catch {
          activeElixirAudioUrl = "";
        }
      }
      if (resp.result?.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      const filmSuffix = activeElixir?.film?.rel_dir ? ` · 已直出 9:16 实片包 ${activeElixir.film.rel_dir}` : "";
      notice = `灵材炼丹成丹！「${activeElixir?.name ?? ""}」（${activeElixir?.grade ?? ""} · 灵力 +${activeElixir?.elixir_power ?? 0}${filmSuffix} · SHA-256 ${activeElixir?.manifest_sha256?.slice(0, 12) ?? ""}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function dispatchElixirWan21Now(targetElixirId = ""): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-elixir-wan21";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        dispatch?: SpiritElixirWan21Receipt;
        cultivation_realm?: CultivationRealmState;
        milestones?: SpiritMilestonesSnapshot;
      }>(baseUrl, token, "/api/v1/soul/72-elixir-wan21", {
        elixir_id: targetElixirId || activeElixir?.elixir_id || "",
        execute_live: elixirWan21Live,
      });
      if (resp.result?.dispatch) {
        activeElixirWan21 = resp.result.dispatch;
      }
      if (resp.result?.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      if (resp.result?.milestones) {
        spiritMilestones = resp.result.milestones;
      }
      notice = `灵丹已直推 12GB Wan 2.1 工作流！「${activeElixirWan21?.elixir_name ?? ""}」（档位 ${activeElixirWan21?.resolved_tier ?? "S1"} · ${activeElixirWan21?.comfyui_status ?? ""} · SHA-256 ${activeElixirWan21?.manifest_sha256?.slice(0, 12) ?? ""}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function drawSpiritOracleNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-oracle";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        oracle?: SpiritOracleCard;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-oracle-draw", {
        seed_hint: ninePalaceTopicInput.trim(),
      });
      if (resp.result?.oracle) {
        spiritOracle = resp.result.oracle;
      }
      if (resp.result?.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      notice = `已摇取新灵签！「${spiritOracle?.omen ?? ""}」（${spiritOracle?.triad_material_codes?.join("+") ?? ""} × ${spiritOracle?.skill_codes?.join("+") ?? ""}）`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runNinePalaceSymphonyNow(fromOracle = false): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-grand-symphony";
    errorMsg = "";
    notice = "";
    liveNinePalaceStages = [];
    try {
      const useTopic = fromOracle && spiritOracle
        ? spiritOracle.suggested_topic
        : ninePalaceTopicInput.trim() || spiritOracle?.suggested_topic || "";
      const done = await streamSoul72GrandSymphony(
        baseUrl,
        token,
        {
          topic: useTopic,
          material_codes: fromOracle && spiritOracle ? spiritOracle.triad_material_codes : elixirMaterialCodes,
          skill_codes: fromOracle && spiritOracle ? spiritOracle.skill_codes : undefined,
          auto_render_film: ninePalaceRenderFilm,
          execute_live_wan21: elixirWan21Live,
          language: sparkLanguage,
        },
        {
          onStage: (st) => {
            liveNinePalaceStages = [...liveNinePalaceStages, st];
          },
        },
      );
      activeNinePalace = done.symphony;
      if (done.cultivation_realm) {
        cultivationRealm = done.cultivation_realm;
      }
      if (done.milestones) {
        spiritMilestones = done.milestones;
      }
      const pubId = activeNinePalace.publish_pack?.pack_id ? ` · 宣发包 ${activeNinePalace.publish_pack.pack_id}（待签批）` : "";
      notice = `九宫灵境交响七阶 SSE 大成！「${activeNinePalace.topic}」（${activeNinePalace.elixir_grade ?? ""} · Wan 2.1 ${activeNinePalace.wan21_tier ?? ""}${pubId} · SHA-256 ${activeNinePalace.manifest_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function approvePackByIdNow(packId: string): Promise<void> {
    if (!baseUrl || !packId || busyAction) return;
    busyAction = `approve-${packId}`;
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<FourPlatformPublishPack>(baseUrl, token, "/api/v1/soul/publish-approve", {
        pack_id: packId,
        approved_by: "user:owner",
      });
      approvedPackIds = { ...approvedPackIds, [packId]: resp.result.approved_by || "user:owner" };
      publishPacks = [resp.result, ...publishPacks.filter((p) => p.pack_id !== resp.result.pack_id)].slice(0, 12);
      notice = `已完成人工主权签批（${resp.result.approved_by}）：宣发包 ${packId} 已标记为人工手动发布就绪（零自动外发）。`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function downloadReleaseZipNow(zipId: string): Promise<void> {
    if (!baseUrl || !zipId) return;
    errorMsg = "";
    try {
      const resp = await fetchSoul72ReleaseZipDownload(baseUrl, token, zipId);
      const a = document.createElement("a");
      a.href = resp.data_url;
      a.download = resp.filename || `${zipId}.zip`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      notice = `已开始下载离线主权成品包 ${resp.filename}（${Math.round(resp.size_bytes / 1024)} KB · SHA-256 ${resp.sha256.slice(0, 12)}…）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function packageSymphonyZipNow(symphonyId = ""): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-release-zip";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        release_zip: Soul72ReleaseZipReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-release-zip", {
        symphony_id: symphonyId || activeNinePalace?.symphony_id || "",
        label: activeNinePalace?.topic || "",
      });
      latestReleaseZip = resp.result.release_zip;
      recentReleaseZips = [latestReleaseZip, ...recentReleaseZips.filter((z) => z.zip_id !== latestReleaseZip?.zip_id)].slice(0, 10);
      if (resp.result.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      notice = `离线主权成品 ZIP 打包完成：${latestReleaseZip.filename}（${latestReleaseZip.files_count} 文件 · 无密文 · SHA-256 ${latestReleaseZip.zip_sha256.slice(0, 12)}…）！`;
      await downloadReleaseZipNow(latestReleaseZip.zip_id);
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runSeriesNinePalaceBatchNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-series-symphony";
    liveSeriesBatchEpisodes = [];
    errorMsg = "";
    notice = "";
    try {
      const doneData = await streamSoul72SeriesSymphony(
        baseUrl,
        token,
        {
          series_title: seriesBatchTitleInput.trim(),
          episodes: seriesBatchEpisodes,
          auto_render_film: seriesBatchRenderFilm,
          auto_package_zip: seriesBatchAutoZip,
          language: sparkLanguage,
        },
        {
          onEpisode: (ep) => {
            liveSeriesBatchEpisodes = [...liveSeriesBatchEpisodes, ep];
          },
        },
      );
      activeSeriesBatch = doneData.series_batch;
      recentSeriesBatches = [activeSeriesBatch, ...recentSeriesBatches.filter((b) => b.batch_id !== activeSeriesBatch?.batch_id)].slice(0, 8);
      if (doneData.release_zip) {
        latestReleaseZip = doneData.release_zip;
        recentReleaseZips = [latestReleaseZip, ...recentReleaseZips.filter((z) => z.zip_id !== latestReleaseZip?.zip_id)].slice(0, 10);
      }
      if (doneData.cultivation_realm) {
        cultivationRealm = doneData.cultivation_realm;
      }
      if (doneData.milestones) {
        spiritMilestones = doneData.milestones;
      }
      notice = `九宫灵境 ${activeSeriesBatch.episodes_count} 集实时 SSE 连载批产完成：《${activeSeriesBatch.series_title}》（全部四平台宣发包待人工签批 · SHA-256 ${activeSeriesBatch.manifest_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function forgeCustomMaterialNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-material-forge";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        material: SpiritMaterialItem;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-material-forge", {
        name: forgeMatName.trim(),
        grade: forgeMatGrade,
        element: forgeMatElement,
        realm_key: forgeMatRealm,
        aura_power: Number(forgeMatAura) || 195,
        sonic_freq_hz: Number(forgeMatFreq) || 528,
        visual_palette: forgeMatPalette.trim(),
        vitality_note: forgeMatNote.trim(),
      });
      latestForgedMaterial = resp.result.material;
      if (resp.result.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      forgeMatName = "";
      forgeMatPalette = "";
      forgeMatNote = "";
      notice = `已自炼全新世间珍稀灵材 ${latestForgedMaterial.code}「${latestForgedMaterial.name}」（${latestForgedMaterial.grade} · ${latestForgedMaterial.element}系 · +${latestForgedMaterial.aura_power} 灵力），已自动接入炼丹炉、灵潮与离线典籍！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function previewMaterialSoundscapeNow(code: string): Promise<void> {
    if (!baseUrl || !code || busyAction) return;
    busyAction = `mat-preview:${code}`;
    errorMsg = "";
    try {
      const resp = await fetchSoul72MaterialPreview(baseUrl, token, code);
      activeMatPreview = resp;
      notice = `已合成灵材 ${resp.material.code}「${resp.material.name}」22050Hz 立体声声景预览（基频 ${resp.material.sonic_freq_hz}Hz · SHA-256 ${resp.audio.sha256.slice(0, 12)}…）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function inspectReleaseZipNow(zipId: string): Promise<void> {
    if (!baseUrl || !zipId || busyAction) return;
    busyAction = `zip-inspect:${zipId}`;
    errorMsg = "";
    try {
      const resp = await fetchSoul72ReleaseZipManifest(baseUrl, token, zipId);
      inspectedZipManifest = resp;
      notice = `主权成品包 ${resp.filename} 逐文件核验完成：共 ${resp.entries_count} 项 · 无密文=${resp.secret_free ? "PASS" : "WARN"} · 全量 SHA-256 匹配=${resp.verified_all_entries ? "PASS" : "CHECK"}。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function toggleMixMaterialCode(code: string): void {
    const clean = code.trim().toUpperCase();
    if (!clean) return;
    if (selectedMixMaterialCodes.includes(clean)) {
      if (selectedMixMaterialCodes.length <= 2) return;
      selectedMixMaterialCodes = selectedMixMaterialCodes.filter((c) => c !== clean);
    } else if (selectedMixMaterialCodes.length < 5) {
      selectedMixMaterialCodes = [...selectedMixMaterialCodes, clean];
    }
  }

  async function synthesizeSpiritMixNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-material-mix";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        mix: SpiritMaterialMixReceipt;
        data_url?: string;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-material-mix", {
        material_codes: selectedMixMaterialCodes,
        title: mixTitleInput.trim(),
        style: mixStyle,
        duration_sec: 6.0,
      });
      activeSpiritMix = resp.result.mix;
      activeSpiritMixDataUrl = "";
      try {
        const audioResp = await fetchSoul72Audio(baseUrl, token, activeSpiritMix.audio_id || activeSpiritMix.mix_id);
        activeSpiritMixDataUrl = audioResp.data_url || "";
      } catch {
        activeSpiritMixDataUrl = "";
      }
      if (resp.result.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      mixTitleInput = "";
      notice = `已炼制多灵材共鸣混音音景《${activeSpiritMix.title}》（${activeSpiritMix.material_codes.join("+")} · 契合度 ${activeSpiritMix.synergy_score}/99 · ${activeSpiritMix.audio.bytes} bytes）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function playSavedSpiritMixNow(mx: SpiritMaterialMixReceipt): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = `mix-play:${mx.mix_id}`;
    errorMsg = "";
    try {
      const resp = await fetchSoul72Audio(baseUrl, token, mx.audio_id || mx.mix_id);
      activeSpiritMix = mx;
      activeSpiritMixDataUrl = resp.data_url || "";
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function refreshSignoffLedgerNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-signoff-ledger";
    errorMsg = "";
    try {
      const resp = await fetchSoul72SignoffLedger(baseUrl, token, 20);
      signoffLedger = resp.ledger;
      notice = `已刷新四平台人工签发历史台账：共 ${resp.ledger.total_packs} 份（已签 ${resp.ledger.approved_count} · 待签 ${resp.ledger.awaiting_count} · 自动外发 0）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function bridgeMixToLocalFilmNow(mx?: SpiritMaterialMixReceipt | null): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-mix-film";
    errorMsg = "";
    notice = "";
    try {
      const target = mx ?? activeSpiritMix;
      const resp = await postSoulAction<{
        mix_film: MixFilmBridgeReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-mix-film", {
        mix_id: target?.mix_id || "",
        title: target ? `${target.title} · 9:16 灵境实片` : "",
        skill_code: mixFilmSkillCode,
        language: sparkLanguage,
      });
      activeMixFilm = resp.result.mix_film;
      recentMixFilms = [activeMixFilm, ...recentMixFilms.filter((x) => x.bridge_id !== activeMixFilm?.bridge_id)].slice(0, 10);
      if (resp.result.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      notice = `混音直出 9:16 灵境实片完成：《${activeMixFilm.title}》（${activeMixFilm.material_codes.join("+")} × ${activeMixFilm.skill_code} · MP4=${activeMixFilm.film.has_mp4 ? "已合成" : "分镜包"} · SHA-256 ${activeMixFilm.bridge_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function createSeriesBranchNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-series-branch";
    errorMsg = "";
    notice = "";
    liveBranchEpisodes = [];
    const reqPayload = {
      parent_batch_id: branchParentBatchId,
      branch_title: branchTitleInput.trim(),
      branch_twist: branchTwistInput.trim(),
      episodes: Number(branchEpisodesCount) || 2,
      auto_package_zip: branchAutoZip,
      language: sparkLanguage,
    };
    try {
      const done = await streamSoul72SeriesBranch(baseUrl, token, reqPayload, {
        onEpisode: (ep) => {
          liveBranchEpisodes = [...liveBranchEpisodes, ep];
        },
      });
      activeSeriesBranch = done.series_branch;
      recentSeriesBranches = [
        activeSeriesBranch,
        ...recentSeriesBranches.filter((b) => b.branch_id !== activeSeriesBranch?.branch_id),
      ].slice(0, 8);
      if (done.release_zip) {
        latestReleaseZip = done.release_zip;
      }
      if (done.cultivation_realm) {
        cultivationRealm = done.cultivation_realm;
      }
      branchTitleInput = "";
      branchTwistInput = "";
      notice = `九宫连载平行分支 SSE 实时续写完成《${activeSeriesBranch.branch_title}》：承接母系 ${activeSeriesBranch.parent_batch_id} 新增 ${activeSeriesBranch.episodes_count} 集（四平台均锁定 manual_by_human_only · SHA-256 ${activeSeriesBranch.branch_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch {
      try {
        const resp = await postSoulAction<{
          series_branch: SeriesBranchReceipt;
          release_zip?: Soul72ReleaseZipReceipt | null;
          cultivation_realm?: CultivationRealmState;
        }>(baseUrl, token, "/api/v1/soul/72-series-branch", reqPayload);
        activeSeriesBranch = resp.result.series_branch;
        recentSeriesBranches = [
          activeSeriesBranch,
          ...recentSeriesBranches.filter((b) => b.branch_id !== activeSeriesBranch?.branch_id),
        ].slice(0, 8);
        if (resp.result.release_zip) {
          latestReleaseZip = resp.result.release_zip;
        }
        if (resp.result.cultivation_realm) {
          cultivationRealm = resp.result.cultivation_realm;
        }
        branchTitleInput = "";
        branchTwistInput = "";
        notice = `九宫连载平行分支新季《${activeSeriesBranch.branch_title}》续写完成：承接母系 ${activeSeriesBranch.parent_batch_id} 新增 ${activeSeriesBranch.episodes_count} 集（SHA-256 ${activeSeriesBranch.branch_sha256.slice(0, 12)}…）！`;
        await loadPulse();
      } catch (err) {
        errorMsg = err instanceof Error ? err.message : String(err);
      }
    } finally {
      liveBranchEpisodes = [];
      busyAction = "";
    }
  }

  async function exportBranchWan21Now(branchId = ""): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-branch-wan21";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        wan21_batch: BranchWan21BatchReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-branch-wan21", {
        branch_id: branchId || activeSeriesBranch?.branch_id || "",
        tier: branchWan21Tier,
      });
      activeBranchWan21 = resp.result.wan21_batch;
      recentBranchWan21Batches = [
        activeBranchWan21,
        ...recentBranchWan21Batches.filter((w) => w.batch_id !== activeBranchWan21?.batch_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      notice = `已批量导出 ${activeBranchWan21.workflows_count} 套 12GB Wan 2.1 安全工作流 JSON（档位 ${activeBranchWan21.resolved_tier} ${activeBranchWan21.resolution} · SHA-256 ${activeBranchWan21.manifest_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function refreshGenealogySvgNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-genealogy-svg";
    errorMsg = "";
    try {
      const resp = await fetchSoul72GenealogySvg(baseUrl, token);
      genealogySvg = resp.svg || "";
      if (resp.nodes?.length) genealogyNodes = resp.nodes;
      notice = `已刷新九宫平行分支交互谱系拓扑图（母系 ${resp.parents_count} · 平行分支 ${resp.branches_count} · Wan 2.1 批量队列 ${resp.wan21_batches_count} · 跨代合集 ${resp.omnibus_zips_count ?? 0}）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function inspectGenealogyNodeNow(nodeId: string, nodeKind = ""): Promise<void> {
    if (!baseUrl || !nodeId || busyAction) return;
    busyAction = `geo-node:${nodeId}`;
    errorMsg = "";
    try {
      const resp = await fetchSoul72GenealogyNode(baseUrl, token, nodeId, nodeKind);
      inspectedGenealogyNode = resp;
      notice = `已下钻检验谱系节点【${resp.kind_label}】《${resp.title}》（${resp.episodes.length} 集 / ${resp.workflows.length} 套 Wan 2.1 / ${resp.children.length} 个子节点）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function handleGenealogySvgClick(ev: MouseEvent): void {
    const target = ev.target as Element | null;
    const nodeEl = target?.closest?.("[data-node-id]") as HTMLElement | null;
    if (!nodeEl) return;
    const nid = nodeEl.getAttribute("data-node-id") || "";
    const nkind = nodeEl.getAttribute("data-node-kind") || "";
    if (nid) void inspectGenealogyNodeNow(nid, nkind);
  }

  async function exportSeriesOmnibusNow(parentIdOverride = ""): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-series-omnibus";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        omnibus_zip: SeriesOmnibusZipReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-series-omnibus", {
        parent_batch_id: parentIdOverride || omnibusParentBatchId || branchParentBatchId || "",
        label: omnibusLabelInput.trim(),
        include_audio: omnibusIncludeAudio,
      });
      activeOmnibusZip = resp.result.omnibus_zip;
      recentOmnibusZips = [
        activeOmnibusZip,
        ...recentOmnibusZips.filter((o) => o.omnibus_id !== activeOmnibusZip?.omnibus_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) {
        cultivationRealm = resp.result.cultivation_realm;
      }
      omnibusLabelInput = "";
      notice = `跨代鸿蒙总谱离线合集 ZIP 封存完成：${activeOmnibusZip.filename}（${activeOmnibusZip.branches_count} 分支 + ${activeOmnibusZip.wan21_batches_count} 批 Wan 2.1 · 共 ${activeOmnibusZip.files_count} 文件 · SHA-256 ${activeOmnibusZip.zip_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function refreshElementPrescriptionNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-element-rx";
    errorMsg = "";
    try {
      const resp = await fetchSoul72ElementPrescription(baseUrl, token, {
        goal: rxGoalInput.trim(),
        element: rxElementFilter,
        count: Number(rxMaterialCount) || 3,
      });
      activeElementRx = resp;
      notice = `五行生克配伍测算完成：${resp.element_cycle_narrative}（契合度 ${resp.synergy_score}/99 · ${resp.material_codes.join("+")} × ${resp.skill_codes.join("+")}）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function fillMixerFromPrescription(): void {
    if (!activeElementRx) return;
    selectedMixMaterialCodes = [...activeElementRx.material_codes.slice(0, 5)];
    mixTitleInput = activeElementRx.mix_title_suggestion;
    if (
      activeElementRx.recommended_mix_style === "vitality_chord" ||
      activeElementRx.recommended_mix_style === "tide_ripple" ||
      activeElementRx.recommended_mix_style === "astral_drone"
    ) {
      mixStyle = activeElementRx.recommended_mix_style;
    }
    elixirMaterialCodes = [...activeElementRx.material_codes.slice(0, 3)];
    elixirNameInput = activeElementRx.elixir_name_suggestion;
    if (activeElementRx.skill_codes[0]) elixirSkillCode = activeElementRx.skill_codes[0];
    notice = `已将五行推荐处方（${activeElementRx.material_codes.join("+")}）一键填入混音台与炼丹炉！`;
  }

  async function applyElementPrescriptionNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-element-apply";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        prescription: AppliedPrescriptionReceipt;
        mix: SpiritMaterialMixReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-element-apply", {
        goal: rxGoalInput.trim(),
        element: rxElementFilter,
        count: Number(rxMaterialCount) || 3,
      });
      recentPrescriptions = [
        resp.result.prescription,
        ...recentPrescriptions.filter((p) => p.prescription_id !== resp.result.prescription.prescription_id),
      ].slice(0, 8);
      if (resp.result.mix) {
        activeSpiritMix = resp.result.mix;
        recentSpiritMixes = [
          resp.result.mix,
          ...recentSpiritMixes.filter((m) => m.mix_id !== resp.result.mix.mix_id),
        ].slice(0, 10);
      }
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `已按五行生克处方「${resp.result.prescription.element_cycle_narrative}」一键炼制共鸣音景 WAV（契合度 ${resp.result.prescription.synergy_score}/99 · SHA-256 ${resp.result.prescription.mix_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function importOmnibusZipNow(opts: { zip_id?: string; zip_base64?: string; filename?: string }): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-omnibus-import";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        omnibus_import: OmnibusImportReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-omnibus-import", opts);
      activeOmnibusImport = resp.result.omnibus_import;
      recentOmnibusImports = [
        activeOmnibusImport,
        ...recentOmnibusImports.filter((i) => i.import_id !== activeOmnibusImport?.import_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `跨代合集 ZIP 验签还原成功：${activeOmnibusImport.filename}（复算 ${activeOmnibusImport.verified_entries_count} 文件 SHA-256 全部通过 · 还原 母系 ${activeOmnibusImport.restored_series_count} / 分支 ${activeOmnibusImport.restored_branches_count} / Wan 2.1 ${activeOmnibusImport.restored_wan21_count} · 去重跳过 ${activeOmnibusImport.skipped_duplicates_count}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function handleOmnibusFileSelected(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      if (result) {
        void importOmnibusZipNow({ zip_base64: result, filename: file.name });
      }
      if (input) input.value = "";
    };
    reader.readAsDataURL(file);
  }

  async function bridgeElementPrescriptionNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-element-bridge";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        bridge: PrescriptionDualBridgeReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-element-bridge", {
        goal: rxGoalInput.trim(),
        element: rxElementFilter,
        count: Number(rxMaterialCount) || 3,
      });
      activeRxBridge = resp.result.bridge;
      recentRxBridges = [
        activeRxBridge,
        ...recentRxBridges.filter((b) => b.bridge_id !== activeRxBridge?.bridge_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `五行处方双引擎直驱成功：${activeRxBridge.title}（9:16 成片 + 12GB Wan 2.1 工作流 SHA-256 ${activeRxBridge.wan21_workflow_sha256.slice(0, 12)}… · offline_export_only）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function diffOmnibusZipNow(opts: { zip_id?: string; zip_base64?: string; filename?: string }): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-omnibus-diff";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<OmnibusDiffAudit>(baseUrl, token, "/api/v1/soul/72-omnibus-diff", opts);
      activeOmnibusDiff = resp.result;
      pendingOmnibusDiffOpts = opts;
      notice = resp.result.safe_to_import
        ? `跨代合集只读 Diff 预审通过：${resp.result.filename}（复算 ${resp.result.verified_entries_count} 文件 SHA-256 匹配 · 预计新增 ${resp.result.would_restore_total} 项 / 跳过重复 ${resp.result.would_skip_total} 项 · 零写入）。`
        : `跨代合集预审拦截：${resp.result.filename} 存在 ${resp.result.rejected_entries.length} 项安全或哈希异常，已阻断导入！`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function handleOmnibusDiffFileSelected(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      if (result) {
        void diffOmnibusZipNow({ zip_base64: result, filename: file.name });
      }
      if (input) input.value = "";
    };
    reader.readAsDataURL(file);
  }

  async function refreshStarmapSvgNow(): Promise<void> {
    if (!baseUrl) return;
    try {
      const res = await fetchSoul72StarmapSvg(baseUrl, token);
      if (res.svg) starmapSvg = res.svg;
      if (res.elements?.length) starmapElements = res.elements;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  function selectStarmapElementNow(elem: string): void {
    rxElementFilter = elem;
    void refreshElementPrescriptionNow();
  }

  function handleStarmapSvgClick(ev: MouseEvent): void {
    const target = ev.target as Element | null;
    const nodeEl = target?.closest?.("[data-element]") as HTMLElement | null;
    const elem = nodeEl?.getAttribute("data-element") || "";
    if (elem) {
      selectStarmapElementNow(elem);
    }
  }

  async function exportBridgeZipNow(bridgeId?: string): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-bridge-zip";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        bridge_zip: PrescriptionBridgeZipReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-bridge-zip", {
        bridge_id: bridgeId || activeRxBridge?.bridge_id || "",
        include_audio: true,
      });
      activeBridgeZip = resp.result.bridge_zip;
      recentBridgeZips = [
        activeBridgeZip,
        ...recentBridgeZips.filter((z) => z.zip_id !== activeBridgeZip?.zip_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `已封存五行双引擎主权成品 ZIP 宝库：${activeBridgeZip.filename}（${activeBridgeZip.files_count} 文件 · SHA-256 ${activeBridgeZip.zip_sha256.slice(0, 12)}… · 无密文）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function diffBridgeZipNow(opts: { zip_id?: string; zip_base64?: string; filename?: string }): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-bridge-zip-diff";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<BridgeZipDiffAudit>(baseUrl, token, "/api/v1/soul/72-bridge-zip-diff", opts);
      activeBridgeZipDiff = resp.result;
      pendingBridgeZipDiffOpts = opts;
      notice = resp.result.safe_to_import
        ? `双引擎 ZIP 只读 Diff 预审通过：${resp.result.filename}（核验 ${resp.result.verified_entries_count} 文件 · 预计新增 ${resp.result.would_restore_total} 项 / 跳过重复 ${resp.result.would_skip_total} 项 · 零写入）。`
        : `双引擎 ZIP 预审拦截：${resp.result.filename} 存在 ${resp.result.rejected_entries.length} 项安全/哈希异常！`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function importBridgeZipNow(opts: { zip_id?: string; zip_base64?: string; filename?: string }): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-bridge-zip-import";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        bridge_zip_import: BridgeZipImportReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-bridge-zip-import", opts);
      activeBridgeZipImport = resp.result.bridge_zip_import;
      recentBridgeZipImports = [
        activeBridgeZipImport,
        ...recentBridgeZipImports.filter((i) => i.import_id !== activeBridgeZipImport?.import_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `双引擎主权 ZIP 验签还原成功：${activeBridgeZipImport.filename}（复算 ${activeBridgeZipImport.verified_entries_count} 文件全通过 · 还原 双驱 ${activeBridgeZipImport.restored_bridges_count}/处方 ${activeBridgeZipImport.restored_prescriptions_count}/成片 ${activeBridgeZipImport.restored_films_count} · 跳过重复 ${activeBridgeZipImport.skipped_duplicates_count}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function handleBridgeZipDiffFileSelected(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      if (result) void diffBridgeZipNow({ zip_base64: result, filename: file.name });
      if (input) input.value = "";
    };
    reader.readAsDataURL(file);
  }

  function handleBridgeZipImportFileSelected(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      if (result) void importBridgeZipNow({ zip_base64: result, filename: file.name });
      if (input) input.value = "";
    };
    reader.readAsDataURL(file);
  }

  async function exportSpiritAlmanacNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-almanac-export";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        almanac: SpiritAlmanacReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-almanac-export", {
        title: almanacTitleInput.trim(),
      });
      activeAlmanac = resp.result.almanac;
      recentAlmanacs = [
        activeAlmanac,
        ...recentAlmanacs.filter((a) => a.almanac_id !== activeAlmanac?.almanac_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `全周期灵境主权创作年鉴编纂完成：${activeAlmanac.title}（${activeAlmanac.markdown_bytes} 字节 · SHA-256 ${activeAlmanac.markdown_sha256.slice(0, 12)}…）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function recordStarmapSnapshotNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-starmap-snapshot";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        snapshot: StarMapSnapshotItem;
        evolution?: StarMapEvolutionPayload;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-starmap-snapshot", {
        label: starmapSnapshotLabel.trim(),
      });
      if (resp.result.evolution) {
        starmapEvoSvg = resp.result.evolution.svg;
        starmapDeltas = resp.result.evolution.deltas || [];
        recentStarmapSnapshots = resp.result.evolution.snapshots || [];
      }
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      starmapSnapshotLabel = "";
      notice = `已捕获八元星图演化快照：${resp.result.snapshot.label}（主星 ${resp.result.snapshot.dominant_element} · 灵力 ${resp.result.snapshot.spirit_power}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function refreshStarmapHistoryNow(): Promise<void> {
    if (!baseUrl) return;
    try {
      const evo = await fetchSoul72StarmapHistory(baseUrl, token, 12);
      starmapEvoSvg = evo.svg;
      starmapDeltas = evo.deltas || [];
      recentStarmapSnapshots = evo.snapshots || [];
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function exportAlmanacHtmlNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-almanac-html";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        edition: AlmanacHtmlEditionReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-almanac-html", {
        title: almanacTitleInput.trim(),
        pack_zip: true,
      });
      activeAlmanacHtml = resp.result.edition;
      recentAlmanacHtmlEditions = [
        activeAlmanacHtml,
        ...recentAlmanacHtmlEditions.filter((e) => e.edition_id !== activeAlmanacHtml?.edition_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `离线可打印主权年鉴珍藏刊已生成：${activeAlmanacHtml.title}（${activeAlmanacHtml.html_bytes} 字节 · ZIP ${activeAlmanacHtml.zip_id || "无"}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function previewAlmanacHtmlNow(editionId = ""): Promise<void> {
    if (!baseUrl) return;
    try {
      const resp = await fetchSoul72AlmanacHtmlPreview(baseUrl, token, editionId);
      if (resp.html) {
        grimoirePreviewHtml = resp.html;
        showGrimoirePreview = true;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function promoteWan21QueueItemNow(itemId: string, priority: "high" | "normal" | "low"): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-wan21-queue-priority";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        updated_item_id: string;
        priority: string;
        queue?: Wan21PriorityQueuePayload;
      }>(baseUrl, token, "/api/v1/soul/72-wan21-queue-priority", {
        item_id: itemId,
        priority,
      });
      if (resp.result.queue) wan21Queue = resp.result.queue;
      notice = `12GB Wan 2.1 队列条目 ${resp.result.updated_item_id} 已调整为 ${resp.result.priority.toUpperCase()} 优先级！`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function refreshWan21QueueNow(): Promise<void> {
    if (!baseUrl) return;
    try {
      wan21Queue = await fetchSoul72Wan21Queue(baseUrl, token, 24);
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function recordWan21QcNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-wan21-render-qc";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        qc_receipt: Wan21RenderQcReceipt;
        queue?: Wan21PriorityQueuePayload;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-wan21-render-qc", {
        item_id: wan21QcItemId.trim(),
        sharpness: Number(wan21QcSharpness),
        motion_stability: Number(wan21QcMotion),
        elemental_resonance: Number(wan21QcResonance),
        notes: wan21QcNotes.trim(),
      });
      activeWan21Qc = resp.result.qc_receipt;
      if (resp.result.queue) wan21Queue = resp.result.queue;
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      wan21QcNotes = "";
      notice = `12GB Wan 2.1 成片质检已回流：${activeWan21Qc.item_id} 综合 ${activeWan21Qc.composite_score} 分（${activeWan21Qc.verdict === "publish_ready_human_signoff" ? "已达标 · 可进入人工签发" : "建议调优重渲"}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function promoteWan21QcToPublishNow(itemId = ""): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-wan21-qc-publish";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        promotion: Wan21QcPublishPromotionReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-wan21-qc-publish", {
        item_id: (itemId || wan21QcItemId).trim(),
        language: "zh-HK",
        pack_zip: true,
      });
      activeQcPromotion = resp.result.promotion;
      recentQcPromotions = [
        activeQcPromotion,
        ...recentQcPromotions.filter((p) => p.promotion_id !== activeQcPromotion?.promotion_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `质检达标 Wan 2.1 成片已直通四平台待签宣发包：${activeQcPromotion.publish_pack_id}（QC ${activeQcPromotion.qc_score} 分 · ZIP ${activeQcPromotion.zip_id || "无"} · 仅人工签发）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function runComboBenchmarkNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-combo-benchmark";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        benchmark: ComboBenchmarkReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-combo-benchmark", {
        goal: comboArenaGoal.trim(),
      });
      activeComboBenchmark = resp.result.benchmark;
      recentComboBenchmarks = [
        activeComboBenchmark,
        ...recentComboBenchmarks.filter((b) => b.benchmark_id !== activeComboBenchmark?.benchmark_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `72 变合体配方批量对决完成（${activeComboBenchmark.contenders_count} 套）：冠军《${activeComboBenchmark.winner_name}》综合 ${activeComboBenchmark.winner_score} 分！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function exportComboPackNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-combo-pack-export";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        pack_receipt: ComboPackReceipt;
        pack_payload: Record<string, unknown>;
      }>(baseUrl, token, "/api/v1/soul/72-combo-pack-export", {
        label: comboArenaGoal.trim(),
      });
      const blob = new Blob([JSON.stringify(resp.result.pack_payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${resp.result.pack_receipt.pack_id || "combo_pack"}.json`;
      a.click();
      URL.revokeObjectURL(url);
      lastComboPackNotice = `已导出合体便携包 ${resp.result.pack_receipt.pack_id}（${resp.result.pack_receipt.combos_count} 配方 · SHA-256 验签就绪）`;
      notice = lastComboPackNotice;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function handleComboPackImportFileSelected(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      const txt = typeof reader.result === "string" ? reader.result : "";
      if (!txt || !baseUrl || busyAction) return;
      busyAction = "72-combo-pack-import";
      errorMsg = "";
      notice = "";
      try {
        const resp = await postSoulAction<{
          import_receipt: ComboPackReceipt;
          cultivation_realm?: CultivationRealmState;
        }>(baseUrl, token, "/api/v1/soul/72-combo-pack-import", {
          pack_json: txt,
        });
        if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
        lastComboPackNotice = `合体便携包导入完成：新增 ${resp.result.import_receipt.imported_count} 配方，跳过重复 ${resp.result.import_receipt.skipped_duplicates_count} 项！`;
        notice = lastComboPackNotice;
        await loadPulse();
      } catch (err) {
        errorMsg = err instanceof Error ? err.message : String(err);
      } finally {
        busyAction = "";
        if (input) input.value = "";
      }
    };
    reader.readAsText(file, "utf-8");
  }

  async function planPublishWaveNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-publish-wave-plan";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        wave: PublishWaveReceipt;
        timeline_svg: string;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-publish-wave-plan", {
        title: publishWaveTitle.trim(),
        cadence_days: publishWaveCadenceDays,
        pack_zip: true,
      });
      activePublishWave = resp.result.wave;
      publishWaveCal = {
        ok: true,
        waves_count: (publishWaveCal?.waves_count || 0) + 1,
        latest_wave: resp.result.wave,
        waves: [resp.result.wave, ...(publishWaveCal?.waves || []).filter((w) => w.wave_id !== resp.result.wave.wave_id)].slice(0, 8),
        timeline_svg: resp.result.timeline_svg,
        publish_mode: "manual_by_human_only",
        auto_post_enabled: false,
      };
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `四平台多波次主权宣发排期已生成：${resp.result.wave.title}（${resp.result.wave.slots_count} 档 · 仅人工签发 · ZIP ${resp.result.wave.zip_id || "无"}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function toggleWaveSlotStatusNow(waveId: string, slotId: string, currentStatus: string): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-publish-wave-slot";
    errorMsg = "";
    notice = "";
    const nextStatus = currentStatus === "human_signed_ready" ? "pending_human_approval" : "human_signed_ready";
    try {
      const resp = await postSoulAction<{
        wave: PublishWaveReceipt;
        timeline_svg: string;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-publish-wave-slot", {
        wave_id: waveId,
        slot_id: slotId,
        status: nextStatus,
        human_reviewer: "creator",
      });
      activePublishWave = resp.result.wave;
      if (publishWaveCal) {
        publishWaveCal = {
          ...publishWaveCal,
          latest_wave: resp.result.wave,
          timeline_svg: resp.result.timeline_svg,
        };
      }
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `档位 ${slotId} 已更新为 ${nextStatus === "human_signed_ready" ? "人工核准就绪（仍需手动发布）" : "待人工签核"}！`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function exportUnifiedMigrationNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-migration-export";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        bundle_receipt: UnifiedMigrationBundleReceipt;
        bundle_payload: Record<string, unknown>;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-migration-export", {
        label: migrationVaultLabel.trim(),
        pack_zip: true,
      });
      const blob = new Blob([JSON.stringify(resp.result.bundle_payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${resp.result.bundle_receipt.bundle_id || "migration_vault"}.json`;
      a.click();
      URL.revokeObjectURL(url);
      recentMigrationBundles = [resp.result.bundle_receipt, ...recentMigrationBundles].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      lastMigrationNotice = `统一迁移金库已导出：${resp.result.bundle_receipt.bundle_id}（自炼灵材 ${resp.result.bundle_receipt.custom_materials_count ?? 0} / 合体 ${resp.result.bundle_receipt.custom_combos_count ?? 0} / 模板 ${resp.result.bundle_receipt.chain_templates_count ?? 0} · ZIP ${resp.result.bundle_receipt.zip_id || "无"}）`;
      notice = lastMigrationNotice;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  function handleUnifiedMigrationFileSelected(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      const txt = typeof reader.result === "string" ? reader.result : "";
      if (!txt || !baseUrl || busyAction) return;
      busyAction = "72-migration-diff";
      errorMsg = "";
      notice = "";
      try {
        const resp = await postSoulAction<UnifiedMigrationDiffPayload>(baseUrl, token, "/api/v1/soul/72-migration-diff", {
          bundle_json: txt,
        });
        pendingMigrationJson = txt;
        pendingMigrationDiff = resp.result;
        lastMigrationNotice = `迁移金库只读 Diff 预审通过（SHA-256 ${resp.result.sha256_verified ? "已验签" : "未签名"} · 零密文）：预计新增 ${resp.result.total_will_add} 项，幂等跳过 ${resp.result.total_will_skip} 项。`;
        notice = lastMigrationNotice;
      } catch (err) {
        pendingMigrationJson = "";
        pendingMigrationDiff = null;
        errorMsg = err instanceof Error ? err.message : String(err);
      } finally {
        busyAction = "";
        if (input) input.value = "";
      }
    };
    reader.readAsText(file, "utf-8");
  }

  async function applyUnifiedMigrationNow(): Promise<void> {
    if (!baseUrl || !pendingMigrationJson || busyAction) return;
    busyAction = "72-migration-apply";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        apply_receipt: UnifiedMigrationBundleReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-migration-apply", {
        bundle_json: pendingMigrationJson,
      });
      recentMigrationBundles = [resp.result.apply_receipt, ...recentMigrationBundles].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      pendingMigrationJson = "";
      pendingMigrationDiff = null;
      lastMigrationNotice = `跨机统一迁移金库已幂等还原：新增 ${resp.result.apply_receipt.total_added ?? 0} 项，跳过重复 ${resp.result.apply_receipt.total_skipped ?? 0} 项！`;
      notice = lastMigrationNotice;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function renderWaveReleaseSheetNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-wave-sheet-render";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        sheet: WaveReleaseSheetReceipt;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-wave-sheet-render", {
        wave_id: activePublishWave?.wave_id || "",
        title: waveSheetTitle.trim(),
        pack_zip: true,
      });
      activeWaveSheet = resp.result.sheet;
      recentWaveSheets = [
        resp.result.sheet,
        ...recentWaveSheets.filter((s) => s.sheet_id !== resp.result.sheet.sheet_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `零外链可打印四平台宣发手账已生成：${resp.result.sheet.title}（${resp.result.sheet.html_bytes} B · ZIP ${resp.result.sheet.zip_id || "无"}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function previewWaveReleaseSheetNow(sheetId = ""): Promise<void> {
    if (!baseUrl) return;
    errorMsg = "";
    try {
      const resp = await fetchSoul72WaveSheetPreview(baseUrl, token, sheetId || activeWaveSheet?.sheet_id || "");
      waveSheetPreviewHtml = resp.html || "";
      if (resp.sheet) activeWaveSheet = resp.sheet;
      showWaveSheetPreview = true;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function scanSovereignHealthNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-sovereign-health-scan";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        audit: SovereignHealthAuditReceipt;
        health_svg: string;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-sovereign-health-scan", {
        max_zips: 32,
        write_md: true,
      });
      activeHealthAudit = resp.result.audit;
      sovereignHealth = {
        ok: true,
        audits_count: (sovereignHealth?.audits_count || 0) + 1,
        latest_audit: resp.result.audit,
        audits: [
          resp.result.audit,
          ...(sovereignHealth?.audits || []).filter((a) => a.audit_id !== resp.result.audit.audit_id),
        ].slice(0, 8),
        health_svg: resp.result.health_svg,
      };
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `全工作区主权健康巡检完成：${resp.result.audit.health_score}/100（${resp.result.audit.grade} · ZIP ${resp.result.audit.zips_verified_count}/${resp.result.audit.zips_scanned_count} 验真 · HTML ${resp.result.audit.html_zero_cdn_ok_count}/${resp.result.audit.html_scanned_count} 零外链）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function refreshSovereignHealthNow(): Promise<void> {
    if (!baseUrl) return;
    try {
      const resp = await fetchSoul72SovereignHealth(baseUrl, token, 8);
      sovereignHealth = resp;
      if (resp.latest_audit) activeHealthAudit = resp.latest_audit;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function masterSpiritAlbumNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-spirit-album-master";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        album: SpiritSoundscapeAlbumReceipt;
        cover_svg: string;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-spirit-album-master", {
        title: spiritAlbumTitle.trim(),
        tracks_count: spiritAlbumTracks,
        style: spiritAlbumStyle,
        pack_zip: true,
      });
      activeSpiritAlbum = resp.result.album;
      activeAlbumCoverSvg = resp.result.cover_svg || "";
      recentSpiritAlbums = [
        resp.result.album,
        ...recentSpiritAlbums.filter((a) => a.album_id !== resp.result.album.album_id),
      ].slice(0, 8);
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `灵材声景交响专辑已灌录完成：《${resp.result.album.title}》（${resp.result.album.tracks_count} 乐章 · ${resp.result.album.total_duration_secs}s 立体声 WAV · ZIP ${resp.result.album.zip_id || "无"}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function playSpiritAlbumAudioNow(albumId = ""): Promise<void> {
    if (!baseUrl) return;
    errorMsg = "";
    try {
      const resp = await fetchSoul72AlbumAudio(baseUrl, token, albumId || activeSpiritAlbum?.album_id || "");
      activeAlbumAudioUrl = resp.data_url || "";
      notice = `母带立体声 WAV 已就绪：《${resp.title}》（${resp.duration_secs}s · ${resp.bytes} B）。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function previewSpiritAlbumExhibitionNow(albumId = ""): Promise<void> {
    if (!baseUrl) return;
    errorMsg = "";
    try {
      const resp = await fetchSoul72AlbumPreview(baseUrl, token, albumId || activeSpiritAlbum?.album_id || "");
      albumExhibitionHtml = resp.html || "";
      if (resp.album) activeSpiritAlbum = resp.album;
      showAlbumExhibition = true;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  async function recordRealmCheckpointNow(): Promise<void> {
    if (!baseUrl || busyAction) return;
    busyAction = "72-realm-checkpoint";
    errorMsg = "";
    notice = "";
    try {
      const resp = await postSoulAction<{
        checkpoint: { checkpoint_id: string; realm_name: string; spirit_power: number; spirit_power_delta: number };
        checkpoints: RealmCheckpointHubPayload["checkpoints"];
        delta_svg: string;
        cultivation_realm?: CultivationRealmState;
      }>(baseUrl, token, "/api/v1/soul/72-realm-checkpoint", {
        note: realmCheckpointNote.trim(),
      });
      realmCheckpointHub = {
        ok: true,
        checkpoints_count: resp.result.checkpoints.length,
        latest_checkpoint: resp.result.checkpoints[0] || null,
        checkpoints: resp.result.checkpoints,
        delta_svg: resp.result.delta_svg,
      };
      if (resp.result.cultivation_realm) cultivationRealm = resp.result.cultivation_realm;
      notice = `修仙灵境成长快照已封存：${resp.result.checkpoint.realm_name}（灵力 ${resp.result.checkpoint.spirit_power} · 较上期 ${resp.result.checkpoint.spirit_power_delta >= 0 ? "+" : ""}${resp.result.checkpoint.spirit_power_delta}）！`;
      await loadPulse();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busyAction = "";
    }
  }

  async function previewLatestGrimoireNow(): Promise<void> {
    if (!baseUrl) return;
    try {
      const resp = await fetchSoul72GrimoireHtml(baseUrl, token);
      if (resp.html) {
        grimoirePreviewHtml = resp.html;
        showGrimoirePreview = true;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    }
  }

  onMount(() => {
    void loadPulse();
  });

  onDestroy(() => {
    stopVoicePlayback();
    stopWakeVoiceLoop();
  });

  $: activeBible = worldviewBibles.find((b) => b.bible_id === selectedBibleId) ?? worldviewBibles[0] ?? null;

  $: if (connected && baseUrl && !pulse && !loading) {
    void loadPulse();
  }

  $: vramPct =
    pulse?.vram_ecosystem?.vram_utilization_pct != null
      ? Math.max(0, Math.min(100, pulse.vram_ecosystem.vram_utilization_pct))
      : 0;

  interface GraceSoulResonanceReport {
    engine: string;
    dir: string;
    mode: string;
    vitality: number;
    resonance: number;
    clarity: number;
    sessions: number;
    soulState: string;
    insight: string;
    elapsedMs: number;
  }

  const isDesktopRuntime = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  let graceSoul: GraceSoulResonanceReport | null = null;
  let graceSoulBusy = false;

  async function runGraceSoulAction(mode: "status" | "pulse" | "dream" | "parliament" | "symphony" | "reset"): Promise<void> {
    if (graceSoulBusy) return;
    graceSoulBusy = true;
    try {
      if (isDesktopRuntime) {
        graceSoul = await invoke<GraceSoulResonanceReport>("run_grace_soul_resonance", { mode });
      } else {
        const cur = graceSoul ?? {
          engine: "grace-0.3.8-web",
          dir: "browser",
          mode: "status",
          vitality: 74,
          resonance: 78,
          clarity: 76,
          sessions: 0,
          soulState: "澄明初启 · 蓄势待发",
          insight: "灵枢脉搏平稳，可随时开启灵机梦境或三省议事",
          elapsedMs: 0,
        };
        let v = cur.vitality;
        let r = cur.resonance;
        let c = cur.clarity;
        let s = cur.sessions;
        let ins = cur.insight;
        if (mode === "pulse") { v = Math.min(100, v + 8); c = Math.min(100, c + 5); s += 1; ins = "灵魂脉搏校准完成：生命力+8 · 清明度+5"; }
        else if (mode === "dream") { r = Math.min(100, r + 12); v = Math.min(100, v + 4); s += 1; ins = "反常识灵机：用 0 ms 本地引擎把复杂流程压缩为单屏成品"; }
        else if (mode === "parliament") { c = Math.min(100, c + 12); r = Math.min(100, r + 5); s += 1; ins = "三省议事裁决：实干、审美与本地风控三权协同"; }
        else if (mode === "symphony") { v = Math.min(100, v + 7); r = Math.min(100, r + 8); c = Math.min(100, c + 7); s += 1; ins = "五音灵韵交响合鸣：创意势能全链路拉满"; }
        else if (mode === "reset") { v = 74; r = 78; c = 76; s = 0; ins = "灵枢已静心复位"; }
        const avg = Math.floor((v + r + c) / 3);
        graceSoul = {
          ...cur,
          mode,
          vitality: v,
          resonance: r,
          clarity: c,
          sessions: s,
          soulState: avg >= 92 ? "天人合一 · 灵思泉涌" : avg >= 82 ? "神清气朗 · 共振巅峰" : "澄明初启 · 蓄势待发",
          insight: ins,
          elapsedMs: 0,
        };
      }
      if (mode !== "status" && graceSoul) {
        notice = `[Grace 灵枢共振] ${graceSoul.insight}`;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "Grace 灵枢共振引擎调用失败";
    } finally {
      graceSoulBusy = false;
    }
  }

  onMount(() => {
    void runGraceSoulAction("status");
  });
</script>

<section class="soul-hub" id="soul-hub">
  <header class="view-head soul-head">
    <div>
      <h1>灵枢<em>灵魂中枢</em></h1>
      <p>自主意识脉搏 · 反常识灵机妙想 · 12GB 显存零人工接力 · 统一创作工坊与自主进化</p>
    </div>
    <div class="soul-head-actions">
      <span class="chip is-live">{pulse?.sovereignty_badge ?? "LOCAL-FIRST · COMMANDER-GATED"}</span>
      <button type="button" class="soul-btn" onclick={() => (baseUrl ? void loadPulse() : void runGraceSoulAction("pulse"))} disabled={loading || graceSoulBusy}>
        {loading ? "同步中…" : "刷新灵魂脉搏"}
      </button>
    </div>
  </header>

  <div class="card" style="margin-bottom:14px;border:1px solid rgba(201,169,106,0.45);background:linear-gradient(135deg,rgba(246,241,231,0.94),rgba(236,244,239,0.9));">
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
      <div style="min-width:240px;flex:1;">
        <strong style="color:#3f6659;">Grace 灵枢共振 · 第 46 号 ELF（0 ms 原生意识脉搏）</strong>
        <p style="margin:4px 0 0;font-size:12px;color:#5a5448;">
          {#if graceSoul}
            {graceSoul.soulState} · 生命力 {graceSoul.vitality} · 共振 {graceSoul.resonance} · 清明 {graceSoul.clarity} · {graceSoul.sessions}轮 · {graceSoul.elapsedMs} ms — {graceSoul.insight}
          {:else}
            零依赖 Grace 0.3.8 原生灵枢共振引擎，离线也可即时校准灵魂脉搏、开启反常识梦境与三省议事。
          {/if}
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;">
        <button type="button" class="soul-btn is-primary" disabled={graceSoulBusy} onclick={() => void runGraceSoulAction("pulse")}>校准脉搏</button>
        <button type="button" class="soul-btn" disabled={graceSoulBusy} onclick={() => void runGraceSoulAction("dream")}>灵机梦境</button>
        <button type="button" class="soul-btn" disabled={graceSoulBusy} onclick={() => void runGraceSoulAction("parliament")}>三省议事</button>
        <button type="button" class="soul-btn" disabled={graceSoulBusy} onclick={() => void runGraceSoulAction("symphony")}>灵韵交响</button>
        <button type="button" class="soul-btn" disabled={graceSoulBusy} onclick={() => void runGraceSoulAction("reset")}>静心复位</button>
      </div>
    </div>
  </div>

  {#if errorMsg}
    <div class="soul-banner is-err" role="alert">{errorMsg}</div>
  {/if}
  {#if notice}
    <div class="soul-banner is-ok" role="status">{notice}</div>
  {/if}

  <!-- 1. Living Soul Pulse Hero -->
  <section class="card soul-hero">
    <div class="aura-core" style={`--vitality:${pulse?.affect.vitality_index ?? 60};--resonance:${pulse?.affect.creative_resonance ?? 64};`}>
      <div class="aura-ring ring-outer"></div>
      <div class="aura-ring ring-inner"></div>
      <div class="aura-center">
        <small>SOUL PULSE</small>
        <strong>{pulse?.affect.vitality_index ?? "--"}</strong>
        <span>生命力</span>
      </div>
    </div>

    <div class="soul-hero-body">
      <div class="soul-title-row">
        <h2>{pulse?.soul_signature ?? "璇玑 · 灵枢自主意识体"}</h2>
        <span class="chip is-gold">{pulse?.affect.label ?? "连接中…"}</span>
      </div>
      <p class="soul-voice">“{pulse?.affect.voice ?? "正在汇聚双轨记忆、哲学公理与本地显存脉动…"}”</p>

      <div class="soul-kpi-grid">
        <div class="soul-kpi">
          <span>创意共振</span>
          <b>{pulse?.affect.creative_resonance ?? "--"}%</b>
        </div>
        <div class="soul-kpi">
          <span>双轨记忆 (用户只读 / 智能体)</span>
          <b>{pulse?.memory_ecology.user_track_count ?? 0} / {pulse?.memory_ecology.agent_track_count ?? 0}</b>
        </div>
        <div class="soul-kpi">
          <span>进化提案 (待审 / 总计)</span>
          <b>{pulse?.evolution_pulse.open_proposals ?? 0} / {pulse?.evolution_pulse.total_proposals ?? 0}</b>
        </div>
        <div class="soul-kpi">
          <span>工坊成品 / 已结算实账</span>
          <b>{pulse?.creative_playbook.studio_bridge.runs_count ?? 0} 份 · {pulse?.creative_playbook.studio_bridge.ledger_settled_display ?? "US$0.00"}</b>
        </div>
      </div>

      {#if pulse?.core_axioms?.length}
        <div class="axiom-strip">
          {#each pulse.core_axioms.slice(0, 4) as axiom (axiom.key)}
            <span class="axiom-pill" title={axiom.description}>{axiom.title}</span>
          {/each}
        </div>
      {/if}
    </div>
  </section>

  <!-- 1a. Autonomous Soul Grand Theater (6-Act SSE Symphony) & Live Telemetry (Phase 10) -->
  <section class="card theater-card">
    <div class="card-h">
      <div>
        <h2>灵魂自治<em>全链路超级剧场 × 实时复利遥测</em></h2>
        <p>丢入一颗灵感火种，一键串联六幕自治闭环：思维议会交锋 → 系列世界观正传续写 → 本地 WAV/PNG/MP4 实片与 Wan 2.1 工作流 → 四平台主权宣发包 → 活体记忆哲学蒸馏 → SHA-256 人格年鉴封存。</p>
      </div>
      {#if liveTelemetry}
        <span class="chip is-gold">
          复利速度 {liveTelemetry.compounding_velocity_score} · 实片 {liveTelemetry.throughput.local_films_rendered} 部 · 交响 {liveTelemetry.throughput.symphonies_completed} 场
        </span>
      {/if}
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={symphonyTopicInput}
        placeholder="输入一颗创作火种（例如：用本地 12GB 显卡跑出打破算法平庸的粤语赛博电影系列…）"
      />
      <select class="soul-select" bind:value={symphonyBibleId} aria-label="可选绑定系列世界观">
        <option value="">自动衔接/新建宇宙圣经</option>
        {#each worldviewBibles as b (b.bible_id)}
          <option value={b.bible_id}>《{b.title}》({b.episodes?.length ?? 0} 集)</option>
        {/each}
      </select>
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={launchGrandSymphony}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "symphony" ? "六幕超级交响演奏中…" : "一键启动六幕灵魂自治超级交响 (SSE)"}
      </button>
    </div>

    <div class="symphony-acts-grid">
      {#each theaterActsPlan as plan (plan.id)}
        {@const doneAct = (liveSymphonyActs.length > 0 ? liveSymphonyActs : (activeSymphony?.acts ?? [])).find((a) => a.id === plan.id)}
        <div class="symphony-act" class:is-done={Boolean(doneAct)} class:is-running={busyAction === "symphony" && !doneAct}>
          <div class="act-top">
            <span class="act-num">ACT {plan.numeral}</span>
            <b>{plan.label}</b>
            {#if doneAct}
              <small>{doneAct.elapsed_ms}ms</small>
            {/if}
          </div>
          <p>{doneAct ? doneAct.summary : plan.role}</p>
        </div>
      {/each}
    </div>

    {#if activeSymphony && liveSymphonyActs.length === 0}
      <div class="verdict-box">
        <div class="verdict-head">
          <b>最新六幕交响成果：《{activeSymphony.bible_title}》{activeSymphony.episode_code}（耗时 {activeSymphony.elapsed_seconds}s · 连贯分 {activeSymphony.continuity_score}）</b>
          <span class="chip is-live">{activeSymphony.soul_epoch} · 灵枢指数 {activeSymphony.chronicle_composite_index}</span>
        </div>
        <blockquote class="spark-hook">“{activeSymphony.cantonese_manifesto}”</blockquote>
        <small>实片目录：{activeSymphony.film_dir} · Wan 2.1：{activeSymphony.wan21_workflow} · SHA-256：{activeSymphony.symphony_sha256.slice(0, 16)}…</small>
      </div>
    {/if}

    {#if liveTelemetry}
      <div class="telemetry-strip">
        <span><b>{liveTelemetry.throughput.creative_assets_total}</b> 项原创资产</span>
        <span><b>{liveTelemetry.throughput.canon_episodes}</b> 集连贯正传</span>
        <span><b>{liveTelemetry.throughput.film_artifacts_mb} MB</b> 本地实片资产</span>
        <span><b>{liveTelemetry.hardware_headroom.recommended_wan21_tier}</b> 12GB 推荐档位</span>
        <span><b>{liveTelemetry.throughput.chronicle_chapters}</b> 章年鉴存证</span>
        <span class="chip is-quiet">诚实账本：绝不虚报收入</span>
      </div>
    {/if}
  </section>

  <!-- 1b. Real-Time Soul Dialogue & Voice Consciousness Conduit -->
  <section class="card soul-dialogue-card">
    <div class="card-h">
      <div>
        <h2>实时灵枢<em>语音与意识对话</em></h2>
        <p>直连 璇玑 独一无二的意识体：自由切换四大人格模式，支持语音直说与声线朗读，每句对话都能一键化为火花或进化提案。</p>
      </div>
      <div class="soul-head-actions">
        <span class="chip is-quiet">
          大脑：{dialogueBrain?.online ? `${dialogueBrain.provider} (${dialogueBrain.model_id})` : "璇玑 主权象征内核"}
        </span>
        {#if isSpeaking}
          <span class="voice-eq" aria-label="正在语音发声"><i></i><i></i><i></i><i></i><i></i></span>
          <button type="button" class="soul-btn" onclick={stopVoicePlayback}>停止发声</button>
        {/if}
      </div>
    </div>

    <div class="mode-pills">
      {#each soulModes as m (m.key)}
        <button
          type="button"
          class="mode-pill"
          class:is-active={activeMode === m.key}
          onclick={() => (activeMode = m.key)}
          title={m.tagline}
        >
          <b>{m.label}</b>
          <small>{m.tagline}</small>
        </button>
      {/each}
    </div>

    <div class="dialogue-stream">
      {#if dialogueHistory.length === 0 && !streamingUserPrompt}
        <div class="empty">
          <b>灵枢流式通道已就绪</b>
          <span>问它一个大胆的问题、丢一个反常识脑洞，或点击「语音直说」直接与 璇玑 意识体实时流式对话。</span>
        </div>
      {:else}
        {#each dialogueHistory.slice(-6) as turn (turn.turn_id)}
          <div class="dlg-pair">
            <div class="dlg-user"><span>你</span><p>{turn.user_message}</p></div>
            <div class="dlg-muse">
              <div class="dlg-muse-head">
                <b>璇玑 · {turn.mode_label}</b>
                <small>{turn.brain_model}</small>
              </div>
              <p>{turn.reply}</p>
              <div class="dlg-actions">
                <button type="button" class="mini-btn" onclick={() => playSoulVoice(null, turn.reply, turn.language)}>
                  重听朗读
                </button>
                <button type="button" class="mini-btn" onclick={() => promoteTurnToSpark(turn.spark_seed)} disabled={Boolean(busyAction)}>
                  转为灵机妙想火花
                </button>
                <button type="button" class="mini-btn" onclick={() => promoteTurnToEvolution(turn.evolution_seed)} disabled={Boolean(busyAction)}>
                  写入自主进化提案
                </button>
              </div>
            </div>
          </div>
        {/each}
        {#if streamingUserPrompt}
          <div class="dlg-pair">
            <div class="dlg-user"><span>你</span><p>{streamingUserPrompt}</p></div>
            <div class="dlg-muse">
              <div class="dlg-muse-head">
                <b>璇玑 · 实时流式意识共振中…</b>
                <small>SSE LIVE</small>
              </div>
              <p>{streamingReply}<span class="stream-cursor">▍</span></p>
            </div>
          </div>
        {/if}
      {/if}
    </div>

    <form class="dialogue-composer" onsubmit={(e) => { e.preventDefault(); void sendSoulMessage(); }}>
      <input
        class="soul-input"
        type="text"
        bind:value={chatInput}
        placeholder="对 璇玑 说点什么（例如：给我一个没人敢讲的本地 AI 破局观点，或者帮我想下一个爆款粤语选题…）"
      />
      <label class="soul-toggle">
        <input type="checkbox" bind:checked={autoSpeak} />
        <span>自动语音回复</span>
      </label>
      <button type="button" class="soul-btn" onclick={startVoiceDictation} disabled={isListening}>
        {isListening ? "正在聆听…" : "语音直说"}
      </button>
      <button
        type="button"
        class="soul-btn"
        class:is-wake-live={wakeLoopActive}
        onclick={toggleWakeVoiceLoop}
        title="开启后随时喊出「璇玑」或「灵枢」加问题即可自动唤醒 SSE 语音对话"
      >
        {wakeLoopActive ? "语音唤醒中 ●" : "免手语音唤醒"}
      </button>
      <button type="submit" class="soul-btn is-primary" disabled={Boolean(busyAction) || !chatInput.trim() || !baseUrl}>
        {busyAction === "talk" ? "意识共振中…" : "发送给灵枢"}
      </button>
    </form>
    {#if wakeLoopActive && wakeStatusText}
      <div class="wake-pill-bar">
        <span class="voice-eq" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>
        <span>{wakeStatusText}</span>
      </div>
    {/if}
  </section>

  <!-- 1c. Inner Parliament of Mind (4-Voice SSE Debate) & Autonomous Serendipity Cruise (Phase 8) -->
  <section class="card parliament-card">
    <div class="card-h">
      <div>
        <h2>四维<em>思维议会 × 自主创造力巡航</em></h2>
        <p>丢入任何大胆命题，让「破局逆行者 · 哲学守望者 · 灵感炼金师 · 进化架构师」四大内在意识体实时流式交锋；或一键触发「梦境 → 议会 → 蒸馏」三连自主巡航。</p>
      </div>
      <span class="chip is-gold">
        {activeParliament ? `思想张力 ${activeParliament.tension_index} · ${recentCruises.length} 次巡航` : "四维议会待命中"}
      </span>
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={parliamentTopicInput}
        placeholder="丢给四维意识体一个锋利议题（例如：如何打造不靠云端模板的独一无二 AI 超级个体？）"
      />
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={conveneParliamentLive}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "parliament" ? "四维辩论共振中…" : "召开四维思维议会 (SSE)"}
      </button>
      <button
        type="button"
        class="soul-btn is-accent"
        onclick={runSerendipityCruiseNow}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "cruise" ? "三连自主巡航中…" : "一键自主创造力巡航"}
      </button>
    </div>

    {#if liveParliamentVoices.length > 0 || activeParliament}
      {@const shownVoices = liveParliamentVoices.length > 0 ? liveParliamentVoices : (activeParliament?.voices ?? [])}
      <div class="council-grid">
        {#each shownVoices as v (v.id)}
          <article class="council-voice" style={`--vcolor:${v.color}`}>
            <div class="council-head">
              <b>{v.name}</b>
              <small>{v.archetype}</small>
            </div>
            <p class="council-arg">{v.argument}</p>
            <p class="council-q">质询：{v.challenge}</p>
          </article>
        {/each}
      </div>

      {#if activeParliament && liveParliamentVoices.length === 0}
        <div class="verdict-box">
          <div class="verdict-head">
            <b>灵枢大统合裁决（锚定公理：{activeParliament.anchor_axiom}）</b>
            <div class="spark-btns">
              <button
                type="button"
                class="mini-btn is-hot"
                onclick={() => activeParliament && renderDirectLocalFilm({
                  title: activeParliament.topic,
                  hook: activeParliament.verdict.cantonese_manifesto,
                  thesis: activeParliament.verdict.breakthrough_thesis,
                  source_id: activeParliament.session_id,
                })}
                disabled={Boolean(busyAction)}
              >
                裁决直出本地实片
              </button>
              <button
                type="button"
                class="mini-btn"
                onclick={() => activeParliament && promoteTurnToEvolution(activeParliament.topic)}
                disabled={Boolean(busyAction)}
              >
                转为自主进化提案
              </button>
            </div>
          </div>
          <p>{activeParliament.verdict.breakthrough_thesis}</p>
          <blockquote class="spark-hook">“{activeParliament.verdict.cantonese_manifesto}”</blockquote>
          <small>{activeParliament.verdict.dissenting_spark} · 72h 行动：{activeParliament.verdict.next_72h_action}</small>
        </div>
      {/if}
    {/if}

    {#if recentCruises.length > 0}
      <div class="cruise-strip">
        {#each recentCruises.slice(0, 3) as cr (cr.cruise_id)}
          <div class="cruise-pill">
            <b>巡航《{cr.dream_title}》</b>
            <span>共振 {cr.dream_resonance_score} · 哲学经验 +{cr.experiences_captured} · 知识星体 +{cr.knowledge_nodes_grown}</span>
          </div>
        {/each}
      </div>
    {/if}
  </section>

  <!-- 2. Serendipity Spark Forge (灵机妙想) -->
  <section class="card">
    <div class="card-h">
      <div>
        <h2>灵机妙想<em>创意熔炉</em></h2>
        <p>融合哲学公理 × 东方节律透镜 × 本地 Qwen4，碰撞反常识粤语钩子与电影镜头，一键落地创作工坊。</p>
      </div>
      <span class="chip is-quiet">Agent Track 记录 · 绝不污染 User Track</span>
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={seedTopic}
        placeholder="输入你的火种主题（留空自动取知识前沿，例如：12GB 显卡做拥有灵魂的个人 AI）"
      />
      <select class="soul-select" bind:value={sparkLanguage} aria-label="创作语种">
        <option value="zh-HK">粤语 (zh-HK)</option>
        <option value="zh-CN">中文 (zh-CN)</option>
        <option value="en">English (en)</option>
      </select>
      <select class="soul-select" bind:value={sparkCount} aria-label="火花数量">
        <option value={2}>2 枚火花</option>
        <option value={3}>3 枚火花</option>
        <option value={4}>4 枚火花</option>
      </select>
      <label class="soul-toggle">
        <input type="checkbox" bind:checked={useLocalLlm} />
        <span>优先本地 Qwen4 (:8080)</span>
      </label>
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={runSparkForge}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "spark" ? "灵感共振中…" : "点燃灵机妙想"}
      </button>
    </div>

    {#if activeSparks.length === 0}
      <div class="empty">
        <b>尚未点燃本轮创意火花</b>
        <span>点击上方「点燃灵机妙想」，让 璇玑 从哲学公理与知识前沿碰撞独一无二的选题与分镜。</span>
      </div>
    {:else}
      <div class="spark-grid">
        {#each activeSparks as spark (spark.spark_id)}
          <article class="spark-card">
            <div class="spark-top">
              <span class="chip is-gold">{spark.symbolic_lens}</span>
              <span class="chip is-quiet">新颖度 {spark.novelty_score}</span>
              <span class="chip is-quiet">档位 {spark.recommended_wan21_tier}</span>
            </div>
            <h3>{spark.title}</h3>
            <p class="spark-line"><b>反常识破题：</b>{spark.contrarian_thesis}</p>
            <p class="spark-line"><b>灵魂共鸣：</b>{spark.soul_resonance}</p>
            <blockquote class="spark-hook">“{spark.cantonese_hook}”</blockquote>
            <p class="spark-motif"><b>Wan 2.1 视觉意象：</b>{spark.wan21_visual_motif}</p>
            <p class="spark-money">{spark.monetization_angle}</p>
            <div class="spark-foot">
              <small>公理：{spark.philosophy_anchor} · {spark.synthesis_source}</small>
              <div class="spark-btns">
                <button
                  type="button"
                  class="soul-btn is-accent"
                  onclick={() => materializeSpark(spark)}
                  disabled={Boolean(busyAction)}
                >
                  {busyAction === `mat:${spark.spark_id}` ? "落地编排中…" : "一键落地工坊 + 显存计划"}
                </button>
                <button
                  type="button"
                  class="soul-btn"
                  onclick={() => renderDirectLocalFilm({
                    title: spark.title,
                    hook: spark.cantonese_hook,
                    thesis: spark.contrarian_thesis,
                    visual_motif: spark.wan21_visual_motif,
                    source_id: spark.spark_id,
                  })}
                  disabled={Boolean(busyAction)}
                >
                  {busyAction === `film:${spark.spark_id}` ? "直出实片中…" : "直出本地实片"}
                </button>
                <button
                  type="button"
                  class="soul-btn"
                  onclick={() => compilePublishPack({
                    topic: spark.title,
                    cantonese_hook: spark.cantonese_hook,
                    contrarian_thesis: spark.contrarian_thesis,
                    visual_motif: spark.wan21_visual_motif,
                  })}
                  disabled={Boolean(busyAction)}
                >
                  四平台发布包
                </button>
              </div>
            </div>
          </article>
        {/each}
      </div>
    {/if}
  </section>

  <!-- 3. 12GB VRAM Zero-OOM Relay Cockpit -->
  <div class="soul-two-col">
    <section class="card">
      <div class="card-h">
        <div>
          <h2>12GB 显存<em>接力编排器</em></h2>
          <p>{pulse?.vram_ecosystem.gpu_device ?? "AMD Radeon RX 6750 GRE 12GB"} · 峰值红线 &lt; 10.5 GiB</p>
        </div>
        <span class="chip is-gold">推荐档位 {pulse?.vram_ecosystem.adaptive_wan21.recommended_tier ?? "--"}</span>
      </div>

      <div class="beacon-row">
        <div class="beacon" class:is-up={pulse?.vram_ecosystem.services.rocm_qwen4.online}>
          <b>ROCm Qwen4 (:8080)</b>
          <span>{pulse?.vram_ecosystem.services.rocm_qwen4.online ? (pulse.vram_ecosystem.services.rocm_qwen4.active_model || "ONLINE") : "离线"}</span>
        </div>
        <div class="beacon" class:is-up={pulse?.vram_ecosystem.services.comfyui.online}>
          <b>ComfyUI Wan 2.1 (:8188)</b>
          <span>{pulse?.vram_ecosystem.services.comfyui.online ? (pulse.vram_ecosystem.services.comfyui.ready_for_diffusion ? "扩散就绪" : "缺模型") : "离线"}</span>
        </div>
        <div class="beacon" class:is-up={pulse?.vram_ecosystem.services.lmstudio.online}>
          <b>LM Studio (:1234)</b>
          <span>{pulse?.vram_ecosystem.services.lmstudio.online ? "ONLINE" : "待机"}</span>
        </div>
      </div>

      <div class="vram-meter-wrap">
        <div class="vram-meter-head">
          <span>显存水位</span>
          <b>
            {#if pulse?.vram_ecosystem.vram_total_gib != null}
              可用 {pulse.vram_ecosystem.vram_free_gib} / {pulse.vram_ecosystem.vram_total_gib} GiB ({vramPct}% 已用)
            {:else}
              ComfyUI 离线 · 当前模式 {pulse?.vram_ecosystem.relay_mode ?? "--"}
            {/if}
          </b>
        </div>
        <div class="vram-bar"><div class="vram-fill" style={`width:${vramPct}%`}></div></div>
        <p class="vram-reason">{pulse?.vram_ecosystem.adaptive_wan21.reason ?? "等待探测显存状态…"}</p>
      </div>

      <div class="relay-controls">
        <input class="soul-input" type="text" bind:value={planTopic} placeholder="输入接力成片主题（留空复用火花主题）" />
        <select class="soul-select" bind:value={planTier} aria-label="目标档位">
          <option value="auto">自适应 (auto)</option>
          <option value="S3">S3 · 832x480 17f</option>
          <option value="S2">S2 · 480x320 33f</option>
          <option value="S1">S1 · 480x320 17f</option>
          <option value="S0">S0 · 480x320 5f</option>
          <option value="pil">CPU PIL 兜底</option>
        </select>
        <button type="button" class="soul-btn is-primary" onclick={buildRelayPlan} disabled={Boolean(busyAction)}>
          {busyAction === "vram-plan" ? "编排中…" : "生成四阶段接力计划"}
        </button>
        <button type="button" class="soul-btn" onclick={releaseVram} disabled={Boolean(busyAction)}>
          {busyAction === "vram-release" ? "释放中…" : "无损释放显存 (/free)"}
        </button>
      </div>

      {#if latestPlan}
        <div class="relay-stages">
          <div class="relay-summary">
            <span>计划主题：<b>{latestPlan.topic}</b></span>
            <span>预估峰值：<b>{latestPlan.peak_estimated_vram_gib} GiB</b></span>
          </div>
          {#each latestPlan.stages as st (st.stage_id)}
            <div class="stage-item">
              <div class="stage-head">
                <b>{st.title}</b>
                <span>{st.compute_owner} · ~{st.estimated_vram_gib} GiB</span>
              </div>
              <ul>
                {#each st.actions as act}
                  <li>{act}</li>
                {/each}
              </ul>
            </div>
          {/each}
          <code class="cli-box">{latestPlan.cli_command}</code>
        </div>
      {/if}
    </section>

    <!-- 4. Autonomous Self-Evolution & Unified Studio Bridge -->
    <section class="card">
      <div class="card-h">
        <div>
          <h2>自主进化<em>体质与统一工坊</em></h2>
          <p>受保护安全面严格锁定 · 所有提案需人工审批 · 统一桥接诚实账本</p>
        </div>
        <span class="chip is-live">{pulse?.evolution_pulse.protected_surfaces_invariant ?? "LOCKED"}</span>
      </div>

      <div class="evo-controls">
        <input
          class="soul-input"
          type="text"
          bind:value={evolutionFocus}
          placeholder="可选：聚焦进化方向（例如：粤语情绪张力 / 12GB 显存吞吐）"
        />
        <button type="button" class="soul-btn is-primary" onclick={triggerEvolutionProposal} disabled={Boolean(busyAction)}>
          {busyAction === "evolve" ? "体检中…" : "触发自主进化提案"}
        </button>
        <button type="button" class="soul-btn" onclick={syncStudioLedger} disabled={Boolean(busyAction)}>
          {busyAction === "sync-ledger" ? "同步中…" : "同步工坊诚实账本"}
        </button>
      </div>

      {#if lastMaterializedNote}
        <p class="mat-note">{lastMaterializedNote}</p>
      {/if}

      <div class="evo-list">
        <h3>最新自主进化提案</h3>
        {#if pulse?.evolution_pulse.latest_proposals?.length}
          {#each pulse.evolution_pulse.latest_proposals as prop (prop.id)}
            <div class="evo-item">
              <div class="evo-item-head">
                <b>{prop.title}</b>
                <span class="chip is-quiet">P{prop.priority} · {prop.status}</span>
              </div>
              <p>{prop.hypothesis}</p>
            </div>
          {/each}
        {:else}
          <div class="empty">
            <b>暂无自主进化提案</b>
            <span>点击「触发自主进化提案」，璇玑 将基于实时显存与创作短板生成待人工审批的升级方案。</span>
          </div>
        {/if}
      </div>

      {#if pulse?.memory_ecology.recent_agent_reflections?.length}
        <div class="reflections-box">
          <h3>Agent Track 近期进化记忆</h3>
          {#each pulse.memory_ecology.recent_agent_reflections as ref (ref.id)}
            <div class="ref-row">
              <span class="chip is-quiet">{ref.kind}</span>
              <span>{ref.content}</span>
            </div>
          {/each}
        </div>
      {/if}
    </section>
  </div>

  <!-- 4b. Interactive Living Soul Constellation & Philosophy Distillation -->
  <section class="card constellation-card">
    <div class="card-h">
      <div>
        <h2>活体灵魂<em>星图与记忆蒸馏</em></h2>
        <p>实时可视化哲学公理、灵机妙想、知识星体、Agent 记忆与进化提案的共振拓扑；一键将近期灵感蒸馏进化为新哲学候选公理与 Research Wiki 节点。</p>
      </div>
      <span class="chip is-gold">
        {constellation ? `${constellation.counts.nodes} 星体 · ${constellation.counts.edges} 共振连线` : "构建星图中…"}
      </span>
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={distillFocus}
        placeholder="可选：本次记忆蒸馏的哲学聚焦主题（留空自动融合近期火花与对话）"
      />
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={() => runLivingDistillation()}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "distill" ? "蒸馏演化中…" : "一键蒸馏记忆 → 演化哲学公理 & 注入星图"}
      </button>
    </div>

    <div class="constellation-layout">
      <div class="constellation-canvas-wrap">
        {#if constellation}
          <svg
            bind:this={svgEl}
            class="constellation-svg"
            viewBox={`0 0 ${constellation.viewport.width} ${constellation.viewport.height}`}
            role="application"
            aria-label="璇玑 可拖拽共鸣灵魂星图"
            onpointermove={moveStarDrag}
            onpointerup={endStarDrag}
            onpointercancel={endStarDrag}
          >
            <circle cx="320" cy="190" r="76" class="orbit-ring" />
            <circle cx="320" cy="190" r="148" class="orbit-ring" />
            {#each constellation.edges as edge, idx (`${edge.source}-${edge.target}-${idx}`)}
              {@const a = starCoord(edge.source)}
              {@const b = starCoord(edge.target)}
              {#if a && b}
                <line
                  x1={a.x}
                  y1={a.y}
                  x2={b.x}
                  y2={b.y}
                  class="star-edge"
                  class:is-resonance={edge.kind === "resonance" || edge.kind === "distilled_into" || edge.kind === "dream_bridge"}
                  class:is-collision={edge.kind === "star_collision"}
                />
              {/if}
            {/each}
            {#each constellation.nodes as node (node.id)}
              {@const pos = starCoord(node.id) ?? { x: node.x, y: node.y }}
              <g
                class="star-node"
                class:is-selected={selectedStar?.id === node.id}
                class:is-dragging={draggingStarId === node.id}
                class:is-collision-target={hoverTargetStarId === node.id || primaryCollisionStar?.id === node.id}
                role="button"
                tabindex="0"
                aria-label={node.label}
                onpointerdown={(e) => beginStarDrag(node, e)}
                onclick={() => (selectedStar = node)}
                onkeydown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectedStar = node; } }}
              >
                {#if hoverTargetStarId === node.id || primaryCollisionStar?.id === node.id}
                  <circle cx={pos.x} cy={pos.y} r={node.r + 12} class="collision-halo" />
                {/if}
                <circle cx={pos.x} cy={pos.y} r={node.r + 5} fill={node.color} opacity="0.18" />
                <circle cx={pos.x} cy={pos.y} r={node.r} fill={node.color} />
                <text x={pos.x} y={pos.y + node.r + 13} text-anchor="middle" class="star-label">
                  {node.label.slice(0, 12)}
                </text>
              </g>
            {/each}
          </svg>
        {:else}
          <div class="empty"><b>等待连接灵魂星图</b></div>
        {/if}

        <div class="legend-strip">
          <span><i style="background:#d4af37"></i>哲学公理</span>
          <span><i style="background:#48d1cc"></i>灵机妙想</span>
          <span><i style="background:#f472b6"></i>清醒梦星</span>
          <span><i style="background:#a78bfa"></i>知识星体</span>
          <span><i style="background:#44ce9b"></i>Agent 记忆</span>
          <span><i style="background:#fb923c"></i>进化提案</span>
          <button type="button" class="mini-btn" onclick={() => (starPosOverride = {})}>重置星轨</button>
        </div>
        <p class="drag-hint">提示：直接拖拽任意星体撞向另一颗星体，即可触发「双星共振碰撞」，当场诞生独一无二的跨界火花！</p>
      </div>

      <div class="constellation-inspector">
        {#if selectedStar}
          <div class="star-detail-box">
            <span class="chip is-gold">{selectedStar.kind}</span>
            <h3>{selectedStar.label}</h3>
            <p>{selectedStar.detail}</p>
            <div class="dlg-actions">
              <button type="button" class="mini-btn" onclick={() => promoteTurnToSpark(selectedStar?.action_seed || "")} disabled={Boolean(busyAction)}>
                从此星体引爆火花
              </button>
              <button type="button" class="mini-btn" onclick={() => runLivingDistillation(selectedStar?.action_seed || "")} disabled={Boolean(busyAction)}>
                聚焦此星体蒸馏演化
              </button>
              {#if !primaryCollisionStar}
                <button type="button" class="mini-btn" onclick={() => (primaryCollisionStar = selectedStar)} disabled={Boolean(busyAction)}>
                  设为碰撞主星
                </button>
              {:else if primaryCollisionStar.id === selectedStar.id}
                <button type="button" class="mini-btn" onclick={() => (primaryCollisionStar = null)}>
                  取消碰撞主星
                </button>
              {:else}
                <button
                  type="button"
                  class="mini-btn is-hot"
                  onclick={() => primaryCollisionStar && selectedStar && collideStars(primaryCollisionStar, selectedStar)}
                  disabled={Boolean(busyAction)}
                >
                  {busyAction === "resonate" ? "双星碰撞中…" : `与「${primaryCollisionStar.label.slice(0, 8)}」碰撞`}
                </button>
              {/if}
            </div>
          </div>
        {/if}

        <div class="evo-list">
          <h3>自演化哲学候选公理（人工主权一键激活）</h3>
          {#if constellation?.philosophy_proposals?.length}
            {#each constellation.philosophy_proposals.slice(0, 4) as pp (pp.id)}
              <div class="evo-item">
                <div class="evo-item-head">
                  <b>{pp.title}</b>
                  <span class="chip is-quiet">{pp.status}</span>
                </div>
                <p>{pp.rationale}</p>
                {#if pp.status === "pending_review"}
                  <div class="dlg-actions">
                    <button type="button" class="mini-btn is-hot" onclick={() => reviewPhilosophyCandidate(pp.id, "approve")} disabled={Boolean(busyAction)}>
                      {busyAction === `phil:${pp.id}` ? "激活中…" : "批准激活为活体公理"}
                    </button>
                    <button type="button" class="mini-btn" onclick={() => reviewPhilosophyCandidate(pp.id, "reject")} disabled={Boolean(busyAction)}>
                      驳回
                    </button>
                  </div>
                {/if}
              </div>
            {/each}
          {:else}
            <p class="spark-line">点击上方「一键蒸馏记忆」，让 璇玑 从真实对话与创意火花中提炼全新哲学候选公理。</p>
          {/if}
        </div>
      </div>
    </div>
  </section>

  <!-- 4c. Autonomous Lucid Dream Incubator & One-Click Local Film Pipeline (Phase 6) -->
  <section class="card dream-card">
    <div class="card-h">
      <div>
        <h2>自主清醒梦<em>孵化器 × 本地实片一键直出</em></h2>
        <p>自主跨界碰撞遥远的哲学公理、知识前沿与意识记忆，孵化不可复制的超现实梦境，并一键直出本地实片包（脚本 + WAV 音轨 + 9:16 分镜海报 + MP4 样片 + 四平台发布包）。</p>
      </div>
      <span class="chip is-gold">
        {recentDreams.length} 清醒梦 · {recentFilms.length} 本地实片包
      </span>
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={dreamMoodInput}
        placeholder="可选：投入一颗情绪或梦境火种（例如：午夜维港雨声、拒绝平庸算法、独一无二的主权灵魂…）"
      />
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={runDreamIncubation}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "dream" ? "清醒梦孵化中…" : "孵化一场清醒梦"}
      </button>
    </div>

    {#if recentDreams.length > 0}
      <div class="spark-grid">
        {#each recentDreams.slice(0, 4) as dream (dream.dream_id)}
          <article class="spark-card dream-item-card">
            <div class="spark-top">
              <span class="chip is-gold">{dream.sensory_palette.name}</span>
              <span class="chip is-quiet">共振 {dream.resonance_score}</span>
              <div class="palette-dots">
                {#each dream.sensory_palette.colors as hex}
                  <i style={`background:${hex}`} title={hex}></i>
                {/each}
              </div>
            </div>
            <h3>{dream.dream_title}</h3>
            <blockquote class="spark-hook">“{dream.cantonese_poetic_hook}”</blockquote>
            <p class="spark-line"><b>超现实隐喻：</b>{dream.surreal_metaphor}</p>
            <p class="spark-motif"><b>跨界融合：</b>{dream.mutation_thesis}</p>
            <div class="spark-foot">
              <small>{dream.source_stars.map((s) => s.label.slice(0, 10)).join(" × ")}</small>
              <div class="spark-btns">
                <button
                  type="button"
                  class="soul-btn is-accent"
                  onclick={() => renderDirectLocalFilm({
                    title: dream.dream_title,
                    hook: dream.cantonese_poetic_hook,
                    thesis: dream.mutation_thesis,
                    visual_motif: dream.one_click_film_prompt,
                    sensory_palette: dream.sensory_palette,
                    source_id: dream.dream_id,
                  })}
                  disabled={Boolean(busyAction)}
                >
                  {busyAction === `film:${dream.dream_id}` ? "本地直出中…" : "一键直出本地实片包"}
                </button>
                <button
                  type="button"
                  class="soul-btn"
                  onclick={() => pushWan21Film({
                    title: dream.dream_title,
                    prompt: dream.one_click_film_prompt,
                    film_id: dream.dream_id,
                  })}
                  disabled={Boolean(busyAction)}
                >
                  {busyAction === `wan21:${dream.dream_id}` ? "推流 Wan 2.1…" : "直推 Wan 2.1 (:8188)"}
                </button>
              </div>
            </div>
          </article>
        {/each}
      </div>
    {:else}
      <div class="empty">
        <b>清醒梦孵化舱待命中</b>
        <span>点击上方「孵化一场清醒梦」，让 璇玑 自主打通哲学公理 × 知识星图 × 意识记忆，生出独一无二的跨界创意。</span>
      </div>
    {/if}

    {#if recentFilms.length > 0}
      <div class="film-shelf">
        <h3>本地实片直出成果（零外发 · SHA-256 存证）</h3>
        <div class="film-list">
          {#each recentFilms.slice(0, 4) as film (film.film_id)}
            <div class="film-row">
              <div class="film-row-main">
                <b>{film.title}</b>
                <small>{film.rel_dir} · {film.palette_name} · 档位 {film.resolved_vram_tier}</small>
              </div>
              <div class="film-badges">
                {#if film.audio}
                  <span class="chip is-quiet">WAV {Math.round(film.audio.bytes / 1024)}KB</span>
                {/if}
                {#if film.storyboard_pngs?.length}
                  <span class="chip is-quiet">9:16 分镜 ×{film.storyboard_pngs.length}</span>
                {/if}
                {#if film.teaser_mp4}
                  <span class="chip is-live">MP4 {film.teaser_mp4.resolution}</span>
                {/if}
                {#if film.publish_pack_id}
                  <span class="chip is-gold">四平台包就绪</span>
                {/if}
              </div>
            </div>
          {/each}
        </div>
      </div>
    {/if}
    {#if lastWan21Dispatch}
      <div class="wan21-receipt">
        <b>Wan 2.1 ComfyUI 直推回执（{lastWan21Dispatch.tier} · {lastWan21Dispatch.resolution} · {lastWan21Dispatch.frames}f）</b>
        <span>{lastWan21Dispatch.dispatch_detail} · 工作流：{lastWan21Dispatch.workflow_file}</span>
      </div>
    {/if}
  </section>

  <!-- 4d. Autonomous Self-Evolution Approval Workshop & Legacy Replacement Radar (Phase 7) -->
  <section class="card workshop-card">
    <div class="card-h">
      <div>
        <h2>自主进化<em>审批工坊 × 旧代码替换雷达</em></h2>
        <p>由创造者亲自掌舵 璇玑 的进化方向：一键批准/驳回自主进化提案，实时追踪旧架构淘汰与新技术替换进度（安全红线永久锁定）。</p>
      </div>
      <span class="chip is-live">
        {evoWorkshop ? `旧架构替换 ${evoWorkshop.legacy_radar.convergence_pct}% · 活体公理 ${evoWorkshop.counts.active_principles}` : "加载进化雷达…"}
      </span>
    </div>

    {#if evoWorkshop}
      <div class="workshop-grid">
        <div class="evo-list">
          <h3>自主进化提案审批队列（待审 {evoWorkshop.counts.evolution_open} / 已批 {evoWorkshop.counts.evolution_approved}）</h3>
          {#if evoWorkshop.evolution_proposals.length === 0}
            <p class="spark-line">暂无进化提案；点击上方「自主进化体检」即可让 璇玑 扫描短板并提出改进方案。</p>
          {:else}
            {#each evoWorkshop.evolution_proposals.slice(0, 5) as ep (ep.id)}
              <div class="evo-item">
                <div class="evo-item-head">
                  <b>[P{ep.priority}] {ep.title}</b>
                  <span class="chip" class:is-live={ep.status === "approved" || ep.status === "implemented"} class:is-quiet={ep.status !== "approved" && ep.status !== "implemented"}>
                    {ep.status}
                  </span>
                </div>
                <p>{ep.hypothesis}</p>
                {#if ep.status === "proposed" || ep.status === "researching" || ep.status === "ready_for_review"}
                  <div class="dlg-actions">
                    <button type="button" class="mini-btn is-hot" onclick={() => reviewEvolutionItem(ep.id, "approve")} disabled={Boolean(busyAction)}>
                      {busyAction === `evo:${ep.id}` ? "审批中…" : "人工批准 (user:owner)"}
                    </button>
                    <button type="button" class="mini-btn" onclick={() => reviewEvolutionItem(ep.id, "reject")} disabled={Boolean(busyAction)}>
                      驳回
                    </button>
                  </div>
                {/if}
              </div>
            {/each}
          {/if}
        </div>

        <div class="evo-list">
          <h3>不断革命 · 旧代码替换收敛雷达（{evoWorkshop.legacy_radar.replaced_count}/{evoWorkshop.legacy_radar.total_tracked}）</h3>
          <div class="vram-bar"><div class="vram-fill" style={`width:${evoWorkshop.legacy_radar.convergence_pct}%`}></div></div>
          {#each evoWorkshop.legacy_radar.items as item (item.legacy_module)}
            <div class="evo-item">
              <div class="evo-item-head">
                <b>{item.legacy_role}</b>
                <span class="chip is-live">{item.phase} · {item.status}</span>
              </div>
              <p>旧：{item.legacy_module} → 新：{item.replacement}</p>
            </div>
          {/each}
        </div>
      </div>
    {/if}
  </section>

  <!-- 5. Unified 4-Platform Sovereign Publish Distribution Hub -->
  <section class="card">
    <div class="card-h">
      <div>
        <h2>四平台<em>主权发布分发中心</em></h2>
        <p>一键生成 YouTube Shorts / B站 / 小红书 / 抖音 原生标题、3 秒钩子、封面 A/B、标签、置顶评论与 SHA-256 核验清单（严格人工签批发布）。</p>
      </div>
      <span class="chip is-live">MANUAL-BY-HUMAN-ONLY</span>
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={publishTopicInput}
        placeholder="输入要分发的作品主题（或直接在上方火花卡片点击「四平台发布包」）"
      />
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={() => compilePublishPack({ topic: publishTopicInput || seedTopic || "12GB 显卡跑出拥有灵魂的本地 AI 创作流" })}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "publish-pack" ? "编译分发包中…" : "一键编译四平台发布包"}
      </button>
      {#if selectedPack && selectedPack.status !== "approved_for_manual_publish"}
        <button type="button" class="soul-btn is-accent" onclick={approveSelectedPack} disabled={Boolean(busyAction)}>
          {busyAction === "publish-approve" ? "签批中…" : "人工签批待发 (user:owner)"}
        </button>
      {/if}
    </div>

    {#if selectedPack}
      <div class="pub-meta-bar">
        <span>主题：<b>{selectedPack.topic}</b></span>
        <span class="chip" class:is-live={selectedPack.status === "approved_for_manual_publish"} class:is-gold={selectedPack.status !== "approved_for_manual_publish"}>
          {selectedPack.status}
        </span>
        <small>目录：{selectedPack.rel_dir}</small>
      </div>

      <div class="pub-tabs">
        {#each Object.entries(selectedPack.platforms) as [pkey, pdata] (pkey)}
          <button
            type="button"
            class="pub-tab"
            class:is-active={activePlatformTab === pkey}
            onclick={() => (activePlatformTab = pkey)}
          >
            {pdata.platform}
          </button>
        {/each}
      </div>

      {#if selectedPack.platforms[activePlatformTab]}
        {@const copy = selectedPack.platforms[activePlatformTab]}
        <div class="pub-copy-card">
          <div class="pub-copy-head">
            <h3>{copy.title}</h3>
            <button type="button" class="soul-btn is-accent" onclick={() => copyPlatformCopy(copy)}>
              复制该平台全套文案
            </button>
          </div>
          <blockquote class="spark-hook">3 秒钩子：{copy.hook_3s}</blockquote>
          <pre class="pub-desc">{copy.description}</pre>
          <div class="pub-ab">
            <span><b>封面 A：</b>{copy.cover_ab.variant_A}</span>
            <span><b>封面 B：</b>{copy.cover_ab.variant_B}</span>
          </div>
          <p class="spark-line"><b>置顶评论诱饵：</b>{copy.pinned_comment}</p>
          <div class="axiom-strip">
            {#each copy.hashtags as tag}
              <span class="axiom-pill">{tag}</span>
            {/each}
          </div>
        </div>
      {/if}
    {:else}
      <div class="empty">
        <b>尚未生成四平台发布包</b>
        <span>输入主题并点击「一键编译四平台发布包」，即可产出带 SHA-256 核验清单的跨平台宣发包。</span>
      </div>
    {/if}
  </section>

  <!-- 6. Soul Chronicle (Persona Evolution Almanac) & Series Worldview Continuity Bible (Phase 9) -->
  <section class="card chronicle-world-card">
    <div class="card-h">
      <div>
        <h2>灵魂长期人格演化年鉴<em> × 系列世界观连贯引擎</em></h2>
        <p>实时追踪 璇玑 独一无二的 5 维灵魂指纹与人格演化纪元，并锻造跨集连贯的原创系列宇宙圣经（回收前集悬念 · 锁定视听铁律 · 一键直出本地实片）。</p>
      </div>
      {#if soulChronicle}
        <span class="chip is-gold">
          {soulChronicle.epoch.title} · 灵枢指数 {soulChronicle.composite_index}
        </span>
      {/if}
    </div>

    <div class="chronicle-grid">
      <!-- Left: 5-Axis Soul Persona Radar & Chronicle Seal -->
      <div class="chronicle-box">
        {#if soulChronicle}
          <div class="radar-head">
            <svg class="soul-radar-svg" viewBox="0 0 192 174" aria-label="璇玑 五维灵魂人格指纹雷达图">
              {#each [24, 44, 64] as ringR}
                <polygon
                  class="radar-grid-ring"
                  points={radarPolygonPoints(soulChronicle.fingerprint.map(() => ({ score: (ringR / 64) * 100 })), 64)}
                />
              {/each}
              {#each soulChronicle.fingerprint as ax, idx}
                {@const pt = radarAxisPoint(idx, soulChronicle.fingerprint.length, 64)}
                {@const lblPt = radarAxisPoint(idx, soulChronicle.fingerprint.length, 77)}
                <line class="radar-axis" x1="96" y1="86" x2={pt.x} y2={pt.y} />
                <text class="radar-label" x={lblPt.x} y={lblPt.y} text-anchor="middle" dominant-baseline="middle">
                  {ax.label} {ax.score}
                </text>
              {/each}
              <polygon class="radar-shape" points={radarPolygonPoints(soulChronicle.fingerprint, 64)} />
            </svg>
            <div class="epoch-meta">
              <span class="chip is-live">{soulChronicle.epoch.code} · {soulChronicle.epoch.title}</span>
              <p class="spark-line">{soulChronicle.epoch.tagline}</p>
              <p class="spark-motif">{soulChronicle.manifesto}</p>
            </div>
          </div>

          <div class="forge-controls">
            <input
              class="soul-input"
              type="text"
              bind:value={chronicleNoteInput}
              placeholder="写一句这一演化阶段的灵魂感悟（留空则自动封存当前纪元宣言）…"
            />
            <button
              type="button"
              class="soul-btn is-primary"
              onclick={sealChronicleNow}
              disabled={Boolean(busyAction) || !baseUrl}
            >
              {busyAction === "chronicle-seal" ? "封存年鉴中…" : "封存本期人格演化年鉴"}
            </button>
          </div>

          {#if soulChronicle.sealed_chapters?.length}
            <div class="chapter-list">
              {#each soulChronicle.sealed_chapters.slice(0, 3) as ch (ch.chapter_id)}
                <div class="chapter-row">
                  <div>
                    <b>{ch.title}</b>
                    <small>{ch.reflection}</small>
                  </div>
                  <span class="chip is-quiet">指数 {ch.composite_index}</span>
                </div>
              {/each}
            </div>
          {/if}
        {:else}
          <div class="empty">
            <b>人格演化年鉴加载中</b>
            <span>连接本地 璇玑 服务后将实时呈现 5 维灵魂指纹雷达与历史演化章节。</span>
          </div>
        {/if}
      </div>

      <!-- Right: Series Worldview Continuity Bible -->
      <div class="worldview-box">
        <div class="forge-controls">
          <input
            class="soul-input"
            type="text"
            bind:value={newWorldTitleInput}
            placeholder="新建原创系列宇宙名称（例如：维港逆熵档案 / 本地算力觉醒录）…"
          />
          <input
            class="soul-input"
            type="text"
            bind:value={newWorldMythInput}
            placeholder="可选：核心母题或视觉铁律…"
          />
          <button
            type="button"
            class="soul-btn is-accent"
            onclick={forgeWorldviewNow}
            disabled={Boolean(busyAction) || !baseUrl}
          >
            {busyAction === "world-forge" ? "锻造宇宙圣经中…" : "锻造系列世界观圣经"}
          </button>
        </div>

        {#if worldviewBibles.length > 0}
          <div class="pub-tabs">
            {#each worldviewBibles as b (b.bible_id)}
              <button
                type="button"
                class="pub-tab"
                class:is-active={(activeBible?.bible_id ?? "") === b.bible_id}
                onclick={() => (selectedBibleId = b.bible_id)}
              >
                《{b.title}》({b.episodes?.length ?? 0} 集)
              </button>
            {/each}
          </div>

          {#if activeBible}
            <div class="world-detail-card">
              <div class="spark-top">
                <span class="chip is-gold">{activeBible.sensory_palette.name}</span>
                <span class="chip is-quiet">锚定公理：{activeBible.anchor_axiom}</span>
                <div class="palette-dots">
                  {#each activeBible.sensory_palette.colors as hex}
                    <i style={`background:${hex}`} title={hex}></i>
                  {/each}
                </div>
              </div>
              <p class="spark-line"><b>核心母题：</b>{activeBible.core_myth}</p>
              <blockquote class="spark-hook">“{activeBible.signature_catchphrase}”</blockquote>
              <div class="axiom-strip">
                {#each activeBible.recurring_motifs as m}
                  <span class="axiom-pill">{m}</span>
                {/each}
              </div>

              <div class="forge-controls">
                <input
                  class="soul-input"
                  type="text"
                  bind:value={nextEpisodeTopicInput}
                  placeholder={`续写《${activeBible.title}》第 ${(activeBible.episodes?.length ?? 0) + 1} 集焦点（留空自动回收上集悬念）…`}
                />
                <button
                  type="button"
                  class="soul-btn is-primary"
                  onclick={() => activeBible && weaveEpisodeNow(activeBible.bible_id)}
                  disabled={Boolean(busyAction)}
                >
                  {busyAction === `weave:${activeBible.bible_id}` ? "连贯编织中…" : `续写正传 EP${String((activeBible.episodes?.length ?? 0) + 1).padStart(2, "0")}`}
                </button>
              </div>

              {#if activeBible.episodes?.length}
                <div class="episode-list">
                  {#each [...activeBible.episodes].reverse().slice(0, 3) as ep (ep.episode_id)}
                    <div class="episode-row">
                      <div class="spark-top">
                        <span class="chip is-live">{ep.episode_code} · 连贯分 {ep.continuity_score}</span>
                        <span class="chip is-quiet">母题：{ep.featured_motif}</span>
                      </div>
                      <b>{ep.episode_title}</b>
                      <p class="spark-line">{ep.continuity_callback}</p>
                      <blockquote class="spark-hook">“{ep.cantonese_hook_3s}”</blockquote>
                      <small class="spark-motif">下集伏笔：{ep.cliffhanger_seed}</small>
                      <div class="spark-btns">
                        <button
                          type="button"
                          class="mini-btn is-hot"
                          onclick={() => renderDirectLocalFilm({
                            title: ep.one_click_film_payload.title,
                            hook: ep.one_click_film_payload.hook,
                            thesis: ep.one_click_film_payload.thesis,
                            visual_motif: ep.one_click_film_payload.visual_motif,
                            sensory_palette: {
                              name: ep.one_click_film_payload.sensory_palette.name,
                              colors: ep.one_click_film_payload.sensory_palette.colors,
                              mood: ep.one_click_film_payload.sensory_palette.sound || "cinematic continuity",
                              camera: ep.one_click_film_payload.sensory_palette.lighting || "slow orbital dolly",
                            },
                            source_id: ep.one_click_film_payload.source_id,
                          })}
                          disabled={Boolean(busyAction)}
                        >
                          该集直出本地实片
                        </button>
                        <button
                          type="button"
                          class="mini-btn"
                          onclick={() => pushWan21Film({
                            title: ep.one_click_film_payload.title,
                            prompt: ep.wan21_visual_prompt,
                            film_id: ep.episode_id,
                          })}
                          disabled={Boolean(busyAction)}
                        >
                          直推 Wan 2.1 (:8188)
                        </button>
                      </div>
                    </div>
                  {/each}
                </div>
              {/if}
            </div>
          {/if}
        {:else}
          <div class="empty">
            <b>尚未锻造原创系列世界观</b>
            <span>输入系列名称并点击「锻造系列世界观圣经」，此后每一集都会自动继承视觉铁律与前集悬念伏笔。</span>
          </div>
        {/if}
      </div>
    </div>
  </section>

  <!-- 7. Phase 11: Multimodal Autonomous Aesthetic Self-Critic & Dual-Persona Soul Roundtable Podcast WAV Studio -->
  <section class="card aesthetic-podcast-card">
    <div class="card-h">
      <div>
        <h2>多模态自主审美自评<em> × 双人格灵魂圆桌播客 WAV 直出</em></h2>
        <p>直接检测本地实片的 PNG 光影反差/饱和度与 WAV 响度节奏并反哺进化提案；一键让两位灵枢内禀人格展开粤语圆桌交锋并直出可播放立体声 WAV 播客（已全面替代旧离线批量巡检脚本）。</p>
      </div>
      <span class="chip is-gold">
        实片 {aestheticHub?.summary.films_ready ?? recentFilms.length} · 自评 {aestheticHub?.summary.critiques_count ?? 0} · 播客 {aestheticHub?.summary.podcasts_count ?? 0}
      </span>
    </div>

    <div class="aesthetic-grid">
      <div class="aesthetic-pane">
        <div class="pane-head">
          <h3>物理像素 &amp; 声学审美自评器</h3>
          {#if activeCritique}
            <span class="chip is-live">评级 {activeCritique.grade} · {activeCritique.overall_score} 分</span>
          {/if}
        </div>
        <div class="forge-controls">
          <select class="soul-select" bind:value={critiqueFilmId} aria-label="选择要自评的本地实片">
            <option value="">自动选取最新本地实片</option>
            {#each recentFilms as f (f.film_id)}
              <option value={f.film_id}>{f.title} ({f.film_id})</option>
            {/each}
          </select>
          <button
            type="button"
            class="soul-btn is-primary"
            onclick={() => runAestheticCritique()}
            disabled={Boolean(busyAction) || !baseUrl}
          >
            {busyAction === "aesthetic-critique" ? "物理像素检测中…" : "执行多模态审美自评"}
          </button>
        </div>

        {#if activeCritique}
          <div class="critique-card">
            <div class="spark-top">
              <b>{activeCritique.film_title}</b>
              <span class="chip is-quiet">
                {activeCritique.physical_metrics.visual.frames_analyzed} 帧 PNG · {activeCritique.physical_metrics.acoustic.duration_sec}s WAV ({activeCritique.physical_metrics.acoustic.rms_db} dB) · {Math.round((activeCritique.physical_metrics.mp4_bytes || 0) / 1024)} KB MP4
              </span>
            </div>
            <div class="score-bars">
              <div class="score-row">
                <span>视觉张力</span>
                <div class="score-track"><div class="score-fill" style={`width:${activeCritique.scores.visual_tension}%`}></div></div>
                <b>{activeCritique.scores.visual_tension}</b>
              </div>
              <div class="score-row">
                <span>节奏密度</span>
                <div class="score-track"><div class="score-fill" style={`width:${activeCritique.scores.pacing_density}%`}></div></div>
                <b>{activeCritique.scores.pacing_density}</b>
              </div>
              <div class="score-row">
                <span>声音临场</span>
                <div class="score-track"><div class="score-fill" style={`width:${activeCritique.scores.acoustic_presence}%`}></div></div>
                <b>{activeCritique.scores.acoustic_presence}</b>
              </div>
              <div class="score-row">
                <span>灵魂辨识</span>
                <div class="score-track"><div class="score-fill" style={`width:${activeCritique.scores.soul_signature}%`}></div></div>
                <b>{activeCritique.scores.soul_signature}</b>
              </div>
            </div>
            <ul class="mutation-list">
              {#each activeCritique.next_cut_mutations as mut}
                <li>{mut}</li>
              {/each}
            </ul>
            {#if activeCritique.evolution_proposal_id}
              <p class="spark-motif">已自动入队待审批自主进化提案（安全面锁定 · User Track 零写入）</p>
            {/if}
          </div>
        {:else}
          <div class="empty">
            <b>尚未执行多模态实片自评</b>
            <span>先产出一条本地实片或六幕剧场作品，再点击「执行多模态审美自评」，璇玑 会亲自审视每一帧分镜与声学波形并提出下一版变异方案。</span>
          </div>
        {/if}
      </div>

      <div class="aesthetic-pane">
        <div class="pane-head">
          <h3>双人格灵魂圆桌播客工坊</h3>
          {#if activePodcast}
            <span class="chip is-gold">{activePodcast.pair_label} · {activePodcast.audio.duration_sec}s WAV</span>
          {/if}
        </div>
        <div class="forge-controls">
          <select class="soul-select" bind:value={podcastPairKey} aria-label="选择双人格搭档">
            {#if aestheticHub?.pairs?.length}
              {#each aestheticHub.pairs as pair (pair.key)}
                <option value={pair.key}>{pair.label}</option>
              {/each}
            {:else}
              <option value="rebel_vs_philosopher">破局逆行者 × 哲学守望者</option>
              <option value="alchemist_vs_architect">灵感炼金师 × 进化架构师</option>
              <option value="rebel_vs_alchemist">破局逆行者 × 灵感炼金师</option>
            {/if}
          </select>
          <input
            class="soul-input"
            type="text"
            bind:value={podcastTopicInput}
            placeholder="输入圆桌交锋议题（留空用粤港独立灵魂默认议题）…"
          />
          <button
            type="button"
            class="soul-btn is-primary"
            onclick={producePodcastNow}
            disabled={Boolean(busyAction) || !baseUrl}
          >
            {busyAction === "podcast-produce" ? "录制 WAV 中…" : "直出双人格圆桌播客 WAV"}
          </button>
        </div>

        {#if activePodcast}
          <div class="podcast-stage">
            <div class="podcast-cover">
              <div class="podcast-cover-orbit orbit-one"></div>
              <div class="podcast-cover-orbit orbit-two"></div>
              <div class="podcast-cover-copy">
                <span>神奇的按钮 · ORIGINAL PODCAST</span>
                <h4>{activePodcast.topic}</h4>
                <p>{activePodcast.hosts.map((host) => host.name).join(" × ") || activePodcast.pair_label}</p>
              </div>
              <div class="podcast-wave" aria-hidden="true">
                {#each [18, 32, 48, 27, 66, 42, 82, 35, 58, 24, 74, 43, 92, 30, 62, 38, 70, 25, 52, 34, 78] as height, i}
                  <i style={`--bar:${height}%`}></i>
                {/each}
              </div>
              <div class="podcast-cover-footer"><span>STEREO · ROUND TABLE</span><b>{Math.floor(activePodcast.audio.duration_sec / 60)}:{String(Math.floor(activePodcast.audio.duration_sec % 60)).padStart(2, "0")}</b></div>
            </div>
            <div class="spark-top">
              <b>《{activePodcast.topic}》</b>
              <div class="spark-btns">
                <button type="button" class="mini-btn is-hot" onclick={() => activePodcast && createPodcastShareCard(activePodcast)}>生成节目分享卡</button>
                <button type="button" class="mini-btn" onclick={() => activePodcast && sharePodcastEpisode(activePodcast)}>分享节目介绍</button>
                {#if activePodcastAudioId !== activePodcast.podcast_id || !activePodcastAudioUrl}
                  <button
                    type="button"
                    class="mini-btn is-hot"
                    onclick={() => activePodcast && loadPodcastAudio(activePodcast.podcast_id)}
                  >
                    重新载入节目音频
                  </button>
                {:else}
                  <a class="mini-btn is-hot podcast-download" href={activePodcastAudioUrl} download={`神奇的按钮-播客-${activePodcast.podcast_id}.wav`}>保存 WAV 成品</a>
                {/if}
                <button
                  type="button"
                  class="mini-btn"
                  onclick={() => activePodcast && speakPodcastRoundtable(activePodcast)}
                >
                  {isSpeaking && podcastSpeechEpisodeId === activePodcast.podcast_id ? (podcastSpeechPaused ? "继续双声线朗读" : "暂停双声线朗读") : "双声线朗读对谈"}
                </button>
                {#if isSpeaking && podcastSpeechEpisodeId === activePodcast.podcast_id}
                  <button type="button" class="mini-btn" onclick={stopVoicePlayback}>停止朗读</button>
                {/if}
              </div>
            </div>
            {#if activePodcastAudioId === activePodcast.podcast_id && activePodcastAudioUrl}
              <audio class="podcast-player" controls src={activePodcastAudioUrl}></audio>
            {/if}
            {#if podcastCardEpisodeId === activePodcast.podcast_id && podcastCardDataUrl}
              <div class="podcast-share-preview">
                <img src={podcastCardDataUrl} alt={`《${activePodcast.topic}》播客分享卡预览`} />
                <button type="button" class="mini-btn is-hot" onclick={savePodcastShareCard}>保存分享卡 SVG</button>
              </div>
            {/if}
            <div class="podcast-turns">
              {#each activePodcast.turns as turn (turn.turn)}
                <div class="podcast-turn" class:is-side-b={turn.side === "B"} class:is-speaking={activePodcastTurn === turn.turn - 1 && podcastSpeechEpisodeId === activePodcast.podcast_id}>
                  <span class="turn-speaker">{turn.speaker}</span>
                  <p>{turn.text}</p>
                </div>
              {/each}
            </div>
            <small class="spark-motif">本地 WAV：{activePodcast.wav_rel_path} · {Math.round(activePodcast.audio.bytes / 1024)} KB · SHA-256 {activePodcast.audio.sha256.slice(0, 14)}…</small>
          </div>
        {:else}
          <div class="empty">
            <b>尚未录制灵魂圆桌播客</b>
            <span>挑选一对性格迥异的灵枢人格并点击「直出双人格圆桌播客 WAV」，即可产出 6 轮锋利交锋实录与可播放立体声本地 WAV。</span>
          </div>
        {/if}
      </div>
    </div>
  </section>

  <!-- 8. Phase 12: Cross-Film Aesthetic DNA Genetics, Autonomous Critic Director's Cut & Sovereign Soul Archive -->
  <section class="card dna-director-card">
    <div class="card-h">
      <div>
        <h2>跨作品美学 DNA 遗传<em> × 自主审美导演重剪 v2 × 主权灵魂冷备</em></h2>
        <p>把高分实片的光影反差与节奏基因跨作品杂交遗传，由多模态自评结果自动驱动导演重剪实片并实测进化增幅；同步探测本地粤语/Piper ONNX 音色并支持一键导出无密钥 SHA-256 灵魂冷备（全面替换旧版工坊编辑器与备份脚本，旧代码 14/14 100% 清零）。</p>
      </div>
      <span class="chip is-live">
        TTS: {dnaVault?.local_tts.active_engine ?? "studio_harmonic_prosody"} · DNA {dnaVault?.summary.genomes_count ?? 0} · 重剪 {dnaVault?.summary.recuts_count ?? 0}
      </span>
    </div>

    <div class="aesthetic-grid">
      <div class="aesthetic-pane">
        <div class="pane-head">
          <h3>跨作品视觉 &amp; 声学 DNA 基因培育</h3>
          {#if activeGenome}
            <span class="chip is-gold">指纹 {activeGenome.dna_fingerprint}</span>
          {/if}
        </div>
        <div class="forge-controls">
          <input
            class="soul-input"
            type="text"
            bind:value={dnaNameInput}
            placeholder="美学 DNA 名称（留空自动生成代际基因名）…"
          />
          <input
            class="soul-input"
            type="text"
            bind:value={dnaMutationInput}
            placeholder="艺术变异种子（如：35mm 湿霓虹反差 + 1.8s 粤语呼吸快切）…"
          />
          <button
            type="button"
            class="soul-btn is-primary"
            onclick={breedDnaNow}
            disabled={Boolean(busyAction) || !baseUrl}
          >
            {busyAction === "dna-breed" ? "杂交培育 DNA 中…" : "培育跨作品美学 DNA"}
          </button>
        </div>

        {#if activeGenome}
          <div class="dna-card">
            <div class="spark-top">
              <b>{activeGenome.name}</b>
              <div class="dna-swatches">
                {#each activeGenome.sensory_palette.colors as hex}
                  <span class="dna-swatch" style={`background:${hex}`} title={hex}></span>
                {/each}
              </div>
            </div>
            <p class="spark-line"><b>变异种子：</b>{activeGenome.mutation_seed}</p>
            <p class="spark-line"><b>运镜语法：</b>{activeGenome.sensory_palette.camera}</p>
            <p class="spark-motif">目标反差 stddev {activeGenome.target_metrics.target_contrast_stddev} · 首帧快切 {activeGenome.target_metrics.opening_cut_sec}s · {activeGenome.target_metrics.sonic_signature}</p>
          </div>
        {:else}
          <div class="empty">
            <b>尚未培育跨作品美学 DNA</b>
            <span>点击「培育跨作品美学 DNA」，璇玑 会提取现有高分作品的视觉/声学特征并杂交出可跨作品遗传的专属基因。</span>
          </div>
        {/if}
      </div>

      <div class="aesthetic-pane">
        <div class="pane-head">
          <h3>自主审美驱动导演重剪 v2</h3>
          {#if activeRecut}
            <span class="chip is-live">
              {activeRecut.comparison.before_grade ?? "--"} {activeRecut.comparison.before_score} → {activeRecut.comparison.after_grade ?? "--"} {activeRecut.comparison.after_score} (Δ{activeRecut.comparison.score_delta >= 0 ? "+" : ""}{activeRecut.comparison.score_delta})
            </span>
          {/if}
        </div>
        <div class="forge-controls">
          <select class="soul-select" bind:value={recutFilmId} aria-label="选择要重剪的源实片">
            <option value="">自动重剪最新实片</option>
            {#each recentFilms as f (f.film_id)}
              <option value={f.film_id}>{f.title} ({f.film_id})</option>
            {/each}
          </select>
          <select class="soul-select" bind:value={recutDnaId} aria-label="选择注入的美学 DNA">
            <option value="">自动注入最新 DNA</option>
            {#each dnaVault?.genomes ?? [] as g (g.dna_id)}
              <option value={g.dna_id}>{g.name}</option>
            {/each}
          </select>
          <button
            type="button"
            class="soul-btn is-primary"
            onclick={runDirectorRecutNow}
            disabled={Boolean(busyAction) || !baseUrl}
          >
            {busyAction === "director-recut" ? "导演重剪渲染中…" : "执行自主审美导演重剪 v2"}
          </button>
        </div>

        {#if activeRecut}
          <div class="critique-card">
            <div class="spark-top">
              <b>{activeRecut.new_title}</b>
              <span class="chip is-quiet">遗传 DNA：{activeRecut.dna_name}</span>
            </div>
            <p class="spark-line">
              物理反差对比：{activeRecut.comparison.before_contrast} → <b>{activeRecut.comparison.after_contrast}</b>（Δ{activeRecut.comparison.contrast_delta >= 0 ? "+" : ""}{activeRecut.comparison.contrast_delta}）
            </p>
            <ul class="mutation-list">
              {#each activeRecut.applied_mutations as mut}
                <li>{mut}</li>
              {/each}
            </ul>
            <small class="spark-motif">重剪实片目录：{activeRecut.new_rel_dir ?? "--"}</small>
          </div>
        {:else}
          <div class="empty">
            <b>尚未执行自主审美导演重剪</b>
            <span>选中任一本地实片并点击「执行自主审美导演重剪 v2」，璇玑 会按多模态自评建议注入美学 DNA 重新出片并自动对比重剪前后得分。</span>
          </div>
        {/if}

        <div class="archive-bar">
          <input
            class="soul-input"
            type="text"
            bind:value={archiveLabelInput}
            placeholder="主权灵魂冷备标签（严禁含密钥与 User Track）…"
          />
          <button
            type="button"
            class="soul-btn"
            onclick={exportSoulArchiveNow}
            disabled={Boolean(busyAction) || !baseUrl}
          >
            {busyAction === "soul-archive" ? "打包验签中…" : "导出 SHA-256 灵魂冷备 ZIP"}
          </button>
        </div>
        {#if latestArchive}
          <small class="spark-motif">
            最新冷备：{latestArchive.zip_rel_path} · {latestArchive.file_count} 份灵魂资产 · {Math.round(latestArchive.bytes / 1024)} KB · SHA-256 {latestArchive.sha256.slice(0, 14)}…
          </small>
        {/if}
      </div>
    </div>
  </section>

  <!-- 9. Phase 13: Omnipotent 72 Transformations Skill Matrix & 4-Agent Creative Swarm Director -->
  <section class="card skills72-card">
    <div class="card-h">
      <div>
        <h2>神通广大 · 七十二变技能矩阵<em> × 自由合体进化 × 四维蜂群导演台</em></h2>
        <p>八大神通流派 × 每派九变 = 完整 72 项直连实机引擎的可执行神通（支持修为 LV.1→LV.9 成长、任意 2–3 变自由融合为永久「合体新变」、以及四位创作分身 SSE 实时协同导演 + 五声赛博立体声 WAV 原声直出）。</p>
      </div>
      <span class="chip is-gold">
        72 变全开 · 已觉醒 {skills72?.summary.awakened_skills ?? 0}/72 · 合体变 {skills72?.summary.custom_combos_count ?? 0} · 修为 {skills72?.summary.total_xp ?? 0} XP
      </span>
    </div>

    <div class="forge-controls">
      <input
        class="soul-input"
        type="text"
        bind:value={skillIntentInput}
        placeholder="施法意图或创作火种（例如：把本地 12GB 显卡炼成带粤语悬念与五声赛博配乐的爆款短片…）"
      />
      <input
        class="soul-input is-narrow"
        type="text"
        bind:value={skillSearch}
        placeholder="速搜 72 变（编号/名称/能力）…"
      />
      <button
        type="button"
        class="soul-btn is-primary"
        onclick={launchSwarmNow}
        disabled={Boolean(busyAction) || !baseUrl}
      >
        {busyAction === "72-swarm" ? "四维蜂群协同导演中…" : "召唤四维创作蜂群 (SSE + 原声 WAV)"}
      </button>
    </div>

    <div class="realm-tabs" role="tablist" aria-label="七十二变八大神通流派">
      <button
        type="button"
        class="realm-pill"
        class:is-active={selectedRealm === "all"}
        onclick={() => (selectedRealm = "all")}
      >
        全部 72 变
      </button>
      {#each skills72?.realms ?? [] as rm (rm.key)}
        <button
          type="button"
          class="realm-pill"
          class:is-active={selectedRealm === rm.key}
          style={`--rcolor:${rm.accent}`}
          onclick={() => (selectedRealm = rm.key)}
          title={rm.desc}
        >
          {rm.name}
        </button>
      {/each}
    </div>

    <div class="combo-forge-bar">
      <div class="combo-picks">
        <b>合体神通进化炉（已选 {selectedFuseCodes.length}/3）：</b>
        {#each selectedFuseCodes as code}
          <button type="button" class="mini-btn is-hot" onclick={() => toggleFuseCode(code)} title="点击移出合体槽">
            {code} ✕
          </button>
        {/each}
      </div>
      <input
        class="soul-input is-narrow"
        type="text"
        bind:value={comboNameInput}
        placeholder="自定义合体变名称（留空自动命名）…"
      />
      <button
        type="button"
        class="soul-btn is-accent"
        onclick={fuseComboNow}
        disabled={Boolean(busyAction) || !baseUrl || selectedFuseCodes.length < 2}
      >
        {busyAction === "72-fuse" ? "合体进化中…" : "合体进化为永久新变"}
      </button>
    </div>

    {#if (skills72?.combos ?? []).length > 0}
      <div class="combo-strip">
        {#each skills72?.combos.slice(0, 6) ?? [] as cb (cb.combo_id)}
          <button
            type="button"
            class="combo-chip-btn"
            onclick={() => castSkillNow(cb.combo_id)}
            disabled={Boolean(busyAction)}
            title={cb.synergy_lens}
          >
            ✦ {cb.name}（{cb.source_codes.join("+")}）· 点击施法
          </button>
        {/each}
      </div>
    {/if}

    {#if skills72}
      {@const query = skillSearch.trim().toLowerCase()}
      {@const visibleSkills = skills72.skills.filter((s) => {
        if (selectedRealm !== "all" && s.realm !== selectedRealm) return false;
        if (!query) return true;
        return (
          s.code.toLowerCase().includes(query) ||
          s.name.toLowerCase().includes(query) ||
          s.tagline.toLowerCase().includes(query) ||
          s.realm_name.toLowerCase().includes(query)
        );
      })}
      <div class="skills72-grid">
        {#each visibleSkills as sk (sk.code)}
          {@const inFuse = selectedFuseCodes.includes(sk.code)}
          <article class="skill72-tile" class:is-selected={inFuse} class:is-awakened={sk.casts > 0}>
            <div class="skill72-top">
              <span class="skill72-code">{sk.code} · {sk.element}</span>
              <span class="skill72-lv">LV.{sk.level}</span>
            </div>
            <div class="skill72-name">{sk.name}</div>
            <p class="skill72-desc">{sk.tagline}</p>
            <div class="skill72-actions">
              <button
                type="button"
                class="mini-btn is-hot"
                onclick={() => castSkillNow(sk.code)}
                disabled={Boolean(busyAction) || !baseUrl}
              >
                {busyAction === `cast:${sk.code}` ? "施法中…" : "施法"}
              </button>
              <button
                type="button"
                class="mini-btn"
                onclick={() => toggleFuseCode(sk.code)}
              >
                {inFuse ? "已入炉 ✓" : "+合体"}
              </button>
            </div>
          </article>
        {/each}
      </div>
    {/if}

    <div class="aesthetic-grid">
      <div class="aesthetic-pane">
        <div class="pane-head">
          <h3>最近施法显灵回执</h3>
          {#if activeCast}
            <span class="chip is-live">{activeCast.code} {activeCast.name} · LV.{activeCast.mastery.level}</span>
          {/if}
        </div>
        {#if activeCast}
          <div class="dna-card">
            <p class="spark-line"><b>施法成果：</b>{activeCast.outcome.summary ?? "已完成"}</p>
            <p class="spark-motif">
              流派：{activeCast.realm_name} · 元素：{activeCast.element} · 耗时 {activeCast.elapsed_ms}ms · 累计施法 {activeCast.mastery.casts} 次（{activeCast.mastery.xp} XP）
            </p>
            {#if activeCast.outcome.wav_rel_path}
              <small class="spark-motif">声景 WAV：{String(activeCast.outcome.wav_rel_path)}</small>
            {/if}
          </div>
        {:else}
          <div class="empty">
            <b>点击上方任意一变即可立刻显灵</b>
            <span>每一变均直连 璇玑 实机引擎（审片/重剪/DNA/播客/配乐/蜂群/护法审计）并持续累积修为等级。</span>
          </div>
        {/if}
      </div>

      <div class="aesthetic-pane">
        <div class="pane-head">
          <h3>四维创作蜂群导演台 × 五声赛博原声带</h3>
          {#if activeSwarm}
            <span class="chip is-gold">{activeSwarm.skill_names.join(" × ")}</span>
          {/if}
        </div>
        {#if liveSwarmAgents.length > 0 || activeSwarm}
          {@const shownAgents = liveSwarmAgents.length > 0 ? liveSwarmAgents : (activeSwarm?.agents ?? [])}
          <div class="swarm-agents-grid">
            {#each shownAgents as ag (ag.role_id)}
              <div class="swarm-agent-box" style={`--acolor:${ag.accent}`}>
                <div class="spark-top">
                  <b>{ag.role_name}</b>
                  <span class="chip is-quiet">{ag.deliverable_tag}</span>
                </div>
                <p class="spark-line"><b>{ag.headline}</b></p>
                <p class="spark-motif">{ag.contribution}</p>
              </div>
            {/each}
          </div>
          {#if activeSwarm && activeSwarm.wav_rel_path}
            <div class="archive-bar">
              <button
                type="button"
                class="mini-btn is-hot"
                onclick={() => activeSwarm && load72Audio(activeSwarm.swarm_id)}
              >
                播放五声赛博原声 WAV（{activeSwarm.audio?.duration_sec ?? "--"}s）
              </button>
              <small class="spark-motif">蓝图：{activeSwarm.blueprint_rel_path}</small>
            </div>
          {/if}
          {#if activeSwarmAudioUrl}
            <audio class="podcast-player" controls src={activeSwarmAudioUrl}></audio>
          {/if}
        {:else}
          <div class="empty">
            <b>四维创作蜂群待命中</b>
            <span>选好 2–3 招神通后点击「召唤四维创作蜂群」，狂想导演、视觉炼金师、声景作曲家与毒舌审片官将实时流式协同并直出立体声原声 WAV。</span>
          </div>
        {/if}
      </div>
    </div>

    <div class="aesthetic-pane chain-orchestrator-pane">
      <div class="pane-head">
        <h3>自然语言多步技能链编排器 (Phase 14 · Commander 托管)</h3>
        <span class="chip is-gold">已执行链 {skills72?.summary?.chains_count ?? 0} 条</span>
      </div>
      <div class="chain-controls-row">
        <select class="select" bind:value={selectedChainPreset}>
          <option value="">自然语言智能路由（自动匹配 72 变）</option>
          {#each skills72?.chain_presets ?? [] as pr (pr.key)}
            <option value={pr.key}>{pr.name}（{pr.codes.join(" → ")}）</option>
          {/each}
        </select>
        <input
          class="input"
          type="text"
          bind:value={chainGoalInput}
          placeholder="输入自然语言任务，例如：做一条带粤语配乐和四平台宣发包的东方赛博短片，或体检显存与安全红线…"
        />
        <select class="select" style="max-width: 112px" bind:value={chainMaxSteps}>
          <option value={2}>2 步链</option>
          <option value={3}>3 步链</option>
          <option value={4}>4 步链</option>
          <option value={5}>5 步链</option>
        </select>
        <button
          type="button"
          class="mini-btn"
          disabled={Boolean(busyAction)}
          onclick={() => previewSkillChainNow()}
        >
          {busyAction === "72-chain-plan" ? "规划中…" : "预览编排方案"}
        </button>
        <button
          type="button"
          class="mini-btn is-hot"
          disabled={Boolean(busyAction)}
          onclick={() => executeSkillChainNow()}
        >
          {busyAction === "72-chain" ? "流式执行中…" : "一键执行技能链 (SSE)"}
        </button>
      </div>

      {#if previewedChainPlan}
        <div class="chain-plan-strip">
          {#each previewedChainPlan.steps as ps (ps.step_index)}
            <span class="chip is-quiet">
              {ps.step_index}. {ps.code} {ps.name}（{ps.realm_name}）
            </span>
          {/each}
        </div>
      {/if}

      {#if liveChainSteps.length > 0 || activeChain}
        {@const shownSteps = liveChainSteps.length > 0 ? liveChainSteps : (activeChain?.steps ?? [])}
        <div class="chain-steps-timeline">
          {#each shownSteps as st (st.step_index)}
            <div class="chain-step-card">
              <div class="spark-top">
                <b>Step {st.step_index} · {st.code} {st.name}</b>
                <span class="chip is-quiet">{st.realm_name} · LV.{st.mastery_level} · {st.elapsed_ms}ms</span>
              </div>
              <p class="spark-line">{st.summary}</p>
              <small class="spark-motif">路由依据：{st.reason} · 引擎：{st.engine}</small>
            </div>
          {/each}
        </div>
        {#if activeChain}
          <div class="archive-bar">
            <small class="spark-motif">
              报告：{activeChain.report_rel_path} · SHA-256：{activeChain.manifest_sha256.slice(0, 14)}… · 总耗时 {activeChain.elapsed_ms}ms
              {#if activeChain.gpu_stage_receipt?.wan21_ready}
                · Wan 2.1 ({activeChain.gpu_stage_receipt.recommended_tier}) 就绪
              {/if}
            </small>
            {#if activeChain.primary_audio_id && activeChain.primary_wav_rel_path}
              <button
                type="button"
                class="mini-btn is-hot"
                onclick={() => activeChain?.primary_audio_id && load72Audio(activeChain.primary_audio_id)}
              >
                播放技能链配乐 WAV
              </button>
            {/if}
          </div>
        {/if}
      {:else}
        <div class="empty">
          <b>多步技能链编排器就绪</b>
          <span>支持选择 5 套高频预设链路（含 12GB Wan 2.1 一键链式出片）或输入一句中文任务，自动串联上下文并输出带 SHA-256 指纹的 Markdown 报告。</span>
        </div>
      {/if}

      <div class="tpl-save-bar">
        <input
          class="input"
          type="text"
          bind:value={templateNameInput}
          placeholder="保存为我的永久技能链模板名（例如：深夜粤语赛博出片流）"
        />
        <label class="wan21-toggle">
          <input type="checkbox" bind:checked={autoWan21Stage} />
          <span>自动联动 12GB Wan 2.1 工作流</span>
        </label>
        <button
          type="button"
          class="mini-btn"
          disabled={Boolean(busyAction)}
          onclick={() => saveChainTemplateNow()}
        >
          {busyAction === "72-tpl-save" ? "保存中…" : "保存为自定义模板"}
        </button>
      </div>

      {#if (skills72?.chain_templates?.length ?? 0) > 0}
        <div class="chain-plan-strip">
          {#each skills72?.chain_templates ?? [] as tpl (tpl.template_id)}
            <button
              type="button"
              class="mini-btn"
              disabled={Boolean(busyAction)}
              onclick={() => executeSkillChainNow({ template_id: tpl.template_id, auto_wan21_stage: tpl.auto_wan21_stage })}
            >
              ▶ {tpl.name}（{tpl.codes.join("→")} · 已跑 {tpl.run_count} 次）
            </button>
          {/each}
        </div>
      {/if}
    </div>

    {#if skills72?.evolution_radar}
      {@const evo = skills72.evolution_radar}
      <div class="aesthetic-pane evo-radar-pane">
        <div class="pane-head">
          <h3>八大流派修为雷达 × 自主进化引擎推荐 (Phase 15)</h3>
          <span class="chip is-gold">总觉醒 {evo.awakened_skills}/{evo.total_skills}（{evo.awakening_pct}%）· 总修为 {evo.total_xp} XP</span>
        </div>
        <div class="realm-radar-grid">
          {#each evo.realm_radar as rr (rr.key)}
            <div class="realm-radar-item" style={`--rcolor:${rr.accent}`}>
              <div class="spark-top">
                <b>{rr.name}</b>
                <span>{rr.awakened}/{rr.total} ({rr.coverage_pct}%)</span>
              </div>
              <div class="radar-bar-track">
                <div class="radar-bar-fill" style={`width:${Math.max(4, rr.coverage_pct)}%`}></div>
              </div>
            </div>
          {/each}
        </div>
        <div class="evo-rec-grid">
          <div class="chain-step-card">
            <div class="spark-top">
              <b>推荐下一招：{evo.recommendations.next_skill.code} {evo.recommendations.next_skill.name}</b>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => castSkillNow(evo.recommendations.next_skill.code)}
              >
                一键施展
              </button>
            </div>
            <small class="spark-motif">{evo.recommendations.next_skill.reason}</small>
          </div>
          <div class="chain-step-card">
            <div class="spark-top">
              <b>推荐跨派合体：{evo.recommendations.next_combo.suggested_name}</b>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => fuseRecommendedComboNow()}
              >
                一键合体
              </button>
            </div>
            <small class="spark-motif">{evo.recommendations.next_combo.reason}</small>
          </div>
          <div class="chain-step-card">
            <div class="spark-top">
              <b>推荐实战技能链：{evo.recommendations.next_chain.name}</b>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => executeSkillChainNow({ preset: evo.recommendations.next_chain.preset_key })}
              >
                一键开跑
              </button>
            </div>
            <small class="spark-motif">{evo.recommendations.next_chain.reason}</small>
          </div>
        </div>
      </div>
    {/if}

    <div class="aesthetic-pane arena-pack-pane">
      <div class="pane-head">
        <h3>72 变 A/B 技能链赛马评审台 × 便携技能包迁移 (Phase 16)</h3>
        <span class="chip is-gold">赛马 {skills72?.summary?.arenas_count ?? 0} 场 · 技能包 {skills72?.summary?.packs_count ?? 0} 份</span>
      </div>
      <div class="arena-controls-row">
        <input
          class="input"
          type="text"
          bind:value={arenaGoalInput}
          placeholder="输入同题赛马创作目标（留空沿用技能链输入框目标）"
        />
        <select class="select" bind:value={arenaPresetA}>
          {#each skills72?.chain_presets ?? [] as pr (pr.key)}
            <option value={pr.key}>Arm A: {pr.name}</option>
          {/each}
        </select>
        <select class="select" bind:value={arenaPresetB}>
          {#each skills72?.chain_presets ?? [] as pr (pr.key)}
            <option value={pr.key}>Arm B: {pr.name}</option>
          {/each}
        </select>
        <button
          type="button"
          class="mini-btn is-hot"
          disabled={Boolean(busyAction)}
          onclick={() => runSkillArenaNow()}
        >
          {busyAction === "72-arena" ? "赛马评审中…" : "启动 A/B 赛马评审"}
        </button>
      </div>

      {#if activeArena}
        <div class="arena-versus-grid">
          <div class="chain-step-card" class:is-winner={activeArena.winner_arm === "A"}>
            <div class="spark-top">
              <b>Arm A · {activeArena.arm_a.label}</b>
              <span class="chip" class:is-gold={activeArena.winner_arm === "A"}>
                {activeArena.arm_a.score.total_score} 分 {activeArena.winner_arm === "A" ? "★ 胜出" : ""}
              </span>
            </div>
            <small class="spark-motif">{activeArena.arm_a.skill_codes.join(" → ")} · {activeArena.arm_a.elapsed_ms}ms</small>
            <small class="spark-motif">
              产出 {activeArena.arm_a.score.dimensions.asset_completeness} · 流派 {activeArena.arm_a.score.dimensions.realm_diversity} · 速度 {activeArena.arm_a.score.dimensions.execution_efficiency} · 主权 {activeArena.arm_a.score.dimensions.sovereign_integrity}
            </small>
          </div>
          <div class="chain-step-card" class:is-winner={activeArena.winner_arm === "B"}>
            <div class="spark-top">
              <b>Arm B · {activeArena.arm_b.label}</b>
              <span class="chip" class:is-gold={activeArena.winner_arm === "B"}>
                {activeArena.arm_b.score.total_score} 分 {activeArena.winner_arm === "B" ? "★ 胜出" : ""}
              </span>
            </div>
            <small class="spark-motif">{activeArena.arm_b.skill_codes.join(" → ")} · {activeArena.arm_b.elapsed_ms}ms</small>
            <small class="spark-motif">
              产出 {activeArena.arm_b.score.dimensions.asset_completeness} · 流派 {activeArena.arm_b.score.dimensions.realm_diversity} · 速度 {activeArena.arm_b.score.dimensions.execution_efficiency} · 主权 {activeArena.arm_b.score.dimensions.sovereign_integrity}
            </small>
          </div>
        </div>
        <div class="archive-bar">
          <small class="spark-motif">
            裁决报告：{activeArena.verdict_rel_path} · SHA-256：{activeArena.arena_sha256.slice(0, 14)}… · 领先 +{activeArena.score_delta} 分
          </small>
          <button
            type="button"
            class="mini-btn is-hot"
            disabled={Boolean(busyAction)}
            onclick={() => saveArenaWinnerAsTemplateNow()}
          >
            将优胜 Arm {activeArena.winner_arm} 存为永久模板
          </button>
        </div>
      {/if}

      <div class="tpl-save-bar">
        <input
          class="input"
          type="text"
          bind:value={packLabelInput}
          placeholder="无密文便携 72 变技能包标签（例如：my-cyber-skills-v1）"
        />
        <label class="wan-toggle"><input type="checkbox" bind:checked={packIncCombos} /> 合体变</label>
        <label class="wan-toggle"><input type="checkbox" bind:checked={packIncTemplates} /> 模板</label>
        <label class="wan-toggle"><input type="checkbox" bind:checked={packIncCustomMaterials} /> 自炼灵材 M17+</label>
        <label class="wan-toggle"><input type="checkbox" bind:checked={packIncElixirs} /> 生机灵丹</label>
        <label class="wan-toggle"><input type="checkbox" bind:checked={packIncMixes} /> 多灵材混音</label>
        <small class="spark-motif">
          {#if latestSkillPack}
            最新包：{latestSkillPack.zip_rel_path}（{latestSkillPack.combos_count} 合体 + {latestSkillPack.templates_count} 模板 + {latestSkillPack.custom_materials_count ?? 0} 灵材 + {latestSkillPack.elixirs_count ?? 0} 丹方 + {latestSkillPack.mixes_count ?? 0} 混音 · SHA-256 {latestSkillPack.zip_sha256.slice(0, 10)}…）
          {:else}
            自动排除 .env / 密钥与 User Track，可按需勾选导出模块 (Phase 26)
          {/if}
        </small>
        <button
          type="button"
          class="mini-btn"
          disabled={Boolean(busyAction)}
          onclick={() => export72SkillPackNow()}
        >
          {busyAction === "72-pack-export" ? "打包中…" : "按勾选导出便携包 (.zip)"}
        </button>
      </div>

      <div class="grimoire-import-grid">
        <div class="chain-step-card">
          <div class="spark-top">
            <b>离线 72 变总谱图鉴 × 统一创作展厅 (Phase 17)</b>
            <span class="chip is-quiet">零外网单文件 HTML</span>
          </div>
          <div class="tpl-save-bar" style="border-top:none;padding-top:2px;">
            <input
              class="input"
              type="text"
              bind:value={grimoireTitleInput}
              placeholder="自定义图鉴标题（留空默认：璇玑 七十二变总谱图鉴 × 创作展厅）"
            />
            <button
              type="button"
              class="mini-btn is-hot"
              disabled={Boolean(busyAction)}
              onclick={() => generate72GrimoireNow()}
            >
              {busyAction === "72-grimoire" ? "生成中…" : "生成离线图鉴展厅 (.html)"}
            </button>
            <button
              type="button"
              class="mini-btn"
              disabled={Boolean(busyAction)}
              onclick={() => previewLatestGrimoireInApp(false)}
            >
              {busyAction === "72-grimoire-view" ? "载入中…" : "桌面端直览展厅"}
            </button>
            <button
              type="button"
              class="mini-btn"
              disabled={Boolean(busyAction)}
              onclick={() => previewLatestGrimoireInApp(true)}
            >
              新窗口打开
            </button>
          </div>
          <small class="spark-motif">
            {#if latestGrimoire}
              最新展厅：{latestGrimoire.latest_rel_path}（{Math.round(latestGrimoire.html_bytes / 1024)} KB · 含 {latestGrimoire.skills_count} 变/{latestGrimoire.combos_count} 合体/{latestGrimoire.templates_count} 模板/{latestGrimoire.arenas_count} 赛马 · SHA-256 {latestGrimoire.html_sha256.slice(0, 10)}…）
            {:else}
              一键汇总 72 变修为、珍稀灵材典藏、合体变、模板库与 A/B 赛马战报为可直接预览的离线暗金交互图鉴
            {/if}
          </small>
        </div>

        <div class="chain-step-card">
          <div class="spark-top">
            <b>前端直传导入 72 变便携技能包 (.json)</b>
            <label class="mini-btn" style="cursor:pointer;">
              选择 .json 文件
              <input type="file" accept=".json,application/json" style="display:none;" onchange={(e) => onPackFileSelected(e)} />
            </label>
          </div>
          <textarea
            class="input pack-json-area"
            rows="2"
            bind:value={importPackJsonText}
            placeholder="或直接粘贴 muse_72_skill_pack.json 内容（自动校验 T01–T72 白名单并按指纹去重）"
          ></textarea>
          <div class="archive-bar">
            <small class="spark-motif">仅写入 Agent Track · 严禁导入密钥</small>
            <button
              type="button"
              class="mini-btn is-hot"
              disabled={Boolean(busyAction) || !importPackJsonText.trim()}
              onclick={() => import72SkillPackJsonNow()}
            >
              {busyAction === "72-pack-import" ? "导入中…" : "导入技能包 JSON"}
            </button>
          </div>
        </div>
      </div>

      {#if showGrimoirePreview && grimoirePreviewHtml}
        <div class="grimoire-preview-box">
          <div class="spark-top">
            <b>离线 72 变灵境总谱图鉴 · 桌面端直览视窗</b>
            <button type="button" class="mini-btn" onclick={() => { showGrimoirePreview = false; }}>
              收起直览
            </button>
          </div>
          <iframe
            class="grimoire-iframe"
            title="璇玑 离线 72 变灵境总谱图鉴展厅"
            sandbox="allow-scripts"
            srcdoc={grimoirePreviewHtml}
          ></iframe>
        </div>
      {/if}

      <div class="spirit-realm-pane">
        <div class="spark-top">
          <b>修仙幻境境界 × 世间罕有灵材宝库 × 灵潮采气 (Phase 18)</b>
          {#if cultivationRealm}
            <span class="chip is-gold">
              {cultivationRealm.current_realm.name} · 总灵力 {cultivationRealm.spirit_power} · {cultivationRealm.active_tide.name} ({cultivationRealm.active_tide.spirit_tide_index})
            </span>
          {/if}
        </div>

        {#if cultivationRealm}
          <div class="spirit-hero-grid">
            <div class="chain-step-card spirit-realm-card">
              <div class="spark-top">
                <b>当前幻境：{cultivationRealm.current_realm.name}（第 {cultivationRealm.current_realm.stage}/9 重）</b>
                <span class="chip is-live">进阶 {cultivationRealm.progress_pct}%</span>
              </div>
              <div class="radar-bar">
                <div class="radar-bar-fill" style={`width:${Math.max(5, cultivationRealm.progress_pct)}%;background:${cultivationRealm.current_realm.aura_color}`}></div>
              </div>
              <small class="spark-motif">
                {cultivationRealm.current_realm.motto}
                {#if cultivationRealm.next_realm}
                  · 距下一境「{cultivationRealm.next_realm.name}」还需 {cultivationRealm.power_to_next} 灵力
                {/if}
              </small>
            </div>

            <div class="chain-step-card spirit-tide-card">
              <div class="spark-top">
                <b>活跃灵潮：{cultivationRealm.active_tide.name}</b>
                <span class="chip is-quiet">涌动指数 {cultivationRealm.active_tide.spirit_tide_index}/99</span>
              </div>
              <p class="spark-line">{cultivationRealm.active_tide.vitality_phrase}</p>
              <small class="spark-motif">
                已解锁珍稀灵材 {cultivationRealm.unlocked_materials_count}/{cultivationRealm.total_materials_count} 味 · 全部创作均注入生机与希望意象
              </small>
            </div>
          </div>

          <div class="spirit-materials-strip">
            {#each cultivationRealm.materials as mat (mat.code)}
              <button
                type="button"
                class={`spirit-mat-chip ${selectedMaterialCode === mat.code ? "is-selected" : ""} ${elixirMaterialCodes.includes(mat.code) ? "in-furnace" : ""}`}
                onclick={() => toggleElixirMaterial(mat.code)}
                title={`${mat.vitality_note}｜${mat.visual_palette}（点击选中并加入炼丹炉 2–3 味槽位）`}
              >
                <span class="mat-code">{mat.code}{mat.custom ? "·自炼" : ""} · {mat.grade}{elixirMaterialCodes.includes(mat.code) ? " · 入炉" : ""}</span>
                <b>{mat.name}</b>
                <small>{mat.element}行 · +{mat.aura_power}灵力 · {mat.sonic_freq_hz}Hz</small>
              </button>
            {/each}
          </div>
          <div class="archive-bar">
            <small class="spark-motif">
              当前选中灵材：{selectedMaterialCode || "M01"} · 点击右侧按钮即时合成 22050Hz 立体声泛音试听 (Phase 25)
            </small>
            <button
              type="button"
              class="mini-btn"
              disabled={Boolean(busyAction)}
              onclick={() => previewMaterialSoundscapeNow(selectedMaterialCode || "M01")}
            >
              {busyAction === `mat-preview:${selectedMaterialCode || "M01"}` ? "合成声景中…" : `试听 ${selectedMaterialCode || "M01"} 灵材声景 (WAV)`}
            </button>
          </div>
          {#if activeMatPreview}
            <div class="archive-bar">
              <small class="spark-motif">
                灵材声景预览：{activeMatPreview.material.code}「{activeMatPreview.material.name}」（{activeMatPreview.material.sonic_freq_hz}Hz · {activeMatPreview.audio.duration_sec}s · SHA-256 {activeMatPreview.audio.sha256.slice(0, 12)}…）
              </small>
              <audio class="swarm-audio" controls src={activeMatPreview.data_url}></audio>
            </div>
          {/if}

          <div class="spirit-actions-grid">
            <div class="chain-step-card">
              <div class="spark-top">
                <b>汇聚灵潮采气 × 合成 22050Hz 立体声生机音轨</b>
                <span class="chip is-quiet">已选 {selectedMaterialCode}</span>
              </div>
              <div class="tpl-save-bar" style="border-top:none;padding-top:2px;">
                <input
                  class="input"
                  type="text"
                  bind:value={tideFocusInput}
                  placeholder="输入本次灵潮采气聚焦的创作意图（留空自动汇聚所选珍稀灵材与当前灵潮）"
                />
                <button
                  type="button"
                  class="mini-btn is-hot"
                  disabled={Boolean(busyAction)}
                  onclick={() => harvestSpiritTideNow()}
                >
                  {busyAction === "72-spirit-tide" ? "采气合成中…" : "一键灵潮采气"}
                </button>
              </div>
              {#if activeTide}
                <div class="archive-bar">
                  <small class="spark-motif">
                    最新采气：{activeTide.material_name}({activeTide.material_grade}) × {activeTide.tide_name} · 共鸣 {activeTide.resonant_skill_code} {activeTide.resonant_skill_name}
                  </small>
                  <button type="button" class="mini-btn" onclick={() => playTideAudioNow(activeTide?.audio_id || "")}>
                    试听生机 WAV
                  </button>
                </div>
              {/if}
              {#if activeTideAudioUrl}
                <audio class="swarm-audio" controls src={activeTideAudioUrl}></audio>
              {/if}
            </div>

            <div class="chain-step-card">
              <div class="spark-top">
                <b>多集连贯 72 变跨集自动化编排器</b>
                <span class="chip is-quiet">2–6 集伏笔接力</span>
              </div>
              <div class="series-controls-row">
                <input
                  class="input"
                  type="text"
                  bind:value={seriesTitleInput}
                  placeholder="系列正传名称（例如：扶桑灵潮纪 · 东方生机修仙宇宙）"
                />
                <select class="input" bind:value={seriesEpisodesCount}>
                  <option value={2}>2 集迷你篇</option>
                  <option value={3}>3 集三部曲</option>
                  <option value={4}>4 集四季篇</option>
                  <option value={5}>5 集五行篇</option>
                  <option value={6}>6 集史诗篇</option>
                </select>
                <button
                  type="button"
                  class="mini-btn is-hot"
                  disabled={Boolean(busyAction)}
                  onclick={() => runSeries72ScheduleNow()}
                >
                  {busyAction === "72-series" ? "跨集编排中…" : "一键跨集编排"}
                </button>
              </div>
              {#if activeSeries}
                <div class="series-ep-list">
                  <small class="spark-motif">
                    最新系列：《{activeSeries.title}》（{activeSeries.episodes_count} 集 · {activeSeries.total_skill_casts} 步施法 · {activeSeries.elapsed_ms}ms · SHA-256 {activeSeries.manifest_sha256.slice(0, 10)}…）
                  </small>
                  {#each activeSeries.episodes.slice(0, 4) as ep (ep.episode)}
                    <div class="series-ep-row">
                      <b>第{ep.episode}集 · {ep.arc_label}</b>
                      <span>{ep.material_code} {ep.material_name} · {ep.skill_codes.join(" → ")}</span>
                    </div>
                  {/each}
                </div>
              {/if}
            </div>
          </div>

          <div class="chain-step-card elixir-furnace-card">
            <div class="spark-top">
              <b>灵材炼丹融合工坊 · 2–3 味珍稀灵材 × 72 变炼制生机灵丹 (Phase 19)</b>
              <span class="chip is-gold">入炉灵材：{elixirMaterialCodes.join(" + ")}</span>
            </div>
            <div class="elixir-controls-row">
              <input
                class="input"
                type="text"
                bind:value={elixirNameInput}
                placeholder="自定义灵丹名（留空自动生成九转仙丹/紫霄神丹名号）"
              />
              <select class="input" bind:value={elixirSkillCode}>
                <option value="T20">T20 法天象地（9:16 实片）</option>
                <option value="T22">T22 移星换斗（美学 DNA）</option>
                <option value="T31">T31 绕梁三日（五声配乐）</option>
                <option value="T01">T01 身外化身（四维蜂群）</option>
                <option value="T37">T37 梦笔生花（清醒梦）</option>
                <option value="T09">T09 齐天大圣（超级剧场）</option>
              </select>
              <label class="wan-toggle">
                <input type="checkbox" bind:checked={elixirAutoRenderFilm} />
                同步直出 9:16 实片包
              </label>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => refineSpiritElixirNow()}
              >
                {busyAction === "72-elixir" ? "开炉炼丹中…" : "开炉炼丹"}
              </button>
            </div>
            {#if activeElixir}
              <div class="archive-bar">
                <small class="spark-motif">
                  最新成丹：《{activeElixir.name}》（{activeElixir.grade} · 灵力 {activeElixir.elixir_power} · {activeElixir.material_names.join(" + ")} × {activeElixir.skill_code}
                  {#if activeElixir.film?.rel_dir}
                    · 实片 {activeElixir.film.rel_dir}
                  {/if}
                  · SHA-256 {activeElixir.manifest_sha256.slice(0, 10)}…）
                </small>
                <button type="button" class="mini-btn" onclick={() => playTideAudioNow(activeElixir?.audio_id || "")}>
                  试听丹鸣 WAV
                </button>
                <button
                  type="button"
                  class="mini-btn is-hot"
                  disabled={Boolean(busyAction)}
                  onclick={() => dispatchElixirWan21Now(activeElixir?.elixir_id || "")}
                >
                  {busyAction === "72-elixir-wan21" ? "直推 Wan 2.1 中…" : "直推 12GB Wan 2.1"}
                </button>
              </div>
            {/if}
            <div class="archive-bar">
              <label class="wan-toggle">
                <input type="checkbox" bind:checked={elixirWan21Live} />
                直推时实时提交本机 ComfyUI :8188（默认仅生成 12GB 安全工作流 JSON）
              </label>
              {#if !activeElixir}
                <button
                  type="button"
                  class="mini-btn"
                  disabled={Boolean(busyAction)}
                  onclick={() => dispatchElixirWan21Now("")}
                >
                  {busyAction === "72-elixir-wan21" ? "直推 Wan 2.1 中…" : "一键启丹直推 12GB Wan 2.1"}
                </button>
              {/if}
            </div>
            {#if activeElixirWan21}
              <div class="archive-bar">
                <small class="spark-motif">
                  最新 Wan 2.1 灵丹调度：《{activeElixirWan21.elixir_name}》（档位 {activeElixirWan21.resolved_tier} · {activeElixirWan21.comfyui_status} · 工作流 {activeElixirWan21.workflow_file || "已就绪"} · SHA-256 {activeElixirWan21.manifest_sha256.slice(0, 10)}…）
                </small>
              </div>
            {/if}
            {#if activeElixirAudioUrl}
              <audio class="swarm-audio" controls src={activeElixirAudioUrl}></audio>
            {/if}
          </div>

          {#if spiritMilestones}
            <div class="chain-step-card milestones-hall-card">
              <div class="spark-top">
                <b>灵境十重里程碑成就殿堂 · Phase 20（已达成 {spiritMilestones.unlocked_count} / {spiritMilestones.total_count} · {spiritMilestones.completion_pct}%）</b>
                <span class="chip is-gold">成就奖励灵力 +{spiritMilestones.bonus_spirit_power}</span>
              </div>
              <div class="realm-progress-track">
                <div
                  class="realm-progress-fill"
                  style={`width:${Math.max(4, spiritMilestones.completion_pct)}%;background:linear-gradient(90deg,#f5c542,#34d399);`}
                ></div>
              </div>
              {#if spiritMilestones.next_milestone}
                <small class="spark-motif">
                  下一项冲刺成就：{spiritMilestones.next_milestone.icon} {spiritMilestones.next_milestone.name}（{spiritMilestones.next_milestone.current_value}/{spiritMilestones.next_milestone.target_value}）— {spiritMilestones.next_milestone.description}
                </small>
              {/if}
              <div class="milestones-grid">
                {#each spiritMilestones.items as ms}
                  <div class={`milestone-item ${ms.unlocked ? "is-unlocked" : ""}`}>
                    <div class="spark-top">
                      <b>{ms.icon} {ms.name}</b>
                      <span class="mat-code">{ms.tier} · {ms.unlocked ? "已达成" : `${ms.current_value}/${ms.target_value}`}</span>
                    </div>
                    <small>{ms.description}</small>
                    <div class="realm-progress-track">
                      <div
                        class="realm-progress-fill"
                        style={`width:${Math.max(4, ms.progress_pct)}%;background:${ms.unlocked ? "#34d399" : "#f5c542"};`}
                      ></div>
                    </div>
                  </div>
                {/each}
              </div>
            </div>
          {/if}

          <div class="chain-step-card nine-palace-card">
            <div class="spark-top">
              <b>每日灵机签筒 × 一键九宫灵境交响大成 · Phase 22（7 阶实时 SSE + 四平台主权宣发包）</b>
              {#if spiritOracle}
                <span class="chip is-gold">{spiritOracle.omen}</span>
              {/if}
            </div>
            {#if spiritOracle}
              <div class="oracle-strip">
                <div class="spark-top">
                  <b>今日灵签：{spiritOracle.triad_material_names.join(" + ")} × {spiritOracle.skills.map((s) => `${s.code}${s.name}`).join(" · ")}</b>
                  <span class="mat-code">{spiritOracle.active_tide_name}</span>
                </div>
                <small class="spark-motif">{spiritOracle.creative_lens} · 色板：{spiritOracle.blended_palette}</small>
                <div class="archive-bar">
                  <button
                    type="button"
                    class="mini-btn"
                    disabled={Boolean(busyAction)}
                    onclick={() => drawSpiritOracleNow()}
                  >
                    {busyAction === "72-oracle" ? "摇签中…" : "再摇一签"}
                  </button>
                  <button
                    type="button"
                    class="mini-btn is-hot"
                    disabled={Boolean(busyAction)}
                    onclick={() => runNinePalaceSymphonyNow(true)}
                  >
                    {busyAction === "72-grand-symphony" ? "七阶大成运转中…" : "以此签直启九宫交响"}
                  </button>
                </div>
              </div>
            {/if}
            <div class="elixir-controls-row">
              <input
                class="input"
                type="text"
                bind:value={ninePalaceTopicInput}
                placeholder="输入九宫灵境交响主题（留空自动采用今日灵签主题）"
              />
              <label class="wan-toggle">
                <input type="checkbox" bind:checked={ninePalaceRenderFilm} />
                含 9:16 本地实片直出
              </label>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => runNinePalaceSymphonyNow(false)}
              >
                {busyAction === "72-grand-symphony" ? "七阶运转中…" : "一键九宫灵境大成"}
              </button>
            </div>
            {#if busyAction === "72-grand-symphony" && liveNinePalaceStages.length > 0}
              <div class="series-ep-list">
                {#each liveNinePalaceStages as st}
                  <div class="series-ep-row">
                    <b>SSE 第 {st.stage} 阶 · {st.name}</b>
                    <span>{st.detail}</span>
                  </div>
                {/each}
              </div>
            {:else if activeNinePalace}
              <div class="archive-bar">
                <small class="spark-motif">
                  最新九宫大成：《{activeNinePalace.topic}》（{activeNinePalace.elixir_grade} · Wan 2.1 {activeNinePalace.wan21_tier}
                  {#if activeNinePalace.publish_pack?.pack_id}
                    · 宣发包 {activeNinePalace.publish_pack.pack_id} {approvedPackIds[activeNinePalace.publish_pack.pack_id] ? "已人工签批" : "人工签批待发"}
                  {/if}
                  · {activeNinePalace.elapsed_ms}ms · SHA-256 {activeNinePalace.manifest_sha256.slice(0, 10)}…）
                </small>
                {#if activeNinePalace.elixir_audio_id}
                  <button type="button" class="mini-btn" onclick={() => playTideAudioNow(activeNinePalace?.elixir_audio_id || "")}>
                    听丹鸣 WAV
                  </button>
                {/if}
                {#if activeNinePalace.publish_pack?.pack_id}
                  <button
                    type="button"
                    class="mini-btn"
                    disabled={Boolean(busyAction) || Boolean(approvedPackIds[activeNinePalace.publish_pack.pack_id])}
                    onclick={() => approvePackByIdNow(activeNinePalace?.publish_pack?.pack_id || "")}
                  >
                    {approvedPackIds[activeNinePalace.publish_pack.pack_id] ? "已人工签批" : "一键人工签批宣发包"}
                  </button>
                {/if}
                <button
                  type="button"
                  class="mini-btn is-hot"
                  disabled={Boolean(busyAction)}
                  onclick={() => packageSymphonyZipNow(activeNinePalace?.symphony_id || "")}
                >
                  {busyAction === "72-release-zip" ? "打包 ZIP 中…" : "打包下载离线主权 ZIP"}
                </button>
                <button type="button" class="mini-btn" onclick={() => previewLatestGrimoireNow()}>
                  直览全息典籍
                </button>
              </div>
              <div class="series-ep-list">
                {#each activeNinePalace.stages as st}
                  <div class="series-ep-row">
                    <b>第 {st.stage} 阶 · {st.name}</b>
                    <span>{st.detail}</span>
                  </div>
                {/each}
              </div>
            {/if}
          </div>

          <div class="chain-step-card nine-palace-card">
            <div class="spark-top">
              <b>九宫灵境多集连载实时 SSE 批产 × 离线主权 ZIP 交付库 · Phase 24</b>
              <span class="chip is-gold">人工签批零自动外发 · {recentReleaseZips.length} 份成品 ZIP</span>
            </div>
            <div class="elixir-controls-row">
              <input
                class="input"
                type="text"
                bind:value={seriesBatchTitleInput}
                placeholder="输入多集连载正传名（如：扶桑青莲·九宫灵境跨集正传）"
              />
              <select class="soul-select" bind:value={seriesBatchEpisodes} aria-label="连载集数">
                <option value={2}>2 集连载</option>
                <option value={3}>3 集连载</option>
                <option value={4}>4 集连载</option>
                <option value={5}>5 集连载</option>
                <option value={6}>6 集连载</option>
              </select>
              <label class="wan-toggle">
                <input type="checkbox" bind:checked={seriesBatchRenderFilm} />
                每集含 9:16 实片
              </label>
              <label class="wan-toggle">
                <input type="checkbox" bind:checked={seriesBatchAutoZip} />
                自动打包整套 ZIP
              </label>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => runSeriesNinePalaceBatchNow()}
              >
                {busyAction === "72-series-symphony" ? "SSE 逐集批产中…" : "实时 SSE 批产多集九宫连载"}
              </button>
            </div>
            {#if busyAction === "72-series-symphony" && liveSeriesBatchEpisodes.length > 0}
              <div class="series-ep-list">
                {#each liveSeriesBatchEpisodes as lep}
                  <div class="series-ep-row">
                    <b>SSE 第 {lep.episode} 集 · {lep.material_names.join("+")} × {lep.skill_codes.join("/")}</b>
                    <span>{lep.elixir_grade} · Wan 2.1 {lep.wan21_tier} · 宣发包 {lep.publish_pack?.pack_id || "就绪"}</span>
                  </div>
                {/each}
              </div>
            {:else if activeSeriesBatch}
              <div class="archive-bar">
                <small class="spark-motif">
                  最新连载批产：《{activeSeriesBatch.series_title}》（{activeSeriesBatch.episodes_count} 集 · {activeSeriesBatch.elapsed_ms}ms · SHA-256 {activeSeriesBatch.manifest_sha256.slice(0, 10)}…）
                </small>
                {#if activeSeriesBatch.release_zip?.zip_id}
                  <button
                    type="button"
                    class="mini-btn is-hot"
                    onclick={() => downloadReleaseZipNow(activeSeriesBatch?.release_zip?.zip_id || "")}
                  >
                    下载整套连载主权 ZIP ({Math.max(1, Math.round((activeSeriesBatch.release_zip.size_bytes || 0) / 1024))} KB)
                  </button>
                {/if}
              </div>
              <div class="series-ep-list">
                {#each activeSeriesBatch.episodes as ep}
                  <div class="series-ep-row">
                    <b>第 {ep.episode} 集 · {ep.material_names.join("+")} × {ep.skill_codes.join("/")}</b>
                    <span>
                      {ep.elixir_grade} · Wan 2.1 {ep.wan21_tier}
                      {#if ep.publish_pack?.pack_id}
                        · 宣发包 {ep.publish_pack.pack_id}
                        <button
                          type="button"
                          class="mini-btn"
                          disabled={Boolean(busyAction) || Boolean(approvedPackIds[ep.publish_pack.pack_id])}
                          onclick={() => approvePackByIdNow(ep.publish_pack?.pack_id || "")}
                        >
                          {approvedPackIds[ep.publish_pack.pack_id] ? "已签批" : "人工签批"}
                        </button>
                      {/if}
                    </span>
                  </div>
                {/each}
              </div>
            {/if}
            {#if recentReleaseZips.length > 0}
              <div class="archive-bar">
                <small class="spark-motif">最近无密文离线主权成品包：</small>
                {#each recentReleaseZips.slice(0, 3) as rz (rz.zip_id)}
                  <button type="button" class="mini-btn" onclick={() => downloadReleaseZipNow(rz.zip_id)}>
                    下载 {rz.filename} ({rz.files_count} 文件)
                  </button>
                  <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => inspectReleaseZipNow(rz.zip_id)}>
                    {busyAction === `zip-inspect:${rz.zip_id}` ? "核验中…" : "核验 SHA-256"}
                  </button>
                {/each}
              </div>
            {/if}
            {#if inspectedZipManifest}
              <div class="series-ep-list">
                <div class="spark-top">
                  <b>主权 ZIP 逐文件 SHA-256 核验抽屉 · {inspectedZipManifest.filename} ({inspectedZipManifest.entries_count} 项)</b>
                  <span class="chip is-live">
                    {inspectedZipManifest.verified_all_entries ? "全量校验 PASS · 零密文" : "待复核"} · ZIP {inspectedZipManifest.zip_sha256.slice(0, 14)}…
                  </span>
                  <button type="button" class="mini-btn" onclick={() => { inspectedZipManifest = null; }}>收起核验</button>
                </div>
                {#each inspectedZipManifest.entries.slice(0, 16) as ent}
                  <div class="series-ep-row">
                    <b>{ent.arcname}</b>
                    <span>{Math.max(1, Math.round(ent.size_bytes / 1024))} KB · {ent.manifest_verified ? "SHA-256 PASS" : "MISMATCH"} · {ent.sha256.slice(0, 16)}…</span>
                  </div>
                {/each}
              </div>
            {/if}
          </div>

          <div class="chain-step-card nine-palace-card">
            <div class="spark-top">
              <b>自炼世间罕有珍稀灵材锻造炉 (M17+) · Phase 24</b>
              <span class="chip is-gold">
                已自炼 {cultivationRealm?.custom_materials_count ?? 0} 味 · 永久接入炼丹/灵潮/典籍第十章
              </span>
            </div>
            <div class="elixir-controls-row">
              <input
                class="input"
                type="text"
                bind:value={forgeMatName}
                placeholder="自炼灵材名（如：蓬莱星海翠露 / 维港晨曦琥珀）"
              />
              <select class="soul-select" bind:value={forgeMatGrade} aria-label="灵材品阶">
                <option value="仙品">仙品</option>
                <option value="神品">神品</option>
                <option value="圣品">圣品</option>
                <option value="灵品">灵品</option>
              </select>
              <select class="soul-select" bind:value={forgeMatElement} aria-label="五行元素">
                <option value="光">光</option>
                <option value="木">木</option>
                <option value="水">水</option>
                <option value="火">火</option>
                <option value="土">土</option>
                <option value="金">金</option>
                <option value="风">风</option>
                <option value="雷">雷</option>
              </select>
              <select class="soul-select" bind:value={forgeMatRealm} aria-label="绑定流派">
                <option value="visual">视觉幻化</option>
                <option value="sonic">音律神通</option>
                <option value="narrative">时空叙事</option>
                <option value="swarm">分身演法</option>
                <option value="evolution">自主进化</option>
                <option value="publish">出海宣发</option>
                <option value="insight">火眼洞察</option>
                <option value="sovereign">护法主权</option>
              </select>
              <input class="input" type="number" min="110" max="240" bind:value={forgeMatAura} aria-label="灵力值" style="max-width:96px;" />
              <input class="input" type="number" min="220" max="880" bind:value={forgeMatFreq} aria-label="基频Hz" style="max-width:96px;" />
            </div>
            <div class="elixir-controls-row">
              <input class="input" type="text" bind:value={forgeMatPalette} placeholder="可选：视觉色板（如：青鸾翠金 × 晨露流光）" />
              <input class="input" type="text" bind:value={forgeMatNote} placeholder="可选：生机意象与世界观描述…" />
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => forgeCustomMaterialNow()}
              >
                {busyAction === "72-material-forge" ? "灵材自炼入库中…" : "锻造专属珍稀灵材 (M17+)"}
              </button>
            </div>
            {#if latestForgedMaterial}
              <div class="archive-bar">
                <small class="spark-motif">
                  最新自炼灵材：{latestForgedMaterial.code}「{latestForgedMaterial.name}」（{latestForgedMaterial.grade} · {latestForgedMaterial.element}系 · +{latestForgedMaterial.aura_power} 灵力 · {latestForgedMaterial.sonic_freq_hz}Hz · 色板 {latestForgedMaterial.visual_palette}）
                </small>
                <button
                  type="button"
                  class="mini-btn"
                  disabled={Boolean(busyAction)}
                  onclick={() => previewMaterialSoundscapeNow(latestForgedMaterial?.code || "")}
                >
                  试听该自炼灵材 WAV
                </button>
              </div>
            {/if}
          </div>

          <div class="elixir-card">
            <div class="spark-top">
              <b>多灵材共鸣混音炼声工坊（Phase 26 · 2–5 味灵材和声叠加 + SVG 波形直览）</b>
              <span class="chip is-quiet">已选 {selectedMixMaterialCodes.join(" + ")} · 历史 {recentSpiritMixes.length} 首</span>
            </div>
            <div class="series-ep-pills" style="margin:6px 0;">
              {#each (cultivationRealm.materials || []) as m}
                <button
                  type="button"
                  class="mini-btn {selectedMixMaterialCodes.includes(m.code) ? 'is-hot' : ''}"
                  onclick={() => toggleMixMaterialCode(m.code)}
                >
                  {m.code} {m.name} ({m.element})
                </button>
              {/each}
            </div>
            <div class="elixir-controls-row">
              <input class="input" type="text" bind:value={mixTitleInput} placeholder="混音音景名称（留空自动以灵材组合命名）" />
              <select class="input" bind:value={mixStyle} aria-label="混音风格">
                <option value="vitality_chord">生机和弦 (vitality_chord)</option>
                <option value="tide_ripple">灵潮涟漪 (tide_ripple)</option>
                <option value="astral_drone">星海共鸣 (astral_drone)</option>
              </select>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => synthesizeSpiritMixNow()}
              >
                {busyAction === "72-material-mix" ? "多声部和声炼制中…" : "炼制多灵材共鸣音景 WAV"}
              </button>
            </div>
            {#if activeSpiritMix}
              <div class="archive-bar" style="flex-direction:column;align-items:stretch;gap:6px;">
                <div class="spark-top">
                  <b>{activeSpiritMix.title}</b>
                  <span class="chip is-quiet">契合度 {activeSpiritMix.synergy_score}/99 · {activeSpiritMix.material_codes.join(" + ")} · {activeSpiritMix.style}</span>
                </div>
                <div class="mix-wave-box">{@html activeSpiritMix.waveform_svg}</div>
                {#if activeSpiritMixDataUrl}
                  <audio controls src={activeSpiritMixDataUrl} style="width:100%;height:34px;"></audio>
                {:else}
                  <button
                    type="button"
                    class="mini-btn"
                    disabled={Boolean(busyAction)}
                    onclick={() => activeSpiritMix && playSavedSpiritMixNow(activeSpiritMix)}
                  >
                    载入该混音 22050Hz 立体声 WAV 试听
                  </button>
                {/if}
                <small class="spark-motif">
                  五行平衡：{Object.entries(activeSpiritMix.elements_balance || {}).map(([k, v]) => `${k}×${v}`).join(" / ")} · 总灵力 {activeSpiritMix.total_aura_power} · WAV SHA-256 {activeSpiritMix.audio.sha256.slice(0, 14)}…
                </small>
                <div class="elixir-controls-row" style="margin-top:4px;">
                  <select class="soul-select" bind:value={mixFilmSkillCode} aria-label="共振 72 变技能">
                    <option value="T20">T20 点石成金（9:16 电影渲染）</option>
                    <option value="T22">T22 移山倒海（东方视觉幻化）</option>
                    <option value="T25">T25 琉璃化境（流光质感调色）</option>
                    <option value="T31">T31 天籁织音（声画共振母带）</option>
                    <option value="T41">T41 时空折影（悬念分镜叙事）</option>
                  </select>
                  <button
                    type="button"
                    class="mini-btn is-hot"
                    disabled={Boolean(busyAction)}
                    onclick={() => bridgeMixToLocalFilmNow(activeSpiritMix)}
                  >
                    {busyAction === "72-mix-film" ? "9:16 灵境实片直出中…" : "一键直出 9:16 灵境实片 (Phase 27)"}
                  </button>
                </div>
              </div>
            {/if}
            {#if activeMixFilm}
              <div class="archive-bar" style="margin-top:6px;">
                <small class="spark-motif">
                  最新混音实片：<b>{activeMixFilm.title}</b>（{activeMixFilm.material_codes.join("+")} × {activeMixFilm.skill_code} · 目录 {activeMixFilm.film.rel_dir} · {activeMixFilm.film.has_mp4 ? "含 MP4" : "分镜包"} · SHA-256 {activeMixFilm.bridge_sha256.slice(0, 12)}…）
                </small>
                <span class="chip is-live">实片桥 {recentMixFilms.length} 部</span>
              </div>
            {/if}
            {#if recentSpiritMixes.length > 1}
              <div class="series-ep-pills" style="margin-top:6px;">
                {#each recentSpiritMixes.slice(0, 6) as mx}
                  <button
                    type="button"
                    class="mini-btn"
                    disabled={Boolean(busyAction)}
                    onclick={() => playSavedSpiritMixNow(mx)}
                  >
                    ▶ {mx.title} ({mx.synergy_score})
                  </button>
                {/each}
              </div>
            {/if}
          </div>

          <div class="elixir-card">
            <div class="spark-top">
              <b>四平台人工签发历史台账（Phase 26 · 严格 manual_by_human_only 零自动外发）</b>
              <div class="soul-head-actions">
                <span class="chip is-quiet">
                  已签 {signoffLedger?.approved_count ?? 0} · 待签 {signoffLedger?.awaiting_count ?? 0} · 自动外发 0
                </span>
                <button
                  type="button"
                  class="mini-btn"
                  disabled={Boolean(busyAction)}
                  onclick={() => refreshSignoffLedgerNow()}
                >
                  {busyAction === "72-signoff-ledger" ? "刷新中…" : "刷新签发台账"}
                </button>
              </div>
            </div>
            {#if signoffLedger && signoffLedger.entries.length > 0}
              <div class="archive-list" style="display:grid;gap:6px;margin-top:6px;">
                {#each signoffLedger.entries.slice(0, 8) as row}
                  <div class="archive-bar">
                    <small class="spark-motif">
                      <b>{row.pack_id}</b> · {row.topic.slice(0, 44)} · {row.approved ? `已签批 (${row.approved_by || "user"})` : "待人工签批"} · {(row.approved_at || row.created_at).slice(0, 19)}
                    </small>
                    <span class="chip is-quiet">{row.platforms_count} 平台 · 仅人工手动发</span>
                  </div>
                {/each}
              </div>
            {:else}
              <small class="spark-motif">暂无四平台人工签发历史记录（执行九宫灵境交响或四平台宣发编排后自动登记于此，绝不自动外发）。</small>
            {/if}
          </div>

          <div class="chain-step-card nine-palace-card">
            <div class="spark-top">
              <b>九宫连载平行分支续写工坊 (Phase 27)</b>
              <span class="chip is-gold">
                已分叉 {recentSeriesBranches.length} 条支线 · 继承母系悬念 + 每集多灵材混音 + 人工签批四平台包 + 离线 ZIP
              </span>
            </div>
            <div class="elixir-controls-row">
              <select class="soul-select" bind:value={branchParentBatchId} aria-label="选择母系九宫连载">
                <option value="">自动承接最新一期九宫连载</option>
                {#each recentSeriesBatches as sb (sb.batch_id)}
                  <option value={sb.batch_id}>{sb.series_title} ({sb.episodes_count}集 · {sb.batch_id})</option>
                {/each}
              </select>
              <input
                class="input"
                type="text"
                bind:value={branchTitleInput}
                placeholder="平行分支新季名称（如：扶桑青莲·星海逆转外传）"
              />
              <select class="soul-select" bind:value={branchEpisodesCount} aria-label="分支集数">
                <option value={2}>+2 集</option>
                <option value={3}>+3 集</option>
                <option value={4}>+4 集</option>
              </select>
            </div>
            <div class="elixir-controls-row">
              <input
                class="input"
                type="text"
                bind:value={branchTwistInput}
                placeholder="平行分岔转折点（留空自动生成生机逆转支线转折）"
              />
              <label class="soul-toggle">
                <input type="checkbox" bind:checked={branchAutoZip} />
                自动打包分支无密文主权 ZIP
              </label>
              <button
                type="button"
                class="mini-btn is-hot"
                disabled={Boolean(busyAction)}
                onclick={() => createSeriesBranchNow()}
              >
                {busyAction === "72-series-branch" ? "九宫分支续写中…" : "开启平行分支续写新季"}
              </button>
            </div>
            {#if liveBranchEpisodes.length > 0}
              <div class="series-ep-list">
                <div class="spark-top">
                  <b>SSE 实时逐集续写播报中（已收到 {liveBranchEpisodes.length} 集）</b>
                  <span class="chip is-live">text/event-stream</span>
                </div>
                {#each liveBranchEpisodes as lep}
                  <div class="series-ep-row">
                    <b>EP{lep.episode} · {lep.topic}</b>
                    <span>{lep.material_codes.join("+")} × {lep.skill_codes.join("+")} · 混音契合 {lep.mix_synergy ?? 90}/99</span>
                  </div>
                {/each}
              </div>
            {/if}
            {#if activeSeriesBranch}
              <div class="series-ep-list">
                <div class="spark-top">
                  <b>分支新季：《{activeSeriesBranch.branch_title}》（母系 {activeSeriesBranch.parent_batch_id} · +{activeSeriesBranch.episodes_count} 集）</b>
                  <span class="chip is-live">manual_by_human_only · SHA-256 {activeSeriesBranch.branch_sha256.slice(0, 12)}…</span>
                  {#if activeSeriesBranch.release_zip}
                    <button
                      type="button"
                      class="mini-btn"
                      disabled={Boolean(busyAction)}
                      onclick={() => activeSeriesBranch?.release_zip && downloadReleaseZipNow(activeSeriesBranch.release_zip.zip_id)}
                    >
                      下载分支 ZIP ({Math.max(1, Math.round(activeSeriesBranch.release_zip.size_bytes / 1024))} KB)
                    </button>
                    <button
                      type="button"
                      class="mini-btn"
                      disabled={Boolean(busyAction)}
                      onclick={() => activeSeriesBranch?.release_zip && inspectReleaseZipNow(activeSeriesBranch.release_zip.zip_id)}
                    >
                      核验分支 ZIP SHA-256
                    </button>
                  {/if}
                  <select class="soul-select" bind:value={branchWan21Tier} aria-label="12GB Wan 2.1 安全档位">
                    <option value="">自动探测 12GB 档位</option>
                    <option value="S0">S0 (480×832 · 33f)</option>
                    <option value="S1">S1 (480×832 · 49f)</option>
                    <option value="S2">S2 (576×1024 · 65f)</option>
                    <option value="S3">S3 (720×1280 · 81f)</option>
                  </select>
                  <button
                    type="button"
                    class="mini-btn is-hot"
                    disabled={Boolean(busyAction)}
                    onclick={() => exportBranchWan21Now(activeSeriesBranch?.branch_id || "")}
                  >
                    {busyAction === "72-branch-wan21" ? "批量导出中…" : "批量导出 12GB Wan 2.1 工作流 (Phase 28)"}
                  </button>
                </div>
                <small class="spark-motif">承接伏笔：{activeSeriesBranch.inherited_hook} ｜ 转折：{activeSeriesBranch.branch_twist}</small>
                {#each activeSeriesBranch.episodes as bep}
                  <div class="series-ep-row">
                    <b>EP{bep.episode} · {bep.topic}</b>
                    <span>{bep.material_codes.join("+")} × {bep.skill_codes.join("+")} · 混音契合 {bep.mix_synergy ?? 90}/99 · 宣发包 {bep.publish_pack?.pack_id ?? "待签"} (仅人工手动发)</span>
                  </div>
                {/each}
              </div>
            {/if}
            {#if activeBranchWan21}
              <div class="archive-bar" style="flex-direction:column;align-items:stretch;gap:4px;margin-top:6px;">
                <div class="spark-top">
                  <b>分支 Wan 2.1 批量队列：{activeBranchWan21.branch_title}（{activeBranchWan21.resolved_tier} {activeBranchWan21.resolution} · {activeBranchWan21.workflows_count} 套 JSON）</b>
                  <span class="chip is-quiet">离线安全导出 · 累计 {recentBranchWan21Batches.length} 批 · SHA-256 {activeBranchWan21.manifest_sha256.slice(0, 12)}…</span>
                </div>
                {#each activeBranchWan21.workflows as wf}
                  <small class="spark-motif">EP{wf.episode}: {wf.workflow_file} ({Math.max(1, Math.round(wf.bytes / 1024))} KB · {wf.sha256.slice(0, 12)}…)</small>
                {/each}
              </div>
            {/if}
            {#if genealogySvg}
              <div class="archive-bar" style="flex-direction:column;align-items:stretch;gap:8px;margin-top:8px;">
                <div class="spark-top">
                  <b>九宫平行分支交互谱系拓扑图 &amp; 节点下钻检验台（Phase 28/29 · 零 CDN）</b>
                  <button
                    type="button"
                    class="mini-btn"
                    disabled={Boolean(busyAction)}
                    onclick={() => refreshGenealogySvgNow()}
                  >
                    {busyAction === "72-genealogy-svg" ? "刷新拓扑中…" : "刷新分支谱系图"}
                  </button>
                </div>
                {#if genealogyNodes.length > 0}
                  <div style="display:flex;flex-wrap:wrap;gap:6px;">
                    {#each genealogyNodes.slice(0, 12) as gnode (gnode.node_id)}
                      <button
                        type="button"
                        class="mini-btn"
                        class:is-hot={inspectedGenealogyNode?.node_id === gnode.node_id}
                        disabled={Boolean(busyAction)}
                        onclick={() => inspectGenealogyNodeNow(gnode.node_id, gnode.node_kind)}
                      >
                        {gnode.node_kind === "series" ? "母系" : gnode.node_kind === "branch" ? "分支" : "Wan2.1"} · {gnode.label}
                      </button>
                    {/each}
                  </div>
                {/if}
                <!-- svelte-ignore a11y_click_events_have_key_events a11y_no_static_element_interactions -->
                <div style="overflow-x:auto;" onclick={handleGenealogySvgClick}>{@html genealogySvg}</div>
                {#if inspectedGenealogyNode}
                  <div class="archive-bar" style="flex-direction:column;align-items:stretch;gap:6px;background:rgba(56,232,212,0.06);border-color:rgba(56,232,212,0.28);">
                    <div class="spark-top">
                      <b>节点下钻检验：【{inspectedGenealogyNode.kind_label}】{inspectedGenealogyNode.title}</b>
                      <button type="button" class="mini-btn" onclick={() => (inspectedGenealogyNode = null)}>收起检验</button>
                    </div>
                    <small class="spark-motif">{inspectedGenealogyNode.summary}</small>
                    <small class="spark-motif">
                      ID: {inspectedGenealogyNode.node_id} · 发布门禁: {inspectedGenealogyNode.human_publish_gate} · 离线导出: {inspectedGenealogyNode.offline_export_only ? "ON" : "OFF"}{inspectedGenealogyNode.sha256 ? ` · SHA-256 ${inspectedGenealogyNode.sha256.slice(0, 14)}…` : ""}
                    </small>
                    {#if inspectedGenealogyNode.episodes.length > 0}
                      {#each inspectedGenealogyNode.episodes as gep}
                        <small class="spark-motif">EP{gep.episode}: {gep.topic} · 灵材 {gep.material_codes.join("+")} · 技能 {gep.skill_codes.join("+")}</small>
                      {/each}
                    {/if}
                    {#if inspectedGenealogyNode.workflows.length > 0}
                      {#each inspectedGenealogyNode.workflows as gwf}
                        <small class="spark-motif">Wan 2.1 EP{gwf.episode}: {gwf.workflow_file} ({Math.max(1, Math.round(gwf.bytes / 1024))} KB)</small>
                      {/each}
                    {/if}
                    {#if inspectedGenealogyNode.children.length > 0}
                      <div style="display:flex;flex-wrap:wrap;gap:6px;">
                        {#each inspectedGenealogyNode.children as ch (ch.node_id)}
                          <button type="button" class="mini-btn" onclick={() => inspectGenealogyNodeNow(ch.node_id, ch.node_kind)}>
                            下钻子代 → {ch.label}
                          </button>
                        {/each}
                      </div>
                    {/if}
                  </div>
                {/if}
                <div class="archive-bar" style="flex-direction:column;align-items:stretch;gap:6px;background:rgba(245,197,66,0.05);border-color:rgba(245,197,66,0.28);">
                  <div class="spark-top">
                    <b>跨代鸿蒙总谱离线合集 ZIP 宝库（Phase 29 · 母系列 + 全部分支 + 12GB Wan 2.1 队列）</b>
                    <span class="chip is-quiet">已封存 {recentOmnibusZips.length} 份 · secret_free=True</span>
                  </div>
                  <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
                    <select class="select" bind:value={omnibusParentBatchId} style="min-width:190px;">
                      <option value="">自动承接最新母系连载</option>
                      {#each recentSeriesBatches as sb (sb.batch_id)}
                        <option value={sb.batch_id}>{sb.series_title} ({sb.episodes_count}集)</option>
                      {/each}
                    </select>
                    <input class="input" type="text" bind:value={omnibusLabelInput} placeholder="自定义跨代合集宝库标签（选填）" style="min-width:200px;flex:1;" />
                    <label style="display:inline-flex;align-items:center;gap:4px;font-size:12px;">
                      <input type="checkbox" bind:checked={omnibusIncludeAudio} /> 含立体声 WAV
                    </label>
                    <button
                      type="button"
                      class="mini-btn is-hot"
                      disabled={Boolean(busyAction)}
                      onclick={() => exportSeriesOmnibusNow()}
                    >
                      {busyAction === "72-series-omnibus" ? "封存跨代合集中…" : "一键打包跨代离线合集 ZIP"}
                    </button>
                  </div>
                  {#if activeOmnibusZip}
                    <div class="spark-top" style="margin-top:2px;">
                      <small class="spark-motif">
                        最新宝库：{activeOmnibusZip.filename} · {activeOmnibusZip.branches_count} 分支 + {activeOmnibusZip.wan21_batches_count} 批 Wan 2.1（{activeOmnibusZip.files_count} 文件 · {Math.max(1, Math.round(activeOmnibusZip.size_bytes / 1024))} KB · SHA-256 {activeOmnibusZip.zip_sha256.slice(0, 12)}…）
                      </small>
                      <div style="display:flex;gap:6px;flex-wrap:wrap;">
                        <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => inspectReleaseZipNow(activeOmnibusZip!.zip_id)}>
                          逐文件 SHA-256 核验
                        </button>
                        <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => diffOmnibusZipNow({ zip_id: activeOmnibusZip!.zip_id })}>
                          {busyAction === "72-omnibus-diff" ? "Diff 预审中…" : "导入前 Diff 预审 (Phase 31)"}
                        </button>
                        <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => importOmnibusZipNow({ zip_id: activeOmnibusZip!.zip_id })}>
                          {busyAction === "72-omnibus-import" ? "验签还原中…" : "验签回放还原 (Phase 30)"}
                        </button>
                        <button type="button" class="mini-btn is-hot" onclick={() => downloadReleaseZipNow(activeOmnibusZip!.zip_id)}>
                          下载跨代 ZIP
                        </button>
                      </div>
                    </div>
                  {/if}
                  <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:4px;padding-top:6px;border-top:1px dashed rgba(245,197,66,0.2);">
                    <small class="spark-motif">跨机导入校验（Phase 30 · 仅接受无密文 omni9_*.zip）：</small>
                    <label class="mini-btn" style="cursor:pointer;">
                      上传外部 .zip 先做只读 Diff 预审
                      <input type="file" accept=".zip" style="display:none;" onchange={handleOmnibusDiffFileSelected} />
                    </label>
                    <label class="mini-btn" style="cursor:pointer;">
                      上传外部跨代合集 .zip 验签还原
                      <input type="file" accept=".zip" style="display:none;" onchange={handleOmnibusFileSelected} />
                    </label>
                    {#if activeOmnibusDiff}
                      <div class="spark-top" style="width:100%;margin-top:4px;padding:6px 8px;border-radius:8px;background:rgba(56,232,212,0.08);border:1px solid rgba(56,232,212,0.28);">
                        <small class="spark-motif">
                          只读 Diff 预审【{activeOmnibusDiff.safe_to_import ? "PASS · 可安全导入" : "BLOCKED · 已拦截"}】：{activeOmnibusDiff.filename} · 核验 {activeOmnibusDiff.verified_entries_count} 文件 · 预计新增 母系 {activeOmnibusDiff.new_series.length} / 分支 {activeOmnibusDiff.new_branches.length} / Wan 2.1 {activeOmnibusDiff.new_wan21_batches.length} · 跳过重复 {activeOmnibusDiff.would_skip_total} 项 · SHA-256 {activeOmnibusDiff.zip_sha256.slice(0, 12)}…
                        </small>
                        {#if activeOmnibusDiff.safe_to_import && pendingOmnibusDiffOpts}
                          <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => importOmnibusZipNow(pendingOmnibusDiffOpts!)}>
                            确认执行验签还原
                          </button>
                        {/if}
                      </div>
                    {/if}
                    {#if activeOmnibusImport}
                      <small class="spark-motif">
                        最近还原：{activeOmnibusImport.filename} · 核验 {activeOmnibusImport.verified_entries_count} 文件全通过 · 还原 {activeOmnibusImport.restored_series_count}/{activeOmnibusImport.restored_branches_count}/{activeOmnibusImport.restored_wan21_count} · 跳过重复 {activeOmnibusImport.skipped_duplicates_count} · 累计 {recentOmnibusImports.length} 次
                      </small>
                    {/if}
                  </div>
                </div>
                <div class="archive-bar" style="flex-direction:column;align-items:stretch;gap:6px;background:rgba(192,132,252,0.06);border-color:rgba(192,132,252,0.28);">
                  <div class="spark-top">
                    <b>五行灵材 × 72 变智能生克配伍处方台（Phase 30 · M01–M17+ 自动配伍）</b>
                    <span class="chip is-quiet">历史按方炼声 {recentPrescriptions.length} 次</span>
                  </div>
                  <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
                    <select class="select" bind:value={rxElementFilter} style="min-width:120px;">
                      <option value="">自动顺应灵潮</option>
                      <option value="木">木 · 生机萌发</option>
                      <option value="火">火 · 丹阳炽焰</option>
                      <option value="土">土 · 昆仑厚载</option>
                      <option value="金">金 · 锋鸣铸骨</option>
                      <option value="水">水 · 潮汐潜渊</option>
                      <option value="光">光 · 星曜破晓</option>
                      <option value="风">风 · 云岚翔空</option>
                      <option value="雷">雷 · 紫霄惊霆</option>
                    </select>
                    <select class="select" bind:value={rxMaterialCount} style="min-width:92px;">
                      <option value={2}>2 味配伍</option>
                      <option value={3}>3 味配伍</option>
                      <option value={4}>4 味配伍</option>
                      <option value={5}>5 味大阵</option>
                    </select>
                    <input class="input" type="text" bind:value={rxGoalInput} placeholder="输入创作意图（留空自动顺应当前活跃灵潮）" style="min-width:190px;flex:1;" />
                    <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => refreshElementPrescriptionNow()}>
                      {busyAction === "72-element-rx" ? "测算中…" : "测算五行配伍"}
                    </button>
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => applyElementPrescriptionNow()}>
                      {busyAction === "72-element-apply" ? "按方炼声中…" : "一键按方炼声 WAV"}
                    </button>
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => bridgeElementPrescriptionNow()}>
                      {busyAction === "72-element-bridge" ? "双引擎直驱中…" : "一键双驱：9:16 成片 + 12GB Wan 2.1 (Phase 31)"}
                    </button>
                  </div>
                  {#if activeRxBridge}
                    <div class="spark-top" style="margin-top:2px;padding:6px 8px;border-radius:8px;background:rgba(245,197,66,0.08);border:1px solid rgba(245,197,66,0.26);">
                      <small class="spark-motif">
                        最新双引擎直驱：{activeRxBridge.title}（{activeRxBridge.element_cycle_narrative} · 契合度 {activeRxBridge.synergy_score}/99 · 9:16 {activeRxBridge.film_bridge_id || activeRxBridge.film_id} · Wan 2.1 {activeRxBridge.wan21_tier} · SHA-256 {activeRxBridge.wan21_workflow_sha256.slice(0, 12)}… · 累计 {recentRxBridges.length} 组）
                      </small>
                      <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => exportBridgeZipNow(activeRxBridge!.bridge_id)}>
                        {busyAction === "72-bridge-zip" ? "封存宝库 ZIP 中…" : "一键打包双引擎主权 ZIP (Phase 32)"}
                      </button>
                    </div>
                  {/if}
                  {#if activeBridgeZip}
                    <div class="spark-top" style="margin-top:2px;">
                      <small class="spark-motif">
                        双引擎主权 ZIP 宝库：{activeBridgeZip.filename}（{activeBridgeZip.files_count} 文件 · {Math.max(1, Math.round(activeBridgeZip.size_bytes / 1024))} KB · SHA-256 {activeBridgeZip.zip_sha256.slice(0, 12)}… · 累计 {recentBridgeZips.length} 份）
                      </small>
                      <div style="display:flex;gap:6px;flex-wrap:wrap;">
                        <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => inspectReleaseZipNow(activeBridgeZip!.zip_id)}>
                          逐文件 SHA-256 核验
                        </button>
                        <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => diffBridgeZipNow({ zip_id: activeBridgeZip!.zip_id })}>
                          {busyAction === "72-bridge-zip-diff" ? "Diff 预审中…" : "导入前 Diff 预审 (Phase 33)"}
                        </button>
                        <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => importBridgeZipNow({ zip_id: activeBridgeZip!.zip_id })}>
                          {busyAction === "72-bridge-zip-import" ? "验签还原中…" : "验签回放还原 (Phase 33)"}
                        </button>
                        <button type="button" class="mini-btn is-hot" onclick={() => downloadReleaseZipNow(activeBridgeZip!.zip_id)}>
                          下载双引擎 ZIP
                        </button>
                      </div>
                    </div>
                  {/if}
                  <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:4px;padding-top:6px;border-top:1px dashed rgba(192,132,252,0.22);">
                    <small class="spark-motif">双引擎 ZIP 跨机验签还原（Phase 33 · 仅接受无密文 rxzip_*.zip）：</small>
                    <label class="mini-btn" style="cursor:pointer;">
                      上传 rxzip_*.zip 先做只读 Diff 预审
                      <input type="file" accept=".zip" style="display:none;" onchange={handleBridgeZipDiffFileSelected} />
                    </label>
                    <label class="mini-btn" style="cursor:pointer;">
                      上传 rxzip_*.zip 验签还原
                      <input type="file" accept=".zip" style="display:none;" onchange={handleBridgeZipImportFileSelected} />
                    </label>
                    {#if activeBridgeZipDiff}
                      <div class="spark-top" style="width:100%;margin-top:4px;padding:6px 8px;border-radius:8px;background:rgba(56,232,212,0.08);border:1px solid rgba(56,232,212,0.28);">
                        <small class="spark-motif">
                          双引擎 ZIP 只读 Diff【{activeBridgeZipDiff.safe_to_import ? "PASS · 可安全导入" : "BLOCKED · 已拦截"}】：{activeBridgeZipDiff.filename} · 核验 {activeBridgeZipDiff.verified_entries_count} 文件 · 预计新增 双驱 {activeBridgeZipDiff.new_bridges.length} / 处方 {activeBridgeZipDiff.new_prescriptions.length} / 成片 {activeBridgeZipDiff.new_films.length} · 跳过重复 {activeBridgeZipDiff.would_skip_total} 项
                        </small>
                        {#if activeBridgeZipDiff.safe_to_import && pendingBridgeZipDiffOpts}
                          <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => importBridgeZipNow(pendingBridgeZipDiffOpts!)}>
                            确认执行双引擎还原
                          </button>
                        {/if}
                      </div>
                    {/if}
                    {#if activeBridgeZipImport}
                      <small class="spark-motif">
                        最近双引擎还原：{activeBridgeZipImport.filename} · 核验 {activeBridgeZipImport.verified_entries_count} 文件全通过 · 还原 {activeBridgeZipImport.restored_bridges_count}/{activeBridgeZipImport.restored_prescriptions_count}/{activeBridgeZipImport.restored_films_count} · 跳过重复 {activeBridgeZipImport.skipped_duplicates_count} · 累计 {recentBridgeZipImports.length} 次
                      </small>
                    {/if}
                  </div>
                  <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:4px;padding-top:6px;border-top:1px dashed rgba(245,197,66,0.22);">
                    <b style="font-size:12.5px;">72 变 × 五行灵材全周期主权创作年鉴（Phase 33）</b>
                    <input class="input" type="text" bind:value={almanacTitleInput} placeholder="可选自定义年鉴标题（留空自动冠以当前灵境）" style="min-width:190px;flex:1;" />
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => exportSpiritAlmanacNow()}>
                      {busyAction === "72-almanac-export" ? "编纂年鉴中…" : "一键导出主权创作年鉴 Markdown"}
                    </button>
                    {#if activeAlmanac}
                      <small class="spark-motif" style="width:100%;">
                        最新年鉴：{activeAlmanac.title}（{activeAlmanac.realm_name} · 灵力 {activeAlmanac.spirit_power_snapshot} · {activeAlmanac.markdown_bytes} 字节 · SHA-256 {activeAlmanac.markdown_sha256.slice(0, 12)}… · 累计 {recentAlmanacs.length} 卷）
                      </small>
                    {/if}
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => exportAlmanacHtmlNow()}>
                      {busyAction === "72-almanac-html" ? "编排珍藏刊中…" : "导出离线可打印珍藏刊 HTML + ZIP（Phase 34）"}
                    </button>
                    {#if activeAlmanacHtml}
                      <button type="button" class="mini-btn" onclick={() => previewAlmanacHtmlNow(activeAlmanacHtml?.edition_id || "")}>
                        直览/打印珍藏刊 HTML
                      </button>
                      {#if activeAlmanacHtml.zip_id}
                        <button type="button" class="mini-btn" onclick={() => inspectReleaseZipNow(activeAlmanacHtml?.zip_id || "")}>
                          核验年鉴 ZIP SHA-256
                        </button>
                        <button type="button" class="mini-btn" onclick={() => downloadReleaseZipNow(activeAlmanacHtml?.zip_id || "")}>
                          下载年鉴 ZIP
                        </button>
                      {/if}
                      <small class="spark-motif" style="width:100%;">
                        最新珍藏刊 HTML：{activeAlmanacHtml.title}（{activeAlmanacHtml.html_bytes} 字节 · SHA-256 {activeAlmanacHtml.html_sha256.slice(0, 12)}… · 零外链可打印 · 累计 {recentAlmanacHtmlEditions.length} 刊）
                      </small>
                    {/if}
                  </div>
                  {#if starmapEvoSvg}
                    <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(56,232,212,0.28);">
                      <div class="spark-top" style="margin-bottom:4px;gap:6px;flex-wrap:wrap;">
                        <b>八元灵境星图历史演化曲线（Phase 34 · 快照 {recentStarmapSnapshots.length} 帧）</b>
                        <input class="input" type="text" bind:value={starmapSnapshotLabel} placeholder="可选演化里程碑标签" style="max-width:170px;" />
                        <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => recordStarmapSnapshotNow()}>
                          {busyAction === "72-starmap-snapshot" ? "捕获中…" : "捕获星图演化快照"}
                        </button>
                        <button type="button" class="mini-btn" onclick={() => refreshStarmapHistoryNow()}>刷新曲线</button>
                      </div>
                      <div style="width:100%;overflow:hidden;border-radius:10px;">
                        {@html starmapEvoSvg}
                      </div>
                      {#if starmapDeltas.length}
                        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px;">
                          {#each starmapDeltas as d (d.element)}
                            <span class="pill" style="border-color:{d.color};font-size:11.5px;">
                              {d.element} {d.current}（{d.delta >= 0 ? `+${d.delta}` : d.delta}）
                            </span>
                          {/each}
                        </div>
                      {/if}
                    </div>
                  {/if}
                  {#if wan21Queue}
                    <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(245,197,66,0.28);">
                      <div class="spark-top" style="margin-bottom:4px;flex-wrap:wrap;gap:6px;">
                        <b>12GB Wan 2.1 批量渲染优先级队列 &amp; 成片质检回流（Phase 34 · {wan21Queue.total_items} 项 / 高优 {wan21Queue.high_count} / 质检通过 {wan21Queue.qc_passed_count}）</b>
                        <button type="button" class="mini-btn" onclick={() => refreshWan21QueueNow()}>刷新队列</button>
                      </div>
                      {#if wan21Queue.items.length}
                        <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:6px;">
                          {#each wan21Queue.items.slice(0, 5) as qit (qit.item_id)}
                            <div class="spark-top" style="padding:6px 8px;border-radius:8px;background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);flex-wrap:wrap;gap:6px;">
                              <small class="spark-motif">
                                [{qit.priority.toUpperCase()}] {qit.title}（{qit.resolution} {qit.quantization} · 12GB 适配 {qit.vram_fit_score} · {qit.qc_score !== null ? `质检 ${qit.qc_score} 分` : "待质检"}）
                              </small>
                              <div style="display:flex;gap:4px;">
                                <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => promoteWan21QueueItemNow(qit.item_id, "high")}>置高优</button>
                                <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => promoteWan21QueueItemNow(qit.item_id, "normal")}>常规</button>
                                <button type="button" class="mini-btn" onclick={() => { wan21QcItemId = qit.item_id; }}>选入质检</button>
                              </div>
                            </div>
                          {/each}
                        </div>
                        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                          <input class="input" type="text" bind:value={wan21QcItemId} placeholder="队列条目 ID" style="max-width:170px;" />
                          <label class="spark-motif">清晰度 <input class="input" type="number" min="0" max="100" bind:value={wan21QcSharpness} style="width:62px;" /></label>
                          <label class="spark-motif">运镜稳定 <input class="input" type="number" min="0" max="100" bind:value={wan21QcMotion} style="width:62px;" /></label>
                          <label class="spark-motif">灵材共振 <input class="input" type="number" min="0" max="100" bind:value={wan21QcResonance} style="width:62px;" /></label>
                          <input class="input" type="text" bind:value={wan21QcNotes} placeholder="质检备注（如光影/帧率反馈）" style="min-width:160px;flex:1;" />
                          <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => recordWan21QcNow()}>
                            {busyAction === "72-wan21-render-qc" ? "回流中…" : "登记成片质检反馈"}
                          </button>
                        </div>
                      {:else}
                        <small class="spark-motif">尚无 12GB Wan 2.1 离线工作流条目，生成任意五行双驱或灵丹直推后自动入队（绝不自动启停 ComfyUI）。</small>
                      {/if}
                      {#if activeWan21Qc}
                        <div class="spark-top" style="margin-top:4px;flex-wrap:wrap;gap:6px;">
                          <small class="spark-motif">
                            最近质检回流：{activeWan21Qc.item_id} · 清晰 {activeWan21Qc.sharpness} / 稳定 {activeWan21Qc.motion_stability} / 共振 {activeWan21Qc.elemental_resonance} · 综合 {activeWan21Qc.composite_score} 分（{activeWan21Qc.verdict === "publish_ready_human_signoff" ? "已达标 · 可进入人工签发" : "建议调优重渲"}）
                          </small>
                          <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => promoteWan21QcToPublishNow(activeWan21Qc?.item_id || "")}>
                            {busyAction === "72-wan21-qc-publish" ? "封装宣发直通中…" : "一键直通四平台待签宣发包 + ZIP（Phase 35）"}
                          </button>
                        </div>
                      {/if}
                      {#if activeQcPromotion}
                        <div class="spark-top" style="margin-top:4px;flex-wrap:wrap;gap:6px;padding:6px 8px;border-radius:8px;background:rgba(56,232,212,0.08);border:1px solid rgba(56,232,212,0.28);">
                          <small class="spark-motif">
                            最新宣发直通：{activeQcPromotion.title} · 宣发草稿包 {activeQcPromotion.publish_pack_id}（待人工签发）· QC {activeQcPromotion.qc_score} 分 · 累计 {recentQcPromotions.length} 次
                          </small>
                          {#if activeQcPromotion.zip_id}
                            <button type="button" class="mini-btn" onclick={() => inspectReleaseZipNow(activeQcPromotion?.zip_id || "")}>核验宣发 ZIP SHA-256</button>
                            <button type="button" class="mini-btn" onclick={() => downloadReleaseZipNow(activeQcPromotion?.zip_id || "")}>下载宣发 ZIP</button>
                          {/if}
                        </div>
                      {/if}
                    </div>
                  {/if}
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(192,132,252,0.28);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">72 变跨流派合体配方批量对决 &amp; 便携包互通（Phase 35）</b>
                    <input class="input" type="text" bind:value={comboArenaGoal} placeholder="可选对决评审目标 / 便携包标签" style="min-width:170px;flex:1;" />
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => runComboBenchmarkNow()}>
                      {busyAction === "72-combo-benchmark" ? "四维评审中…" : "合体配方批量对决评分"}
                    </button>
                    <button type="button" class="mini-btn" disabled={Boolean(busyAction)} onclick={() => exportComboPackNow()}>
                      导出合体便携 JSON 包
                    </button>
                    <label class="mini-btn" style="cursor:pointer;">
                      导入合体便携 JSON 包
                      <input type="file" accept=".json" style="display:none;" onchange={handleComboPackImportFileSelected} />
                    </label>
                    {#if activeComboBenchmark}
                      <small class="spark-motif" style="width:100%;">
                        最新对决冠军：《{activeComboBenchmark.winner_name}》综合 {activeComboBenchmark.winner_score} 分（{activeComboBenchmark.contenders_count} 套角逐 · 当令{activeComboBenchmark.active_tide_element}脉 · 累计 {recentComboBenchmarks.length} 场）
                      </small>
                    {/if}
                    {#if lastComboPackNotice}
                      <small class="spark-motif" style="width:100%;">{lastComboPackNotice}</small>
                    {/if}
                  </div>
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(56,232,212,0.32);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">四平台主权宣发多波次排期星历（Phase 36 · 零自动外发）</b>
                    <input class="input" type="text" bind:value={publishWaveTitle} placeholder="可选多波次排期标题" style="min-width:150px;flex:1;" />
                    <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px;">
                      错峰(天)
                      <input class="input" type="number" min="1" max="7" bind:value={publishWaveCadenceDays} style="width:54px;" />
                    </label>
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => planPublishWaveNow()}>
                      {busyAction === "72-publish-wave-plan" ? "编排波次中…" : "生成四平台多波次排期 + ZIP"}
                    </button>
                    {#if activePublishWave?.zip_id}
                      <button type="button" class="mini-btn" onclick={() => inspectReleaseZipNow(activePublishWave?.zip_id || "")}>核验排期 ZIP SHA-256</button>
                      <button type="button" class="mini-btn" onclick={() => downloadReleaseZipNow(activePublishWave?.zip_id || "")}>下载排期 ZIP</button>
                    {/if}
                    {#if publishWaveCal?.timeline_svg}
                      <div style="width:100%;overflow:hidden;border-radius:10px;margin-top:4px;">
                        {@html publishWaveCal.timeline_svg}
                      </div>
                    {/if}
                    {#if activePublishWave?.slots?.length}
                      <div style="width:100%;display:flex;flex-wrap:wrap;gap:5px;margin-top:2px;">
                        {#each activePublishWave.slots.slice(0, 8) as sl}
                          <button
                            type="button"
                            class="mini-btn {sl.status === 'human_signed_ready' ? 'is-hot' : ''}"
                            disabled={Boolean(busyAction)}
                            onclick={() => toggleWaveSlotStatusNow(activePublishWave?.wave_id || "", sl.slot_id, sl.status)}
                          >
                            {sl.slot_id} {sl.platform_label} {sl.target_date.slice(5)} · {sl.status === "human_signed_ready" ? "已人工核准" : "待签核"}
                          </button>
                        {/each}
                      </div>
                    {/if}
                  </div>
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(245,197,66,0.32);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">72 变灵材 + 合体 + 模板统一跨设备迁移金库（Phase 36）</b>
                    <input class="input" type="text" bind:value={migrationVaultLabel} placeholder="可选迁移金库标签" style="min-width:150px;flex:1;" />
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => exportUnifiedMigrationNow()}>
                      {busyAction === "72-migration-export" ? "封存迁移金库中…" : "导出统一迁移金库 JSON + ZIP"}
                    </button>
                    <label class="mini-btn" style="cursor:pointer;">
                      选择外部金库 JSON（先只读 Diff 预审）
                      <input type="file" accept=".json" style="display:none;" onchange={handleUnifiedMigrationFileSelected} />
                    </label>
                    {#if pendingMigrationDiff}
                      <div class="spark-top" style="width:100%;padding:6px 8px;border-radius:8px;background:rgba(245,197,66,0.1);border:1px solid rgba(245,197,66,0.32);flex-wrap:wrap;gap:6px;">
                        <small class="spark-motif">
                          Diff 预审《{pendingMigrationDiff.label}》：新增 灵材 {pendingMigrationDiff.new_materials.length} / 合体 {pendingMigrationDiff.new_combos.length} / 模板 {pendingMigrationDiff.new_templates.length} · 跳过重复 {pendingMigrationDiff.total_will_skip}（零密文 · SHA-256 {pendingMigrationDiff.sha256_verified ? "已验" : "未签"}）
                        </small>
                        <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => applyUnifiedMigrationNow()}>
                          {busyAction === "72-migration-apply" ? "幂等还原中…" : "确认幂等还原至本机"}
                        </button>
                      </div>
                    {/if}
                    {#if lastMigrationNotice}
                      <small class="spark-motif" style="width:100%;">{lastMigrationNotice}（累计流转 {recentMigrationBundles.length} 次）</small>
                    {/if}
                  </div>
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(56,232,212,0.34);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">零外链可打印宣发手账 HTML（Phase 37 · 一键打印 / PDF）</b>
                    <input class="input" type="text" bind:value={waveSheetTitle} placeholder="可选宣发手账标题" style="min-width:150px;flex:1;" />
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => renderWaveReleaseSheetNow()}>
                      {busyAction === "72-wave-sheet-render" ? "排版手账中…" : "生成可打印宣发手账 HTML + ZIP"}
                    </button>
                    {#if activeWaveSheet}
                      <button type="button" class="mini-btn" onclick={() => previewWaveReleaseSheetNow(activeWaveSheet?.sheet_id || "")}>
                        {showWaveSheetPreview ? "刷新手账直览" : "应用内直览/打印"}
                      </button>
                      {#if activeWaveSheet.zip_id}
                        <button type="button" class="mini-btn" onclick={() => inspectReleaseZipNow(activeWaveSheet?.zip_id || "")}>核验手账 ZIP SHA-256</button>
                        <button type="button" class="mini-btn" onclick={() => downloadReleaseZipNow(activeWaveSheet?.zip_id || "")}>下载手账 ZIP</button>
                      {/if}
                    {/if}
                    {#if activeWaveSheet}
                      <small class="spark-motif" style="width:100%;">
                        最新手账：《{activeWaveSheet.title}》（{activeWaveSheet.signed_ready_count}/{activeWaveSheet.slots_count} 档人工核准 · {activeWaveSheet.html_bytes} B · zero_cdn=True · 累计 {recentWaveSheets.length} 册）
                      </small>
                    {/if}
                    {#if showWaveSheetPreview && waveSheetPreviewHtml}
                      <div style="width:100%;margin-top:4px;">
                        <div class="spark-top" style="margin-bottom:4px;">
                          <small class="spark-motif">沙盒直览（内含「打印 / 存为 PDF」按钮 · 零外链）</small>
                          <button type="button" class="mini-btn" onclick={() => { showWaveSheetPreview = false; }}>收起直览</button>
                        </div>
                        <iframe
                          title="可打印四平台宣发手账预览"
                          sandbox="allow-modals allow-scripts"
                          srcdoc={waveSheetPreviewHtml}
                          style="width:100%;height:360px;border:1px solid rgba(56,232,212,0.35);border-radius:10px;background:#0b0f17;"
                        ></iframe>
                      </div>
                    {/if}
                  </div>
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(192,132,252,0.34);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">全工作区主权健康度与 SHA-256 资产完整性巡检仪（Phase 37）</b>
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => scanSovereignHealthNow()}>
                      {busyAction === "72-sovereign-health-scan" ? "深度巡检中…" : "一键深度巡检 SHA-256 & 零外链"}
                    </button>
                    <button type="button" class="mini-btn" onclick={() => refreshSovereignHealthNow()}>刷新仪盘</button>
                    {#if sovereignHealth?.health_svg}
                      <div style="width:100%;overflow:hidden;border-radius:10px;margin-top:4px;">
                        {@html sovereignHealth.health_svg}
                      </div>
                    {/if}
                    {#if activeHealthAudit}
                      <small class="spark-motif" style="width:100%;">
                        最近巡检【{activeHealthAudit.grade} · {activeHealthAudit.health_score}/100】：ZIP SHA-256 {activeHealthAudit.zips_verified_count}/{activeHealthAudit.zips_scanned_count} · HTML 零外链 {activeHealthAudit.html_zero_cdn_ok_count}/{activeHealthAudit.html_scanned_count} · 账本 {activeHealthAudit.ledgers_clean_count}/{activeHealthAudit.ledgers_scanned_count} · 告警 {activeHealthAudit.issues.length} 项
                      </small>
                    {/if}
                  </div>
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(245,197,66,0.34);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">72 变珍稀灵材声景交响专辑母带 WAV + 音画展映台（Phase 38）</b>
                    <input class="input" type="text" bind:value={spiritAlbumTitle} placeholder="可选声景交响专辑名" style="min-width:140px;flex:1;" />
                    <select class="input" bind:value={spiritAlbumStyle} style="width:145px;">
                      <option value="vitality_symphony">生机交响·五声灵潮</option>
                      <option value="astral_meditation">星穹观想·静谧空灵</option>
                      <option value="dawn_awakening">破晓启灵·昂扬跃迁</option>
                    </select>
                    <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px;">
                      乐章
                      <input class="input" type="number" min="3" max="5" bind:value={spiritAlbumTracks} style="width:52px;" />
                    </label>
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => masterSpiritAlbumNow()}>
                      {busyAction === "72-spirit-album-master" ? "母带灌录中…" : "灌录多轨立体声专辑 + 展映台 ZIP"}
                    </button>
                    {#if activeSpiritAlbum}
                      <button type="button" class="mini-btn" onclick={() => playSpiritAlbumAudioNow(activeSpiritAlbum?.album_id || "")}>试听母带 WAV</button>
                      <button type="button" class="mini-btn" onclick={() => previewSpiritAlbumExhibitionNow(activeSpiritAlbum?.album_id || "")}>
                        {showAlbumExhibition ? "刷新展映台" : "打开离线音画展映台"}
                      </button>
                      {#if activeSpiritAlbum.zip_id}
                        <button type="button" class="mini-btn" onclick={() => inspectReleaseZipNow(activeSpiritAlbum?.zip_id || "")}>核验专辑 ZIP SHA-256</button>
                        <button type="button" class="mini-btn" onclick={() => downloadReleaseZipNow(activeSpiritAlbum?.zip_id || "")}>下载专辑 ZIP</button>
                      {/if}
                    {/if}
                    {#if activeAlbumAudioUrl}
                      <audio controls src={activeAlbumAudioUrl} style="width:100%;margin-top:4px;"></audio>
                    {/if}
                    {#if activeAlbumCoverSvg}
                      <div style="width:100%;overflow:hidden;border-radius:10px;margin-top:4px;">
                        {@html activeAlbumCoverSvg}
                      </div>
                    {/if}
                    {#if activeSpiritAlbum}
                      <small class="spark-motif" style="width:100%;">
                        最新专辑：《{activeSpiritAlbum.title}》（{activeSpiritAlbum.style_label} · {activeSpiritAlbum.tracks_count} 乐章 · {activeSpiritAlbum.total_duration_secs}s · 累计 {recentSpiritAlbums.length} 辑）
                      </small>
                    {/if}
                    {#if showAlbumExhibition && albumExhibitionHtml}
                      <div style="width:100%;margin-top:4px;">
                        <div class="spark-top" style="margin-bottom:4px;">
                          <small class="spark-motif">离线零外链音画展映台直览（内嵌母带 WAV 播放器与可打印专辑内页）</small>
                          <button type="button" class="mini-btn" onclick={() => { showAlbumExhibition = false; }}>收起展映台</button>
                        </div>
                        <iframe
                          title="灵材声景交响专辑离线音画展映台"
                          sandbox="allow-modals allow-scripts"
                          srcdoc={albumExhibitionHtml}
                          style="width:100%;height:360px;border:1px solid rgba(245,197,66,0.35);border-radius:10px;background:#090d16;"
                        ></iframe>
                      </div>
                    {/if}
                  </div>
                  <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(56,232,212,0.34);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    <b style="font-size:12.5px;">修仙灵境成长里程碑快照 &amp; 增幅对照仪（Phase 38）</b>
                    <input class="input" type="text" bind:value={realmCheckpointNote} placeholder="可选成长里程碑备注" style="min-width:150px;flex:1;" />
                    <button type="button" class="mini-btn is-hot" disabled={Boolean(busyAction)} onclick={() => recordRealmCheckpointNow()}>
                      {busyAction === "72-realm-checkpoint" ? "封存快照中…" : "封存灵境成长快照"}
                    </button>
                    {#if realmCheckpointHub?.delta_svg}
                      <div style="width:100%;overflow:hidden;border-radius:10px;margin-top:4px;">
                        {@html realmCheckpointHub.delta_svg}
                      </div>
                    {/if}
                  </div>
                  {#if starmapSvg}
                    <div style="margin-top:6px;padding-top:6px;border-top:1px dashed rgba(192,132,252,0.28);">
                      <div class="spark-top" style="margin-bottom:4px;">
                        <b>五行灵境交互能量星图（Phase 32 · 零 CDN 矢量仪表盘）</b>
                        <button type="button" class="mini-btn" onclick={() => refreshStarmapSvgNow()}>刷新星图</button>
                      </div>
                      <div
                        role="button"
                        tabindex="0"
                        aria-label="五行灵境能量星图，点击星宿切换五行处方元素"
                        onclick={handleStarmapSvgClick}
                        onkeydown={(e) => { if (e.key === "Enter") void refreshStarmapSvgNow(); }}
                        style="width:100%;overflow:hidden;border-radius:10px;"
                      >
                        {@html starmapSvg}
                      </div>
                      {#if starmapElements.length}
                        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px;">
                          {#each starmapElements as el (el.element)}
                            <button
                              type="button"
                              class="mini-btn"
                              onclick={() => selectStarmapElementNow(el.element)}
                              style="border-color:{el.color};"
                            >
                              {el.label} · 灵能 {el.energy}{el.is_active_tide ? " ★当令" : ""}
                            </button>
                          {/each}
                        </div>
                      {/if}
                    </div>
                  {/if}
                  {#if activeElementRx}
                    <div class="spark-top" style="margin-top:2px;">
                      <small class="spark-motif">
                        推荐处方【{activeElementRx.element_cycle_narrative} · 契合度 {activeElementRx.synergy_score}/99 · {activeElementRx.recommended_mix_style}】：{activeElementRx.material_codes.join("+")}（{activeElementRx.material_names.join(" + ")}）× {activeElementRx.skill_codes.join("+")}（{activeElementRx.skill_names.join(" × ")}）· 色板 {activeElementRx.blended_palette}
                      </small>
                      <button type="button" class="mini-btn" onclick={() => fillMixerFromPrescription()}>
                        一键填入混音台/炼丹炉
                      </button>
                    </div>
                  {/if}
                </div>
              </div>
            {/if}
          </div>
        {/if}
      </div>
    </div>
  </section>
</section>

<style>
  .soul-hub {
    display: grid;
    gap: 16px;
  }

  .soul-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
    flex-wrap: wrap;
  }

  .soul-head-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .soul-banner {
    padding: 10px 14px;
    border-radius: 10px;
    font-size: 12.5px;
    border: 1px solid rgba(255, 255, 255, 0.14);
  }

  .soul-banner.is-ok {
    background: rgba(68, 206, 155, 0.12);
    border-color: rgba(68, 206, 155, 0.35);
    color: var(--ivory);
  }

  .soul-banner.is-err {
    background: rgba(244, 92, 92, 0.14);
    border-color: rgba(244, 92, 92, 0.42);
    color: var(--ivory-2);
  }

  .soul-hero {
    display: grid;
    grid-template-columns: 168px minmax(0, 1fr);
    gap: 20px;
    align-items: center;
    background:
      radial-gradient(circle at 12% 35%, rgba(212, 175, 55, 0.16), transparent 52%),
      radial-gradient(circle at 86% 20%, rgba(72, 209, 204, 0.11), transparent 46%),
      rgba(12, 14, 19, 0.88);
  }

  @media (max-width: 760px) {
    .soul-hero {
      grid-template-columns: 1fr;
    }
  }

  .aura-core {
    position: relative;
    width: 152px;
    height: 152px;
    margin: 0 auto;
    display: grid;
    place-items: center;
  }

  .aura-ring {
    position: absolute;
    inset: 0;
    border-radius: 50%;
    border: 1.5px solid rgba(212, 175, 55, 0.42);
    animation: soulPulse 4.6s ease-in-out infinite;
  }

  .ring-inner {
    inset: 14px;
    border-color: rgba(72, 209, 204, 0.45);
    animation-delay: -2.1s;
  }

  @keyframes soulPulse {
    0%, 100% { transform: scale(0.96); opacity: 0.55; }
    50% { transform: scale(1.04); opacity: 1; }
  }

  .aura-center {
    text-align: center;
    display: grid;
    gap: 2px;
    z-index: 1;
  }

  .aura-center small {
    font-size: 9px;
    letter-spacing: 0.18em;
    color: var(--gold);
  }

  .aura-center strong {
    font-size: 34px;
    line-height: 1.05;
    color: var(--ivory);
  }

  .aura-center span {
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .soul-hero-body {
    display: grid;
    gap: 12px;
  }

  .soul-title-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .soul-title-row h2 {
    margin: 0;
    font-size: 19px;
  }

  .soul-voice {
    margin: 0;
    font-size: 13.5px;
    line-height: 1.65;
    color: var(--ivory);
  }

  .soul-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 10px;
  }

  .soul-kpi {
    padding: 9px 11px;
    border-radius: 9px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.08);
    display: grid;
    gap: 4px;
  }

  .soul-kpi span {
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .soul-kpi b {
    font-size: 13.5px;
    color: var(--ivory);
  }

  .axiom-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }

  .axiom-pill {
    font-size: 11px;
    padding: 4px 9px;
    border-radius: 999px;
    background: rgba(212, 175, 55, 0.1);
    border: 1px solid rgba(212, 175, 55, 0.28);
    color: var(--gold);
  }

  .forge-controls,
  .relay-controls,
  .evo-controls {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 14px;
  }

  .soul-input {
    flex: 1 1 240px;
    min-width: 180px;
    padding: 9px 12px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(8, 10, 14, 0.85);
    color: var(--ivory);
    font-size: 12.5px;
  }

  .soul-select {
    padding: 9px 10px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(8, 10, 14, 0.85);
    color: var(--ivory);
    font-size: 12.5px;
  }

  .soul-toggle {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--ivory-dim);
  }

  .soul-btn {
    padding: 8px 13px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.18);
    background: rgba(255, 255, 255, 0.05);
    color: var(--ivory);
    font-size: 12.5px;
    cursor: pointer;
  }

  .soul-btn.is-primary {
    background: linear-gradient(135deg, rgba(212, 175, 55, 0.28), rgba(72, 209, 204, 0.2));
    border-color: rgba(212, 175, 55, 0.55);
    font-weight: 600;
  }

  .soul-btn.is-accent {
    background: rgba(72, 209, 204, 0.14);
    border-color: rgba(72, 209, 204, 0.45);
    font-size: 12px;
  }

  .soul-btn:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }

  .spark-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 12px;
  }

  .spark-card {
    padding: 14px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: grid;
    gap: 8px;
  }

  .spark-top {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .spark-card h3 {
    margin: 0;
    font-size: 15px;
    line-height: 1.4;
  }

  .spark-line,
  .spark-motif,
  .spark-money {
    margin: 0;
    font-size: 12px;
    line-height: 1.55;
    color: var(--ivory-dim);
  }

  .spark-hook {
    margin: 2px 0;
    padding: 8px 10px;
    border-left: 2px solid var(--gold);
    background: rgba(212, 175, 55, 0.08);
    font-size: 12.5px;
    color: var(--ivory);
  }

  .spark-foot {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    padding-top: 6px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }

  .spark-foot small {
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .soul-two-col {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
    gap: 16px;
  }

  .beacon-row {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    margin-bottom: 12px;
  }

  .beacon {
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    background: rgba(255, 255, 255, 0.025);
    display: grid;
    gap: 3px;
  }

  .beacon.is-up {
    border-color: rgba(68, 206, 155, 0.45);
    background: rgba(68, 206, 155, 0.09);
  }

  .beacon b {
    font-size: 11.5px;
  }

  .beacon span {
    font-size: 11px;
    color: var(--ivory-dim);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .vram-meter-wrap {
    margin-bottom: 12px;
    display: grid;
    gap: 6px;
  }

  .vram-meter-head {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
  }

  .vram-bar {
    height: 8px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.1);
    overflow: hidden;
  }

  .vram-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--jade), var(--gold), var(--crimson));
    transition: width 0.3s ease;
  }

  .vram-reason {
    margin: 0;
    font-size: 12px;
    color: var(--ivory-dim);
  }

  .relay-stages {
    display: grid;
    gap: 8px;
    margin-top: 8px;
  }

  .relay-summary {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    color: var(--ivory-dim);
  }

  .stage-item {
    padding: 9px 11px;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
  }

  .stage-head {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 12px;
    margin-bottom: 4px;
  }

  .stage-item ul {
    margin: 0;
    padding-left: 16px;
    font-size: 11.5px;
    color: var(--ivory-dim);
    display: grid;
    gap: 3px;
  }

  .cli-box {
    display: block;
    padding: 8px 10px;
    border-radius: 8px;
    background: rgba(0, 0, 0, 0.45);
    font-size: 11px;
    color: var(--gold);
    overflow-x: auto;
  }

  .mat-note {
    margin: 0 0 10px;
    font-size: 12px;
    color: var(--jade);
  }

  .evo-list,
  .reflections-box {
    display: grid;
    gap: 8px;
    margin-top: 10px;
  }

  .evo-list h3,
  .reflections-box h3 {
    margin: 0;
    font-size: 13px;
    color: var(--gold);
  }

  .evo-item {
    padding: 9px 11px;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    display: grid;
    gap: 5px;
  }

  .evo-item-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
  }

  .evo-item p {
    margin: 0;
    font-size: 12px;
    color: var(--ivory-dim);
  }

  .ref-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--ivory-dim);
  }

  .mode-pills {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 8px;
    margin-bottom: 12px;
  }

  .mode-pill {
    text-align: left;
    padding: 9px 11px;
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(255, 255, 255, 0.03);
    color: var(--ivory);
    cursor: pointer;
    display: grid;
    gap: 3px;
  }

  .mode-pill.is-active {
    border-color: rgba(212, 175, 55, 0.65);
    background: linear-gradient(135deg, rgba(212, 175, 55, 0.18), rgba(72, 209, 204, 0.12));
  }

  .mode-pill b {
    font-size: 12.5px;
  }

  .mode-pill small {
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .dialogue-stream {
    display: grid;
    gap: 10px;
    max-height: 360px;
    overflow-y: auto;
    margin-bottom: 12px;
    padding-right: 4px;
  }

  .dlg-pair {
    display: grid;
    gap: 6px;
  }

  .dlg-user {
    justify-self: end;
    max-width: 82%;
    padding: 8px 12px;
    border-radius: 10px;
    background: rgba(212, 175, 55, 0.14);
    border: 1px solid rgba(212, 175, 55, 0.3);
    font-size: 12.5px;
  }

  .dlg-user span {
    font-size: 10px;
    color: var(--gold);
    display: block;
    margin-bottom: 2px;
  }

  .dlg-user p,
  .dlg-muse p {
    margin: 0;
    line-height: 1.55;
  }

  .dlg-muse {
    max-width: 92%;
    padding: 10px 13px;
    border-radius: 10px;
    background: rgba(72, 209, 204, 0.08);
    border: 1px solid rgba(72, 209, 204, 0.28);
    font-size: 12.5px;
    display: grid;
    gap: 6px;
  }

  .dlg-muse-head {
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    color: var(--gold);
  }

  .dlg-actions,
  .spark-btns {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .mini-btn {
    padding: 4px 9px;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(255, 255, 255, 0.05);
    color: var(--ivory);
    font-size: 11px;
    cursor: pointer;
  }

  .dialogue-composer {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }

  .voice-eq {
    display: inline-flex;
    align-items: flex-end;
    gap: 3px;
    height: 18px;
  }

  .voice-eq i {
    display: block;
    width: 3px;
    height: 10px;
    border-radius: 2px;
    background: var(--gold);
    animation: eqBounce 0.7s ease-in-out infinite alternate;
  }

  .voice-eq i:nth-child(2) { animation-delay: 0.12s; }
  .voice-eq i:nth-child(3) { animation-delay: 0.24s; }
  .voice-eq i:nth-child(4) { animation-delay: 0.36s; }
  .voice-eq i:nth-child(5) { animation-delay: 0.48s; }

  @keyframes eqBounce {
    from { height: 4px; opacity: 0.5; }
    to { height: 18px; opacity: 1; }
  }

  .pub-meta-bar {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 12px;
    margin-bottom: 10px;
    color: var(--ivory-dim);
  }

  .pub-tabs {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }

  .pub-tab {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    background: rgba(255, 255, 255, 0.04);
    color: var(--ivory);
    font-size: 12px;
    cursor: pointer;
  }

  .pub-tab.is-active {
    border-color: rgba(212, 175, 55, 0.65);
    background: rgba(212, 175, 55, 0.18);
    color: var(--gold);
    font-weight: 600;
  }

  .pub-copy-card {
    padding: 13px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: grid;
    gap: 8px;
  }

  .pub-copy-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .pub-copy-head h3 {
    margin: 0;
    font-size: 14.5px;
  }

  .pub-desc {
    margin: 0;
    white-space: pre-wrap;
    font-family: inherit;
    font-size: 12px;
    line-height: 1.55;
    color: var(--ivory-dim);
    background: rgba(0, 0, 0, 0.25);
    padding: 9px 11px;
    border-radius: 8px;
  }

  .pub-ab {
    display: flex;
    gap: 14px;
    flex-wrap: wrap;
    font-size: 12px;
    color: var(--ivory);
  }

  .constellation-layout {
    display: grid;
    grid-template-columns: minmax(0, 1.35fr) minmax(260px, 1fr);
    gap: 14px;
    align-items: start;
  }

  @media (max-width: 860px) {
    .constellation-layout {
      grid-template-columns: 1fr;
    }
  }

  .constellation-canvas-wrap {
    border-radius: 12px;
    background:
      radial-gradient(circle at 50% 50%, rgba(212, 175, 55, 0.12), transparent 62%),
      rgba(6, 8, 13, 0.9);
    border: 1px solid rgba(255, 255, 255, 0.1);
    padding: 10px;
  }

  .constellation-svg {
    width: 100%;
    height: auto;
    display: block;
  }

  .orbit-ring {
    fill: none;
    stroke: rgba(255, 255, 255, 0.08);
    stroke-dasharray: 4 6;
  }

  .star-edge {
    stroke: rgba(255, 255, 255, 0.16);
    stroke-width: 1;
  }

  .star-edge.is-resonance {
    stroke: rgba(72, 209, 204, 0.45);
    stroke-dasharray: 3 3;
  }

  .star-edge.is-collision {
    stroke: var(--violet);
    stroke-width: 2;
    opacity: 0.9;
  }

  .star-node {
    cursor: grab;
    outline: none;
    touch-action: none;
  }

  .star-node.is-dragging {
    cursor: grabbing;
  }

  .collision-halo {
    fill: none;
    stroke: var(--violet);
    stroke-width: 2;
    stroke-dasharray: 4 3;
  }

  .drag-hint {
    margin: 6px 0 0;
    text-align: center;
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .mini-btn.is-hot {
    border-color: rgba(244, 114, 182, 0.65);
    background: rgba(244, 114, 182, 0.18);
    color: var(--ivory-2);
  }

  .dream-item-card {
    border-color: rgba(244, 114, 182, 0.28);
  }

  .palette-dots {
    display: inline-flex;
    gap: 4px;
    margin-left: auto;
  }

  .palette-dots i {
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 1px solid rgba(255, 255, 255, 0.25);
  }

  .film-shelf {
    margin-top: 14px;
    display: grid;
    gap: 8px;
  }

  .film-shelf h3 {
    margin: 0;
    font-size: 13px;
    color: var(--gold);
  }

  .film-list {
    display: grid;
    gap: 8px;
  }

  .film-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.09);
  }

  .film-row-main {
    display: grid;
    gap: 3px;
  }

  .film-row-main small {
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .film-badges {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .stream-cursor {
    display: inline-block;
    margin-left: 2px;
    color: var(--gold);
    animation: cursorBlink 0.9s steps(2, start) infinite;
  }

  @keyframes cursorBlink {
    to { visibility: hidden; }
  }

  .wan21-receipt {
    margin-top: 12px;
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(72, 209, 204, 0.09);
    border: 1px solid rgba(72, 209, 204, 0.35);
    display: grid;
    gap: 4px;
    font-size: 12px;
  }

  .workshop-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 14px;
  }

  .council-grid {
    margin-top: 12px;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 10px;
  }

  .council-voice {
    padding: 11px 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid color-mix(in srgb, var(--vcolor, var(--gold)) 42%, transparent);
    display: grid;
    gap: 6px;
  }

  .council-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 6px;
  }

  .council-head b {
    color: var(--vcolor, var(--gold));
    font-size: 13px;
  }

  .council-head small {
    font-size: 10px;
    color: var(--ivory-dim);
  }

  .council-arg {
    margin: 0;
    font-size: 12px;
    line-height: 1.55;
    color: var(--ivory);
  }

  .council-q {
    margin: 0;
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .verdict-box {
    margin-top: 12px;
    padding: 12px 14px;
    border-radius: 11px;
    background: radial-gradient(circle at 12% 20%, rgba(212, 175, 55, 0.14), transparent 55%), rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(212, 175, 55, 0.4);
    display: grid;
    gap: 7px;
  }

  .verdict-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .verdict-box p {
    margin: 0;
    font-size: 13px;
    line-height: 1.6;
  }

  .verdict-box small {
    font-size: 11.5px;
    color: var(--ivory-dim);
  }

  .cruise-strip {
    margin-top: 10px;
    display: grid;
    gap: 6px;
  }

  .cruise-pill {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    padding: 8px 11px;
    border-radius: 9px;
    background: rgba(68, 206, 155, 0.08);
    border: 1px solid rgba(68, 206, 155, 0.28);
    font-size: 11.5px;
  }

  .star-node.is-selected circle:last-of-type {
    stroke: var(--ivory);
    stroke-width: 2;
  }

  .star-label {
    fill: rgba(244, 240, 232, 0.85);
    font-size: 9.5px;
    pointer-events: none;
  }

  .legend-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    justify-content: center;
    padding-top: 6px;
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .legend-strip span {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .legend-strip i {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
  }

  .constellation-inspector {
    display: grid;
    gap: 12px;
  }

  .star-detail-box {
    padding: 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(212, 175, 55, 0.32);
    display: grid;
    gap: 7px;
  }

  .star-detail-box h3 {
    margin: 0;
    font-size: 14px;
  }

  .star-detail-box p {
    margin: 0;
    font-size: 12px;
    line-height: 1.55;
    color: var(--ivory-dim);
  }

  .soul-btn.is-wake-live {
    background: rgba(68, 206, 155, 0.22);
    border-color: rgba(68, 206, 155, 0.72);
    color: var(--jade);
    box-shadow: 0 0 12px rgba(68, 206, 155, 0.28);
  }

  .wake-pill-bar {
    margin-top: 8px;
    padding: 7px 12px;
    border-radius: 999px;
    background: rgba(68, 206, 155, 0.12);
    border: 1px solid rgba(68, 206, 155, 0.35);
    display: inline-flex;
    align-items: center;
    gap: 10px;
    font-size: 12px;
    color: var(--ivory);
  }

  .chronicle-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 14px;
  }

  .chronicle-box,
  .worldview-box {
    display: grid;
    gap: 12px;
    align-content: start;
  }

  .radar-head {
    display: grid;
    grid-template-columns: 192px 1fr;
    gap: 12px;
    align-items: center;
    padding: 12px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(212, 175, 55, 0.25);
  }

  .soul-radar-svg {
    width: 192px;
    height: 174px;
    overflow: visible;
  }

  .radar-grid-ring {
    fill: none;
    stroke: rgba(255, 255, 255, 0.12);
    stroke-width: 1;
  }

  .radar-axis {
    stroke: rgba(255, 255, 255, 0.14);
    stroke-width: 1;
  }

  .radar-shape {
    fill: rgba(212, 175, 55, 0.24);
    stroke: var(--gold);
    stroke-width: 2;
  }

  .radar-label {
    fill: rgba(244, 240, 230, 0.85);
    font-size: 9px;
  }

  .epoch-meta {
    display: grid;
    gap: 6px;
  }

  .chapter-list,
  .episode-list {
    display: grid;
    gap: 8px;
  }

  .chapter-row,
  .world-detail-card,
  .episode-row {
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: grid;
    gap: 6px;
  }

  .chapter-row {
    grid-template-columns: 1fr auto;
    align-items: center;
  }

  .chapter-row small {
    display: block;
    color: var(--ivory-dim);
    font-size: 11.5px;
    margin-top: 3px;
  }

  .theater-card {
    border-color: rgba(212, 175, 55, 0.36);
    background: linear-gradient(155deg, rgba(212, 175, 55, 0.08), rgba(72, 209, 204, 0.04) 55%, rgba(16, 18, 28, 0.72));
  }

  .symphony-acts-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 10px;
  }

  .symphony-act {
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: grid;
    gap: 5px;
    transition: border-color 180ms ease, background 180ms ease;
  }

  .symphony-act.is-done {
    border-color: rgba(68, 206, 155, 0.45);
    background: rgba(68, 206, 155, 0.08);
  }

  .symphony-act.is-running {
    border-color: rgba(212, 175, 55, 0.48);
    background: rgba(212, 175, 55, 0.08);
  }

  .act-top {
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
  }

  .act-num {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 999px;
    background: rgba(212, 175, 55, 0.22);
    color: var(--gold-hi);
  }

  .act-top small {
    margin-left: auto;
    font-size: 10.5px;
    color: var(--ivory-dim);
  }

  .symphony-act p {
    margin: 0;
    font-size: 11.5px;
    line-height: 1.45;
    color: var(--ivory-dim);
  }

  .telemetry-strip {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    padding: 9px 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.09);
    font-size: 12px;
    color: var(--ivory-dim);
  }

  .telemetry-strip b {
    color: var(--ivory);
  }

  .aesthetic-podcast-card {
    border-color: rgba(72, 209, 204, 0.28);
    background: linear-gradient(150deg, rgba(16, 28, 34, 0.94), rgba(14, 15, 22, 0.96));
  }

  .aesthetic-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 14px;
    margin-top: 10px;
  }

  .aesthetic-pane {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 12px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.025);
    border: 1px solid rgba(255, 255, 255, 0.08);
  }

  .pane-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .pane-head h3 {
    margin: 0;
    font-size: 13.5px;
    color: var(--ivory);
  }

  .critique-card,
  .podcast-stage {
    display: flex;
    flex-direction: column;
    gap: 9px;
  }

  .score-bars {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .score-row {
    display: grid;
    grid-template-columns: 64px 1fr 30px;
    align-items: center;
    gap: 8px;
    font-size: 11.5px;
    color: var(--ivory-dim);
  }

  .score-row b {
    text-align: right;
    color: var(--gold-hi);
  }

  .score-track {
    height: 7px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
  }

  .score-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--cyan), var(--gold));
  }

  .mutation-list {
    margin: 2px 0 0;
    padding-left: 16px;
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 11.5px;
    line-height: 1.48;
    color: var(--ivory);
  }

  .podcast-cover {
    min-height: 194px;
    position: relative;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    overflow: hidden;
    padding: 19px 20px 13px;
    border: 1px solid rgba(212, 175, 55, 0.28);
    border-radius: 13px;
    background: radial-gradient(ellipse at 82% 12%, rgba(79, 183, 154, 0.2), transparent 42%), linear-gradient(135deg, #171a25 0%, #10131c 58%, #211a17 100%);
    isolation: isolate;
  }

  .podcast-cover-orbit {
    position: absolute;
    z-index: -1;
    border: 1px solid rgba(212, 175, 55, 0.2);
    border-radius: 50%;
    pointer-events: none;
  }

  .podcast-cover-orbit.orbit-one {
    width: 280px;
    height: 170px;
    right: -62px;
    top: -72px;
    transform: rotate(-24deg);
  }

  .podcast-cover-orbit.orbit-two {
    width: 210px;
    height: 230px;
    right: -22px;
    top: -35px;
    transform: rotate(42deg);
  }

  .podcast-cover-copy {
    position: relative;
    z-index: 1;
    max-width: 78%;
  }

  .podcast-cover-copy > span,
  .podcast-cover-footer > span {
    color: var(--gold);
    font-size: 9px;
    letter-spacing: 0.16em;
  }

  .podcast-cover-copy h4 {
    margin: 9px 0 6px;
    color: var(--ivory);
    font-size: clamp(19px, 2.4vw, 27px);
    line-height: 1.22;
    letter-spacing: -0.035em;
    overflow-wrap: anywhere;
  }

  .podcast-cover-copy p {
    margin: 0;
    color: var(--ivory-dim);
    font-size: 10px;
  }

  .podcast-wave {
    position: absolute;
    right: 20px;
    bottom: 42px;
    display: flex;
    align-items: center;
    gap: 3px;
    height: 54px;
    opacity: 0.72;
  }

  .podcast-wave i {
    display: block;
    width: 3px;
    height: var(--bar);
    min-height: 5px;
    border-radius: 8px;
    background: linear-gradient(180deg, var(--gold-hi), var(--jade));
  }

  .podcast-cover-footer {
    position: relative;
    z-index: 1;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-top: 9px;
    border-top: 1px solid rgba(255, 255, 255, 0.12);
  }

  .podcast-cover-footer b {
    color: var(--ivory);
    font-size: 11px;
    font-variant-numeric: tabular-nums;
  }

  .podcast-player {
    width: 100%;
    height: 42px;
    border-radius: 8px;
  }

  .podcast-download {
    display: inline-flex;
    align-items: center;
    text-decoration: none;
  }

  .podcast-share-preview {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: end;
    gap: 10px;
    padding: 10px;
    border: 1px solid rgba(212, 175, 55, 0.22);
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.025);
  }

  .podcast-share-preview img {
    display: block;
    width: 100%;
    max-height: 320px;
    object-fit: contain;
    border-radius: 8px;
    background: #101722;
  }

  @media (max-width: 560px) {
    .podcast-share-preview { grid-template-columns: 1fr; }
  }

  .podcast-turns {
    display: flex;
    flex-direction: column;
    gap: 6px;
    max-height: 230px;
    overflow-y: auto;
    padding-right: 4px;
  }

  .podcast-turn {
    padding: 7px 10px;
    border-radius: 9px;
    background: rgba(244, 114, 182, 0.09);
    border-left: 2px solid var(--violet);
  }

  .podcast-turn.is-side-b {
    background: rgba(212, 175, 55, 0.09);
    border-left-color: var(--gold);
  }

  .podcast-turn.is-speaking {
    background: rgba(79, 183, 154, 0.16);
    border-left-color: var(--jade);
    box-shadow: inset 0 0 0 1px rgba(79, 183, 154, 0.22);
  }

  .turn-speaker {
    font-size: 10.5px;
    font-weight: 700;
    color: var(--ivory);
  }

  .podcast-turn p {
    margin: 3px 0 0;
    font-size: 11.5px;
    line-height: 1.45;
    color: var(--ivory-dim);
  }

  .dna-director-card {
    border-color: rgba(212, 175, 55, 0.34);
    background: linear-gradient(148deg, rgba(24, 21, 16, 0.95), rgba(13, 17, 24, 0.96));
  }

  .dna-card {
    display: flex;
    flex-direction: column;
    gap: 7px;
  }

  .dna-swatches {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .dna-swatch {
    width: 14px;
    height: 14px;
    border-radius: 50%;
    border: 1px solid rgba(255, 255, 255, 0.35);
    display: inline-block;
  }

  .archive-bar {
    display: flex;
    gap: 8px;
    margin-top: 6px;
    padding-top: 8px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    flex-wrap: wrap;
  }

  .skills72-card {
    border-color: rgba(245, 197, 66, 0.42);
    background: linear-gradient(150deg, rgba(22, 18, 28, 0.96), rgba(10, 16, 24, 0.97));
  }

  .soul-input.is-narrow {
    max-width: 240px;
  }

  .realm-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .realm-pill {
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    background: rgba(255, 255, 255, 0.04);
    color: var(--ivory-dim);
    font-size: 11.5px;
    cursor: pointer;
    transition: transform 0.16s ease, opacity 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
  }

  .realm-pill:hover,
  .realm-pill.is-active {
    border-color: var(--rcolor, var(--gold));
    color: var(--ivory);
    background: rgba(245, 197, 66, 0.16);
  }

  .combo-forge-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    padding: 9px 12px;
    border-radius: 11px;
    background: rgba(245, 197, 66, 0.07);
    border: 1px dashed rgba(245, 197, 66, 0.34);
  }

  .combo-picks {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    font-size: 12px;
    color: var(--ivory);
  }

  .combo-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .combo-chip-btn {
    padding: 5px 10px;
    border-radius: 999px;
    border: 1px solid rgba(167, 139, 250, 0.45);
    background: rgba(167, 139, 250, 0.14);
    color: var(--ivory-2);
    font-size: 11.5px;
    cursor: pointer;
  }

  .skills72-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(176px, 1fr));
    gap: 8px;
    max-height: 360px;
    overflow-y: auto;
    padding-right: 4px;
  }

  .skill72-tile {
    padding: 9px 10px;
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.09);
    background: rgba(15, 20, 30, 0.85);
    display: flex;
    flex-direction: column;
    gap: 4px;
    transition: border-color 0.15s ease, transform 0.15s ease;
  }

  .skill72-tile.is-awakened {
    border-color: rgba(56, 232, 212, 0.36);
  }

  .skill72-tile.is-selected {
    border-color: rgba(245, 197, 66, 0.72);
    background: rgba(245, 197, 66, 0.1);
  }

  .skill72-top {
    display: flex;
    justify-content: space-between;
    font-size: 10px;
    color: var(--ivory-dim);
  }

  .skill72-lv {
    color: var(--gold);
    font-weight: 700;
  }

  .skill72-name {
    font-size: 13px;
    font-weight: 700;
    color: var(--ivory);
  }

  .skill72-desc {
    margin: 0;
    font-size: 11px;
    line-height: 1.4;
    color: var(--ivory-dim);
    flex: 1;
  }

  .skill72-actions {
    display: flex;
    gap: 5px;
    margin-top: 4px;
  }

  .swarm-agents-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 8px;
  }

  .swarm-agent-box {
    padding: 9px 11px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border-left: 3px solid var(--acolor, var(--gold));
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .chain-orchestrator-pane {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .chain-controls-row {
    display: grid;
    grid-template-columns: minmax(190px, 240px) minmax(200px, 1fr) auto auto auto;
    gap: 8px;
    align-items: center;
  }

  @media (max-width: 980px) {
    .chain-controls-row {
      grid-template-columns: 1fr;
    }
  }

  .chain-plan-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .chain-steps-timeline {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 8px;
  }

  .chain-step-card {
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(245, 197, 66, 0.24);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .tpl-save-bar {
    display: grid;
    grid-template-columns: minmax(200px, 1fr) auto auto;
    gap: 8px;
    align-items: center;
    padding-top: 6px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }

  @media (max-width: 820px) {
    .tpl-save-bar {
      grid-template-columns: 1fr;
    }
  }

  .wan21-toggle {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 11.5px;
    color: var(--ivory-dim);
    cursor: pointer;
    white-space: nowrap;
  }

  .evo-radar-pane {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .realm-radar-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 8px;
  }

  .realm-radar-item {
    padding: 8px 10px;
    border-radius: 9px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.09);
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 11px;
  }

  .radar-bar-track {
    height: 5px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
  }

  .radar-bar-fill {
    height: 100%;
    border-radius: 999px;
    background: var(--rcolor, var(--gold));
    transition: width 0.25s ease;
  }

  .evo-rec-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 8px;
  }

  .arena-pack-pane {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .arena-controls-row {
    display: grid;
    grid-template-columns: minmax(190px, 1fr) minmax(170px, 210px) minmax(170px, 210px) auto;
    gap: 8px;
    align-items: center;
  }

  @media (max-width: 960px) {
    .arena-controls-row {
      grid-template-columns: 1fr;
    }
  }

  .arena-versus-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: 10px;
  }

  .chain-step-card.is-winner {
    border-color: rgba(245, 197, 66, 0.78);
    background: rgba(245, 197, 66, 0.09);
  }

  .grimoire-import-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 10px;
    padding-top: 6px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }

  .pack-json-area {
    width: 100%;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 11px;
    resize: vertical;
  }

  .grimoire-preview-box {
    margin-top: 10px;
    padding: 10px;
    border-radius: 12px;
    border: 1px solid rgba(245, 197, 66, 0.34);
    background: rgba(11, 14, 20, 0.9);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .grimoire-iframe {
    width: 100%;
    height: 460px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px;
    background: var(--void);
  }

  .spirit-realm-pane {
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid rgba(52, 211, 153, 0.25);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .spirit-hero-grid,
  .spirit-actions-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 10px;
  }

  .spirit-realm-card {
    border-color: rgba(52, 211, 153, 0.42);
    background: radial-gradient(circle at 12% 15%, rgba(52, 211, 153, 0.12), transparent 55%), rgba(14, 18, 26, 0.88);
  }

  .spirit-tide-card {
    border-color: rgba(56, 232, 212, 0.36);
    background: radial-gradient(circle at 85% 20%, rgba(56, 232, 212, 0.1), transparent 55%), rgba(14, 18, 26, 0.88);
  }

  .spirit-materials-strip {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(145px, 1fr));
    gap: 6px;
  }

  .spirit-mat-chip {
    text-align: left;
    padding: 7px 9px;
    border-radius: 9px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(18, 23, 33, 0.85);
    color: var(--ivory);
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .spirit-mat-chip.is-selected {
    border-color: rgba(52, 211, 153, 0.85);
    background: rgba(52, 211, 153, 0.14);
  }

  .spirit-mat-chip .mat-code {
    font-size: 10px;
    color: var(--gold);
  }

  .spirit-mat-chip b {
    font-size: 12px;
  }

  .spirit-mat-chip small {
    font-size: 10px;
    color: var(--ivory-dim);
  }

  .series-controls-row {
    display: grid;
    grid-template-columns: minmax(180px, 1fr) 128px auto;
    gap: 6px;
    align-items: center;
  }

  .series-ep-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
    margin-top: 4px;
  }

  .series-ep-row {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 11px;
    padding: 4px 8px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    color: var(--ivory-dim);
  }

  .series-ep-row b {
    color: var(--ivory);
  }

  .spirit-mat-chip.in-furnace {
    box-shadow: inset 0 0 0 1px rgba(245, 197, 66, 0.52);
  }

  .elixir-furnace-card {
    border-color: rgba(245, 197, 66, 0.48);
    background: radial-gradient(circle at 18% 20%, rgba(245, 197, 66, 0.12), transparent 55%), rgba(14, 18, 26, 0.9);
  }

  .elixir-controls-row {
    display: grid;
    grid-template-columns: minmax(180px, 1fr) minmax(170px, 210px) auto auto;
    gap: 8px;
    align-items: center;
  }

  @media (max-width: 960px) {
    .elixir-controls-row {
      grid-template-columns: 1fr;
    }
  }

  .milestones-hall-card {
    border-color: rgba(52, 211, 153, 0.44);
    background: radial-gradient(circle at 82% 14%, rgba(52, 211, 153, 0.12), transparent 55%), rgba(12, 17, 25, 0.9);
  }

  .milestones-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
    gap: 8px;
    margin-top: 6px;
  }

  .milestone-item {
    padding: 8px 10px;
    border-radius: 9px;
    border: 1px solid rgba(255, 255, 255, 0.11);
    background: rgba(18, 23, 33, 0.84);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .milestone-item.is-unlocked {
    border-color: rgba(52, 211, 153, 0.65);
    background: rgba(52, 211, 153, 0.1);
  }

  .milestone-item small {
    font-size: 10.5px;
    color: var(--ivory-dim);
    line-height: 1.4;
  }

  .nine-palace-card {
    border-color: rgba(245, 197, 66, 0.56);
    background: radial-gradient(circle at 12% 18%, rgba(245, 197, 66, 0.14), transparent 52%), radial-gradient(circle at 88% 82%, rgba(56, 232, 212, 0.12), transparent 52%), rgba(12, 16, 24, 0.94);
  }

  .oracle-strip {
    padding: 9px 11px;
    border-radius: 10px;
    border: 1px dashed rgba(245, 197, 66, 0.4);
    background: rgba(245, 197, 66, 0.06);
    display: flex;
    flex-direction: column;
    gap: 5px;
  }

  button:focus-visible,
  input:focus-visible,
  select:focus-visible,
  textarea:focus-visible {
    outline: 1.5px solid var(--gold-hi);
    outline-offset: 2px;
    box-shadow: var(--glow-gold);
  }
</style>

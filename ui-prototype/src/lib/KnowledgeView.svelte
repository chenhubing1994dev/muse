<script lang="ts">
  import CelestialBaguaLab from "./CelestialBaguaLab.svelte";
  import KnowledgeStarMap from "./KnowledgeStarMap.svelte";
  import type {
    ApiClient,
    CelestialCatalogResponse,
    KnowledgeGraphResponse,
  } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let knowledgeGraph: KnowledgeGraphResponse | null = null;
  export let celestialCatalog: CelestialCatalogResponse | null = null;
  export let presetLowerBits = "";
  export let onQueryGraph: (opts: { nodeType: string | null; q: string }) => Promise<void> = async () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  async function saveHypothesisInspiration(payload: {
    title: string;
    content: string;
    tags: string[];
    domains: string[];
  }): Promise<void> {
    if (!client) return;
    await client.submitInspiration({
      title: payload.title,
      content: payload.content,
      tags: payload.tags,
      research_domains: payload.domains,
      allow_external_research: false,
      source: "muse_local_dashboard",
    });
    await onRefresh();
  }
</script>

<header class="view-head">
  <div>
    <h1>知识<em>图谱</em></h1>
    <p>Research Wiki 中的主张、来源、实验与失败构成可追溯星图；卦象与星宿作为结构透镜，只生成可证伪假设，不冒充事实证据。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">{knowledgeGraph?.nodes.length ?? 0} 星体</span>
    <span class="chip is-quiet">{knowledgeGraph?.edges.length ?? 0} 连边</span>
  </div>
</header>

<KnowledgeStarMap
  {client}
  {connected}
  graph={knowledgeGraph}
  {onQueryGraph}
/>

<CelestialBaguaLab
  {client}
  {connected}
  celestial={celestialCatalog}
  {presetLowerBits}
  onSaveHypothesisInspiration={saveHypothesisInspiration}
/>

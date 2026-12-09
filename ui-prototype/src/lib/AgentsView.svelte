<script lang="ts">
  import AgentGalaxyPanel from "./AgentGalaxyPanel.svelte";
  import type {
    AgentOrgChartResponse,
    AgentRecord,
    ApiClient,
    GalaxyResponse,
  } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let agents: AgentRecord[] = [];
  export let registryConfigured = false;
  export let agentOrgChart: AgentOrgChartResponse | null = null;
  export let galaxySnapshot: GalaxyResponse | null = null;
</script>

<header class="view-head">
  <div>
    <h1>智能<em>体</em></h1>
    <p>唯一调度权威 Muse Commander 统御专家角色、角色安全策略与本机能力；模板元数据与实连进程在界面上严格区分。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">{galaxySnapshot?.specialist_profiles.length ?? 0} 专家席</span>
    <span class={`chip ${registryConfigured ? "is-live" : "is-quiet"}`}>{registryConfigured ? "Registry 已连接" : "Registry 未配置"}</span>
  </div>
</header>

<AgentGalaxyPanel
  {client}
  {connected}
  {agents}
  {registryConfigured}
  orgChart={agentOrgChart}
  galaxy={galaxySnapshot}
/>

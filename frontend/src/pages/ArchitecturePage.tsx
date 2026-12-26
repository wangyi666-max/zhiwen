import { useEffect, useState } from 'react';
import { Boxes, Cpu, Database, GitBranch, Layers, MessageSquareText, Puzzle, Search, ShieldCheck, Sparkles, Workflow } from 'lucide-react';
import { api } from '../api';
import type { ScenarioItem } from '../types';

function Layer({ title, icon, children }: { title: string; icon: any; children: any }) {
  const Icon = icon;
  return (
    <div className="arch-layer">
      <div className="layer-title">
        <Icon size={14} /> {title}
      </div>
      {children}
    </div>
  );
}

function Box({ t, d, accent }: { t: string; d: string; accent?: boolean }) {
  return (
    <div className={`arch-box ${accent ? 'accent' : ''}`}>
      <div className="t">{t}</div>
      <div className="d">{d}</div>
    </div>
  );
}

type CapItem = { name: string; desc: string; status: string };
type CapGroup = { group: string; items: CapItem[] };
type SystemItem = { name: string; route: string; mode: string; desc: string };
type IntegrationMode = { name: string; desc: string };
type PluginItem = { id: string; name: string; source: string; enabled: boolean; pack_id: string; submodules?: any[] };
type SubmoduleItem = { id: string; name: string; type: string; entity_type?: string; route?: string };
type Capabilities = {
  name: string;
  tagline: string;
  positioning: string;
  capabilities: CapGroup[];
  systems: SystemItem[];
  integration_modes: IntegrationMode[];
  pack: Record<string, any>;
  packs: { id: string; name: string; version: string; description?: string; active: boolean; metrics?: number; dimensions?: number; apis?: number; faqs?: number; roles?: number }[];
};

export default function ArchitecturePage() {
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [plugins, setPlugins] = useState<PluginItem[]>([]);
  const [submodules, setSubmodules] = useState<SubmoduleItem[]>([]);
  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [err, setErr] = useState('');

  useEffect(() => {
    api.get<Capabilities>('/api/engine/capabilities').then(setCaps).catch((e) => setErr(String(e?.message || e)));
    api.get<PluginItem[]>('/api/plugins').then(setPlugins).catch(() => {});
    api.get<SubmoduleItem[]>('/api/submodules').then(setSubmodules).catch(() => {});
    api.get<ScenarioItem[]>('/api/scenarios').then(setScenarios).catch(() => {});
  }, []);

  const pack = caps?.pack || {};
  const packChips: [string, string][] = [
    ['指标', pack.metrics], ['维度', pack.dimensions], ['术语', pack.terms], ['示例', pack.examples],
    ['业务 API', pack.apis], ['FAQ', pack.faqs], ['角色', pack.roles], ['实体类别', pack.entities],
    ['知识文档', pack.knowledge], ['功能入口', pack.modules],
  ];

  return (
    <div className="arch fade-up">
      <div className="card card-pad" style={{ background: 'linear-gradient(120deg,#111a35,#1e2b5c)', color: '#fff', border: 'none' }}>
        <div style={{ fontSize: 20, fontWeight: 800, letterSpacing: 0.5 }}>智问 ZhiWen · 通用引擎 + 多业务系统</div>
        <div style={{ color: '#a5b4fc', fontSize: 13, marginTop: 4 }}>
          一个通用引擎：理解、搜索、分析、治理、接入全部内置；业务差异全部来自「业务配置包」。换包即换业务，各业务系统通过配置包 / REST API / 深链 / iframe / MCP 接入。
        </div>
      </div>

      <Layer title="① 接入与交互层：多个业务系统" icon={Layers}>
        <div className="arch-boxes">
          <Box t="智能搜索工作台" d="对话式搜索与问数、多结果块、上下文条、SQL 透明可编辑、溯源与依据、点赞与纠正" accent />
          <Box t="业务系统宿主" d="监管大屏、车辆/企业子模块；问数结果通过深链跳转到业务子模块" />
          <Box t="开放 API / MCP" d="POST /api/ask 可被 IM、门户、Agent 调用；身份与角色随请求透传" />
          <Box t="场景中心" d="13 个业务场景一览：插件来源、指标维度、子模块、闭卷基准与示例问题直达" accent />
          <Box t="管理后台" d="配置包导入导出、指标/维度/术语/示例/API/FAQ/路由/角色/评测/审计/缺口" accent />
        </div>
      </Layer>
      <div className="arch-arrow">▼</div>

      <Layer title="② 对话与综合搜索层（确定性规则，不绕过权限/护栏/审计）" icon={MessageSquareText}>
        <div className="arch-boxes">
          <Box t="闲聊与能力卡" d="你好/谢谢/你能做什么；能力卡实时统计当前配置包" />
          <Box t="复合问题拆解" d="一句话多件事 → 子问题分别执行 → 合并结果块" accent />
          <Box t="指代与上下文" d="它/该车/这家门店继承上一轮实体；上下文条可清除" accent />
          <Box t="归因分析" d="为什么/原因：本期 vs 上期，按配置维度拆解贡献率" accent />
          <Box t="实体 / 知识 / 功能检索" d="实体卡、知识卡、功能入口卡；实体检索逐条行级过滤" />
          <Box t="综合搜索结果块" d="实体、指标、知识、功能、API、FAQ 统一为可独立溯源的块" />
        </div>
      </Layer>
      <div className="arch-arrow">▼</div>

      <Layer title="③ 问数引擎（业务无关核心）" icon={Cpu}>
        <div className="arch-boxes">
          <Box t="语义理解" d="配置驱动的确定性解析器（指标/维度/时间/筛选/排序/追问继承）+ 可选 LLM 意图与实体抽取" accent />
          <Box t="决策引擎（路由）" d="候选生成 → 加权打分 → 规则硬约束 → 阈值裁决 ROUTE / CLARIFY / REFUSE，证据全量落库" accent />
          <Box t="执行器" d="语义层 SQL 编译器 · 受控 Text2SQL（LLM + 自修复）· 业务 API 工具 · 示例复用 · 知识问答" accent />
          <Box t="SQL 护栏" d="sqlglot AST 校验：单条 SELECT、表白名单、禁 DDL/DML、自动 LIMIT、只读连接、超时中断" />
          <Box t="结果增强" d="图表推断、接地气结论（自动同比/环比/占比）、追问建议、列级脱敏、CSV 导出" />
          <Box t="反馈闭环" d="点赞/点踩、纠正 SQL 一键回流为已验证示例、未答问题进入能力缺口" />
        </div>
      </Layer>
      <div className="arch-arrow">▼</div>

      <div className="arch-cols">
        <Layer title="④ 业务配置包（可导入/导出/快照/回滚）" icon={Boxes}>
          <div className="arch-boxes" style={{ gridTemplateColumns: '1fr 1fr' }}>
            <Box t="数据源与表结构" d="SQLite / 数据库连接；表、字段注释、别名、样例值" />
            <Box t="指标（语义层）" d="名称、别名、口径说明、SQL 片段、基表、格式与单位" accent />
            <Box t="维度与取值" d="字段引用、取值字典、取值别名、默认 TopN" />
            <Box t="术语与规则" d="业务术语 → 筛选条件 / 时间口径（如「两客一危」「大单」）" />
            <Box t="示例问答" d="已验证 Q→SQL，用于示例复用与 LLM few-shot" />
            <Box t="业务 API 工具" d="名称、关键词、参数、返回字段、深链模板" />
            <Box t="知识文档 / FAQ" d="口径解释、业务概念、政策依据；知识卡与 FAQ" />
            <Box t="实体 / 功能入口" d="企业/车辆/门店/商品实体卡；宿主系统功能导航" />
            <Box t="路由与角色权限" d="阈值、权重、硬规则；行级规则、列级脱敏" accent />
            <Box t="首页文案与示例" d="home_title / home_subtitle / home_hint / home_examples" />
          </div>
        </Layer>
        <Layer title="⑤ 数据与业务系统" icon={Database}>
          <div className="arch-boxes" style={{ gridTemplateColumns: '1fr' }}>
            {(caps?.packs || []).map((p) => (
              <Box key={p.id} t={`${p.name}（${p.id}）`} d={p.description || `${p.metrics ?? 0} 指标 · ${p.dimensions ?? 0} 维度 · ${p.apis ?? 0} 业务 API`} accent={p.active} />
            ))}
            {!caps && <Box t="业务配置包 / 插件" d="交通、零售、设备维保、政务热线四个内置包 + plugins/ 目录插件（能源园区）+ 后台安装插件 + CSV/JSON 数据接入自动建模" />}
            <Box t="业务系统 API" d="车辆定位/档案、门店客流/档案、设备状态/档案、工单进度/部门值班（演示为 mock://，可切换真实 HTTP）" />
            <Box t="LLM 网关（可选）" d="OpenAI 兼容接口：DeepSeek / Qwen / GPT / vLLM / Ollama；未配置或失败时自动回退本地引擎" />
            <Box t="JimuReport 集成" d="报表/大屏呈现层：问数结果可导出为积木数据集配置，通过 iframe/链接嵌入积木报表与仪表盘" />
          </div>
        </Layer>
      </div>

      <Layer title="⑥ 一次问数的完整链路" icon={Workflow}>
        <div className="arch-boxes" style={{ gridTemplateColumns: 'repeat(7, 1fr)' }}>
          <Box t="1 提问" d="中文问题 + 角色 + 会话上下文" />
          <Box t="2 对话与搜索" d="闲聊/复合/指代/归因/实体/知识/功能" accent />
          <Box t="3 解析" d="时间/指标/维度/筛选/术语/追问继承" />
          <Box t="4 路由" d="API / FAQ / 语义层 / 示例 / LLM SQL" accent />
          <Box t="5 执行" d="编译或生成 SQL → 护栏校验 → 只读执行" />
          <Box t="6 增强" d="图表、结论、追问、脱敏、深链" />
          <Box t="7 沉淀" d="消息、审计、溯源、缺口、反馈" accent />
        </div>
      </Layer>

      <div className="card card-pad">
        <div className="card-title"><Search size={15} /> 通用引擎能力地图</div>
        {err && <div style={{ color: '#b91c1c', fontSize: 12 }}>能力地图加载失败：{err}</div>}
        {!caps && !err && <div style={{ color: 'var(--muted)', fontSize: 12 }}>加载中…</div>}
        {caps && (
          <>
            <div style={{ fontSize: 12.5, color: 'var(--muted)', marginBottom: 10 }}>{caps.positioning}</div>
            <div className="cap-grid">
              {caps.capabilities.map((g) => (
                <div key={g.group} className="cap-group">
                  <div className="cap-group-title">{g.group}</div>
                  {g.items.map((it) => (
                    <div key={it.name} className="cap-item">
                      <div className="cap-item-head">
                        <span>{it.name}</span>
                        <span className={`cap-status ${it.status === 'ready' ? 'ready' : 'planned'}`}>{it.status === 'ready' ? '已具备' : '规划中'}</span>
                      </div>
                      <div className="cap-item-desc">{it.desc}</div>
                    </div>
                  ))}
                </div>
              ))}
            </div>
            <div style={{ marginTop: 12, display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
              <span style={{ fontSize: 12, color: 'var(--muted)' }}>当前配置包「{pack.name}」：</span>
              {packChips.map(([k, v]) => (
                <span key={k} className="context-chip">{k} {v ?? 0}</span>
              ))}
            </div>
            <div style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
              <span style={{ fontSize: 12, color: 'var(--muted)' }}>已加载业务包：</span>
              {caps.packs.map((p) => (
                <span key={p.id} className={`context-chip ${p.active ? 'active' : ''}`}>{p.name}{p.active ? '（当前）' : ''}{typeof p.metrics === 'number' ? ` · ${p.metrics} 指标` : ''}</span>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="card card-pad">
        <div className="card-title"><Boxes size={15} /> 场景矩阵 · {scenarios.length} 个业务场景 <span className="sub">内置 4 个 + 目录插件 9 个；每个场景自带指标、维度、术语、实体、API、FAQ、角色、子模块与闭卷基准</span></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: 8 }}>
          {scenarios.map((s) => (
            <div key={s.id} className="arch-box" style={{ borderColor: s.pack_id === pack.id ? '#1a73e8' : undefined }}>
              <div className="t" style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                <span>{s.name}</span>
                <span className={`tag ${s.source === 'builtin' ? 'gray' : 'cyan'}`}>{s.source === 'builtin' ? '内置' : '目录插件'}</span>
              </div>
              <div className="d">{s.category} · {s.metrics} 指标 · {s.dimensions} 维度 · {s.submodules.length} 子模块 · 基准 {s.last_eval ? `${s.last_eval.passed}/${s.last_eval.total}` : `${s.benchmark_total} 题`}</div>
            </div>
          ))}
          {!scenarios.length && <span className="small muted">加载中…</span>}
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-title"><Puzzle size={15} /> 插件与子模块平台</div>
        <div style={{ fontSize: 12.5, color: 'var(--muted)', marginBottom: 10 }}>
          业务能力以插件方式放入：<code>plugins/&lt;id&gt;/plugin.json</code> 自动发现（当前 9 个目录插件），或在后台「插件与子模块」安装声明式插件；子模块支持 entity / iframe / external，由通用路由 <code>/sub/&lt;子模块&gt;/&lt;实体&gt;</code> 渲染。
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
          <span style={{ fontSize: 12, color: 'var(--muted)' }}>已登记插件：</span>
          {plugins.map((p) => <span key={p.id} className="context-chip">{p.name} · {p.source === 'builtin' ? '内置' : p.source === 'directory' ? '目录插件' : '后台安装'}{p.enabled ? '' : '（停用）'}</span>)}
          {!plugins.length && <span className="small muted">加载中…</span>}
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          <span style={{ fontSize: 12, color: 'var(--muted)' }}>当前业务包子模块：</span>
          {submodules.map((s) => <span key={s.id} className="context-chip">{s.name} · {s.type}{s.entity_type ? ` · ${s.entity_type}` : ''}</span>)}
          {!submodules.length && <span className="small muted">当前业务包暂无子模块</span>}
        </div>
      </div>

      <div className="arch-cols">
        <div className="card card-pad">
          <div className="card-title"><GitBranch size={15} /> 各业务系统如何接入</div>
          <div className="system-list">
            {(caps?.systems || []).map((s) => (
              <div key={s.name} className="system-row">
                <div>
                  <div className="system-name">{s.name} <span className="system-mode">{s.mode}</span></div>
                  <div className="system-desc">{s.desc}</div>
                </div>
                <code className="system-route">{s.route || '—'}</code>
              </div>
            ))}
          </div>
          <div style={{ marginTop: 10, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {(caps?.integration_modes || []).map((m) => (
              <span key={m.name} className="context-chip" title={m.desc}>{m.name}</span>
            ))}
          </div>
        </div>
        <div className="card card-pad">
          <div className="card-title"><ShieldCheck size={15} /> 关键设计取舍</div>
          <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.9, fontSize: 13 }}>
            <li><strong>确定性优先</strong>：高频问题走配置化语义层，不依赖模型「猜」口径；LLM 只做受控增强。2026 年多项研究（AtScale、dbt、SMQ 语义层智能体）均表明语义层比换模型更能提升准确率。</li>
            <li><strong>可离线</strong>：未配置大模型时，语义解析、综合搜索、对话层、SQL 编译、结论生成全部可运行。</li>
            <li><strong>业务无关</strong>：引擎代码不含任何行业词汇；内置 4 个业务包 + 9 个目录插件（能源、医疗、教育、文旅、农业、物流、物业、餐饮、直播电商）+ 数据接入自动建模均通过同一引擎运行；插件可携带配置包、seed 数据、子模块与 mock API。</li>
            <li><strong>可解释</strong>：每次路由的候选、得分、阈值、规则命中、结果块与 SQL 全部可追溯。</li>
            <li><strong>可治理</strong>：只读连接 + AST 护栏 + 行级/列级权限 + 全量审计 + 能力缺口闭环。</li>
          </ul>
        </div>
      </div>

      <div className="arch-cols">
        <div className="card card-pad">
          <div className="card-title"><Sparkles size={15} /> 与 JimuReport / 管理后台的关系</div>
          <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.9, fontSize: 13 }}>
            <li><strong>JimuReport</strong>：承担报表设计、大屏、打印与数据源管理（Java 侧）；智问引擎作为独立服务嵌入，不修改其源码，规避 GPL 与「禁止同类竞争」条款风险。</li>
            <li><strong>管理后台</strong>：对应公司提出的「问数后台管理界面」，把关键字、规则、API、表结构、指标、示例、实体、知识、功能入口全部集中为可导入导出的配置包。</li>
            <li><strong>子模块跳转</strong>：API 工具返回深链（如 /sub/vehicle/V00002），问数结果卡片一键跳转到业务子模块，对应「通用搜索引擎 + 子模块」的定位。</li>
            <li><strong>集成方式</strong>：REST API / 深链 / iframe / MCP；身份令牌透传，权限在引擎侧按角色注入。</li>
          </ul>
        </div>
        <div className="card card-pad">
          <div className="card-title"><Cpu size={15} /> 2026 同行与顶刊给我们的三条结论</div>
          <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.9, fontSize: 13 }}>
            <li><strong>语义层是准确率主杠杆</strong>：AtScale 2026 的 7 模型 410 题对照中，语义层给每个模型 +20~31 分，换模型最多差 17.6 分；dbt 2026 基准中语义层把准确率推到 98.2%~100%。</li>
            <li><strong>「语义层 + 确定性编译」是主流方向</strong>：ThoughtSpot Spotter Semantics 用确定性 search tokens 而非 LLM 直出 SQL；Snowflake Cortex Analyst 用 Semantic Views；SMQ 论文用语义中间表示 + 确定性编译器在 Spider2-Snow 达到 94.15%。</li>
            <li><strong>从「一张图」到「一次分析」</strong>：2026 年 ChatBI 竞争点转向复合问题、归因、证据链、报告与闭环；这正是我们对话层与综合搜索的演进方向。</li>
            <li><strong>场景模板化与插件市场</strong>：FineChatBI、观远、DataWind、SwiftAgent 都以行业模板/场景包降低落地成本；智问用「场景中心 + 目录插件 + 后台安装 + 数据接入」把场景做成可放取资产，而不是写进引擎。</li>
          </ul>
        </div>
      </div>
    </div>
  );
}

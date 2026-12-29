import { useEffect, useState } from 'react';
import { ArrowRight, Boxes, Cpu, Database, Layers, MessageSquareText, Puzzle, Scale, ShieldCheck, Sparkles, Workflow } from 'lucide-react';
import { api } from '../api';
import type { ScenarioItem } from '../types';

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
  packs: { id: string; name: string; version: string; description?: string; active: boolean }[];
};

const PILLARS = [
  { key: 'ask', label: '问', title: '统一入口', desc: '一句话搜索与问数：指标、实体、文档、网页统一召回。', route: '/search', api: '/api/search/multi · /api/ask' },
  { key: 'judge', label: '判', title: '判断台', desc: 'State + Questions → Noul / Score / Choice；判断在判断层，决策在代码。', route: '/judge', api: '/api/v3/judge · /api/engine/judge' },
  { key: 'act', label: '办', title: '决策与交付', desc: '决策引擎返回结果与链接，业务系统在上层办理；交付中心一键打包。', route: '/engine', api: '/api/engine/decide · /api/v3/decide' },
];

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
  ];

  return (
    <div className="arch fade-up arch3">
      <div className="arch3-hero">
        <div className="arch3-hero-kicker"><Sparkles size={14} /> 智问 ZhiWen 3.0 · 问 → 判 → 办</div>
        <h1>一个决策操作系统</h1>
        <p>先问清楚，再判明白，最后办到位。引擎只做检索、路由与决策；业务系统在上层办理；业务差异来自配置包与插件。</p>
      </div>

      <div className="arch3-pillars">
        {PILLARS.map((p) => (
          <a key={p.key} className={'arch3-pillar pillar-' + p.key} href={'#' + p.route}>
            <span className="arch3-pillar-label">{p.label}</span>
            <div>
              <strong>{p.title}</strong>
              <p>{p.desc}</p>
              <code>{p.api}</code>
            </div>
            <ArrowRight size={15} />
          </a>
        ))}
      </div>

      <div className="arch-cols">
        <div className="card card-pad">
          <div className="card-title"><Layers size={15} /> 接入与交互层</div>
          <div className="arch3-boxes">
            <div className="arch3-box"><b>通用搜索</b><span>一个搜索框，多引擎融合、结果直达</span></div>
            <div className="arch3-box"><b>智能问数</b><span>指标、图表、结论、SQL 与溯源</span></div>
            <div className="arch3-box accent"><b>判断台</b><span>State → Noul / Score / Choice → 代码策略</span></div>
            <div className="arch3-box accent"><b>决策引擎</b><span>decision / results / links，业务系统在上层</span></div>
            <div className="arch3-box"><b>交付中心</b><span>五步法、验收清单、一键交付包</span></div>
            <div className="arch3-box"><b>开放 API / MCP / 嵌入</b><span>REST、只读 MCP、iframe 与 SDK</span></div>
          </div>
        </div>
        <div className="card card-pad">
          <div className="card-title"><ShieldCheck size={15} /> 关键取舍</div>
          <ul className="arch3-list">
            <li><strong>确定性优先</strong>：语义层 + 规则 + 护栏，LLM 只做受控增强。</li>
            <li><strong>可离线</strong>：无模型 Key 也能搜索、问数、判断与决策。</li>
            <li><strong>业务无关</strong>：引擎不含行业词；换配置包即换业务。</li>
            <li><strong>可解释 / 可治理</strong>：路由、SQL、判断 trace 全链路可追溯与审计。</li>
          </ul>
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-title"><Cpu size={15} /> 通用引擎能力地图 <span className="sub">业务无关核心 · 13 个业务场景共用同一引擎</span></div>
        {!caps && !err && <div style={{ color: 'var(--muted)', fontSize: 12 }}>加载中…</div>}
        {err && <div className="refused-card">{err}</div>}
        {caps && (
          <>
            <div className="arch3-positioning">{caps.positioning}</div>
            <div className="cap-grid arch3-cap-grid">
              {caps.capabilities.map((g) => (
                <div key={g.group} className="cap-group">
                  <div className="cap-group-title">{g.group}</div>
                  {g.items.map((it) => (
                    <div key={it.name} className="cap-item">
                      <div className="cap-item-head">
                        <span>{it.name}</span>
                        <span className={'cap-status ' + (it.status === 'ready' ? 'ready' : 'planned')}>{it.status === 'ready' ? '已具备' : '规划中'}</span>
                      </div>
                      <div className="cap-item-desc">{it.desc}</div>
                    </div>
                  ))}
                </div>
              ))}
            </div>
            <div className="arch3-chips">
              <span className="arch3-chips-label">当前配置包「{pack.name}」：</span>
              {packChips.map(([k, v]) => <span key={k} className="context-chip">{k} {v ?? 0}</span>)}
            </div>
            <div className="arch3-loaded">已加载业务包：{caps.packs.length} 个场景（内置 4 个 + 目录插件 9 个），可按需导入 / 切换；当前示例：{pack.name}。</div>
          </>
        )}
      </div>

      <div className="card card-pad">
        <div className="card-title"><Boxes size={15} /> 场景矩阵 · {scenarios.length || 13} 个业务场景 <span className="sub">内置 4 个 + 目录插件 9 个</span></div>
        <div className="arch3-scenario-text">
          13 个业务场景：交通监管、零售经营、设备维保、政务服务热线、能源园区、医疗门诊、教育校园、文旅景区、农业种植、物流配送、社区物业、餐饮连锁、直播电商。
          每个场景自带指标、维度、术语、实体、API、FAQ、角色、子模块与闭卷基准；当前示例为「{pack.name || '通用引擎'}」，完整清单见「场景中心」。
        </div>
        <div className="arch3-chips">
          {plugins.map((p) => <span key={p.id} className="context-chip">{p.name} · {p.source === 'builtin' ? '内置' : p.source === 'directory' ? '目录插件' : '后台安装'}{p.enabled ? '' : '（停用）'}</span>)}
          {!plugins.length && <span className="small muted">插件加载中…</span>}
        </div>
        <div className="arch3-chips">
          {submodules.map((s) => <span key={s.id} className="context-chip">{s.name} · {s.type}</span>)}
          {!submodules.length && <span className="small muted">当前业务包暂无子模块</span>}
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-title"><Workflow size={15} /> 各业务系统如何接入</div>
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
        <div className="arch3-chips">
          {(caps?.integration_modes || []).map((m) => <span key={m.name} className="context-chip" title={m.desc}>{m.name}</span>)}
        </div>
      </div>
    </div>
  );
}

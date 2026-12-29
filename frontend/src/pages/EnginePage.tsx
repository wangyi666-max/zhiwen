import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight, Braces, CheckCircle2, Code2, Copy, Cpu, ExternalLink, Globe, Layers, Play, Search,
  ShieldCheck, Sparkles, Terminal, Workflow,
} from 'lucide-react';
import { api } from '../api';
import { toast } from '../components/ui';
import type { Role } from '../types';
import SearchTopbar from '../components/SearchTopbar';
import MobileTabbar from '../components/MobileTabbar';

type EngineManifest = {
  name: string;
  version: string;
  business_agnostic: boolean;
  positioning: string;
  principles: string[];
  endpoints: { method: string; path: string; desc: string }[];
  integration_modes: { name: string; desc: string }[];
  no_business_ui_required: boolean;
  business_layer: string;
};

type DecideItem = {
  id?: string;
  kind?: string;
  kind_label?: string;
  title?: string;
  snippet?: string;
  link?: string;
  link_type?: string;
  action?: string;
  source?: string;
  score?: number;
  matched_engines?: string[];
};

type DecideResult = {
  query: string;
  decision: 'search' | 'refuse' | 'empty';
  reason: string;
  message: string;
  total: number;
  results: DecideItem[];
  links: { title?: string; link?: string; kind?: string; action?: string; link_type?: string }[];
  suggestions?: { text?: string; kind?: string; kind_label?: string }[];
  recovery?: string[];
  engine: { name: string; version: string; business_agnostic: boolean };
  trace: Record<string, any>;
};

type JudgeAnswer = {
  type: 'noul' | 'score' | 'choice';
  noul?: number;
  score?: number;
  choice?: string;
  probabilities?: number[] | Record<string, number>;
  confidence?: number;
  trace?: Record<string, any>;
};

type JudgeResult = {
  answers: Record<string, JudgeAnswer>;
  engine: { name: string; mode: string; external_model_called: boolean; architecture?: string };
  trace: Record<string, any>;
};

const JUDGE_STATE = {
  docs: { top_level_count: 6, archive_count: 31 },
  architecture: { summary_only: true, pack_cards_removed: true },
  security: { auth_required: false },
  verification: { tests: '208 passed' },
};

const JUDGE_QUESTIONS = {
  docs_concise: {
    type: 'noul',
    instructions: 'Is the documentation concise: core docs kept and historical docs archived?',
    checks: [
      { path: 'docs.top_level_count', op: 'lte', value: 6 },
      { path: 'docs.archive_count', op: 'gte', value: 25 },
    ],
  },
  architecture_clarity: {
    type: 'score',
    instructions: 'How clear and uncluttered is the architecture page?',
    criteria: ['Cluttered', 'Mostly clear', 'Clear and concise'],
    checks: [
      { level: 2, checks: [{ path: 'architecture.summary_only', op: 'truthy' }, { path: 'architecture.pack_cards_removed', op: 'truthy' }] },
      { level: 1, checks: [{ path: 'architecture.summary_only', op: 'truthy' }] },
    ],
  },
  next_improvement: {
    type: 'choice',
    instructions: 'Which area is the most important next improvement?',
    choices: ['security_and_auth', 'ui_ux_and_mobile', 'docs'],
    checks: [{ choice: 'security_and_auth', checks: [{ path: 'security.auth_required', op: 'falsy' }] }],
  },
};

const EXAMPLES = [
  { label: '查实体', query: '西安市第一医院' },
  { label: '查指标', query: '2026年各市的报警总数' },
  { label: '查口径', query: '药占比口径' },
  { label: '交易拒答', query: '帮我订一张去北京的机票' },
];

const DECISION_LABEL: Record<string, string> = {
  search: '检索结果',
  refuse: '边界拒答',
  empty: '无匹配结果',
};

const CODE_TABS = ['cURL', 'JavaScript', 'Python', 'MCP'] as const;
type CodeTab = (typeof CODE_TABS)[number];

function buildSnippets(origin: string, q: string): Record<CodeTab, string> {
  const query = q || '西安市第一医院';
  const payload = JSON.stringify({ query, role_id: 'province' });
  return {
    cURL: `curl -s ${origin}/api/engine/decide \\
  -H "Content-Type: application/json" \\
  -d '${payload}'`,
    JavaScript: `const res = await fetch('${origin}/api/engine/decide', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ query: ${JSON.stringify(query)}, role_id: 'province' }),
});
const { decision, results, links } = await res.json();
if (decision === 'search') window.location.href = links[0]?.link || '/';`,
    Python: `import requests

resp = requests.post(
    "${origin}/api/engine/decide",
    json={"query": ${JSON.stringify(query)}, "role_id": "province"},
    timeout=10,
)
data = resp.json()  # decision: search | refuse | empty
print(data["decision"], len(data["results"]), data["links"])`,
    MCP: `// MCP Streamable HTTP: POST ${origin}/mcp
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "zhiwen_decide",
    "arguments": { "query": ${JSON.stringify(query)} }
  }
}`,
  };
}

function openLink(link: string) {
  if (!link) return;
  if (link.startsWith('http')) {
    window.open(link, '_blank', 'noopener,noreferrer');
    return;
  }
  const path = link.replace(/^#/, '').replace(/^\/#/, '');
  window.location.hash = '#' + (path.startsWith('/') ? path : '/' + path);
}

export default function EnginePage({
  roleId,
  roles,
  onChangeRole,
  onNavigate,
  llmReady,
}: {
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
}) {
  const [manifest, setManifest] = useState<EngineManifest | null>(null);
  const [query, setQuery] = useState('西安市第一医院');
  const [result, setResult] = useState<DecideResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [codeTab, setCodeTab] = useState<CodeTab>('cURL');
  const [copied, setCopied] = useState(false);
  const [judgeResult, setJudgeResult] = useState<JudgeResult | null>(null);
  const [judgeLoading, setJudgeLoading] = useState(false);
  const [judgeError, setJudgeError] = useState('');
  const ran = useRef(false);

  const run = async (value?: string) => {
    const q = (value ?? query).trim();
    if (!q) {
      setError('请输入要检索的问题或关键词');
      return;
    }
    setQuery(q);
    setLoading(true);
    setError('');
    try {
      const data = await api.post<DecideResult>('/api/engine/decide', { query: q, role_id: roleId, limit: 10 });
      setResult(data);
    } catch (e: any) {
      setError(e.message || '决策引擎调用失败');
    } finally {
      setLoading(false);
    }
  };

  const runJudge = async () => {
    setJudgeLoading(true);
    setJudgeError('');
    try {
      const data = await api.post<JudgeResult>('/api/engine/judge', { state: JUDGE_STATE, questions: JUDGE_QUESTIONS });
      setJudgeResult(data);
    } catch (e: any) {
      setJudgeError(e.message || '结构化判断调用失败');
    } finally {
      setJudgeLoading(false);
    }
  };

  useEffect(() => {
    api.get<EngineManifest>('/api/engine/manifest').then(setManifest).catch(() => {});
  }, []);

  useEffect(() => {
    if (ran.current) return;
    ran.current = true;
    run('西安市第一医院');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const decision = result?.decision || '';
  const snippets = buildSnippets(window.location.origin, query.trim());

  return (
    <div className="search-page engine-page" data-testid="engine-page">
      <SearchTopbar
        active="engine"
        roleId={roleId}
        roles={roles}
        onChangeRole={onChangeRole}
        onNavigate={onNavigate}
        llmReady={llmReady}
      />
      <main id="main-content" tabIndex={-1} className="search-main engine-main">
        <section className="engine-hero">
          <div className="eng-hero-kicker"><Cpu size={14} /> 企业级决策引擎 · 业务无关</div>
          <h1>企业级决策引擎，业务系统在上层</h1>
          <p>
            引擎只做检索、路由与决策；业务系统调用 API 拿到结果与链接后自行跳转或办理。
            不绑定业务 UI，不执行交易或写操作，没有业务配置包也能运行。
          </p>
          <div className="engine-hero-pills">
            <span className="pill ok"><CheckCircle2 size={12} /> 业务无关 · business_agnostic</span>
            <span className="pill"><ShieldCheck size={12} /> 交易 / 写操作拒答</span>
            <span className="pill"><Code2 size={12} /> REST / MCP / 嵌入</span>
            {manifest && <span className="pill brand">v{manifest.version}</span>}
          </div>
        </section>

        <div className="engine-grid">
          <section className="engine-card engine-console" data-testid="engine-console">
            <div className="engine-card-head">
              <div>
                <h2><Terminal size={17} /> 在线调试</h2>
                <p>输入一句话，看引擎如何决策、返回哪些结果与跳转链接。</p>
              </div>
              <span className="engine-endpoint">POST /api/engine/decide</span>
            </div>
            <div className="engine-query-row">
              <label className="engine-query-label" htmlFor="engine-query">问题或关键词</label>
              <div className="engine-query-box">
                <div className="engine-query-field">
                  <Search size={17} />
                  <input
                    id="engine-query"
                    data-testid="engine-query"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') run(); }}
                    placeholder="例如：西安市第一医院 / 2026年各市的报警总数 / 帮我订票"
                  />
                </div>
                <button className="btn primary" onClick={() => run()} disabled={loading} data-testid="engine-run">
                  <Play size={14} /> {loading ? '决策中…' : '运行决策'}
                </button>
              </div>
            </div>
            <div className="engine-examples">
              <span className="muted small">试试</span>
              {EXAMPLES.map((ex) => (
                <button key={ex.query} className="hot-chip" onClick={() => run(ex.query)}>{ex.label}：{ex.query}</button>
              ))}
            </div>

            {error && <div className="refused-card">{error}</div>}
            {result && (
              <div className="engine-result" data-testid="engine-decision" data-decision={decision}>
                <div className="engine-decision-row">
                  <span className={`engine-decision-badge decision-${decision}`}>{DECISION_LABEL[decision] || decision}</span>
                  <span className="muted small">decision: {decision}</span>
                  <span className="muted small">total: {result.total}</span>
                  <span className="muted small">took: {result.trace?.took_ms ?? '-'} ms</span>
                  <span className="pill ok">business_pack_required: false</span>
                </div>
                <p className="engine-message" aria-live="polite">{result.message}</p>
                {result.results.length > 0 && (
                  <div className="engine-results" data-testid="engine-results">
                    {result.results.map((item, i) => (
                      <button
                        key={`${item.id || item.title}-${i}`}
                        className="engine-result-item"
                        onClick={() => item.link && openLink(item.link)}
                      >
                        <span className="engine-result-kind">{item.kind_label || item.kind || '结果'}</span>
                        <span className="engine-result-body">
                          <strong>{item.title}</strong>
                          <span>{item.snippet}</span>
                          <code>{item.link}</code>
                        </span>
                        {item.link?.startsWith('http') ? <ExternalLink size={14} /> : <ArrowRight size={14} />}
                      </button>
                    ))}
                  </div>
                )}
                {result.decision === 'empty' && (
                  <div className="engine-empty">
                    <div>没有匹配结果；可以换更短的关键词，或由业务系统补充文档/收录。</div>
                    {result.suggestions && result.suggestions.length > 0 && (
                      <div className="engine-suggestions">
                        {result.suggestions.map((s) => (
                          <button key={s.text} className="hot-chip" onClick={() => run(s.text || '')}>{s.text}</button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                {result.decision === 'refuse' && (
                  <div className="engine-refuse-note">
                    <ShieldCheck size={15} /> 交易、支付、下单、退款、审批等写操作不在引擎范围内；业务办理请留在上层业务系统。
                  </div>
                )}
                <details className="engine-trace" data-testid="engine-trace">
                  <summary><Braces size={13} /> 查看 trace</summary>
                  <pre>{JSON.stringify(result.trace, null, 2)}</pre>
                </details>
              </div>
            )}
          </section>

          <aside className="engine-side">
            <section className="engine-card">
              <div className="engine-card-head">
                <div>
                  <h2><Workflow size={17} /> 业务在上层，引擎在下层</h2>
                  <p>引擎负责检索、路由与决策，业务系统负责页面、流程与办理。</p>
                </div>
              </div>
              <ol className="engine-flow">
                <li><span>1</span><div><strong>业务系统调用引擎</strong><p>门户、IM、业务系统后端调用 <code>POST /api/engine/decide</code>，透传角色与租户。</p></div></li>
                <li><span>2</span><div><strong>引擎返回决策与链接</strong><p>返回 <code>search / refuse / empty</code>、结果、<code>link</code> 与 <code>action</code>。</p></div></li>
                <li><span>3</span><div><strong>业务系统跳转或办理</strong><p>打开档案、问数、文档或外链；审批、支付、下单留在业务系统。</p></div></li>
              </ol>
            </section>

            <section className="engine-card" data-testid="engine-manifest">
              <div className="engine-card-head">
                <div>
                  <h2><Layers size={17} /> 引擎清单</h2>
                  <p>{manifest?.positioning || '引擎只做检索、路由与决策；业务系统在上层。'}</p>
                </div>
              </div>
              <div className="engine-endpoints">
                {(manifest?.endpoints || [
                  { method: 'GET', path: '/api/engine/manifest', desc: '引擎清单与契约' },
                  { method: 'POST', path: '/api/engine/decide', desc: '决策、结果与链接' },
                ]).map((e) => (
                  <div className="engine-endpoint-row" key={`${e.method}-${e.path}`}>
                    <span className={`engine-method method-${e.method.toLowerCase()}`}>{e.method}</span>
                    <code>{e.path}</code>
                    <span>{e.desc}</span>
                  </div>
                ))}
              </div>
              <div className="engine-modes">
                {(manifest?.integration_modes || []).map((m) => (
                  <span className="tag gray" key={m.name}>{m.name}</span>
                ))}
              </div>
            </section>
          </aside>
        </div>

        <section className="engine-section">
          <div className="search-section-head">
            <h2>企业级决策引擎</h2>
            <span>企业级决策引擎可独立接入业务系统，不需要业务后台、大屏或子模块</span>
          </div>
          <div className="engine-delivery-grid">
            <div className="engine-delivery-card"><Code2 size={18} /><strong>最小调用</strong><p>一个 HTTP 接口即可接入：输入 query，返回 decision、results、links 与 trace。</p></div>
            <div className="engine-delivery-card"><ShieldCheck size={18} /><strong>边界清晰</strong><p>只读检索与决策；交易、支付、下单、退款、审批明确拒答。</p></div>
            <div className="engine-delivery-card"><Globe size={18} /><strong>无业务包也能跑</strong><p>文档、外部收录与互联网搜索即可提供通用检索；业务包是可选项。</p></div>
            <div className="engine-delivery-card"><Sparkles size={18} /><strong>可追溯</strong><p>每次决策返回 trace：引擎、耗时、命中来源与业务包依赖标记。</p></div>
          </div>
        </section>

        <section className="engine-section">
          <div className="search-section-head">
            <h2>接入方式</h2>
            <span>业务系统按自己的技术栈选择</span>
          </div>
          <div className="engine-integration-grid">
            <button className="search-integration-card" onClick={() => onNavigate('/apis')}>
              <span className="search-integration-icon"><Code2 size={17} /></span>
              <div><strong>REST API</strong><p>业务系统后端直接调用 <code>/api/engine/decide</code>，拿到结果与链接后自行跳转。</p></div>
              <ArrowRight size={15} />
            </button>
            <button className="search-integration-card" onClick={() => onNavigate('/arch')}>
              <span className="search-integration-icon"><Layers size={17} /></span>
              <div><strong>只读 MCP</strong><p>外部 AI 客户端通过 <code>/mcp</code> 调用 <code>zhiwen_decide</code>，不暴露交易或写操作。</p></div>
              <ArrowRight size={15} />
            </button>
            <button className="search-integration-card" onClick={() => onNavigate('/delivery')}>
              <span className="search-integration-icon"><Terminal size={17} /></span>
              <div><strong>企业级交付文档</strong><p>交付中心下载 <code>06-企业级决策引擎.md</code>，含最小调用、响应结构与接入步骤。</p></div>
              <ArrowRight size={15} />
            </button>
          </div>
        </section>

        <section className="engine-section" data-testid="engine-snippets">
          <div className="search-section-head">
            <h2>接入代码</h2>
            <span>复制即用：调用决策引擎、拿到结果与链接后由业务系统自行跳转</span>
          </div>
          <div className="engine-code-card">
            <div className="engine-code-bar">
              <div className="engine-code-tabs" role="tablist" aria-label="接入代码语言">
                {CODE_TABS.map((tab) => (
                  <button
                    key={tab}
                    role="tab"
                    aria-selected={codeTab === tab}
                    className={`engine-code-tab ${codeTab === tab ? 'active' : ''}`}
                    onClick={() => { setCodeTab(tab); setCopied(false); }}
                  >{tab}</button>
                ))}
              </div>
              <button
                className="btn sm"
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(snippets[codeTab]);
                    setCopied(true);
                    toast('已复制接入代码');
                  } catch {
                    toast('复制失败，请手动选择代码', 'error');
                  }
                }}
              >
                <Copy size={13} /> {copied ? '已复制' : '复制代码'}
              </button>
            </div>
            <pre className="engine-code" data-testid="engine-code"><code>{snippets[codeTab]}</code></pre>
            <div className="engine-code-foot">
              <span><ShieldCheck size={13} /> 只读检索与决策</span>
              <span><Code2 size={13} /> 响应含 decision / results / links / trace</span>
              <span><Globe size={13} /> 透传 role_id / X-Tenant-Id</span>
            </div>
          </div>
        </section>

        <section className="engine-section" data-testid="engine-judge">
          <div className="search-section-head">
            <h2>结构化判断原语（Jev 架构启发）</h2>
            <span>State + Questions + Noul / Score / Choice；判断在判断层，决策在代码</span>
          </div>
          <div className="engine-card" style={{ padding: 16 }}>
            <div style={{ fontSize: 13, color: 'var(--muted)', lineHeight: 1.8, marginBottom: 10 }}>
              借鉴 Jev / TypeSafe System One 的开源架构：把证据作为 <code>state</code>，把要判断的语义写成带类型的 <code>questions</code>，返回带概率/置信度的 <code>noul / score / choice</code>；动作由代码里的真值表策略决定，可测试、可审计。当前为<strong>本地离线实现</strong>（<code>POST /api/engine/judge</code>），不调用外部模型、不需要 Key。
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', marginBottom: 10 }}>
              <button className="btn primary sm" onClick={runJudge} disabled={judgeLoading} data-testid="engine-judge-run">
                <Play size={13} /> {judgeLoading ? '判断中…' : '运行示例评审'}
              </button>
              <span className="context-chip">docs_concise · noul</span>
              <span className="context-chip">architecture_clarity · score</span>
              <span className="context-chip">next_improvement · choice</span>
            </div>
            {judgeError && <div style={{ color: '#b91c1c', fontSize: 12 }}>{judgeError}</div>}
            {judgeResult && (
              <div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
                  {Object.entries(judgeResult.answers).map(([key, a]) => (
                    <div key={key} className="engine-delivery-card" data-testid={`engine-judge-${key}`}>
                      <strong>{key}</strong>
                      <p>
                        {a.type === 'noul' && `noul = ${Number(a.noul ?? 0).toFixed(2)}（${(a.noul ?? 0) >= 0.5 ? '是' : '否'}）`}
                        {a.type === 'score' && `score = ${a.score} / 2`}
                        {a.type === 'choice' && `choice = ${a.choice}`}
                      </p>
                      <span className="context-chip">置信度 {Number(a.confidence ?? 0).toFixed(2)} · {a.type}</span>
                    </div>
                  ))}
                </div>
                <div className="engine-code-foot" style={{ marginTop: 10 }}>
                  <span><ShieldCheck size={13} /> {judgeResult.engine.mode} · 外部模型未调用</span>
                  <span><Code2 size={13} /> 策略在代码：docs_concise ≥ 0.5 → 保持精简；next = security_and_auth → 生产开启登录/HTTPS</span>
                </div>
              </div>
            )}
          </div>
        </section>
      </main>
      <MobileTabbar active="more" onNavigate={onNavigate} />
    </div>
  );
}

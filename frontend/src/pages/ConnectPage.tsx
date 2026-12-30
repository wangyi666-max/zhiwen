import { useEffect, useState } from 'react';
import {
  ArrowRight, BookOpen, Check, Code2, Copy, Cpu, ExternalLink, GitBranch, Layers,
  Plug, ShieldCheck, Workflow,
} from 'lucide-react';
import { api } from '../api';
import { toast } from '../components/ui';

type Role = { id: string; name: string };

const STAGE_DESC: Record<string, string> = {
  state: '共享输入', guards: '代码守卫', questions: '隔离并行', readout: '本地校准',
  policy: '真值表', handler: '只读处理', verify: '校验回退',
};

const CURL_SNIPPET = `curl -X POST http://<host>/api/decision/run \\
  -H 'Content-Type: application/json' \\
  -d '{"state":"2025年各季度报警总数","role_id":"province"}'`;

const LEGACY_LINKS = [
  { label: '通用搜索', path: '/search' },
  { label: '智能问数', path: '/chat' },
  { label: '文档知识库', path: '/admin/documents' },
  { label: '管理后台', path: '/admin/overview' },
  { label: '交付中心', path: '/delivery' },
  { label: '更多工具', path: '/more' },
];

function pct(v: any, digits = 1) {
  const n = Number(v);
  if (!Number.isFinite(n)) return '—';
  return (n * 100).toFixed(digits) + '%';
}

export default function ConnectPage({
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
  const [manifest, setManifest] = useState<any>(null);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.get<any>('/api/decision/manifest').then(setManifest).catch((e: any) => setError(e.message || '加载架构契约失败'));
  }, []);

  const copyCurl = async () => {
    try {
      await navigator.clipboard.writeText(CURL_SNIPPET);
      setCopied(true);
      toast('已复制 curl 示例');
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      toast('复制失败，请手动选择文本复制', 'error');
    }
  };

  const refs: any[] = manifest?.references || [];
  const grouped = ['official', 'paper', 'community'].map((kind) => ({
    kind,
    label: kind === 'official' ? '官方文档与发布' : kind === 'paper' ? '论文与学术' : '开源社区与解读',
    items: refs.filter((r) => r.kind === kind),
  }));
  const metrics = manifest?.model?.metrics || {};
  const dataset = manifest?.dataset || {};
  const endpoints: any[] = manifest?.endpoints || [];

  return (
    <div className="dec-page" data-testid="connect-page">
      <section className="dec-hero">
        <div className="dec-kicker"><Plug size={14} aria-hidden="true" /> Architecture · Contract · Integration</div>
        <h1>架构与接入</h1>
        <p>一个契约，三种接入方式：REST API、只读 MCP、iframe / 嵌入 SDK。业务系统负责页面与交易，智问负责只读检索、问数、判断与校验。</p>
      </section>

      {error && <div className="dec-alert" role="alert">{error}</div>}

      <section className="dec-card" aria-label="决策流水线">
        <div className="dec-section-head">
          <div>
            <h2><Workflow size={18} aria-hidden="true" /> 决策流水线</h2>
            <p className="dec-muted">State → Guards → Questions → Readout → Policy → Handler → Verify → Outcome</p>
          </div>
          {manifest && <span className="dec-mini-pill">v{manifest.version}</span>}
        </div>
        <ol className="dec-pipe-grid">
          {(manifest?.pipeline || ['state', 'guards', 'questions', 'readout', 'policy', 'handler', 'verify']).map((s: string, i: number, arr: string[]) => (
            <li key={s} className="dec-pipe-card">
              <span className="dec-pipe-idx">{String(i + 1).padStart(2, '0')}</span>
              <strong>{s}</strong>
              <em>{STAGE_DESC[s] || s}</em>
              {i < arr.length - 1 && <ArrowRight size={14} className="dec-pipe-arrow" aria-hidden="true" />}
            </li>
          ))}
        </ol>
        <div className="dec-three-grid">
          <div className="dec-three-card">
            <h3><Cpu size={16} aria-hidden="true" /> 判断在模型</h3>
            <p>本地校准读出对同一 state 并行回答隔离的类型化问题，直接给出 Choice / Score / Noul 概率；不调用外部模型或 API Key。</p>
          </div>
          <div className="dec-three-card">
            <h3><GitBranch size={16} aria-hidden="true" /> 决策在代码</h3>
            <p>动作由代码真值表与风险阈值决定：普通 0.5、敏感 0.65、高风险拒答；没有自由文本输出可以决定动作。</p>
          </div>
          <div className="dec-three-card">
            <h3><ShieldCheck size={16} aria-hidden="true" /> 执行在只读处理器</h3>
            <p>ask_data / search / documents / clarify / refuse 复用既有语义层、多引擎检索与目录；校验失败按代码回退链处理。</p>
          </div>
        </div>
      </section>

      <section className="dec-card" aria-label="类型化原语">
        <div className="dec-section-head">
          <div>
            <h2><Layers size={18} aria-hidden="true" /> 类型化原语</h2>
            <p className="dec-muted">契约对齐公开 TypeSafe / Jev 文档：只输出类型化概率，不生成自由文本。</p>
          </div>
        </div>
        <div className="dec-prim-grid">
          {['choice', 'score', 'noul'].map((key) => {
            const p = manifest?.primitives?.[key] || {};
            return (
              <div key={key} className="dec-prim-card">
                <div className="dec-answer-head">
                  <span className={'dec-type-badge ' + key}>{key.toUpperCase()}</span>
                  <code>{key}</code>
                </div>
                <p className="dec-muted">字段：{(p.fields || []).join(' / ') || '—'}</p>
                <p className="dec-prim-formula">{p.confidence || '—'}</p>
              </div>
            );
          })}
        </div>
        <p className="dec-muted">Box（图像定位）为保留原语，本地 readout 未启用。Noul 只给 P(是)，不附带 confidence 字段。</p>
      </section>

      <section className="dec-card" aria-label="API 接入">
        <div className="dec-section-head">
          <div>
            <h2><Code2 size={18} aria-hidden="true" /> API 接入</h2>
            <p className="dec-muted">核心入口 3 个，运行记录、回放、反馈与校准接口见下表。</p>
          </div>
        </div>
        <div className="dec-api-grid">
          <div className="dec-table-wrap">
            <table className="dec-table dec-api-table">
              <thead>
                <tr><th scope="col">方法</th><th scope="col">路径</th><th scope="col">说明</th></tr>
              </thead>
              <tbody>
                {endpoints.map((e: any) => (
                  <tr key={e.method + e.path}>
                    <td><span className={'dec-method ' + String(e.method).toLowerCase()}>{e.method}</span></td>
                    <td><code>{e.path}</code></td>
                    <td>{e.desc}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="dec-curl-card">
            <div className="dec-curl-head">
              <strong>curl 示例</strong>
              <button type="button" className="dec-btn ghost sm" onClick={copyCurl}>
                {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />} {copied ? '已复制' : '复制'}
              </button>
            </div>
            <pre className="dec-pre">{CURL_SNIPPET}</pre>
            <p className="dec-muted">MCP 只读工具：<code>/mcp</code>（zhiwen_decide / zhiwen_search / zhiwen_ask）。嵌入方式：<code>?embed=1</code> 或 iframe SDK。</p>
          </div>
        </div>
      </section>

      <section className="dec-card" aria-label="模型与数据集">
        <div className="dec-section-head">
          <div>
            <h2><Cpu size={18} aria-hidden="true" /> 模型与数据集</h2>
            <p className="dec-muted">
              {manifest?.model?.name || 'zhiwen-systemone-local'} v{manifest?.model?.version || '—'} · 训练 {manifest?.model?.train_size ?? '—'} / 校准 {manifest?.model?.calibration_size ?? '—'} / 测试 {manifest?.model?.test_size ?? '—'}
            </p>
          </div>
          <span className="dec-mini-pill">本地离线 · 外部模型未调用</span>
        </div>
        <div className="dec-model-grid">
          <div className="dec-table-wrap">
            <table className="dec-table">
              <thead>
                <tr><th scope="col">读出任务</th><th scope="col">类型</th><th scope="col">准确率</th><th scope="col">Brier</th><th scope="col">ECE</th><th scope="col">温度 T</th></tr>
              </thead>
              <tbody>
                {Object.entries(metrics).map(([head, m]: [string, any]) => (
                  <tr key={head}>
                    <td><code>{head}</code></td>
                    <td>{manifest?.questions?.[head]?.type || '—'}</td>
                    <td>{m.accuracy !== undefined ? pct(m.accuracy, 1) : '—'}</td>
                    <td>{m.brier !== undefined ? Number(m.brier).toFixed(3) : '—'}</td>
                    <td>{m.ece !== undefined ? Number(m.ece).toFixed(3) : '—'}</td>
                    <td>{m.temperature !== undefined ? Number(m.temperature).toFixed(2) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="dec-dataset-card">
            <h3>路由数据集</h3>
            <p className="dec-muted">共 {dataset.count ?? '—'} 条标注样本 · sha256 {String(dataset.sha256 || '').slice(0, 12) || '—'}</p>
            <div className="dec-dataset-bars">
              {Object.entries(dataset.counts || {}).map(([intent, n]: [string, any]) => (
                <div key={intent} className="dec-bar-row">
                  <span>{intent}</span>
                  <div className="dec-bar"><i style={{ width: Math.max(4, Math.round((Number(n) / Math.max(1, Number(dataset.count || 1))) * 100)) + '%' }} /></div>
                  <em>{n}</em>
                </div>
              ))}
            </div>
            <p className="dec-muted">本地 readout 是离线特征模型 + 温度校准，遵循 Jev 架构契约；它不是 TypeSafe Jev 模型本身，也不宣称完成真实 RLCD 训练。</p>
          </div>
        </div>
      </section>

      <section className="dec-card" aria-label="边界与来源">
        <div className="dec-section-head">
          <div>
            <h2><BookOpen size={18} aria-hidden="true" /> 边界与调研来源</h2>
            <p className="dec-muted">区分官方披露、论文方法、社区观察与本地实现边界。</p>
          </div>
        </div>
        <ul className="dec-plain-list dec-boundary-list">
          {(manifest?.boundaries || []).map((b: string) => <li key={b}>{b}</li>)}
        </ul>
        <div className="dec-ref-grid">
          {grouped.map((g) => (
            <div key={g.kind} className="dec-ref-col">
              <h3>{g.label}</h3>
              <ul>
                {g.items.map((r: any) => (
                  <li key={r.url}>
                    <a href={r.url} target="_blank" rel="noreferrer">
                      {r.title} <ExternalLink size={12} aria-hidden="true" />
                    </a>
                  </li>
                ))}
                {!g.items.length && <li className="dec-muted">—</li>}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section className="dec-card" aria-label="兼容入口">
        <div className="dec-section-head">
          <div>
            <h2>兼容入口</h2>
            <p className="dec-muted">新主界面只保留决策台、运行与校准、架构与接入三个入口；后台与旧版工具仍可通过以下链接进入。</p>
          </div>
        </div>
        <div className="dec-links">
          {LEGACY_LINKS.map((l) => (
            <button key={l.path} type="button" className="dec-chip" onClick={() => onNavigate(l.path)}>{l.label}</button>
          ))}
        </div>
      </section>
    </div>
  );
}

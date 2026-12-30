import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle, ArrowRight, CheckCircle2, CircleHelp, Database, FileText, Play, RotateCcw,
  Search, ShieldAlert, Sparkles, XCircle,
} from 'lucide-react';
import { api } from '../api';

type Role = { id: string; name: string };

type Manifest = {
  version: string;
  tagline: string;
  positioning: string;
  pipeline: string[];
  architecture: Record<string, string>;
  primitives: Record<string, any>;
  questions: Record<string, { type: string; instructions: string; criteria?: any }>;
  handlers: { action: string; label: string; desc: string }[];
  examples: { id: string; title: string; query: string; expected_action: string }[];
  model: { name: string; version: string; metrics: Record<string, any> };
};

type Answer = {
  type: string;
  noul?: number;
  score?: number;
  choice?: string;
  confidence?: number;
  probabilities?: Record<string, number>;
  legend?: Record<string, string>;
};

type RunResult = {
  id: string;
  query: string;
  action: string;
  predicted_action: string;
  label?: string;
  message: string;
  answers: Record<string, Answer>;
  policy: Record<string, any>;
  output: Record<string, any>;
  handler: Record<string, any>;
  verify: Record<string, any>;
  fallback: Record<string, any> | null;
  guard: Record<string, any> | null;
  trace: Record<string, any>;
  usage: { total_ms: number; readout_ms: number };
  created_at: string;
};

const STAGE_LABEL: Record<string, string> = {
  state: '状态', guards: '守卫', questions: '类型化问题', readout: '本地读出',
  policy: '代码策略', handler: '只读处理', verify: '校验回退',
};

const ACTION_META: Record<string, { label: string; cls: string; icon: any }> = {
  ask_data: { label: '智能问数', cls: 'ask', icon: Database },
  search: { label: '通用检索', cls: 'search', icon: Search },
  documents: { label: '文档检索', cls: 'docs', icon: FileText },
  clarify: { label: '澄清引导', cls: 'clarify', icon: CircleHelp },
  refuse: { label: '边界拒答', cls: 'refuse', icon: ShieldAlert },
};

function pct(v: any, digits = 0) {
  const n = Number(v);
  if (!Number.isFinite(n)) return '—';
  return (n * 100).toFixed(digits) + '%';
}

function num(v: any, digits = 2) {
  const n = Number(v);
  if (!Number.isFinite(n)) return '—';
  return n.toFixed(digits);
}

function AnswerCard({ qid, answer, spec }: { qid: string; answer: Answer; spec?: Manifest['questions'][string] }) {
  const title = spec?.instructions || qid;
  if (answer.type === 'noul') {
    const p = Number(answer.noul ?? 0);
    const yes = p >= 0.5;
    return (
      <div className="dec-answer-card" data-testid={`answer-${qid}`}>
        <div className="dec-answer-head">
          <span className="dec-type-badge noul">Noul</span>
          <code>{qid}</code>
          <span className="dec-answer-val">{pct(p)}</span>
        </div>
        <div className="dec-answer-title">{title}</div>
        <div className="dec-bar"><i style={{ width: Math.max(2, Math.min(100, p * 100)) + '%' }} /></div>
        <div className="dec-answer-foot">P(是) = {num(p, 3)} · {yes ? '偏“是”' : '偏“否”'} · 无 confidence 字段</div>
      </div>
    );
  }
  if (answer.type === 'choice') {
    const entries = Object.entries(answer.probabilities || {}).sort((a, b) => Number(b[1]) - Number(a[1]));
    return (
      <div className="dec-answer-card" data-testid={`answer-${qid}`}>
        <div className="dec-answer-head">
          <span className="dec-type-badge choice">Choice</span>
          <code>{qid}</code>
          <span className="dec-answer-val">{pct(answer.confidence)}</span>
        </div>
        <div className="dec-answer-title">{title}</div>
        <div className="dec-choice-picked">{answer.choice}</div>
        <div className="dec-bars">
          {entries.map(([key, val]) => (
            <div key={key} className={'dec-bar-row' + (key === answer.choice ? ' active' : '')}>
              <span>{key}</span>
              <div className="dec-bar"><i style={{ width: Math.max(2, Math.min(100, Number(val) * 100)) + '%' }} /></div>
              <em>{pct(val)}</em>
            </div>
          ))}
        </div>
        <div className="dec-answer-foot">confidence = (K·max p − 1)/(K − 1) = {num(answer.confidence, 3)}</div>
      </div>
    );
  }
  const criteria = Array.isArray(spec?.criteria) ? spec!.criteria as string[] : [];
  const probs = answer.probabilities || {};
  const score = Number(answer.score ?? 0);
  const entries = Object.entries(probs).sort((a, b) => Number(a[0]) - Number(b[0]));
  return (
    <div className="dec-answer-card" data-testid={`answer-${qid}`}>
      <div className="dec-answer-head">
        <span className="dec-type-badge score">Score</span>
        <code>{qid}</code>
        <span className="dec-answer-val">{pct(answer.confidence)}</span>
      </div>
      <div className="dec-answer-title">{title}</div>
      <div className="dec-score-picked">
        <strong>{num(score, 2)}</strong>
        <span>/ {Math.max(0, criteria.length - 1)} · {criteria[Math.round(score)] || answer.legend?.[String(Math.round(score))] || '档位 ' + Math.round(score)}</span>
      </div>
      <div className="dec-bars">
        {entries.map(([key, val]) => (
          <div key={key} className={'dec-bar-row' + (Number(key) === Math.round(score) ? ' active' : '')}>
            <span>{criteria[Number(key)] || answer.legend?.[key] || key}</span>
            <div className="dec-bar"><i style={{ width: Math.max(2, Math.min(100, Number(val) * 100)) + '%' }} /></div>
            <em>{pct(val)}</em>
          </div>
        ))}
      </div>
      <div className="dec-answer-foot">score = 期望档位 Σ i·p_i；confidence 按偏离度公式计算</div>
    </div>
  );
}

function RunOutput({ result, onUseExample }: { result: RunResult; onUseExample: (q: string) => void }) {
  const out = result.output || {};
  if (result.action === 'ask_data') {
    const columns: string[] = out.columns || [];
    const rows: any[][] = out.rows || [];
    return (
      <div className="dec-output">
        {columns.length > 0 && rows.length > 0 && (
          <div className="dec-table-wrap">
            <table className="dec-table">
              <thead>
                <tr>{columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr>
              </thead>
              <tbody>
                {rows.slice(0, 8).map((row, i) => (
                  <tr key={i}>{row.map((cell, j) => <td key={j}>{typeof cell === 'number' ? cell.toLocaleString('zh-CN') : String(cell ?? '—')}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {out.sql && (
          <details className="dec-details">
            <summary>查看受控 SQL 与溯源</summary>
            <pre className="dec-pre">{out.sql}</pre>
            {out.explanation && <p className="dec-muted">{out.explanation}</p>}
          </details>
        )}
        {Array.isArray(out.followups) && out.followups.length > 0 && (
          <div className="dec-chips" aria-label="追问建议">
            {out.followups.slice(0, 4).map((q: string) => (
              <button key={q} type="button" className="dec-chip" onClick={() => onUseExample(q)}>{q}</button>
            ))}
          </div>
        )}
      </div>
    );
  }
  if (result.action === 'search' || result.action === 'documents') {
    const items: any[] = out.items || [];
    if (!items.length) {
      return (
        <div className="dec-output">
          {Array.isArray(out.suggestions) && out.suggestions.length > 0 && (
            <div className="dec-chips">
              {out.suggestions.slice(0, 5).map((s: any) => (
                <button key={s.title || s.question || s.query} type="button" className="dec-chip" onClick={() => onUseExample(s.question || s.query || s.title)}>
                  {s.question || s.title || s.query}
                </button>
              ))}
            </div>
          )}
        </div>
      );
    }
    return (
      <div className="dec-output">
        {out.role_id && <p className="dec-muted">按角色 {out.role_id} 权限过滤</p>}
        <ul className="dec-items">
          {items.slice(0, 6).map((it, idx) => (
            <li key={it.id || idx} className="dec-item">
              <div className="dec-item-head">
                <span className="dec-kind">{it.kind_label || it.kind || '结果'}</span>
                {it.link ? (
                  <a href={it.link} target={it.link.startsWith('http') ? '_blank' : undefined} rel={it.link.startsWith('http') ? 'noreferrer' : undefined} className="dec-item-title">
                    {it.title || '未命名结果'}
                  </a>
                ) : (
                  <span className="dec-item-title">{it.title || '未命名结果'}</span>
                )}
              </div>
              {it.snippet && <p className="dec-item-snippet">{it.snippet}</p>}
              <div className="dec-item-meta">
                {it.source && <span>来源：{it.source}</span>}
                {typeof it.score === 'number' && <span>相关度 {num(it.score, 1)}</span>}
                {Array.isArray(it.matched_engines) && it.matched_engines.length > 0 && <span>引擎：{it.matched_engines.join(' / ')}</span>}
              </div>
            </li>
          ))}
        </ul>
      </div>
    );
  }
  if (result.action === 'clarify') {
    const examples: any[] = out.examples || [];
    const suggestions: any[] = out.suggestions || [];
    return (
      <div className="dec-output">
        {(examples.length > 0 || suggestions.length > 0) && (
          <div className="dec-chips" aria-label="可尝试的查询">
            {examples.slice(0, 4).map((e: any) => (
              <button key={e.query} type="button" className="dec-chip" onClick={() => onUseExample(e.query)}>{e.title}：{e.query}</button>
            ))}
            {suggestions.slice(0, 4).map((s: any) => (
              <button key={s.title || s.question || s.query} type="button" className="dec-chip" onClick={() => onUseExample(s.question || s.query || s.title)}>
                {s.question || s.title || s.query}
              </button>
            ))}
          </div>
        )}
        {Array.isArray(out.capabilities) && out.capabilities.length > 0 && (
          <p className="dec-muted">可处理：{out.capabilities.join(' · ')}</p>
        )}
      </div>
    );
  }
  if (result.action === 'refuse') {
    return (
      <div className="dec-output">
        {Array.isArray(out.boundary) && out.boundary.length > 0 && (
          <ul className="dec-plain-list">
            {out.boundary.map((b: string) => <li key={b}>{b}</li>)}
          </ul>
        )}
        {Array.isArray(out.alternatives) && out.alternatives.length > 0 && (
          <ul className="dec-plain-list">
            {out.alternatives.map((b: string) => <li key={b}>{b}</li>)}
          </ul>
        )}
      </div>
    );
  }
  return <div className="dec-output" />;
}

export default function DecisionPage({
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
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState('');
  const [replay, setReplay] = useState<any>(null);
  const [replayLoading, setReplayLoading] = useState(false);

  useEffect(() => {
    api.get<Manifest>('/api/decision/manifest').then(setManifest).catch((e: any) => setError(e.message || '加载决策契约失败'));
  }, []);

  const examples = useMemo(() => manifest?.examples || [], [manifest]);

  const runQuery = async (text: string) => {
    const q = text.trim();
    if (!q) {
      setError('请先输入一句话');
      return;
    }
    setLoading(true);
    setError('');
    setReplay(null);
    try {
      const data = await api.post<RunResult>('/api/decision/run', {
        state: q, role_id: roleId, include_web: true, limit: 8,
      });
      setResult(data);
    } catch (e: any) {
      setError(e.message || '决策运行失败，请稍后重试');
    } finally {
      setLoading(false);
    }
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    runQuery(query);
  };

  const useExample = (q: string) => {
    setQuery(q);
    runQuery(q);
  };

  const doReplay = async () => {
    if (!result) return;
    setReplayLoading(true);
    try {
      const data = await api.post<any>(`/api/decision/replay/${result.id}`);
      setReplay(data);
    } catch (e: any) {
      setError(e.message || '回放失败');
    } finally {
      setReplayLoading(false);
    }
  };

  const meta = result ? (ACTION_META[result.action] || { label: result.action, cls: 'search', icon: Sparkles }) : null;
  const ActionIcon = meta?.icon || Sparkles;
  const questionEntries = result ? Object.entries(result.answers || {}) : [];
  const evaluated: any[] = result?.policy?.evaluated || [];

  return (
    <div className="dec-page" data-testid="decision-page">
      <section className="dec-hero">
        <div className="dec-kicker"><Sparkles size={14} aria-hidden="true" /> Jev-native Decision OS · v{manifest?.version || '4.0.0'}</div>
        <h1>决策台</h1>
        <p>输入一句话：类型化问题并行读出概率，代码真值表决定动作，只读处理器执行并校验。判断在模型，决策在代码。</p>
        {manifest && (
          <ol className="dec-pipeline" aria-label="决策流水线">
            {manifest.pipeline.map((s, i) => (
              <li key={s} className="dec-pipe-step">
                <span>{STAGE_LABEL[s] || s}</span>
                {i < manifest.pipeline.length - 1 && <ArrowRight size={13} aria-hidden="true" />}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="dec-card dec-input-card" aria-label="输入与示例">
        <form className="dec-form" onSubmit={onSubmit}>
          <label htmlFor="dec-query" className="dec-label">输入一句话</label>
          <div className="dec-form-row">
            <input
              id="dec-query"
              className="dec-input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="例如：2025年各季度报警总数"
              autoComplete="off"
            />
            <button type="submit" className="dec-btn primary" disabled={loading}>
              <Play size={15} aria-hidden="true" /> {loading ? '运行中…' : '运行决策'}
            </button>
          </div>
        </form>
        {examples.length > 0 && (
          <div className="dec-examples" aria-label="示例问题">
            <span className="dec-examples-label">示例</span>
            {examples.map((ex) => (
              <button key={ex.id} type="button" className="dec-chip" onClick={() => useExample(ex.query)} title={ex.title}>
                {ex.query}
              </button>
            ))}
          </div>
        )}
        {error && <div className="dec-alert" role="alert"><AlertTriangle size={15} aria-hidden="true" /> {error}</div>}
      </section>

      {result && meta && (
        <>
          <section className={'dec-card dec-result-card action-' + meta.cls} data-testid="decision-result" aria-label="决策结果">
            <div className="dec-result-top">
              <div className="dec-result-heading">
                <span className={'dec-action-badge ' + meta.cls}>
                  <ActionIcon size={16} aria-hidden="true" /> {meta.label}
                </span>
                <h2>{result.query}</h2>
              </div>
              <div className="dec-result-actions">
                <button type="button" className="dec-btn ghost" onClick={doReplay} disabled={replayLoading} data-testid="replay-btn">
                  <RotateCcw size={14} aria-hidden="true" /> {replayLoading ? '回放中…' : '回放校验'}
                </button>
                <button type="button" className="dec-btn ghost" onClick={() => onNavigate('/runs?run=' + result.id)}>
                  查看运行记录
                </button>
              </div>
            </div>
            <p className="dec-message">{result.message}</p>
            <div className="dec-meta-grid">
              <div><span>策略规则</span><strong>{result.policy?.rule || '—'}</strong></div>
              <div><span>风险等级</span><strong>{result.policy?.risk || '—'}</strong></div>
              <div><span>意图概率</span><strong>{num(result.policy?.probability, 3)}</strong></div>
              <div><span>阈值</span><strong>{num(result.policy?.threshold, 2)}</strong></div>
              <div><span>校验</span><strong className={result.verify?.verified ? 'ok' : 'warn'}>{result.verify?.verified ? '通过' : '未通过'}</strong></div>
              <div><span>总耗时</span><strong>{num(result.usage?.total_ms, 1)} ms</strong></div>
            </div>
            {result.fallback && (
              <div className="dec-note">
                <AlertTriangle size={15} aria-hidden="true" />
                主处理器 {result.fallback.from} 未通过校验（{(result.fallback.failed || []).join('、') || result.fallback.reason}），已按代码回退链转到 {result.fallback.to} 并重新校验。
              </div>
            )}
            {replay && (
              <div className={'dec-note ' + (replay.consistent ? 'ok' : 'warn')} data-testid="replay-result">
                {replay.consistent ? <CheckCircle2 size={15} aria-hidden="true" /> : <XCircle size={15} aria-hidden="true" />}
                {replay.consistent ? '回放一致：守卫、隔离读出与代码策略均复现原结果。' : '回放不一致：请检查模型版本或输入。'}
              </div>
            )}
            <RunOutput result={result} onUseExample={useExample} />
          </section>

          <section className="dec-card" aria-label="类型化问题答案">
            <div className="dec-section-head">
              <div>
                <h2>类型化问题答案</h2>
                <p className="dec-muted">共享 state · 问题隔离并行 fan-out · 问题 ID 不送读出 · 外部模型未调用</p>
              </div>
              {result.trace?.readout?.latency_ms !== undefined && (
                <span className="dec-mini-pill">读出 {num(result.trace.readout.latency_ms, 1)} ms</span>
              )}
            </div>
            {result.guard?.matched ? (
              <div className="dec-guard-box">
                <strong>守卫直接判定：{result.guard.id}</strong>
                <p className="dec-muted">{result.guard.message}</p>
                <ul className="dec-plain-list">
                  {(result.guard.checks || []).map((c: any, i: number) => (
                    <li key={i}>{c.passed ? '✓' : '✗'} {c.id}：{c.detail}</li>
                  ))}
                </ul>
              </div>
            ) : questionEntries.length > 0 ? (
              <div className="dec-answers-grid">
                {questionEntries.map(([qid, ans]) => (
                  <AnswerCard key={qid} qid={qid} answer={ans} spec={manifest?.questions?.[qid]} />
                ))}
              </div>
            ) : (
              <p className="dec-muted">本次运行没有返回类型化答案。</p>
            )}
          </section>

          <section className="dec-card" aria-label="策略与轨迹">
            <details className="dec-details">
              <summary>策略真值表评估（{evaluated.length} 条规则）</summary>
              <ul className="dec-rule-list">
                {evaluated.map((r) => (
                  <li key={r.id} className={r.passed ? 'passed' : ''}>
                    {r.passed ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />}
                    <code>{r.id}</code>
                    <span>→ {r.action}</span>
                    <em>{Object.entries(r.reasons || {}).map(([k, v]) => `${k}: ${v}`).join('；')}</em>
                  </li>
                ))}
              </ul>
            </details>
            <details className="dec-details">
              <summary>完整决策轨迹（state / questions / answers / policy / handler / verify）</summary>
              <pre className="dec-pre">{JSON.stringify(result.trace, null, 2)}</pre>
            </details>
            <p className="dec-muted dec-runid">运行 ID：<code>{result.id}</code> · 已持久化，可在「运行与校准」中回放与反馈。</p>
          </section>
        </>
      )}

      {!result && !loading && (
        <section className="dec-card dec-empty" aria-label="使用说明">
          <div className="dec-empty-grid">
            <div>
              <h2><ShieldAlert size={17} aria-hidden="true" /> 只读边界</h2>
              <p>只做检索、问数、文档查询与决策辅助；订票、支付、转账、审批、删除、发送等写操作由守卫或策略拒答。</p>
            </div>
            <div>
              <h2><CheckCircle2 size={17} aria-hidden="true" /> 判断在模型，决策在代码</h2>
              <p>本地校准读出给出 Choice / Score / Noul 概率，动作由代码真值表与风险阈值决定，可测试、可审计、可回放。</p>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

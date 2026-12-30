import { useEffect, useState } from 'react';
import {
  Activity, AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, CircleMinus, CircleX,
  RefreshCw, RotateCcw, XCircle,
} from 'lucide-react';
import { api, formatTime } from '../api';

type Role = { id: string; name: string };

type RunItem = {
  id: string;
  created_at: string;
  query: string;
  action: string;
  predicted_action: string;
  decision_confidence: number;
  verified: boolean;
  outcome: string;
  outcome_note: string;
  latency_ms: number;
  model_version: string;
  policy_rule: string;
  handler_status: string;
};

type Calibration = {
  total_runs: number;
  labeled_runs: number;
  outcomes: Record<string, number>;
  good_rate: number | null;
  accept_rate: number | null;
  by_action: Record<string, { runs: number; labeled: number; good: number; partial: number; bad: number; good_rate: number | null; mean_confidence: number | null }>;
  reliability: { lo: number; hi: number; n: number; labeled: number; good: number; good_rate: number | null; mean_confidence: number | null }[];
  note: string;
};

const ACTION_LABEL: Record<string, string> = {
  ask_data: '智能问数', search: '通用检索', documents: '文档检索', clarify: '澄清引导', refuse: '边界拒答',
};
const ACTION_CLS: Record<string, string> = {
  ask_data: 'ask', search: 'search', documents: 'docs', clarify: 'clarify', refuse: 'refuse',
};
const OUTCOME_LABEL: Record<string, string> = { good: '正确', partial: '部分正确', bad: '错误', unknown: '未标注' };

function pct(v: any, digits = 0) {
  const n = Number(v);
  if (v === null || v === undefined || !Number.isFinite(n)) return '—';
  return (n * 100).toFixed(digits) + '%';
}

export default function RunsPage({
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
  const [runs, setRuns] = useState<RunItem[]>([]);
  const [total, setTotal] = useState(0);
  const [cal, setCal] = useState<Calibration | null>(null);
  const [actionFilter, setActionFilter] = useState('');
  const [outcomeFilter, setOutcomeFilter] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState('');
  const [detail, setDetail] = useState<any>(null);
  const [replay, setReplay] = useState<any>(null);
  const [busyId, setBusyId] = useState('');

  const loadCal = async () => {
    try { setCal(await api.get<Calibration>('/api/decision/calibration')); } catch { /* keep previous */ }
  };

  const loadRuns = async (af = actionFilter, of = outcomeFilter) => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ limit: '30' });
      if (af) params.set('action', af);
      if (of) params.set('outcome', of);
      const data = await api.get<{ total: number; items: RunItem[] }>('/api/decision/runs?' + params.toString());
      setRuns(data.items || []);
      setTotal(data.total || 0);
    } catch (e: any) {
      setError(e.message || '加载运行记录失败');
    } finally {
      setLoading(false);
    }
  };

  const openDetail = async (id: string) => {
    if (expandedId === id) {
      setExpandedId('');
      setDetail(null);
      setReplay(null);
      return;
    }
    setExpandedId(id);
    setDetail(null);
    setReplay(null);
    setBusyId(id);
    try {
      setDetail(await api.get<any>(`/api/decision/runs/${id}`));
    } catch (e: any) {
      setError(e.message || '加载运行详情失败');
    } finally {
      setBusyId('');
    }
  };

  useEffect(() => {
    api.get<any>('/api/decision/manifest').then(setManifest).catch(() => undefined);
    loadRuns('', '');
    loadCal();
    const m = window.location.hash.match(/[?&]run=([^&]+)/);
    if (m) {
      const id = decodeURIComponent(m[1]);
      setExpandedId(id);
      setBusyId(id);
      api.get<any>(`/api/decision/runs/${id}`).then(setDetail).catch((e: any) => setError(e.message || '加载运行详情失败')).finally(() => setBusyId(''));
    }
  }, []);

  const changeFilter = (kind: 'action' | 'outcome', value: string) => {
    if (kind === 'action') {
      setActionFilter(value);
      loadRuns(value, outcomeFilter);
    } else {
      setOutcomeFilter(value);
      loadRuns(actionFilter, value);
    }
  };

  const markOutcome = async (id: string, outcome: string) => {
    setBusyId(id);
    try {
      await api.post('/api/decision/outcome', { run_id: id, outcome });
      setRuns((prev) => prev.map((r) => (r.id === id ? { ...r, outcome } : r)));
      if (detail?.id === id) setDetail({ ...detail, outcome });
      await loadCal();
    } catch (e: any) {
      setError(e.message || '记录反馈失败');
    } finally {
      setBusyId('');
    }
  };

  const doReplay = async (id: string) => {
    setBusyId(id);
    try {
      setReplay(await api.post<any>(`/api/decision/replay/${id}`));
    } catch (e: any) {
      setError(e.message || '回放失败');
    } finally {
      setBusyId('');
    }
  };

  const intentMetrics = manifest?.model?.metrics?.intent || {};
  const reliability = cal?.reliability || [];
  const maxBinN = Math.max(1, ...reliability.map((b) => b.n));
  const byAction = Object.entries(cal?.by_action || {});

  return (
    <div className="dec-page" data-testid="runs-page">
      <section className="dec-hero">
        <div className="dec-kicker"><Activity size={14} aria-hidden="true" /> Replay · Outcome · Calibration</div>
        <h1>运行与校准</h1>
        <p>每次决策都留下可回放的轨迹；用结果反馈观察置信度与准确率是否对齐。反馈是观察性的，不会自动重训模型。</p>
      </section>

      <section className="dec-stats" aria-label="关键指标">
        <div className="dec-stat">
          <span>运行总数</span>
          <strong>{cal ? cal.total_runs : '—'}</strong>
          <em>当前租户持久化记录</em>
        </div>
        <div className="dec-stat">
          <span>已反馈</span>
          <strong>{cal ? cal.labeled_runs : '—'}</strong>
          <em>正确 / 部分正确 / 错误</em>
        </div>
        <div className="dec-stat">
          <span>好结果占比</span>
          <strong>{cal && cal.good_rate !== null ? pct(cal.good_rate) : '—'}</strong>
          <em>good / 已反馈</em>
        </div>
        <div className="dec-stat">
          <span>Intent 测试准确率</span>
          <strong>{intentMetrics.accuracy !== undefined ? pct(intentMetrics.accuracy, 1) : '—'}</strong>
          <em>ECE {intentMetrics.ece !== undefined ? Number(intentMetrics.ece).toFixed(3) : '—'} · 留出测试集</em>
        </div>
      </section>

      <section className="dec-card" aria-label="运行记录">
        <div className="dec-section-head">
          <div>
            <h2>运行记录</h2>
            <p className="dec-muted">共 {total} 条 · 点击「详情」查看类型化答案与轨迹，可直接回放校验并标记结果。</p>
          </div>
          <div className="dec-filters">
            <select className="dec-select" value={actionFilter} onChange={(e) => changeFilter('action', e.target.value)} aria-label="按动作筛选">
              <option value="">全部动作</option>
              {Object.entries(ACTION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className="dec-select" value={outcomeFilter} onChange={(e) => changeFilter('outcome', e.target.value)} aria-label="按反馈筛选">
              <option value="">全部反馈</option>
              <option value="good">正确</option>
              <option value="partial">部分正确</option>
              <option value="bad">错误</option>
            </select>
            <button type="button" className="dec-btn ghost" onClick={() => { loadRuns(); loadCal(); }} disabled={loading}>
              <RefreshCw size={14} aria-hidden="true" /> 刷新
            </button>
          </div>
        </div>
        {error && <div className="dec-alert" role="alert"><AlertTriangle size={15} aria-hidden="true" /> {error}</div>}
        {loading && !runs.length && <p className="dec-muted">加载中…</p>}
        {!loading && !runs.length && (
          <div className="dec-empty-box">
            <p>还没有运行记录。到决策台运行一次，记录会出现在这里。</p>
            <button type="button" className="dec-btn primary" onClick={() => onNavigate('/')}>去决策台</button>
          </div>
        )}
        <ul className="dec-run-list">
          {runs.map((r) => {
            const open = expandedId === r.id;
            return (
              <li key={r.id} className={'dec-run-item' + (open ? ' open' : '')}>
                <div className="dec-run-main">
                  <div className="dec-run-query">
                    <span className={'dec-action-badge sm ' + (ACTION_CLS[r.action] || 'search')}>{ACTION_LABEL[r.action] || r.action}</span>
                    <strong>{r.query || '（空输入）'}</strong>
                  </div>
                  <div className="dec-run-meta">
                    <span>概率 {pct(r.decision_confidence, 1)}</span>
                    <span>{r.verified ? '校验通过' : '校验未通过'}</span>
                    <span>{r.latency_ms ? Number(r.latency_ms).toFixed(0) + ' ms' : '—'}</span>
                    <span>{formatTime(r.created_at)}</span>
                    {r.predicted_action && r.predicted_action !== r.action && <span>预测 {r.predicted_action} → 最终 {r.action}</span>}
                  </div>
                </div>
                <div className="dec-run-side">
                  <div className="dec-outcome-group" role="group" aria-label="结果反馈">
                    {(['good', 'partial', 'bad'] as const).map((oc) => (
                      <button
                        key={oc}
                        type="button"
                        className={'dec-outcome-btn ' + oc + (r.outcome === oc ? ' active' : '')}
                        onClick={() => markOutcome(r.id, oc)}
                        disabled={busyId === r.id}
                        aria-pressed={r.outcome === oc}
                        title={'标记为' + OUTCOME_LABEL[oc]}
                      >
                        {oc === 'good' ? <CheckCircle2 size={13} aria-hidden="true" /> : oc === 'partial' ? <CircleMinus size={13} aria-hidden="true" /> : <CircleX size={13} aria-hidden="true" />}
                        {OUTCOME_LABEL[oc]}
                      </button>
                    ))}
                  </div>
                  <button type="button" className="dec-btn ghost sm" onClick={() => openDetail(r.id)} aria-expanded={open}>
                    {open ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />} 详情
                  </button>
                </div>
                {open && (
                  <div className="dec-run-detail" data-testid="run-detail">
                    {busyId === r.id && !detail && <p className="dec-muted">加载详情中…</p>}
                    {detail && detail.id === r.id && (
                      <>
                        <div className="dec-detail-grid">
                          <div><span>策略规则</span><strong>{detail.policy?.rule || '—'}</strong></div>
                          <div><span>风险</span><strong>{detail.policy?.risk || '—'}</strong></div>
                          <div><span>概率 / 阈值</span><strong>{Number(detail.policy?.probability ?? 0).toFixed(3)} / {Number(detail.policy?.threshold ?? 0).toFixed(2)}</strong></div>
                          <div><span>处理器状态</span><strong>{detail.handler?.status || '—'}</strong></div>
                          <div><span>反馈</span><strong>{OUTCOME_LABEL[detail.outcome || ''] || '未标注'}</strong></div>
                          <div><span>运行 ID</span><strong><code>{detail.id}</code></strong></div>
                        </div>
                        {detail.answers && Object.keys(detail.answers).length > 0 && (
                          <div className="dec-detail-answers">
                            {Object.entries(detail.answers).map(([qid, ans]: [string, any]) => (
                              <span key={qid} className="dec-mini-pill">
                                {qid}: {ans.type === 'noul' ? pct(ans.noul) : ans.type === 'choice' ? `${ans.choice} (${pct(ans.confidence)})` : `${Number(ans.score).toFixed(2)} (${pct(ans.confidence)})`}
                              </span>
                            ))}
                          </div>
                        )}
                        {detail.fallback && (
                          <p className="dec-note"><AlertTriangle size={14} aria-hidden="true" /> 回退：{detail.fallback.from} → {detail.fallback.to}（{(detail.fallback.failed || []).join('、')}）</p>
                        )}
                        <div className="dec-detail-actions">
                          <button type="button" className="dec-btn ghost sm" onClick={() => doReplay(r.id)} disabled={busyId === r.id}>
                            <RotateCcw size={14} aria-hidden="true" /> 回放校验
                          </button>
                        </div>
                        {replay && replay.run_id === r.id && (
                          <div className={'dec-note ' + (replay.consistent ? 'ok' : 'warn')} data-testid="runs-replay-result">
                            {replay.consistent ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />}
                            {replay.consistent ? '回放一致：守卫、隔离读出与代码策略均复现。' : '回放不一致，请检查模型版本。'}
                          </div>
                        )}
                        <details className="dec-details">
                          <summary>完整轨迹 JSON</summary>
                          <pre className="dec-pre">{JSON.stringify({ policy: detail.policy, verify: detail.verify, trace: detail.trace }, null, 2)}</pre>
                        </details>
                      </>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      <section className="dec-card" aria-label="校准视图">
        <div className="dec-section-head">
          <div>
            <h2>校准视图</h2>
            <p className="dec-muted">结果反馈仅用于观察置信度与准确率的对齐，不会自动重训模型。</p>
          </div>
        </div>
        {cal && cal.labeled_runs === 0 ? (
          <div className="dec-empty-box">
            <p>还没有结果反馈。在上方运行记录里标记「正确 / 部分正确 / 错误」，这里会按置信度分箱展示校准情况。</p>
          </div>
        ) : (
          <div className="dec-cal-grid">
            <div>
              <h3>置信度分箱</h3>
              <table className="dec-table dec-cal-table">
                <thead>
                  <tr><th scope="col">区间</th><th scope="col">样本</th><th scope="col">平均置信度</th><th scope="col">好结果率</th><th scope="col">分布</th></tr>
                </thead>
                <tbody>
                  {reliability.map((b) => (
                    <tr key={b.lo}>
                      <td>{Math.round(b.lo * 100)}–{Math.round(Math.min(1, b.hi) * 100)}%</td>
                      <td>{b.n}</td>
                      <td>{b.mean_confidence !== null ? pct(b.mean_confidence, 1) : '—'}</td>
                      <td>{b.good_rate !== null ? pct(b.good_rate, 1) : '—'}</td>
                      <td>
                        <div className="dec-bar"><i style={{ width: Math.max(2, Math.round((b.n / maxBinN) * 100)) + '%' }} /></div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div>
              <h3>按动作汇总</h3>
              <table className="dec-table dec-cal-table">
                <thead>
                  <tr><th scope="col">动作</th><th scope="col">运行</th><th scope="col">已反馈</th><th scope="col">正确</th><th scope="col">好结果率</th></tr>
                </thead>
                <tbody>
                  {byAction.map(([action, s]) => (
                    <tr key={action}>
                      <td>{ACTION_LABEL[action] || action}</td>
                      <td>{s.runs}</td>
                      <td>{s.labeled}</td>
                      <td>{s.good}</td>
                      <td>{s.good_rate !== null ? pct(s.good_rate, 1) : '—'}</td>
                    </tr>
                  ))}
                  {!byAction.length && <tr><td colSpan={5}>暂无数据</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

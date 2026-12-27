import { Fragment, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Cpu, Play, RefreshCw, Save, XCircle } from 'lucide-react';
import { api, formatTime } from '../api';
import { Field, Modal, PathTag, toast } from '../components/ui';

/* --------------------------------- Eval --------------------------------- */
export function Eval() {
  const [packs, setPacks] = useState<any[]>([]);
  const [packId, setPackId] = useState('');
  const [cases, setCases] = useState<any[]>([]);
  const [last, setLast] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [running, setRunning] = useState(false);
  const [mode, setMode] = useState('');
  const [openId, setOpenId] = useState<number | null>(null);
  const [category, setCategory] = useState('全部');

  const load = async (pid = packId) => {
    const q = pid ? `?pack_id=${encodeURIComponent(pid)}` : '';
    const [c, l, h] = await Promise.all([api.get<any[]>(`/api/eval/cases${q}`), api.get<any>(`/api/eval/last${q}`), api.get<any[]>(`/api/eval/history${q}`)]);
    setCases(c);
    setLast(l);
    setHistory(h);
  };
  useEffect(() => {
    api.get<any[]>('/api/packs').then((list) => {
      setPacks(list);
      const active = list.find((p) => p.is_active) || list[0];
      const pid = active?.id || '';
      setPackId(pid);
    }).catch(() => {});
  }, []);
  useEffect(() => {
    if (packId) load(packId).catch(() => {});
  }, [packId]);

  const run = async () => {
    setRunning(true);
    try {
      const res = await api.post<any>('/api/eval/run', { mode: mode || null, pack_id: packId || null }, 300000);
      toast(`评测完成：执行准确率 ${res.accuracy}%，路由准确率 ${res.routing_accuracy}%`);
      await load(packId);
    } catch (e: any) {
      toast(e.message || '评测失败', 'error');
    } finally {
      setRunning(false);
    }
  };

  const categories = useMemo(() => ['全部', ...Array.from(new Set(cases.map((c) => c.category).filter(Boolean)))], [cases]);
  const details = (last?.details || []).filter((d: any) => category === '全部' || d.category === category);

  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>效果评测（闭卷基准集）</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>对基准集逐题运行问数引擎，与标准 SQL 的结果集逐行比对（执行准确率），同时统计路由准确率。共 {cases.length} 题，覆盖指标、趋势、筛选、排名、占比、明细、术语、API、知识问答。</div>
          </div>
          <div className="grow" />
          <select className="select" aria-label="选择评测业务配置包" style={{ width: 190 }} value={packId} onChange={(e) => { setPackId(e.target.value); setCategory('全部'); setOpenId(null); }} title="选择评测业务配置包">
            {packs.map((p) => (
              <option key={p.id} value={p.id}>{p.name}{p.is_active ? '（当前）' : ''}</option>
            ))}
          </select>
          <select className="select" aria-label="选择评测引擎模式" style={{ width: 150 }} value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="">按当前引擎模式</option>
            <option value="local">强制确定性引擎</option>
            <option value="auto">auto（有 LLM 则用）</option>
          </select>
          <button className="btn primary" onClick={run} disabled={running}><Play size={14} /> {running ? '评测中…' : '运行评测'}</button>
        </div>
        {last ? (
          <div className="stat-grid">
            <div className="stat-card"><div className="label">执行准确率</div><div className="value">{last.accuracy}<small>%</small></div><div className="hint">{last.passed} / {last.total} 题通过</div></div>
            <div className="stat-card"><div className="label">路由准确率</div><div className="value">{last.routing_accuracy}<small>%</small></div><div className="hint">路径选择正确占比</div></div>
            <div className="stat-card"><div className="label">总耗时</div><div className="value">{(last.details || []).reduce((s: number, d: any) => s + (d.elapsed_ms || 0), 0).toFixed(0)}<small>ms</small></div><div className="hint">平均 {((last.details || []).reduce((s: number, d: any) => s + (d.elapsed_ms || 0), 0) / Math.max(1, last.total)).toFixed(0)} ms/题</div></div>
            <div className="stat-card"><div className="label">评测时间</div><div className="value" style={{ fontSize: 16 }}>{formatTime(last.created_at)}</div><div className="hint">引擎模式：{last.mode}</div></div>
          </div>
        ) : (
          <div className="empty">尚未运行评测，点击右上角「运行评测」生成基线数据。</div>
        )}
      </div>

      {last && (
        <div className="card card-pad">
          <div className="row wrap" style={{ marginBottom: 10 }}>
            <div className="card-title" style={{ margin: 0, whiteSpace: 'nowrap' }}>逐题结果</div>
            <div className="grow" />
            <div className="row wrap" style={{ gap: 6 }}>
              {categories.map((c) => (
                <button key={c} className={`btn sm ${category === c ? 'primary' : 'ghost'}`} onClick={() => setCategory(c)}>{c}</button>
              ))}
            </div>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>#</th><th>问题</th><th>类别</th><th>期望路径</th><th>实际路径</th><th>结果</th><th>耗时</th><th></th></tr></thead>
              <tbody>
                {details.map((d: any) => (
                  <Fragment key={d.id}>
                    <tr>
                      <td>{d.id}</td>
                      <td>{d.question}</td>
                      <td className="small muted">{d.category}</td>
                      <td><PathTag path={d.expected_path} /></td>
                      <td><PathTag path={d.actual_path} /></td>
                      <td>{d.passed ? <span className="tag green"><CheckCircle2 size={12} /> 通过</span> : <span className="tag red"><XCircle size={12} /> 未通过</span>}</td>
                      <td className="small muted">{d.elapsed_ms} ms</td>
                      <td><button className="icon-btn" onClick={() => setOpenId(openId === d.id ? null : d.id)} title="展开或收起详情" aria-label="展开或收起详情">{openId === d.id ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</button></td>
                    </tr>
                    {openId === d.id && (
                      <tr key={`${d.id}-detail`}>
                        <td colSpan={8} style={{ background: '#fafbff' }}>
                          {d.error && <div className="tag red" style={{ marginBottom: 8, display: 'inline-flex' }}>{d.error}</div>}
                          <div className="small muted" style={{ marginBottom: 4 }}>生成 SQL</div>
                          <pre className="code" style={{ marginBottom: 8 }}>{d.generated_sql || '—'}</pre>
                          <div className="small muted" style={{ marginBottom: 4 }}>标准 SQL</div>
                          <pre className="code light">{d.expected_sql || '（非 SQL 路径）'}</pre>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card card-pad">
        <div className="card-title">评测历史</div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>时间</th><th>模式</th><th>通过 / 总数</th><th>执行准确率</th><th>路由准确率</th></tr></thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.id}><td className="small muted">{formatTime(h.created_at)}</td><td>{h.mode}</td><td>{h.passed} / {h.total}</td><td>{h.accuracy}%</td><td>{h.routing_accuracy}%</td></tr>
              ))}
              {history.length === 0 && <tr><td colSpan={5} className="empty">暂无历史</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

/* --------------------------------- Logs --------------------------------- */
export function Logs() {
  const [tab, setTab] = useState<'logs' | 'feedback' | 'gaps'>('logs');
  const [logs, setLogs] = useState<any[]>([]);
  const [feedback, setFeedback] = useState<any[]>([]);
  const [gaps, setGaps] = useState<any[]>([]);
  const [openId, setOpenId] = useState<number | null>(null);
  const [gapEdit, setGapEdit] = useState<any>(null);

  const load = async () => {
    const [l, f, g] = await Promise.all([api.get<any[]>('/api/logs?limit=200'), api.get<any[]>('/api/feedback'), api.get<any[]>('/api/gaps')]);
    setLogs(l);
    setFeedback(f);
    setGaps(g);
  };
  useEffect(() => {
    load().catch(() => {});
  }, []);

  const dismissGap = async (id: number) => {
    await api.post(`/api/gaps/${id}/dismiss`);
    toast('已忽略该缺口');
    load();
  };
  const saveGapExample = async () => {
    if (!gapEdit) return;
    try {
      const res = await api.post<any>(`/api/gaps/${gapEdit.id}/to-example`, { sql: gapEdit.sql });
      toast(`已转为已验证示例（返回 ${res.row_count} 行）`);
      setGapEdit(null);
      load();
    } catch (e: any) {
      toast(e.message || '转换失败', 'error');
    }
  };

  return (
    <>
      <div className="card card-pad">
        <div className="tabs">
          <button className={`tab ${tab === 'logs' ? 'active' : ''}`} onClick={() => setTab('logs')}>审计日志（{logs.length}）</button>
          <button className={`tab ${tab === 'feedback' ? 'active' : ''}`} onClick={() => setTab('feedback')}>用户反馈（{feedback.length}）</button>
          <button className={`tab ${tab === 'gaps' ? 'active' : ''}`} onClick={() => setTab('gaps')}>能力缺口（{gaps.filter((g) => g.status === 'open').length} 待处理）</button>
          <div className="grow" />
          <button className="btn sm" onClick={load}><RefreshCw size={13} /> 刷新</button>
        </div>

        {tab === 'logs' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>时间</th><th>问题</th><th>路径</th><th>引擎</th><th>角色</th><th>状态</th><th>行数</th><th>耗时</th><th>置信度</th><th></th></tr></thead>
              <tbody>
                {logs.map((l) => (
                  <Fragment key={l.id}>
                    <tr>
                      <td className="small muted">{formatTime(l.created_at)}</td>
                      <td style={{ maxWidth: 260 }}>{l.question}</td>
                      <td><PathTag path={l.path} /></td>
                      <td className="small">{l.engine}</td>
                      <td className="small muted">{l.role_id}</td>
                      <td><span className={`tag ${l.status === 'ok' ? 'green' : l.status === 'error' ? 'red' : 'amber'}`}>{l.status}</span></td>
                      <td>{l.row_count}</td>
                      <td className="small">{l.elapsed_ms} ms</td>
                      <td className="small">{Math.round((l.confidence || 0) * 100)}%</td>
                      <td><button className="icon-btn" onClick={() => setOpenId(openId === l.id ? null : l.id)} title="展开或收起详情" aria-label="展开或收起详情">{openId === l.id ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</button></td>
                    </tr>
                    {openId === l.id && (
                      <tr key={`${l.id}-d`}>
                        <td colSpan={10} style={{ background: '#fafbff' }}>
                          {l.error && <div className="tag red" style={{ marginBottom: 6 }}>{l.error}</div>}
                          <div className="small muted" style={{ marginBottom: 4 }}>SQL</div>
                          <pre className="code" style={{ marginBottom: 8 }}>{l.sql || '—'}</pre>
                          <div className="small muted" style={{ marginBottom: 4 }}>路由证据（候选与得分）</div>
                          <pre className="code light">{JSON.stringify(l.trace?.candidates || [], null, 2)}</pre>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
                {logs.length === 0 && <tr><td colSpan={10} className="empty">暂无审计日志</td></tr>}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'feedback' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>时间</th><th>问题</th><th>路径</th><th>评价</th><th>备注</th></tr></thead>
              <tbody>
                {feedback.map((f) => (
                  <tr key={f.id}>
                    <td className="small muted">{formatTime(f.created_at)}</td>
                    <td>{f.question}</td>
                    <td><PathTag path={f.path} /></td>
                    <td>{f.rating > 0 ? <span className="tag green">有用</span> : <span className="tag red">不准确</span>}</td>
                    <td className="small muted">{f.comment || '—'}</td>
                  </tr>
                ))}
                {feedback.length === 0 && <tr><td colSpan={5} className="empty">暂无反馈</td></tr>}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'gaps' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>时间</th><th>问题</th><th>原因</th><th>置信度</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                {gaps.map((g) => (
                  <tr key={g.id}>
                    <td className="small muted">{formatTime(g.created_at)}</td>
                    <td>{g.question}</td>
                    <td><span className="tag amber">{g.reason}</span></td>
                    <td>{Math.round((g.confidence || 0) * 100)}%</td>
                    <td><span className={`tag ${g.status === 'open' ? 'amber' : g.status === 'converted' ? 'green' : 'gray'}`}>{g.status}</span></td>
                    <td>
                      {g.status === 'open' && (
                        <div className="row" style={{ gap: 6 }}>
                          <button className="btn sm primary" onClick={() => setGapEdit({ ...g, sql: '' })}>转为示例</button>
                          <button className="btn sm" onClick={() => dismissGap(g.id)}>忽略</button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
                {gaps.length === 0 && <tr><td colSpan={6} className="empty">暂无能力缺口，说明当前配置包覆盖良好</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {gapEdit && (
        <Modal
          title="能力缺口 → 已验证示例"
          wide
          onClose={() => setGapEdit(null)}
          footer={<><button className="btn" onClick={() => setGapEdit(null)}>取消</button><button className="btn primary" onClick={saveGapExample} disabled={!gapEdit.sql.trim()}>校验并保存</button></>}
        >
          <div className="small muted" style={{ marginBottom: 8 }}>
            问题：<strong>{gapEdit.question}</strong>。填写一条可回答该问题的 SQL，系统会先经护栏校验并试执行，成功后写入示例库；后续相似问题将命中「示例复用」路径。
          </div>
          <textarea className="textarea" aria-label="缺口示例 SQL" style={{ minHeight: 160 }} value={gapEdit.sql} onChange={(e) => setGapEdit({ ...gapEdit, sql: e.target.value })} placeholder="SELECT ... FROM fact_alarm a WHERE ..." />
        </Modal>
      )}
    </>
  );
}

/* ------------------------------- Settings ------------------------------- */
export function Settings() {
  const [s, setS] = useState<any>(null);
  const [form, setForm] = useState({ mode: 'auto', base_url: '', model: '', api_key: '' });
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<any>(null);
  const [saving, setSaving] = useState(false);

  const load = () => api.get<any>('/api/settings').then((d) => {
    setS(d);
    setForm({ mode: d.mode, base_url: d.base_url, model: d.model, api_key: '' });
  });
  useEffect(() => {
    load().catch(() => {});
  }, []);

  const save = async () => {
    setSaving(true);
    try {
      const payload: any = { mode: form.mode, base_url: form.base_url, model: form.model };
      if (form.api_key.trim()) payload.api_key = form.api_key.trim();
      await api.put('/api/settings', payload);
      toast('模型设置已保存');
      setForm({ ...form, api_key: '' });
      await load();
    } catch (e: any) {
      toast(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };
  const clearKey = async () => {
    if (!confirm('确认清除已保存的 API Key？清除后将回退到本地确定性引擎。')) return;
    try {
      await api.put('/api/settings', { api_key: '__clear__' });
      toast('已清除 API Key');
      await load();
    } catch (e: any) {
      toast(e.message || '清除失败', 'error');
    }
  };
  const test = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      setTestResult(await api.post<any>('/api/settings/test', undefined, 90000));
    } catch (e: any) {
      setTestResult({ ok: false, error: e.message });
    } finally {
      setTesting(false);
    }
  };

  if (!s) return <div className="card card-pad">加载中…</div>;
  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><Cpu size={16} /> 引擎与大模型设置</div>
        <div className="section-desc">引擎支持三种模式：<strong>auto</strong>（配置了 API Key 时低置信度问题交给大模型，否则全部走确定性引擎）、<strong>local</strong>（强制离线确定性引擎）、<strong>llm</strong>（优先大模型受控 Text2SQL，失败自动回退）。</div>
        <div className="form-grid">
          <Field label="引擎模式">
            <select className="select" value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
              <option value="auto">auto · 自动（推荐）</option>
              <option value="local">local · 仅确定性引擎（可离线）</option>
              <option value="llm">llm · 优先大模型 SQL</option>
            </select>
          </Field>
          <Field label="模型名称"><input className="input" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="deepseek-chat / qwen-max / gpt-4o-mini" /></Field>
          <Field label="Base URL" hint="OpenAI 兼容接口，例如 https://api.deepseek.com 或 https://dashscope.aliyuncs.com/compatible-mode/v1">
            <input className="input mono" value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} />
          </Field>
          <Field label={`API Key ${s.api_key_set ? `（已配置：${s.api_key_masked}）` : '（未配置）'}`} hint="留空表示保持不变；也可通过环境变量 LLM_API_KEY 提供">
            <input className="input mono" type="password" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} placeholder={s.api_key_set ? '••••••••（留空不修改）' : 'sk-...'} />
          </Field>
        </div>
        <div className="row" style={{ marginTop: 14 }}>
          <button className="btn primary" onClick={save} disabled={saving}><Save size={14} /> {saving ? '保存中…' : '保存设置'}</button>
          <button className="btn" onClick={test} disabled={testing}><Play size={14} /> {testing ? '测试中…' : '测试连接'}</button>
          {s.api_key_set && <button className="btn danger" onClick={clearKey}>清除 API Key</button>}
          <span className="grow" />
          <span className={`pill ${s.available ? 'ok' : 'warn'}`}>{s.available ? '大模型已就绪' : '未配置大模型 · 使用本地确定性引擎'}</span>
        </div>
        {testResult && (
          <div style={{ marginTop: 12 }} className={testResult.ok ? 'tag green' : 'tag red'}>
            {testResult.ok ? `连接成功 · ${testResult.model} · ${testResult.latency_ms} ms · 回复：${testResult.reply}` : `连接失败：${testResult.error}`}
          </div>
        )}
      </div>

      <div className="card card-pad">
        <div className="card-title">运行参数与安全护栏</div>
        <div className="kv">
          <div className="k">数据截至</div><div>{s.data_as_of}（相对时间如「本月」「近30天」以此为准）</div>
          <div className="k">最大返回行数</div><div>{s.max_rows} 行（超出自动截断）</div>
          <div className="k">SQL 超时</div><div>{s.sql_timeout} 秒（超时自动中断）</div>
          <div className="k">SQL 护栏</div><div>sqlglot AST 校验：仅单条 SELECT / WITH；表白名单；禁止 DDL/DML/PRAGMA/ATTACH；只读连接（mode=ro）</div>
          <div className="k">权限</div><div>行级规则注入 WHERE；列级规则结果脱敏；API 路径校验实体归属</div>
          <div className="k">审计</div><div>每次问数记录问题、路径、候选得分、SQL、状态、耗时、角色</div>
        </div>
      </div>
    </>
  );
}

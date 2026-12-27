import { useEffect, useState } from 'react';
import { Edit3, Play, Plus, Trash2 } from 'lucide-react';
import { api } from '../api';
import type { ApiTool, Dimension, Example, Faq, Metric, Role, Term } from '../types';
import { Field, Modal, toast } from '../components/ui';

const splitList = (s: string) => s.split(/[，,]/).map((x) => x.trim()).filter(Boolean);

function useList<T>(url: string) {
  const [items, setItems] = useState<T[]>([]);
  const load = () => api.get<T[]>(url).then(setItems).catch((e) => toast(e.message, 'error'));
  useEffect(() => {
    load();
  }, [url]);
  return { items, load };
}

/* ------------------------------- Metrics ------------------------------- */
export function Metrics({ packId }: { packId: string }) {
  const { items, load } = useList<Metric>(`/api/packs/${packId}/metrics`);
  const [edit, setEdit] = useState<Metric | null>(null);
  const blank: Metric = { name: '', aliases: [], description: '', expression: '', base_table: 'fact_alarm', format: 'integer', unit: '', sort_no: 99 };
  const save = async () => {
    if (!edit) return;
    try {
      if (edit.id) await api.put(`/api/metrics/${edit.id}`, edit);
      else await api.post(`/api/packs/${packId}/metrics`, edit);
      toast('指标已保存');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const remove = async (m: Metric) => {
    if (!confirm(`确认删除指标「${m.name}」？`)) return;
    await api.del(`/api/metrics/${m.id}`);
    toast('已删除');
    load();
  };
  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>指标管理（语义层）</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>指标 = 业务口径 + SQL 片段 + 基表。确定性引擎按指标表达式编译 SQL，不依赖大模型猜测口径。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => setEdit({ ...blank })}><Plus size={14} /> 新增指标</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>指标名称</th><th>别名 / 同义词</th><th>口径说明</th><th>SQL 片段</th><th>基表</th><th>格式</th><th></th></tr></thead>
            <tbody>
              {items.map((m) => (
                <tr key={m.id}>
                  <td><strong>{m.name}</strong></td>
                  <td className="small">{(m.aliases || []).join('、')}</td>
                  <td className="small muted" style={{ maxWidth: 220 }}>{m.description}</td>
                  <td className="mono small" style={{ maxWidth: 320, wordBreak: 'break-all' }}>{m.expression}</td>
                  <td className="mono small">{m.base_table}</td>
                  <td className="small">{m.format}{m.unit ? ` · ${m.unit}` : ''}</td>
                  <td>
                    <div className="row" style={{ gap: 2 }}>
                      <button className="icon-btn" onClick={() => setEdit({ ...m })} title="编辑指标" aria-label="编辑指标"><Edit3 size={14} /></button>
                      <button className="icon-btn" onClick={() => remove(m)} title="删除指标" aria-label="删除指标"><Trash2 size={14} /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={edit.id ? '编辑指标' : '新增指标'} wide onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>保存</button></>}>
          <div className="form-grid">
            <Field label="指标名称"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="别名 / 同义词（逗号分隔）"><input className="input" value={(edit.aliases || []).join('，')} onChange={(e) => setEdit({ ...edit, aliases: splitList(e.target.value) })} /></Field>
            <Field label="SQL 聚合表达式" full hint="使用配置的基表别名，例如 COUNT(a.alarm_id)、ROUND(AVG(m.online_rate), 2)">
              <textarea className="textarea" value={edit.expression} onChange={(e) => setEdit({ ...edit, expression: e.target.value })} />
            </Field>
            <Field label="基表" hint="与路由配置中的 base_aliases 对应"><input className="input mono" value={edit.base_table} onChange={(e) => setEdit({ ...edit, base_table: e.target.value })} /></Field>
            <Field label="展示格式">
              <select className="select" value={edit.format} onChange={(e) => setEdit({ ...edit, format: e.target.value })}>
                <option value="integer">integer 整数</option><option value="decimal">decimal 小数</option><option value="percent">percent 百分比</option><option value="km">km 里程</option><option value="number">number 通用</option>
              </select>
            </Field>
            <Field label="单位"><input className="input" value={edit.unit} onChange={(e) => setEdit({ ...edit, unit: e.target.value })} placeholder="起 / 辆 / % / 分钟" /></Field>
            <Field label="排序号"><input className="input" type="number" value={edit.sort_no} onChange={(e) => setEdit({ ...edit, sort_no: Number(e.target.value) })} /></Field>
            <Field label="口径说明" full><textarea className="textarea plain" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
    </>
  );
}

/* ------------------------------ Dimensions ------------------------------ */
export function Dimensions({ packId }: { packId: string }) {
  const { items, load } = useList<Dimension>(`/api/packs/${packId}/dimensions`);
  const [edit, setEdit] = useState<(Dimension & { aliasesText?: string; valuesText?: string; vaText?: string }) | null>(null);
  const open = (d?: Dimension) => {
    const base: Dimension = d || { name: '', aliases: [], column_ref: '', kind: 'category', values: [], value_aliases: {}, description: '', sort_no: 99 };
    setEdit({ ...base, aliasesText: (base.aliases || []).join('，'), valuesText: (base.values || []).join('，'), vaText: JSON.stringify(base.value_aliases || {}, null, 0) });
  };
  const save = async () => {
    if (!edit) return;
    let va: Record<string, string> = {};
    try {
      va = edit.vaText ? JSON.parse(edit.vaText) : {};
    } catch {
      toast('取值别名不是合法 JSON', 'error');
      return;
    }
    const body: Dimension = {
      id: edit.id, name: edit.name, aliases: splitList(edit.aliasesText || ''), column_ref: edit.column_ref, kind: edit.kind,
      values: splitList(edit.valuesText || ''), value_aliases: va, description: edit.description, sort_no: edit.sort_no,
    };
    try {
      if (body.id) await api.put(`/api/dimensions/${body.id}`, body);
      else await api.post(`/api/packs/${packId}/dimensions`, body);
      toast('维度已保存');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const remove = async (d: Dimension) => {
    if (!confirm(`确认删除维度「${d.name}」？`)) return;
    await api.del(`/api/dimensions/${d.id}`);
    load();
  };
  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>维度管理</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>维度定义分组字段、取值字典与取值别名（如「西安」→「西安市」）。「各/按/分 + 维度别名」会触发分组。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => open()}><Plus size={14} /> 新增维度</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>维度</th><th>别名</th><th>字段引用</th><th>类型</th><th>取值数</th><th>取值别名</th><th>说明</th><th></th></tr></thead>
            <tbody>
              {items.map((d) => (
                <tr key={d.id}>
                  <td><strong>{d.name}</strong></td>
                  <td className="small">{(d.aliases || []).join('、')}</td>
                  <td className="mono small">{d.column_ref}</td>
                  <td><span className="tag gray">{d.kind}</span></td>
                  <td>{(d.values || []).length}</td>
                  <td className="small muted">{Object.keys(d.value_aliases || {}).length}</td>
                  <td className="small muted" style={{ maxWidth: 200 }}>{d.description}</td>
                  <td><div className="row" style={{ gap: 2 }}><button className="icon-btn" onClick={() => open(d)} title="编辑维度" aria-label="编辑维度"><Edit3 size={14} /></button><button className="icon-btn" onClick={() => remove(d)} title="删除维度" aria-label="删除维度"><Trash2 size={14} /></button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={edit.id ? '编辑维度' : '新增维度'} wide onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>保存</button></>}>
          <div className="form-grid">
            <Field label="维度名称"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="别名（逗号分隔）"><input className="input" value={edit.aliasesText} onChange={(e) => setEdit({ ...edit, aliasesText: e.target.value })} /></Field>
            <Field label="字段引用" hint="形如 表别名.字段，例如 r.region_name"><input className="input mono" value={edit.column_ref} onChange={(e) => setEdit({ ...edit, column_ref: e.target.value })} /></Field>
            <Field label="类型">
              <select className="select" value={edit.kind} onChange={(e) => setEdit({ ...edit, kind: e.target.value })}>
                <option value="category">category 分类</option><option value="entity">entity 实体（默认 TopN）</option><option value="time">time 时间</option>
              </select>
            </Field>
            <Field label="取值列表（逗号分隔）" full><textarea className="textarea plain" value={edit.valuesText} onChange={(e) => setEdit({ ...edit, valuesText: e.target.value })} /></Field>
            <Field label="取值别名 JSON" full hint='例如 {"西安":"西安市","客车":"长途客车"}'><textarea className="textarea" value={edit.vaText} onChange={(e) => setEdit({ ...edit, vaText: e.target.value })} /></Field>
            <Field label="说明" full><input className="input" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
    </>
  );
}

/* -------------------------------- Terms -------------------------------- */
export function Terms({ packId }: { packId: string }) {
  const { items, load } = useList<Term>(`/api/packs/${packId}/terms`);
  const [edit, setEdit] = useState<Term | null>(null);
  const blank: Term = { name: '', aliases: [], description: '', apply_kind: 'filter', apply_value: '', sort_no: 99 };
  const save = async () => {
    if (!edit) return;
    try {
      if (edit.id) await api.put(`/api/terms/${edit.id}`, edit);
      else await api.post(`/api/packs/${packId}/terms`, edit);
      toast('术语已保存');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const remove = async (t: Term) => {
    if (!confirm(`确认删除术语「${t.name}」？`)) return;
    await api.del(`/api/terms/${t.id}`);
    load();
  };
  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>术语与业务规则</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>把业务黑话映射为确定性的筛选条件或时间口径，例如「两客一危」→ 车辆类型 IN (...)；「近期」→ 最近 30 天。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => setEdit({ ...blank })}><Plus size={14} /> 新增术语</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>术语</th><th>别名</th><th>应用方式</th><th>规则值</th><th>说明</th><th></th></tr></thead>
            <tbody>
              {items.map((t) => (
                <tr key={t.id}>
                  <td><strong>{t.name}</strong></td>
                  <td className="small">{(t.aliases || []).join('、')}</td>
                  <td><span className={`tag ${t.apply_kind === 'filter' ? 'indigo' : t.apply_kind === 'time' ? 'cyan' : 'gray'}`}>{t.apply_kind}</span></td>
                  <td className="mono small" style={{ maxWidth: 320, wordBreak: 'break-all' }}>{t.apply_value || '—'}</td>
                  <td className="small muted" style={{ maxWidth: 220 }}>{t.description}</td>
                  <td><div className="row" style={{ gap: 2 }}><button className="icon-btn" onClick={() => setEdit({ ...t })} title="编辑术语" aria-label="编辑术语"><Edit3 size={14} /></button><button className="icon-btn" onClick={() => remove(t)} title="删除术语" aria-label="删除术语"><Trash2 size={14} /></button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={edit.id ? '编辑术语' : '新增术语'} onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>保存</button></>}>
          <div className="form-grid">
            <Field label="术语名称"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="别名（逗号分隔）"><input className="input" value={(edit.aliases || []).join('，')} onChange={(e) => setEdit({ ...edit, aliases: splitList(e.target.value) })} /></Field>
            <Field label="应用方式">
              <select className="select" value={edit.apply_kind} onChange={(e) => setEdit({ ...edit, apply_kind: e.target.value })}>
                <option value="filter">filter 追加 WHERE 条件</option><option value="time">time 时间口径</option><option value="none">none 仅释义</option>
              </select>
            </Field>
            <Field label="规则值" hint="filter：SQL 条件；time：last_30_days / this_month / last_month / this_year / last_year">
              <input className="input mono" value={edit.apply_value} onChange={(e) => setEdit({ ...edit, apply_value: e.target.value })} />
            </Field>
            <Field label="说明" full><input className="input" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
    </>
  );
}

/* ------------------------------- Examples ------------------------------- */
export function Examples({ packId }: { packId: string }) {
  const { items, load } = useList<Example>(`/api/packs/${packId}/examples`);
  const [edit, setEdit] = useState<Example | null>(null);
  const blank: Example = { question: '', sql: '', path: 'sql', verified: true };
  const save = async () => {
    if (!edit) return;
    try {
      if (edit.id) await api.put(`/api/examples/${edit.id}`, edit);
      else await api.post(`/api/packs/${packId}/examples`, edit);
      toast('示例已保存（SQL 已通过护栏校验）');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const remove = async (ex: Example) => {
    if (!confirm('确认删除该示例？')) return;
    await api.del(`/api/examples/${ex.id}`);
    load();
  };
  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>示例问答（已验证 Q→SQL）</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>用于示例复用与大模型 few-shot；用户「纠正 SQL」与「能力缺口转示例」也会沉淀到这里。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => setEdit({ ...blank })}><Plus size={14} /> 新增示例</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>问题</th><th>SQL</th><th>来源</th><th>状态</th><th></th></tr></thead>
            <tbody>
              {items.map((ex) => (
                <tr key={ex.id}>
                  <td style={{ maxWidth: 220 }}>{ex.question}</td>
                  <td className="mono small" style={{ maxWidth: 420, wordBreak: 'break-all' }}>{ex.sql}</td>
                  <td><span className="tag gray">{ex.source || 'manual'}</span></td>
                  <td>{ex.verified ? <span className="tag green">已验证</span> : <span className="tag amber">待验证</span>}</td>
                  <td><div className="row" style={{ gap: 2 }}><button className="icon-btn" onClick={() => setEdit({ ...ex })} title="编辑示例" aria-label="编辑示例"><Edit3 size={14} /></button><button className="icon-btn" onClick={() => remove(ex)} title="删除示例" aria-label="删除示例"><Trash2 size={14} /></button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={edit.id ? '编辑示例' : '新增示例'} wide onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>校验并保存</button></>}>
          <div className="form-grid">
            <Field label="问题" full><input className="input" value={edit.question} onChange={(e) => setEdit({ ...edit, question: e.target.value })} /></Field>
            <Field label="SQL（保存前会经过护栏校验并试执行）" full><textarea className="textarea" style={{ minHeight: 160 }} value={edit.sql} onChange={(e) => setEdit({ ...edit, sql: e.target.value })} /></Field>
            <Field label="路径">
              <select className="select" value={edit.path} onChange={(e) => setEdit({ ...edit, path: e.target.value })}>
                <option value="sql">sql</option><option value="metric">metric</option>
              </select>
            </Field>
            <Field label="是否已验证">
              <select className="select" value={edit.verified ? '1' : '0'} onChange={(e) => setEdit({ ...edit, verified: e.target.value === '1' })}>
                <option value="1">已验证</option><option value="0">待验证</option>
              </select>
            </Field>
          </div>
        </Modal>
      )}
    </>
  );
}

/* --------------------------------- APIs --------------------------------- */
export function Apis({ packId }: { packId: string }) {
  const { items, load } = useList<ApiTool>(`/api/packs/${packId}/apis`);
  const [edit, setEdit] = useState<(ApiTool & { aliasesText?: string; paramsText?: string; fieldsText?: string }) | null>(null);
  const [testResult, setTestResult] = useState<any>(null);
  const open = (a?: ApiTool) => {
    const base: ApiTool = a || { name: '', aliases: [], description: '', method: 'GET', url: 'mock://', params: [], response_fields: [], deep_link_template: '', enabled: true, sort_no: 99 };
    setEdit({ ...base, aliasesText: (base.aliases || []).join('，'), paramsText: JSON.stringify(base.params || [], null, 2), fieldsText: JSON.stringify(base.response_fields || [], null, 2) });
  };
  const save = async () => {
    if (!edit) return;
    let params: any, fields: any;
    try {
      params = edit.paramsText ? JSON.parse(edit.paramsText) : [];
      fields = edit.fieldsText ? JSON.parse(edit.fieldsText) : [];
    } catch {
      toast('参数或返回字段不是合法 JSON', 'error');
      return;
    }
    const body: ApiTool = { id: edit.id, name: edit.name, aliases: splitList(edit.aliasesText || ''), description: edit.description, method: edit.method, url: edit.url, params, response_fields: fields, deep_link_template: edit.deep_link_template, enabled: edit.enabled, sort_no: edit.sort_no };
    try {
      if (body.id) await api.put(`/api/apis/${body.id}`, body);
      else await api.post(`/api/packs/${packId}/apis`, body);
      toast('API 工具已保存');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const remove = async (a: ApiTool) => {
    if (!confirm(`确认删除 API「${a.name}」？`)) return;
    await api.del(`/api/apis/${a.id}`);
    load();
  };
  const test = async (a: ApiTool) => {
    try {
      const res = await api.post<any>(`/api/apis/${a.id}/test`, { params: {} });
      setTestResult({ api: a.name, res });
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>业务 API 工具</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>把业务系统的接口注册为「可问能力」：关键词命中 + 参数抽取（车牌/企业）→ 调用接口 → 返回字段卡片 + 深链跳转子模块。演示使用 mock:// 协议，可改为真实 HTTP 地址。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => open()}><Plus size={14} /> 注册 API</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>名称</th><th>触发关键词</th><th>接口</th><th>参数</th><th>深链模板</th><th>状态</th><th></th></tr></thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.id}>
                  <td><strong>{a.name}</strong><div className="small muted" style={{ maxWidth: 200 }}>{a.description}</div></td>
                  <td className="small">{(a.aliases || []).join('、')}</td>
                  <td className="mono small">{a.method} {a.url}</td>
                  <td className="small">{(a.params || []).map((p: any) => `${p.name}(${p.source})`).join('、')}</td>
                  <td className="mono small">{a.deep_link_template || '—'}</td>
                  <td>{a.enabled ? <span className="tag green">启用</span> : <span className="tag gray">停用</span>}</td>
                  <td>
                    <div className="row" style={{ gap: 2 }}>
                      <button className="icon-btn" title="测试调用" aria-label="测试调用" onClick={() => test(a)}><Play size={14} /></button>
                      <button className="icon-btn" onClick={() => open(a)} title="编辑 API 工具" aria-label="编辑 API 工具"><Edit3 size={14} /></button>
                      <button className="icon-btn" onClick={() => remove(a)} title="删除 API 工具" aria-label="删除 API 工具"><Trash2 size={14} /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={edit.id ? '编辑 API 工具' : '注册 API 工具'} wide onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>保存</button></>}>
          <div className="form-grid">
            <Field label="名称"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="触发关键词 / 别名（逗号分隔）"><input className="input" value={edit.aliasesText} onChange={(e) => setEdit({ ...edit, aliasesText: e.target.value })} /></Field>
            <Field label="接口地址" hint="mock://vehicle_location?plate={plate} 或 https://host/api/xxx"><input className="input mono" value={edit.url} onChange={(e) => setEdit({ ...edit, url: e.target.value })} /></Field>
            <Field label="请求方法">
              <select className="select" value={edit.method} onChange={(e) => setEdit({ ...edit, method: e.target.value })}><option>GET</option><option>POST</option></select>
            </Field>
            <Field label="参数定义 JSON" full hint='[{"name":"plate","type":"string","required":true,"source":"plate","description":"车牌号"}]，source 支持 plate / enterprise / alarm_id / vehicle_id / constant'>
              <textarea className="textarea" value={edit.paramsText} onChange={(e) => setEdit({ ...edit, paramsText: e.target.value })} />
            </Field>
            <Field label="返回字段 JSON" full hint='[{"name":"address","desc":"当前所在位置"}]'>
              <textarea className="textarea" value={edit.fieldsText} onChange={(e) => setEdit({ ...edit, fieldsText: e.target.value })} />
            </Field>
            <Field label="深链模板" hint="例如 /sub/vehicle/{vehicle_id}，用于跳转到业务子模块"><input className="input mono" value={edit.deep_link_template} onChange={(e) => setEdit({ ...edit, deep_link_template: e.target.value })} /></Field>
            <Field label="是否启用">
              <select className="select" value={edit.enabled ? '1' : '0'} onChange={(e) => setEdit({ ...edit, enabled: e.target.value === '1' })}><option value="1">启用</option><option value="0">停用</option></select>
            </Field>
            <Field label="说明" full><textarea className="textarea plain" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
      {testResult && (
        <Modal title={`接口测试 · ${testResult.api}`} wide onClose={() => setTestResult(null)} footer={<button className="btn primary" onClick={() => setTestResult(null)}>关闭</button>}>
          <pre className="code light">{JSON.stringify(testResult.res, null, 2)}</pre>
        </Modal>
      )}
    </>
  );
}

/* --------------------------------- FAQs --------------------------------- */
export function Faqs({ packId }: { packId: string }) {
  const { items, load } = useList<Faq>(`/api/packs/${packId}/faqs`);
  const [edit, setEdit] = useState<Faq | null>(null);
  const blank: Faq = { question: '', answer: '', aliases: [], sort_no: 99 };
  const save = async () => {
    if (!edit) return;
    try {
      if (edit.id) await api.put(`/api/faqs/${edit.id}`, edit);
      else await api.post(`/api/packs/${packId}/faqs`, edit);
      toast('知识问答已保存');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const remove = async (f: Faq) => {
    if (!confirm('确认删除该知识问答？')) return;
    await api.del(`/api/faqs/${f.id}`);
    load();
  };
  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>知识问答（FAQ）</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>回答口径解释、业务概念类问题（如「什么是两客一危一重」「处理率和处置率的区别」），与数据查询走不同路径。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => setEdit({ ...blank })}><Plus size={14} /> 新增知识问答</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>问题</th><th>答案</th><th>别名</th><th></th></tr></thead>
            <tbody>
              {items.map((f) => (
                <tr key={f.id}>
                  <td style={{ maxWidth: 240 }}><strong>{f.question}</strong></td>
                  <td className="small" style={{ maxWidth: 420 }}>{f.answer}</td>
                  <td className="small muted">{(f.aliases || []).join('、')}</td>
                  <td><div className="row" style={{ gap: 2 }}><button className="icon-btn" onClick={() => setEdit({ ...f })} title="编辑知识问答" aria-label="编辑知识问答"><Edit3 size={14} /></button><button className="icon-btn" onClick={() => remove(f)} title="删除知识问答" aria-label="删除知识问答"><Trash2 size={14} /></button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={edit.id ? '编辑知识问答' : '新增知识问答'} wide onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>保存</button></>}>
          <div className="form-grid">
            <Field label="问题" full><input className="input" value={edit.question} onChange={(e) => setEdit({ ...edit, question: e.target.value })} /></Field>
            <Field label="答案" full><textarea className="textarea plain" style={{ minHeight: 110 }} value={edit.answer} onChange={(e) => setEdit({ ...edit, answer: e.target.value })} /></Field>
            <Field label="别名 / 相似问法（逗号分隔）" full><input className="input" value={(edit.aliases || []).join('，')} onChange={(e) => setEdit({ ...edit, aliases: splitList(e.target.value) })} /></Field>
          </div>
        </Modal>
      )}
    </>
  );
}

/* -------------------------------- Routing -------------------------------- */
export function Routing({ packId }: { packId: string }) {
  const [cfg, setCfg] = useState<any>(null);
  const [ruleEdit, setRuleEdit] = useState<any>(null);
  useEffect(() => {
    api.get<any>(`/api/packs/${packId}/routing`).then(setCfg).catch((e) => toast(e.message, 'error'));
  }, [packId]);
  if (!cfg) return <div className="card card-pad">加载中…</div>;
  const save = async () => {
    try {
      await api.put(`/api/packs/${packId}/routing`, { config: cfg });
      toast('路由配置已保存，立即生效');
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  const setThreshold = (k: string, v: number) => setCfg({ ...cfg, thresholds: { ...cfg.thresholds, [k]: v } });
  const setWeight = (k: string, v: number) => setCfg({ ...cfg, weights: { ...cfg.weights, [k]: v } });
  const saveRule = () => {
    const rules = [...(cfg.rules || [])];
    const idx = rules.findIndex((r: any) => r.id === ruleEdit.id);
    const rule = { ...ruleEdit, when_keywords: typeof ruleEdit.keywordsText === 'string' ? splitList(ruleEdit.keywordsText) : ruleEdit.when_keywords };
    delete rule.keywordsText;
    if (idx >= 0) rules[idx] = rule;
    else rules.push(rule);
    setCfg({ ...cfg, rules });
    setRuleEdit(null);
  };
  const removeRule = (id: string) => setCfg({ ...cfg, rules: (cfg.rules || []).filter((r: any) => r.id !== id) });
  return (
    <>
      <div className="card card-pad">
        <div className="card-title">路由与决策引擎配置</div>
        <div className="section-desc">决策引擎按「候选得分 + 权重 + 硬规则」裁决路径：得分 ≥ route 阈值直接执行；介于 clarify 与 route 之间进入澄清；低于 clarify 拒答并记录能力缺口。</div>
        <div className="form-grid">
          <Field label={`直接执行阈值 route = ${cfg.thresholds.route}`} hint="越高越保守（更多澄清），建议 0.65–0.85">
            <input type="range" min={0.4} max={0.95} step={0.01} value={cfg.thresholds.route} onChange={(e) => setThreshold('route', Number(e.target.value))} />
          </Field>
          <Field label={`澄清阈值 clarify = ${cfg.thresholds.clarify}`} hint="低于该值直接拒答并进入能力缺口">
            <input type="range" min={0.1} max={0.7} step={0.01} value={cfg.thresholds.clarify} onChange={(e) => setThreshold('clarify', Number(e.target.value))} />
          </Field>
          {['alias', 'rule', 'example', 'faq', 'llm'].map((k) => (
            <Field key={k} label={`权重 · ${k} = ${cfg.weights[k] ?? 1}`}>
              <input type="range" min={0.2} max={1.5} step={0.05} value={cfg.weights[k] ?? 1} onChange={(e) => setWeight(k, Number(e.target.value))} />
            </Field>
          ))}
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <button className="btn primary" onClick={save}>保存路由配置</button>
          <span className="small muted">路径优先级：{(cfg.path_priority || []).join(' → ')}</span>
        </div>
      </div>

      <div className="card card-pad">
        <div className="row" style={{ marginBottom: 10 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>硬规则（关键词 → 强制路径）</div>
            <div className="section-desc" style={{ margin: '4px 0 0' }}>规则命中后会把目标路径的候选得分提升到 0.95，用于「实时定位必须走业务 API」这类不可被模型覆盖的约束。</div>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={() => setRuleEdit({ id: `R-${Date.now().toString().slice(-5)}`, name: '', keywordsText: '', when_path: 'api', priority: 10, enabled: true, note: '' })}><Plus size={14} /> 新增规则</button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>规则</th><th>关键词</th><th>目标路径</th><th>优先级</th><th>状态</th><th>说明</th><th></th></tr></thead>
            <tbody>
              {(cfg.rules || []).map((r: any) => (
                <tr key={r.id}>
                  <td><strong>{r.name}</strong><div className="small muted mono">{r.id}</div></td>
                  <td className="small">{(r.when_keywords || []).join('、')}</td>
                  <td><span className="tag indigo">{r.when_path}</span></td>
                  <td>{r.priority}</td>
                  <td>{r.enabled ? <span className="tag green">启用</span> : <span className="tag gray">停用</span>}</td>
                  <td className="small muted" style={{ maxWidth: 240 }}>{r.note}</td>
                  <td>
                    <div className="row" style={{ gap: 2 }}>
                      <button className="icon-btn" onClick={() => setRuleEdit({ ...r, keywordsText: (r.when_keywords || []).join('，') })} title="编辑路由规则" aria-label="编辑路由规则"><Edit3 size={14} /></button>
                      <button className="icon-btn" onClick={() => removeRule(r.id)} title="删除路由规则" aria-label="删除路由规则"><Trash2 size={14} /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="small muted" style={{ marginTop: 8 }}>提示：修改规则后记得点击上方「保存路由配置」。</div>
      </div>

      {ruleEdit && (
        <Modal title="编辑路由规则" onClose={() => setRuleEdit(null)} footer={<><button className="btn" onClick={() => setRuleEdit(null)}>取消</button><button className="btn primary" onClick={saveRule}>确定</button></>}>
          <div className="form-grid">
            <Field label="规则名称"><input className="input" value={ruleEdit.name} onChange={(e) => setRuleEdit({ ...ruleEdit, name: e.target.value })} /></Field>
            <Field label="目标路径">
              <select className="select" value={ruleEdit.when_path} onChange={(e) => setRuleEdit({ ...ruleEdit, when_path: e.target.value })}>
                <option value="api">api</option><option value="faq">faq</option><option value="metric">metric</option><option value="example">example</option><option value="llm_sql">llm_sql</option>
              </select>
            </Field>
            <Field label="触发关键词（逗号分隔）" full><input className="input" value={ruleEdit.keywordsText} onChange={(e) => setRuleEdit({ ...ruleEdit, keywordsText: e.target.value })} /></Field>
            <Field label="优先级"><input className="input" type="number" value={ruleEdit.priority} onChange={(e) => setRuleEdit({ ...ruleEdit, priority: Number(e.target.value) })} /></Field>
            <Field label="是否启用">
              <select className="select" value={ruleEdit.enabled ? '1' : '0'} onChange={(e) => setRuleEdit({ ...ruleEdit, enabled: e.target.value === '1' })}><option value="1">启用</option><option value="0">停用</option></select>
            </Field>
            <Field label="说明" full><input className="input" value={ruleEdit.note} onChange={(e) => setRuleEdit({ ...ruleEdit, note: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
    </>
  );
}

/* --------------------------------- Roles --------------------------------- */
export function Roles({ packId }: { packId: string }) {
  const { items, load } = useList<Role>(`/api/packs/${packId}/roles`);
  const [edit, setEdit] = useState<(Role & { rowText?: string; colText?: string }) | null>(null);
  const open = (r: Role) => setEdit({ ...r, rowText: JSON.stringify(r.row_rules || [], null, 2), colText: JSON.stringify(r.col_rules || [], null, 2) });
  const save = async () => {
    if (!edit) return;
    let row_rules: any, col_rules: any;
    try {
      row_rules = edit.rowText ? JSON.parse(edit.rowText) : [];
      col_rules = edit.colText ? JSON.parse(edit.colText) : [];
    } catch {
      toast('行级/列级规则不是合法 JSON', 'error');
      return;
    }
    try {
      await api.put(`/api/packs/${packId}/roles/${edit.id}`, { name: edit.name, description: edit.description, row_rules, col_rules });
      toast('角色权限已保存');
      setEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };
  return (
    <>
      <div className="card card-pad">
        <div className="card-title">角色与数据权限</div>
        <div className="section-desc">行级规则会在 SQL 编译阶段自动注入 WHERE 条件（如地市监管员仅可见西安市）；列级规则会对结果列脱敏（如企业安全员看到的车牌号打码）；API 路径同样会校验行级权限。</div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>角色</th><th>说明</th><th>行级规则</th><th>列级规则</th><th></th></tr></thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id}>
                  <td><strong>{r.name}</strong><div className="small muted mono">{r.id}</div></td>
                  <td className="small muted" style={{ maxWidth: 240 }}>{r.description}</td>
                  <td className="mono small">{(r.row_rules || []).map((x: any) => `${x.column_ref} = '${x.value}'`).join('；') || '—'}</td>
                  <td className="mono small">{(r.col_rules || []).map((x: any) => `${x.column}:${x.action}`).join('；') || '—'}</td>
                  <td><button className="btn sm" onClick={() => open(r)}><Edit3 size={12} /> 编辑</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {edit && (
        <Modal title={`编辑角色 · ${edit.name}`} wide onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>取消</button><button className="btn primary" onClick={save}>保存</button></>}>
          <div className="form-grid">
            <Field label="角色名称"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="说明"><input className="input" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
            <Field label="行级规则 JSON" full hint='[{"column_ref":"r.region_name","value":"西安市","label":"西安市"}]'>
              <textarea className="textarea" value={edit.rowText} onChange={(e) => setEdit({ ...edit, rowText: e.target.value })} />
            </Field>
            <Field label="列级规则 JSON" full hint='[{"column":"plate_no","action":"mask","label":"车牌号脱敏"}]'>
              <textarea className="textarea" value={edit.colText} onChange={(e) => setEdit({ ...edit, colText: e.target.value })} />
            </Field>
          </div>
        </Modal>
      )}
    </>
  );
}

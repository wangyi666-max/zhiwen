import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Play, RefreshCw, RotateCcw, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../api';
import { toast } from '../components/ui';

type ActionParam = { name: string; type?: string; required?: boolean; desc?: string; max_length?: number };
type ActionDef = { name: string; title: string; description: string; risk: string; approval_required: boolean; roles: string[]; params: ActionParam[]; enabled: boolean };
type ActionRequest = {
  id: string; action_name: string; title: string; params: Record<string, any>; reason: string; requester: string;
  role_id: string; status: string; approver: string; comment: string; result: Record<string, any>; rollback: Record<string, any>;
  created_at: string; updated_at: string;
};

const STATUS_LABEL: Record<string, string> = {
  pending: '待审批', approved: '已批准', rejected: '已驳回', executed: '已执行', failed: '执行失败', rolled_back: '已回滚',
};
const STATUS_CLASS: Record<string, string> = {
  pending: 'amber', approved: 'indigo', rejected: 'red', executed: 'green', failed: 'red', rolled_back: 'gray',
};

export default function ActionsPage({ roleId }: { roleId: string }) {
  const [catalog, setCatalog] = useState<ActionDef[]>([]);
  const [requests, setRequests] = useState<ActionRequest[]>([]);
  const [selected, setSelected] = useState('');
  const [params, setParams] = useState<Record<string, string>>({});
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState('');
  const [err, setErr] = useState('');

  const load = async () => {
    try {
      const data = await api.get<{ catalog: ActionDef[]; requests: ActionRequest[] }>('/api/actions');
      setCatalog(data.catalog || []);
      setRequests(data.requests || []);
      setErr('');
      if (!selected && data.catalog?.length) setSelected(data.catalog[0].name);
    } catch (e: any) {
      setErr(e.message || '加载失败');
    }
  };

  useEffect(() => { load(); }, []);
  const current = useMemo(() => catalog.find((a) => a.name === selected), [catalog, selected]);

  const submitRequest = async () => {
    if (!current) return;
    setBusy('request');
    try {
      const body: Record<string, any> = { reason, role_id: roleId };
      const clean: Record<string, any> = {};
      for (const p of current.params || []) {
        const v = params[p.name];
        if (v !== undefined && v !== '') clean[p.name] = p.type === 'number' ? Number(v) : v;
      }
      body.params = clean;
      await api.post(`/api/actions/${current.name}/request`, body);
      toast('写操作申请已提交，等待管理员审批', 'info');
      setParams({});
      setReason('');
      await load();
    } catch (e: any) {
      toast(e.message || '提交失败', 'error');
    } finally { setBusy(''); }
  };

  const act = async (id: string, action: 'approve' | 'reject' | 'execute' | 'rollback') => {
    setBusy(id + action);
    try {
      if (action === 'approve') await api.post(`/api/actions/${id}/approve`, { approve: true, comment: '同意', role_id: roleId });
      else if (action === 'reject') await api.post(`/api/actions/${id}/approve`, { approve: false, comment: '驳回', role_id: roleId });
      else if (action === 'execute') await api.post(`/api/actions/${id}/execute`, { role_id: roleId });
      else await api.post(`/api/actions/${id}/rollback`, { role_id: roleId });
      toast('操作成功', 'info');
      await load();
    } catch (e: any) {
      toast(e.message || '操作失败', 'error');
    } finally { setBusy(''); }
  };

  return (
    <div className="fade-up" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div className="card card-pad">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
          <div>
            <div className="card-title" style={{ marginBottom: 4 }}><ShieldAlert size={17} /> 写操作 Action 网关</div>
            <div className="section-desc" style={{ margin: 0 }}>
              申请 → 管理员审批 → 执行 → 回滚，全链路审计；问数、搜索与 MCP 均不暴露写操作。当前身份：<b>{roleId}</b>（审批/执行需 admin 角色）。
            </div>
          </div>
          <button className="btn sm" onClick={load}><RefreshCw size={14} /> 刷新</button>
        </div>
      </div>

      {err && <div className="card card-pad" style={{ color: 'var(--danger)' }}>{err}</div>}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 14, alignItems: 'start' }}>
        <div className="card card-pad">
          <div className="card-title">发起写操作申请</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <select className="select" aria-label="选择写操作" value={selected} onChange={(e) => { setSelected(e.target.value); setParams({}); }}>
              {catalog.map((a) => <option key={a.name} value={a.name}>{a.title}（{a.risk}）</option>)}
            </select>
            {current && <div className="small muted">{current.description}</div>}
            {current && (current.params || []).map((p) => (
              <label key={p.name} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <span className="small">{p.desc || p.name}{p.required ? ' *' : ''}</span>
                <input className="input" value={params[p.name] || ''} onChange={(e) => setParams({ ...params, [p.name]: e.target.value })} placeholder={p.name} />
              </label>
            ))}
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span className="small">申请原因</span>
              <textarea className="textarea" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="例如：月度安全督办" />
            </label>
            <button className="btn primary" disabled={!current || busy === 'request'} onClick={submitRequest} data-testid="action-request-submit">
              {busy === 'request' ? '提交中…' : '提交申请'}
            </button>
            {current && <div className="small muted">允许角色：{(current.roles || []).join(' / ') || '全部'}；审批：{current.approval_required ? '需要管理员审批' : '无需审批'}</div>}
          </div>
        </div>

        <div className="card card-pad">
          <div className="card-title">申请记录 <span className="sub">共 {requests.length} 条</span></div>
          <div className="table-wrap">
            <table className="data-table" data-testid="action-requests-table">
              <thead>
                <tr><th>操作</th><th>参数</th><th>申请人 / 角色</th><th>状态</th><th>结果</th><th>操作</th></tr>
              </thead>
              <tbody>
                {requests.map((r) => (
                  <tr key={r.id}>
                    <td><div style={{ fontWeight: 600 }}>{r.title}</div><div className="small muted mono">{r.id}</div></td>
                    <td className="small">{JSON.stringify(r.params)}</td>
                    <td className="small">{r.requester}<div className="muted">{r.role_id}</div></td>
                    <td><span className={`tag ${STATUS_CLASS[r.status] || 'gray'}`}>{STATUS_LABEL[r.status] || r.status}</span></td>
                    <td className="small" style={{ maxWidth: 220, wordBreak: 'break-all' }}>
                      {r.result?.message_id || r.result?.task_id || r.result?.error || (r.rollback?.rolled_back ? '已回滚' : '—')}
                    </td>
                    <td>
                      <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
                        {r.status === 'pending' && <>
                          <button className="btn sm primary" disabled={!!busy} onClick={() => act(r.id, 'approve')}><CheckCircle2 size={13} /> 批准</button>
                          <button className="btn sm danger" disabled={!!busy} onClick={() => act(r.id, 'reject')}><XCircle size={13} /> 驳回</button>
                        </>}
                        {r.status === 'approved' && <button className="btn sm primary" disabled={!!busy} onClick={() => act(r.id, 'execute')}><Play size={13} /> 执行</button>}
                        {r.status === 'executed' && <button className="btn sm" disabled={!!busy} onClick={() => act(r.id, 'rollback')}><RotateCcw size={13} /> 回滚</button>}
                      </div>
                    </td>
                  </tr>
                ))}
                {!requests.length && <tr><td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 24 }}>暂无写操作申请</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

import { useEffect, useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, Clock, MessageSquare, ThumbsUp } from 'lucide-react';
import { api, formatTime } from '../api';
import { PathTag } from '../components/ui';

export default function Overview({ onJump }: { onJump: (key: string) => void }) {
  const [data, setData] = useState<any>(null);
  useEffect(() => {
    api.get('/api/overview').then(setData).catch(() => {});
  }, []);
  if (!data) return <div className="card card-pad">加载中…</div>;
  const maxPath = Math.max(1, ...data.path_distribution.map((p: any) => p.count));
  const pathLabel: Record<string, string> = { metric: '语义层查询', api: '业务 API', faq: '知识问答', example: '示例复用', llm_sql: '大模型 SQL', clarify: '澄清', refuse: '拒答', '': '未知' };
  return (
    <>
      <div className="stat-grid">
        <div className="stat-card"><div className="label"><MessageSquare size={13} /> 累计问数</div><div className="value">{data.total_queries}</div><div className="hint">会话数 {data.sessions}</div></div>
        <div className="stat-card"><div className="label"><CheckCircle2 size={13} /> 自动解决率</div><div className="value">{data.auto_resolved_rate}<small>%</small></div><div className="hint">成功返回结果的占比</div></div>
        <div className="stat-card"><div className="label"><Clock size={13} /> 平均耗时</div><div className="value">{data.avg_elapsed_ms}<small>ms</small></div><div className="hint">端到端（含路由与执行）</div></div>
        <div className="stat-card"><div className="label"><ThumbsUp size={13} /> 用户好评率</div><div className="value">{data.positive_rate === null ? '—' : data.positive_rate + '%'}</div><div className="hint">共 {data.feedback_total} 条反馈</div></div>
        <div className="stat-card"><div className="label"><AlertTriangle size={13} /> 待处理能力缺口</div><div className="value">{data.open_gaps}</div><div className="hint" style={{ cursor: 'pointer', color: '#4f46e5' }} onClick={() => onJump('logs')}>去处理 →</div></div>
        <div className="stat-card"><div className="label"><Activity size={13} /> 最近评测准确率</div><div className="value">{data.last_eval ? data.last_eval.accuracy + '%' : '未评测'}</div><div className="hint">{data.last_eval ? `${data.last_eval.passed}/${data.last_eval.total} · 路由 ${data.last_eval.routing_accuracy}%` : '前往「效果评测」运行'}</div></div>
      </div>

      <div className="split-2">
        <div className="card card-pad">
          <div className="card-title">路径分布 <span className="sub">不同回答路径的使用占比</span></div>
          {data.path_distribution.length === 0 && <div className="empty">暂无数据</div>}
          <div className="bar-list">
            {data.path_distribution.map((p: any) => (
              <div className="bar-item" key={p.path}>
                <span className="name">{pathLabel[p.path] || p.path}</span>
                <div className="track"><div className="fill" style={{ width: `${(p.count / maxPath) * 100}%` }} /></div>
                <span className="val">{p.count}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card card-pad">
          <div className="card-title">高频问题 <span className="sub">Top 8</span></div>
          {data.top_questions.length === 0 && <div className="empty">暂无数据</div>}
          <div className="bar-list">
            {data.top_questions.map((q: any, i: number) => (
              <div className="bar-item" key={i}>
                <span className="name" style={{ width: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={q.question}>{q.question}</span>
                <div className="track"><div className="fill" style={{ width: `${(q.count / Math.max(1, data.top_questions[0].count)) * 100}%` }} /></div>
                <span className="val">{q.count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-title">最近问数记录</div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>时间</th><th>问题</th><th>路径</th><th>引擎</th><th>状态</th><th>行数</th><th>耗时</th></tr></thead>
            <tbody>
              {data.recent_queries.map((r: any) => (
                <tr key={r.id}>
                  <td className="small muted">{formatTime(r.created_at)}</td>
                  <td>{r.question}</td>
                  <td><PathTag path={r.path} /></td>
                  <td>{r.engine}</td>
                  <td><span className={`tag ${r.status === 'ok' ? 'green' : r.status === 'error' ? 'red' : 'amber'}`}>{r.status}</span></td>
                  <td>{r.row_count}</td>
                  <td>{r.elapsed_ms} ms</td>
                </tr>
              ))}
              {data.recent_queries.length === 0 && <tr><td colSpan={7} className="empty">暂无记录，去问数工作台提几个问题吧</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

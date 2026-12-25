import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Bus, Building2, Phone, ShieldAlert, User } from 'lucide-react';
import { api } from '../api';
import EChart from '../components/EChart';

const AXIS = { axisLabel: { color: '#64748b' }, axisLine: { lineStyle: { color: '#cbd5e1' } }, splitLine: { lineStyle: { color: '#eef1f6' } } };

export default function SubModulePage({
  kind,
  id,
  onNavigate,
  onBack,
}: {
  kind: 'vehicle' | 'enterprise';
  id: string;
  onNavigate: (path: string) => void;
  onBack: () => void;
}) {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setData(null);
    setError('');
    api
      .get(kind === 'vehicle' ? `/api/sub/vehicle/${id}` : `/api/sub/enterprise/${id}`)
      .then(setData)
      .catch((e) => setError(e.message || '加载失败'));
  }, [kind, id]);

  const vehicleMonthlyOption = useMemo(() => {
    if (!data || kind !== 'vehicle') return null;
    const rows = data.monthly || [];
    return {
      color: ['#6366f1', '#22d3ee'],
      tooltip: { trigger: 'axis' },
      legend: { top: 0, textStyle: { color: '#475569' } },
      grid: { left: 10, right: 10, top: 34, bottom: 6, containLabel: true },
      xAxis: { type: 'category', data: rows.map((r: any) => r.month), ...AXIS },
      yAxis: [{ type: 'value', name: '风险评分', ...AXIS }, { type: 'value', name: '报警数', ...AXIS, splitLine: { show: false } }],
      series: [
        { name: '风险评分', type: 'line', smooth: true, symbolSize: 6, data: rows.map((r: any) => r.risk_score) },
        { name: '报警数', type: 'bar', yAxisIndex: 1, barMaxWidth: 22, itemStyle: { borderRadius: [5, 5, 0, 0] }, data: rows.map((r: any) => r.alarm_count) },
      ],
    };
  }, [data, kind]);

  const entMonthlyOption = useMemo(() => {
    if (!data || kind !== 'enterprise') return null;
    const rows = data.monthly || [];
    return {
      color: ['#6366f1'],
      tooltip: { trigger: 'axis' },
      grid: { left: 10, right: 10, top: 18, bottom: 6, containLabel: true },
      xAxis: { type: 'category', data: rows.map((r: any) => r.month), ...AXIS },
      yAxis: { type: 'value', ...AXIS },
      series: [{ type: 'bar', barMaxWidth: 26, itemStyle: { borderRadius: [5, 5, 0, 0] }, data: rows.map((r: any) => r.alarms) }],
    };
  }, [data, kind]);

  const entTypeOption = useMemo(() => {
    if (!data || kind !== 'enterprise') return null;
    return {
      color: ['#6366f1', '#22d3ee', '#f59e0b', '#10b981', '#f472b6', '#8b5cf6', '#ef4444', '#14b8a6', '#eab308'],
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      legend: { type: 'scroll', bottom: 0, textStyle: { color: '#475569' } },
      series: [{ type: 'pie', radius: ['40%', '66%'], center: ['50%', '44%'], label: { formatter: '{b}\n{d}%', fontSize: 11, color: '#334155' }, itemStyle: { borderColor: '#fff', borderWidth: 2 }, data: (data.alarm_types || []).map((r: any) => ({ name: r.name, value: r.value })) }],
    };
  }, [data, kind]);

  if (error) return <div className="card card-pad">{error}</div>;
  if (!data || (kind === 'vehicle' && !data.vehicle) || (kind === 'enterprise' && !data.enterprise)) {
    return <div className="card card-pad">正在加载子模块数据…</div>;
  }

  if (kind === 'vehicle') {
    const v = data.vehicle;
    return (
      <div className="sub-page fade-up">
        <div className="sub-hero">
          <Bus size={34} color="#a5b4fc" />
          <div>
            <div className="plate">{v.plate_no}</div>
            <div className="sub">车辆监管详情 · 业务子模块演示（由问数结果中的深链跳转进入）</div>
          </div>
          <div className="back">
            <button className="btn" onClick={onBack}><ArrowLeft size={14} /> 返回问数</button>
          </div>
        </div>
        <div className="split-2">
          <div className="card card-pad">
            <div className="card-title">车辆档案</div>
            <div className="kv">
              <div className="k">车辆类型</div><div>{v.vehicle_type}</div>
              <div className="k">品牌</div><div>{v.brand}</div>
              <div className="k">所属企业</div><div><a href={`#/sub/enterprise/${v.enterprise_id}`} onClick={(e) => { e.preventDefault(); onNavigate(`/sub/enterprise/${v.enterprise_id}`); }}>{v.enterprise_name}</a></div>
              <div className="k">所属地市</div><div>{v.region_name}（{v.area}）</div>
              <div className="k">企业信用 / 风险</div><div><span className="tag indigo">{v.credit_level} 级</span> <span className={`tag ${v.risk_level === '高风险' ? 'red' : v.risk_level === '中风险' ? 'amber' : 'green'}`}>{v.risk_level}</span></div>
              <div className="k">终端状态</div><div><span className={`tag ${v.online_status === '在线' ? 'green' : 'gray'}`}>{v.online_status}</span></div>
              <div className="k">终端安装日期</div><div>{v.install_date}</div>
            </div>
          </div>
          <div className="card card-pad">
            <div className="card-title"><User size={15} /> 主驾驾驶员</div>
            <div className="kv">
              <div className="k">姓名</div><div>{v.driver.driver_name}</div>
              <div className="k">性别 / 年龄</div><div>{v.driver.gender} · {v.driver.age} 岁（{v.driver.age_group}）</div>
              <div className="k">驾龄</div><div>{v.driver.driving_years} 年</div>
              <div className="k">驾驶员编号</div><div className="mono">{v.driver.driver_id}</div>
            </div>
            <div className="small muted" style={{ marginTop: 12 }}>
              提示：在问数工作台提问「{v.plate_no}现在在哪里？」或「{v.plate_no}的驾驶员是谁」，也会通过业务 API 返回数据并跳转到本页面。
            </div>
          </div>
        </div>
        <div className="card card-pad">
          <div className="card-title">近 6 个月风险评分与报警数</div>
          <EChart option={vehicleMonthlyOption} height={260} />
        </div>
        <div className="card card-pad">
          <div className="card-title">最近报警记录</div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>时间</th><th>报警类型</th><th>等级</th><th>车速(km/h)</th><th>处理状态</th><th>处理时长(分钟)</th></tr></thead>
              <tbody>
                {data.recent_alarms.map((a: any, i: number) => (
                  <tr key={i}>
                    <td>{a.time}</td><td>{a.type}</td>
                    <td><span className={`tag ${a.level === '一级' ? 'red' : a.level === '二级' ? 'amber' : 'gray'}`}>{a.level}</span></td>
                    <td>{a.speed}</td><td>{a.status}</td><td>{a.handle_minutes ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  const e = data.enterprise;
  const s = data.stats;
  return (
    <div className="sub-page fade-up">
      <div className="sub-hero">
        <Building2 size={34} color="#a5b4fc" />
        <div>
          <div className="plate" style={{ fontSize: 22 }}>{e.enterprise_name}</div>
          <div className="sub">企业档案 · 业务子模块演示（由问数结果中的深链跳转进入）</div>
        </div>
        <div className="back">
          <button className="btn" onClick={onBack}><ArrowLeft size={14} /> 返回问数</button>
        </div>
      </div>
      <div className="stat-grid">
        <div className="stat-card"><div className="label">在管车辆</div><div className="value">{s.vehicle_count}<small>辆</small></div></div>
        <div className="stat-card"><div className="label">驾驶员</div><div className="value">{s.driver_count}<small>人</small></div></div>
        <div className="stat-card"><div className="label">2026 年报警数</div><div className="value">{s.alarm_2026}<small>起</small></div></div>
        <div className="stat-card"><div className="label">2026 年处理率</div><div className="value">{s.handle_rate_2026 ?? '—'}<small>%</small></div></div>
      </div>
      <div className="split-2">
        <div className="card card-pad">
          <div className="card-title">企业档案</div>
          <div className="kv">
            <div className="k">所属地市</div><div>{e.region_name}（{e.area}）</div>
            <div className="k">行业类型</div><div>{e.industry_type}</div>
            <div className="k">信用等级</div><div><span className="tag indigo">{e.credit_level} 级</span></div>
            <div className="k">风险等级</div><div><span className={`tag ${e.risk_level === '高风险' ? 'red' : e.risk_level === '中风险' ? 'amber' : 'green'}`}>{e.risk_level}</span></div>
            <div className="k">企业编号</div><div className="mono">{e.enterprise_id}</div>
          </div>
        </div>
        <div className="card card-pad">
          <div className="card-title">2026 年报警类型分布</div>
          <EChart option={entTypeOption} height={230} />
        </div>
      </div>
      <div className="card card-pad">
        <div className="card-title">2026 年月度报警趋势</div>
        <EChart option={entMonthlyOption} height={230} />
      </div>
      <div className="card card-pad">
        <div className="card-title">在管车辆（前 12 辆）</div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>车牌号</th><th>车辆类型</th><th>终端状态</th><th></th></tr></thead>
            <tbody>
              {data.vehicles.map((v: any) => (
                <tr key={v.vehicle_id}>
                  <td><strong>{v.plate_no}</strong></td><td>{v.vehicle_type}</td>
                  <td><span className={`tag ${v.online_status === '在线' ? 'green' : 'gray'}`}>{v.online_status}</span></td>
                  <td><button className="btn sm" onClick={() => onNavigate(`/sub/vehicle/${v.vehicle_id}`)}>查看车辆详情</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

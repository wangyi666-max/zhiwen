import { useEffect, useMemo, useState } from 'react';
import { Activity, ArrowRight, ShieldCheck } from 'lucide-react';
import { api } from '../api';
import EChart from '../components/EChart';

const AXIS = { axisLabel: { color: '#93a4c4' }, axisLine: { lineStyle: { color: 'rgba(148,163,184,0.3)' } }, splitLine: { lineStyle: { color: 'rgba(148,163,184,0.12)' } } };
const COLORS = ['#60a5fa', '#22d3ee', '#fbbf24', '#34d399', '#fb7185', '#a78bfa', '#f97316', '#2dd4bf', '#facc15', '#93c5fd'];

export default function DashboardPage({ onAsk }: { onAsk: (q: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/api/dashboard').then(setData).catch((e) => setError(e.message || '加载失败'));
  }, []);

  const trendOption = useMemo(() => {
    if (!data) return null;
    const months = data.monthly_trend.map((r: any) => r.month);
    return {
      color: ['#60a5fa', '#22d3ee'],
      tooltip: { trigger: 'axis' },
      legend: { top: 0, textStyle: { color: '#93a4c4' } },
      grid: { left: 10, right: 10, top: 34, bottom: 6, containLabel: true },
      xAxis: { type: 'category', data: months, ...AXIS },
      yAxis: [
        { type: 'value', name: '报警数', nameTextStyle: { color: '#93a4c4' }, ...AXIS },
        { type: 'value', name: '处理率%', min: 60, max: 100, nameTextStyle: { color: '#93a4c4' }, ...AXIS, splitLine: { show: false } },
      ],
      series: [
        { name: '报警数', type: 'bar', barMaxWidth: 22, itemStyle: { borderRadius: [5, 5, 0, 0], color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#60a5fa' }, { offset: 1, color: 'rgba(26,115,232,0.25)' }] } }, data: data.monthly_trend.map((r: any) => r.alarms) },
        { name: '处理率', type: 'line', yAxisIndex: 1, smooth: true, symbolSize: 6, lineStyle: { width: 2.5, color: '#22d3ee' }, itemStyle: { color: '#22d3ee' }, data: data.monthly_trend.map((r: any) => r.handle_rate) },
      ],
    };
  }, [data]);

  const regionOption = useMemo(() => {
    if (!data) return null;
    const rows = [...data.region_ranking].reverse();
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 10, right: 24, top: 8, bottom: 6, containLabel: true },
      xAxis: { type: 'value', ...AXIS },
      yAxis: { type: 'category', data: rows.map((r: any) => r.name), ...AXIS },
      series: [{ type: 'bar', barMaxWidth: 16, itemStyle: { borderRadius: [0, 5, 5, 0], color: { type: 'linear', x: 0, y: 0, x2: 1, y2: 0, colorStops: [{ offset: 0, color: '#1a73e8' }, { offset: 1, color: '#22d3ee' }] } }, data: rows.map((r: any) => r.value) }],
    };
  }, [data]);

  const typeOption = useMemo(() => {
    if (!data) return null;
    return {
      color: COLORS,
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      legend: { type: 'scroll', bottom: 0, textStyle: { color: '#93a4c4' } },
      series: [{ type: 'pie', radius: ['40%', '66%'], center: ['50%', '44%'], label: { color: '#cbd5e1', fontSize: 11, formatter: '{b}\n{d}%' }, itemStyle: { borderColor: '#0f172a', borderWidth: 2 }, data: data.alarm_type_share.map((r: any) => ({ name: r.name, value: r.value })) }],
    };
  }, [data]);

  const vehicleOption = useMemo(() => {
    if (!data) return null;
    return {
      tooltip: { trigger: 'axis' },
      grid: { left: 10, right: 16, top: 18, bottom: 6, containLabel: true },
      xAxis: { type: 'category', data: data.vehicle_type_km_alarm.map((r: any) => r.name), ...AXIS },
      yAxis: { type: 'value', ...AXIS },
      series: [{ type: 'bar', barMaxWidth: 34, itemStyle: { borderRadius: [6, 6, 0, 0], color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#22d3ee' }, { offset: 1, color: 'rgba(34,211,238,0.2)' }] } }, label: { show: true, position: 'top', color: '#cbd5e1' }, data: data.vehicle_type_km_alarm.map((r: any) => r.value) }],
    };
  }, [data]);

  const entOption = useMemo(() => {
    if (!data) return null;
    const rows = [...data.top_enterprises].reverse();
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 10, right: 30, top: 8, bottom: 6, containLabel: true },
      xAxis: { type: 'value', ...AXIS },
      yAxis: { type: 'category', data: rows.map((r: any) => r.name.replace('有限公司', '')), ...AXIS },
      series: [{ type: 'bar', barMaxWidth: 14, itemStyle: { borderRadius: [0, 5, 5, 0], color: { type: 'linear', x: 0, y: 0, x2: 1, y2: 0, colorStops: [{ offset: 0, color: '#f472b6' }, { offset: 1, color: '#fbbf24' }] } }, data: rows.map((r: any) => r.value) }],
    };
  }, [data]);

  if (error) return <div className="card card-pad">{error}</div>;
  if (!data) return <div className="card card-pad">正在加载监管大屏数据…</div>;
  const k = data.kpis;

  return (
    <div className="dash">
      <div className="dash-head">
        <div>
          <h2>陕西省「两客一危一重」安全监测运行态势</h2>
          <div className="sub">数据截至 {data.as_of} · 演示数据为合成数据 · 由智问引擎同源指标口径计算</div>
        </div>
        <div className="grow" />
        <button className="btn sm" style={{ background: 'rgba(26,115,232,0.22)', borderColor: 'rgba(138,180,248,0.45)', color: '#e8f0fe' }} onClick={() => onAsk('2026年各市的报警总数')}>
          <Activity size={14} /> 去问数工作台 <ArrowRight size={14} />
        </button>
      </div>

      <div className="dash-kpis">
        <div className="dash-tile"><div className="label">在管重点车辆</div><div className="value">{k.vehicle_total.toLocaleString()}<span className="unit">辆</span></div><div className="hint">两客一危一重</div></div>
        <div className="dash-tile"><div className="label">运输企业 / 驾驶员</div><div className="value">{k.enterprise_total}<span className="unit">家</span> · {k.driver_total.toLocaleString()}<span className="unit">人</span></div><div className="hint">覆盖全省 10 个地市</div></div>
        <div className="dash-tile"><div className="label">本月报警总数（{data.month}）</div><div className="value">{k.month_alarms.toLocaleString()}<span className="unit">起</span></div><div className="hint">较年初持续下降</div></div>
        <div className="dash-tile"><div className="label">本月处理率</div><div className="value">{k.month_handle_rate}<span className="unit">%</span></div><div className="hint">已处理 ÷ 报警总数</div></div>
        <div className="dash-tile"><div className="label">本月千公里报警数</div><div className="value">{k.month_km_alarm}<span className="unit">起/千公里</span></div><div className="hint">行业安全水平核心指标</div></div>
        <div className="dash-tile"><div className="label">本月平均在线率</div><div className="value">{k.month_online_rate}<span className="unit">%</span></div><div className="hint">终端在线时长占比</div></div>
        <div className="dash-tile"><div className="label">本月高风险车辆</div><div className="value">{k.month_high_risk}<span className="unit">辆</span></div><div className="hint">月风险评分 ≥ 80</div></div>
        <div className="dash-tile"><div className="label">数据口径</div><div className="value" style={{ fontSize: 18 }}><ShieldCheck size={18} style={{ verticalAlign: -3 }} /> 语义层统一治理</div><div className="hint">指标、维度、术语全部来自配置包</div></div>
      </div>

      <div className="dash-grid">
        <div className="dash-panel"><h3>近 12 个月报警趋势与处理率</h3><EChart option={trendOption} height={260} /></div>
        <div className="dash-panel"><h3>2026 年各地市报警数排名</h3><EChart option={regionOption} height={260} /></div>
      </div>
      <div className="dash-grid three">
        <div className="dash-panel"><h3>2026 年报警类型分布</h3><EChart option={typeOption} height={250} /></div>
        <div className="dash-panel"><h3>各车型千公里报警数</h3><EChart option={vehicleOption} height={250} /></div>
        <div className="dash-panel"><h3>重点企业报警数 TOP8</h3><EChart option={entOption} height={250} /></div>
      </div>
      <div className="dash-panel">
        <h3>最新报警动态</h3>
        <table className="dash-table">
          <thead>
            <tr><th>时间</th><th>地市</th><th>企业</th><th>车牌</th><th>报警类型</th><th>等级</th><th>状态</th></tr>
          </thead>
          <tbody>
            {data.recent_alarms.map((r: any, i: number) => (
              <tr key={i}>
                <td>{r.time}</td><td>{r.region}</td><td>{r.enterprise}</td><td>{r.plate}</td><td>{r.type}</td>
                <td><span className={`tag ${r.level === '一级' ? 'red' : r.level === '二级' ? 'amber' : 'gray'}`}>{r.level}</span></td>
                <td>{r.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

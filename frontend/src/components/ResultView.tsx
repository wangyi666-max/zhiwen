import { useEffect, useMemo, useState } from 'react';
import {
  ArrowUpRight, BarChart3, BookOpen, Building2, ChevronDown, ChevronRight, HelpCircle, Layers, LineChart, PieChart,
  ShieldAlert, Sparkles, Table2, TrendingUp, Wrench,
} from 'lucide-react';
import type { Block, Message } from '../types';
import { formatNumber } from '../api';
import EChart from './EChart';

const PALETTE = ['#6366f1', '#22d3ee', '#f59e0b', '#10b981', '#f472b6', '#8b5cf6', '#ef4444', '#14b8a6', '#eab308', '#3b82f6'];

type DataLike = { columns: string[]; rows: any[][]; chart?: { type?: string; x?: string; y?: string[]; horizontal?: boolean }; row_count?: number };

function buildOption(type: string, msg: DataLike) {
  const cols = msg.columns;
  const rows = msg.rows;
  const chart = msg.chart || {};
  const xCol = chart.x && cols.includes(chart.x) ? chart.x : cols[0];
  const xi = Math.max(0, cols.indexOf(xCol));
  let yCols = (chart.y || []).filter((c) => cols.includes(c));
  if (!yCols.length) yCols = cols.slice(1);
  const yIdx = yCols.map((c) => cols.indexOf(c));
  const xData = rows.map((r) => String(r[xi]));

  if (type === 'pie') {
    const yi = yIdx[0] ?? 1;
    return {
      color: PALETTE,
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      legend: { type: 'scroll', bottom: 0, textStyle: { color: '#475569' } },
      series: [
        {
          type: 'pie',
          radius: ['42%', '68%'],
          center: ['50%', '44%'],
          data: rows.map((r) => ({ name: String(r[xi]), value: Number(r[yi]) || 0 })),
          label: { formatter: '{b}\n{d}%', color: '#334155', fontSize: 11 },
          itemStyle: { borderColor: '#fff', borderWidth: 2 },
        },
      ],
    };
  }

  const horizontal = type === 'bar' && !!chart.horizontal;
  const series = yIdx.map((yi, i) => ({
    name: yCols[i],
    type: type === 'line' || type === 'area' ? 'line' : 'bar',
    smooth: true,
    symbolSize: 6,
    barMaxWidth: 36,
    areaStyle: type === 'area' ? { opacity: 0.16 } : undefined,
    itemStyle: { borderRadius: type === 'bar' ? (horizontal ? [0, 6, 6, 0] : [6, 6, 0, 0]) : 0, color: PALETTE[i % PALETTE.length] },
    lineStyle: { width: 2.5 },
    data: rows.map((r) => (typeof r[yi] === 'number' ? r[yi] : Number(r[yi]) || 0)),
  }));
  const categoryAxis: any = {
    type: 'category',
    data: xData,
    axisLabel: { color: '#64748b', interval: 0, rotate: !horizontal && xData.length > 8 ? 30 : 0, width: 96, overflow: 'truncate' },
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisTick: { show: false },
  };
  const valueAxis: any = { type: 'value', axisLabel: { color: '#64748b' }, splitLine: { lineStyle: { color: '#eef1f6' } } };
  return {
    color: PALETTE,
    tooltip: { trigger: 'axis', axisPointer: { type: type === 'bar' ? 'shadow' : 'line' } },
    legend: yCols.length > 1 ? { top: 0, textStyle: { color: '#475569' } } : undefined,
    grid: { left: 12, right: 20, top: yCols.length > 1 ? 38 : 18, bottom: 8, containLabel: true },
    xAxis: horizontal ? valueAxis : categoryAxis,
    yAxis: horizontal ? { ...categoryAxis, inverse: true } : valueAxis,
    series,
  };
}

function DataTable({ columns, rows }: { columns: string[]; rows: any[][] }) {
  const numericCols = useMemo(() => {
    return columns.map((_, i) => rows.length > 0 && rows.some((r) => typeof r[i] === 'number'));
  }, [columns, rows]);
  return (
    <div className="result-table-wrap">
      <table className="result-table">
        <thead>
          <tr>
            {columns.map((c, i) => (
              <th key={i} className={numericCols[i] ? 'num' : ''}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={ri}>
              {r.map((v, ci) => (
                <td key={ci} className={numericCols[ci] ? 'num' : ''}>
                  {formatNumber(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DataBlock({ data }: { data: DataLike }) {
  const [view, setView] = useState<string>('');
  const columns = data.columns || [];
  const rows = data.rows || [];
  if (!columns.length) return null;
  const baseType = data.chart?.type || 'table';
  const active = view || baseType;
  const isKpi = baseType === 'kpi' && rows.length === 1;
  const canChart = rows.length > 1 && columns.length >= 2;

  const chartButtons: { key: string; label: string; icon: any }[] = [
    { key: 'bar', label: '柱状图', icon: BarChart3 },
    { key: 'line', label: '折线图', icon: LineChart },
    { key: 'area', label: '面积图', icon: TrendingUp },
    { key: 'pie', label: '饼图', icon: PieChart },
    { key: 'table', label: '数据表', icon: Table2 },
  ];

  if (isKpi && active !== 'table') {
    return (
      <div>
        <div className="kpi-grid">
          {columns.map((c, i) => (
            <div className="kpi-card" key={i}>
              <div className="label">{c}</div>
              <div className="value">{formatNumber(rows[0][i])}</div>
            </div>
          ))}
        </div>
        <div className="chart-toolbar" style={{ marginTop: 10 }}>
          <button className="btn sm ghost" onClick={() => setView('table')}>
            <Table2 size={13} /> 查看数据表
          </button>
        </div>
      </div>
    );
  }

  return (
    <div>
      {canChart && (
        <div className="chart-toolbar">
          {chartButtons.map((b) => {
            const Icon = b.icon;
            return (
              <button key={b.key} className={`btn sm ${active === b.key ? 'primary' : 'ghost'}`} onClick={() => setView(b.key)}>
                <Icon size={13} /> {b.label}
              </button>
            );
          })}
          <span className="small muted" style={{ marginLeft: 'auto' }}>
            共 {data.row_count ?? rows.length} 行
          </span>
        </div>
      )}
      {active === 'table' || !canChart ? (
        <DataTable columns={columns} rows={rows} />
      ) : (
        <div className="chart-box">
          <EChart option={buildOption(active, data)} height={300} />
        </div>
      )}
    </div>
  );
}

function SqlToggle({ sql, explanation }: { sql: string; explanation?: string }) {
  const [open, setOpen] = useState(false);
  if (!sql) return null;
  return (
    <div className="block-sql">
      <button className="action-btn" onClick={() => setOpen(!open)}>
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />} 查看 SQL
      </button>
      {open && (
        <div className="sql-panel" style={{ marginTop: 8 }}>
          {explanation && (
            <div className="sql-head">
              <span>口径说明：{explanation}</span>
            </div>
          )}
          <pre className="code">{sql}</pre>
        </div>
      )}
    </div>
  );
}

function KnowledgeCard({ k }: { k: { title: string; content: string; snippet: string; source: string } }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="knowledge-card">
      <div className="knowledge-text">{open ? k.content : k.snippet}</div>
      <div className="row" style={{ gap: 8, marginTop: 8 }}>
        {k.content && k.content !== k.snippet && (
          <button className="action-btn" onClick={() => setOpen(!open)}>
            {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />} {open ? '收起' : '展开全文'}
          </button>
        )}
        {k.source && <span className="tag gray">{k.source}</span>}
      </div>
    </div>
  );
}

function BlockCard({ block, onNavigate, onSwitchPackAndAsk }: { block: Block; onNavigate: (path: string) => void; onSwitchPackAndAsk?: (packId: string, question: string) => void }) {
  const tr = block.trace || {};
  if (block.result_type === 'pack') {
    const p = tr.pack;
    if (!p) return null;
    return (
      <div className="pack-card">
        <div className="small muted" style={{ marginBottom: 8 }}>{p.description}</div>
        {(p.hits || []).map((h: any, i: number) => (
          <div key={i} className="pack-hit">
            <span className="tag gray">{h.kind === 'knowledge' ? '知识' : '功能'}</span>
            <span className="pack-hit-title">{h.title}</span>
            <span className="pack-hit-snippet">{h.snippet}</span>
          </div>
        ))}
        <button className="btn primary sm" style={{ marginTop: 10 }} onClick={() => onSwitchPackAndAsk?.(p.id, p.question)}>
          切换到「{p.name}」并提问 <ArrowUpRight size={14} />
        </button>
      </div>
    );
  }
  if (block.result_type === 'entity') {
    const e = tr.entity;
    if (!e) return null;
    return (
      <div className="entity-card">
        {e.description && <div className="small muted" style={{ marginBottom: 8 }}>{e.description}</div>}
        <div className="entity-fields">
          {(e.fields || []).map((f, i) => (
            <div className="entity-field" key={i}>
              <div className="k">{f.label}</div>
              <div className="v">{formatNumber(f.value)}</div>
            </div>
          ))}
        </div>
        {e.route && (
          <button className="btn primary sm" style={{ marginTop: 10 }} onClick={() => onNavigate(e.route)}>
            打开{e.name}档案 <ArrowUpRight size={14} />
          </button>
        )}
      </div>
    );
  }
  if (block.result_type === 'knowledge') {
    const k = tr.knowledge;
    if (!k) return null;
    return <KnowledgeCard k={k} />;
  }
  if (block.result_type === 'module') {
    const m = tr.module;
    if (!m) return null;
    return (
      <div className="module-card">
        <div className="small muted" style={{ marginBottom: 8 }}>{m.description}</div>
        {m.route && (
          <button className="btn primary sm" onClick={() => onNavigate(m.route)}>
            打开{m.name} <ArrowUpRight size={14} />
          </button>
        )}
      </div>
    );
  }
  if (block.result_type === 'api') {
    const api = tr.api;
    return (
      <div className="api-card">
        <div className="api-fields">
          {(block.rows || []).map((r, i) => (
            <div className="api-field" key={i}>
              <div className="k">{r[0]}</div>
              <div className="v">{formatNumber(r[1])}</div>
            </div>
          ))}
        </div>
        {api?.deep_link && (
          <button className="btn primary sm" onClick={() => onNavigate(api.deep_link)}>
            前往业务子模块查看详情 <ArrowUpRight size={14} />
          </button>
        )}
      </div>
    );
  }
  if (block.result_type === 'faq') {
    return <div className="faq-card">{block.insight}</div>;
  }
  if (block.result_type === 'table') {
    return (
      <div>
        <DataBlock data={block} />
        <SqlToggle sql={block.sql} explanation={block.explanation} />
      </div>
    );
  }
  return <div className="small muted">{block.insight}</div>;
}

const KIND_ICON: Record<string, any> = {
  entity: Building2,
  knowledge: BookOpen,
  module: Layers,
  api: Wrench,
  metric: BarChart3,
  analysis: TrendingUp,
  faq: HelpCircle,
  pack: Layers,
};

const KIND_LABEL: Record<string, string> = {
  metric: '指标', entity: '实体', knowledge: '知识', module: '功能', api: '接口', analysis: '分析', faq: '问答', pack: '业务频道',
};

function BlockList({ msg, onNavigate, onSwitchPackAndAsk }: { msg: Message; onNavigate: (path: string) => void; onSwitchPackAndAsk?: (packId: string, question: string) => void }) {
  const blocks = msg.trace.blocks || [];
  const [filter, setFilter] = useState<string>('all');
  if (!blocks.length) return null;
  const label = msg.result_type === 'search' ? '搜索结果' : msg.result_type === 'analysis' ? '归因拆解' : '分项结果';
  const kinds = Array.from(new Set(blocks.map((b) => b.kind || b.result_type)));
  const shown = filter === 'all' ? blocks : blocks.filter((b) => (b.kind || b.result_type) === filter);
  return (
    <div className="blocks">
      <div className="blocks-head">
        <Sparkles size={14} /> {label} · 共 {blocks.length} 条
      </div>
      {kinds.length > 1 && (
        <div className="block-tabs">
          <button className={`block-tab ${filter === 'all' ? 'on' : ''}`} onClick={() => setFilter('all')}>
            全部 {blocks.length}
          </button>
          {kinds.map((k) => (
            <button key={k} className={`block-tab ${filter === k ? 'on' : ''}`} onClick={() => setFilter(k)}>
              {KIND_LABEL[k] || k} {blocks.filter((b) => (b.kind || b.result_type) === k).length}
            </button>
          ))}
        </div>
      )}
      {shown.map((b, i) => {
        const Icon = KIND_ICON[b.kind] || KIND_ICON[b.result_type] || Sparkles;
        return (
          <div className="block-card" key={i}>
            <div className="block-head">
              <span className="block-icon"><Icon size={15} /></span>
              <div className="block-title-wrap">
                <div className="block-title">{b.title}</div>
                {b.insight && b.result_type !== 'faq' && b.result_type !== 'knowledge' && b.result_type !== 'module' && b.result_type !== 'pack' && (
                  <div className="block-insight">{b.insight}</div>
                )}
              </div>
              {typeof b.score === 'number' && b.score > 0 && (
                <span className="small muted">相关度 {(b.score * 100).toFixed(0)}%</span>
              )}
            </div>
            <div className="block-body">
              <BlockCard block={b} onNavigate={onNavigate} onSwitchPackAndAsk={onSwitchPackAndAsk} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function CapabilityCard({ caps }: { caps: NonNullable<Message['trace']['capabilities']> }) {
  const items = [
    { label: '指标', value: caps.metrics },
    { label: '维度', value: caps.dimensions },
    { label: '实体', value: caps.entities.length },
    { label: '知识', value: caps.knowledge },
    { label: '业务接口', value: caps.apis },
    { label: '功能入口', value: caps.modules.length },
  ];
  return (
    <div className="capability-card">
      <div className="capability-grid">
        {items.map((it) => (
          <div className="capability-item" key={it.label}>
            <div className="v">{it.value}</div>
            <div className="k">{it.label}</div>
          </div>
        ))}
      </div>
      <div className="small muted" style={{ marginTop: 10, lineHeight: 1.7 }}>
        {caps.entities.length > 0 && <div>可检索实体：{caps.entities.join('、')}</div>}
        {caps.modules.length > 0 && <div>功能入口：{caps.modules.join('、')}</div>}
      </div>
    </div>
  );
}

export default function ResultView({
  msg,
  onNavigate,
  onForce,
  onSwitchPackAndAsk,
}: {
  msg: Message;
  onNavigate: (path: string) => void;
  onForce: (force: string) => void;
  onSwitchPackAndAsk?: (packId: string, question: string) => void;
}) {
  if (msg.result_type === 'chitchat') {
    return msg.trace.capabilities ? <CapabilityCard caps={msg.trace.capabilities} /> : null;
  }
  if ((msg.result_type === 'multi' || msg.result_type === 'search' || msg.result_type === 'analysis') && (msg.trace.blocks || []).length) {
    return <BlockList msg={msg} onNavigate={onNavigate} onSwitchPackAndAsk={onSwitchPackAndAsk} />;
  }
  if (msg.result_type === 'api') {
    const api = msg.trace.api;
    return (
      <div className="api-card">
        <div className="api-fields">
          {msg.rows.map((r, i) => (
            <div className="api-field" key={i}>
              <div className="k">{r[0]}</div>
              <div className="v">{formatNumber(r[1])}</div>
            </div>
          ))}
        </div>
        {api?.deep_link && (
          <button className="btn primary sm" onClick={() => onNavigate(api.deep_link)}>
            前往业务子模块查看详情 <ArrowUpRight size={14} />
          </button>
        )}
      </div>
    );
  }
  if (msg.result_type === 'faq') {
    return <div className="faq-card">{msg.insight}</div>;
  }
  if (msg.result_type === 'clarify') {
    const options = msg.trace.options || [];
    return (
      <div className="clarify-card">
        <div className="row" style={{ gap: 6, fontWeight: 600, color: '#92400e' }}>
          <HelpCircle size={16} /> 请确认你的意图
        </div>
        <div className="clarify-options">
          {options.map((o, i) => (
            <button key={i} className="clarify-option" onClick={() => onForce(o.force)}>
              <span className="tag amber">选项 {i + 1}</span>
              <span className="grow">{o.label}</span>
              <span className="small muted">置信度 {(o.score * 100).toFixed(0)}%</span>
            </button>
          ))}
          {!options.length && <div className="small muted">可以补充说明指标、时间范围或分组维度后重试。</div>}
        </div>
      </div>
    );
  }
  if (msg.result_type === 'refused') {
    return (
      <div className="refused-card">
        <div className="row" style={{ gap: 6, fontWeight: 600 }}>
          <ShieldAlert size={16} /> 无法回答
        </div>
        <div className="small" style={{ marginTop: 4 }}>
          该问题已进入「能力缺口」列表，管理员可在管理后台补充指标、术语或示例后让系统支持。
        </div>
      </div>
    );
  }
  if (msg.result_type !== 'table' || !msg.columns.length) return null;
  return <DataBlock data={msg} />;
}

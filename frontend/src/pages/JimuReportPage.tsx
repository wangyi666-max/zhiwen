import { useEffect, useState } from 'react';
import { ExternalLink, FileBarChart, RefreshCw, ShieldCheck } from 'lucide-react';
import { api } from '../api';

type JimuConfig = {
  enabled: boolean;
  url: string;
  public_url: string;
  report_id: string;
  view_url: string;
  mode: string;
  license_note: string;
};

export default function JimuReportPage() {
  const [cfg, setCfg] = useState<JimuConfig | null>(null);
  const [err, setErr] = useState('');
  const [nonce, setNonce] = useState(0);

  const load = () => {
    setErr('');
    api.get<JimuConfig>('/api/integrations/jimu').then(setCfg).catch((e) => setErr(String(e?.message || e)));
  };

  useEffect(() => { load(); }, []);

  const src = cfg ? (cfg.view_url || cfg.url) : '';

  return (
    <div className="fade-up" style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%' }}>
      <div className="card card-pad" style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
        <div className="brand-logo" style={{ background: 'linear-gradient(135deg,#0e7490,#0891b2)' }}><FileBarChart size={18} /></div>
        <div style={{ flex: 1, minWidth: 240 }}>
          <div style={{ fontWeight: 800, fontSize: 16 }}>JimuReport 积木报表 · 并排集成</div>
          <div className="small muted" style={{ marginTop: 3 }}>
            智问负责搜索/问数/语义层，JimuReport 作为独立报表服务并排嵌入；不修改 JimuReport 源码，遵循 GPLv3 及补充条款。
          </div>
        </div>
        <span className={`pill ${cfg?.enabled ? 'ok' : 'warn'}`}>{cfg?.enabled ? '报表服务已配置' : '未配置报表服务'}</span>
        <button className="btn sm" onClick={() => { setNonce((n) => n + 1); load(); }}><RefreshCw size={14} /> 刷新</button>
        {cfg?.enabled && <a className="btn sm primary" href={src} target="_blank" rel="noreferrer"><ExternalLink size={14} /> 新窗口打开</a>}
      </div>

      {err && <div className="card card-pad" style={{ color: 'var(--danger)' }}>加载失败：{err}</div>}

      {cfg && !cfg.enabled && (
        <div className="card card-pad" data-testid="jimu-not-configured">
          <div className="card-title"><ShieldCheck size={16} /> 并排集成配置说明</div>
          <p className="section-desc">
            将 JimuReport 作为独立服务部署（推荐独立 MySQL 与 Java 进程），然后通过环境变量把报表地址注入智问；智问只做 iframe 并排展示与深链跳转，不复制、不修改其源码。
          </p>
          <div className="table-wrap">
            <table className="table">
              <tbody>
                <tr><td className="mono">ZHIWEN_JIMUREPORT_URL</td><td>JimuReport 服务地址，例如 http://127.0.0.1:8085</td></tr>
                <tr><td className="mono">ZHIWEN_JIMUREPORT_PUBLIC_URL</td><td>浏览器可访问地址（与后端内网地址不同时配置）</td></tr>
                <tr><td className="mono">ZHIWEN_JIMUREPORT_REPORT_ID</td><td>默认报表 ID；配置后自动拼接 /jmreport/view/&lt;id&gt;</td></tr>
              </tbody>
            </table>
          </div>
          <p className="small muted" style={{ marginTop: 12 }}>
            本地验收可使用 <span className="mono">scripts/mock_jimu_report.py</span> 启动模拟报表服务，验证并排 iframe、深链与跨域加载；真实 JimuReport 部署步骤见 docs/02-技术架构与选型.md。
          </p>
        </div>
      )}

      {cfg?.enabled && (
        <div className="card" style={{ flex: 1, minHeight: 520, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
          <div className="row" style={{ padding: '10px 14px', borderBottom: '1px solid var(--line)', gap: 8 }}>
            <span className="tag cyan">并排模式</span>
            <span className="small muted">报表服务：{cfg.public_url || cfg.url}</span>
            {cfg.report_id && <span className="tag gray">报表 ID：{cfg.report_id}</span>}
          </div>
          <iframe
            key={nonce}
            data-testid="jimu-iframe"
            title="JimuReport 积木报表"
            src={src}
            style={{ flex: 1, width: '100%', minHeight: 480, border: 'none', background: '#fff' }}
          />
        </div>
      )}
    </div>
  );
}

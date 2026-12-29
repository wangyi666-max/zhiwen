import { useEffect, useState } from 'react';
import {
  ArrowRight, CheckCircle2, Circle, ClipboardCheck, Clock, Database, Download, FileText, Layers,
  Package, Rocket, ShieldCheck, Smartphone, Sparkles, Users,
} from 'lucide-react';
import { api, withTenant } from '../api';
import type { Role } from '../types';
import SearchTopbar from '../components/SearchTopbar';
import MobileTabbar from '../components/MobileTabbar';
import { toast } from '../components/ui';

type DeliveryOverview = {
  project: { name: string; client: string; short_name: string; positioning: string; goal: string; stage: string; owner: string; version: string; generated_at: string; active_pack: { id: string; name: string; version: string } };
  metrics: { version: string; scenarios: number; entries: number; engines: number; documents: number; external: number; admin_modules: number };
  stages: { id: string; name: string; week: string; status: string; status_label: string; owner: string; goal: string; deliverables: string[]; acceptance: string }[];
  deliverables: { name: string; desc: string; status: string; where: string }[];
  acceptance: { label: string; status: string; detail: string }[];
  quick_start: { step: number; title: string; desc: string; action: string }[];
  demo_script: { step: number; title: string; question: string; expect: string }[];
  human_checks: { id: string; title: string; desc: string; status: string; evidence: string }[];
  engine_delivery: { id: string; title: string; desc: string; status: string; where: string }[];
  engine: { name: string; version: string; business_agnostic: boolean; endpoints: string[] };
  links: { label: string; path: string }[];
};

function statusClass(status: string) {
  if (status === 'ready' || status === 'passed') return 'ok';
  if (status === 'env') return 'warn';
  return 'gray';
}

export default function DeliveryPage({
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
  const [data, setData] = useState<DeliveryOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.get<DeliveryOverview>('/api/delivery/overview')
      .then((res) => { if (!cancelled) setData(res); })
      .catch((e: any) => { if (!cancelled) setError(e.message || '加载交付信息失败'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  const download = async () => {
    setDownloading(true);
    try {
      const resp = await fetch(withTenant('/api/delivery/package'));
      if (!resp.ok) throw new Error(`下载失败（${resp.status}）`);
      const blob = await resp.blob();
      const disposition = resp.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="?([^";]+)"?/);
      const filename = match?.[1] || `zhiwen-delivery-${data?.project.version || '3.0.0'}.zip`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast('交付包已开始下载');
    } catch (e: any) {
      toast(e.message || '下载失败，请稍后重试', 'error');
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="search-page delivery-page" data-testid="delivery-page">
      <SearchTopbar
        active="delivery"
        roleId={roleId}
        roles={roles}
        onChangeRole={onChangeRole}
        onNavigate={onNavigate}
        llmReady={llmReady}
      />
      <main id="main-content" tabIndex={-1} className="search-main delivery-main">
        <section className="delivery-hero">
          <div className="eng-hero-kicker"><ClipboardCheck size={14} /> 企业级项目交付 · 问 → 判 → 办 · 验收清单</div>
          <h1>交付中心：把 3.0 交付成可验收的项目</h1>
          <p>{data?.project.goal || '从范围确认、数据接入、场景配置、闭卷评测到试点上线：每一步都有交付物与验收标准。'}</p>
          <div className="delivery-hero-actions">
            <button className="btn primary" onClick={download} disabled={downloading} data-testid="delivery-download">
              <Download size={15} /> {downloading ? '正在打包…' : '下载项目交付包'}
            </button>
            <button className="btn" onClick={() => onNavigate('/search')}>去搜索体验 <ArrowRight size={14} /></button>
            <button className="btn" onClick={() => onNavigate('/judge')} data-testid="judge-delivery">去判断台 <ArrowRight size={14} /></button>
            <button className="btn" onClick={() => document.getElementById('delivery-acceptance')?.scrollIntoView({ behavior: 'smooth' })}>查看验收清单</button>
          </div>
          {data && (
            <div className="delivery-meta">
              <span><Package size={13} /> {data.project.name}</span>
              <span><Layers size={13} /> 当前业务包：{data.project.active_pack.name}</span>
              <span><Sparkles size={13} /> 版本 {data.project.version}</span>
            </div>
          )}
        </section>

        {error && <div className="refused-card" style={{ marginTop: 14 }}>{error}</div>}
        {loading && <div className="empty">正在加载项目交付信息…</div>}

        {data && (
          <>
            <section className="delivery-metrics">
              <div className="delivery-metric"><span>业务场景</span><b>{data.metrics.scenarios}</b><small>4 内置 + 9 目录插件</small></div>
              <div className="delivery-metric"><span>收录条目</span><b>{data.metrics.entries.toLocaleString('zh-CN')}</b><small>可搜索、可跳转</small></div>
              <div className="delivery-metric"><span>检索引擎</span><b>{data.metrics.engines}</b><small>可插拔、并行召回</small></div>
              <div className="delivery-metric"><span>文档</span><b>{data.metrics.documents}</b><small>全文检索 + 原文高亮</small></div>
              <div className="delivery-metric"><span>后台模块</span><b>{data.metrics.admin_modules}</b><small>配置、运营、评测</small></div>
            </section>

            <section className="delivery-section" data-testid="delivery-v3">
              <div className="search-section-head">
                <h2>3.0 · 问 → 判 → 办</h2>
                <span>三层能力已具备：统一入口、结构化判断、决策与交付</span>
              </div>
              <div className="delivery-v3-grid">
                <button className="delivery-v3-card" onClick={() => onNavigate('/search')}>
                  <b>问</b><strong>统一搜索与问数</strong><span>指标、实体、文档、网页统一召回</span><ArrowRight size={14} />
                </button>
                <button className="delivery-v3-card accent" onClick={() => onNavigate('/judge')}>
                  <b>判</b><strong>判断台</strong><span>State → Noul / Score / Choice → 代码策略</span><ArrowRight size={14} />
                </button>
                <button className="delivery-v3-card" onClick={() => onNavigate('/engine')}>
                  <b>办</b><strong>决策引擎与交付</strong><span>decision / results / links + 一键交付包</span><ArrowRight size={14} />
                </button>
              </div>
            </section>

            <section className="delivery-section" data-testid="engine-delivery">
              <div className="search-section-head">
                <h2>企业级决策引擎</h2>
                <span>企业级决策引擎可独立接入业务系统，不需要业务后台、大屏或子模块</span>
              </div>
              <div className="delivery-engine-banner">
                <div>
                  <strong>{data.engine?.name || '智问决策引擎'} · 业务无关</strong>
                  <p>业务系统在上层调用 <code>POST /api/engine/decide</code>，拿到 decision、results、links 后自行跳转或办理；引擎不接业务页面、审批、支付、下单。</p>
                </div>
                <button className="btn primary" onClick={() => onNavigate('/engine')}>打开引擎调试台 <ArrowRight size={14} /></button>
              </div>
              <div className="delivery-engine-grid">
                {(data.engine_delivery || []).map((e) => (
                  <div className="delivery-engine-card" key={e.id}>
                    <div className="delivery-engine-head">
                      <strong>{e.title}</strong>
                      <span className={`tag ${statusClass(e.status)}`}>{e.status === 'ready' ? '已具备' : '待环境'}</span>
                    </div>
                    <p>{e.desc}</p>
                    <code>{e.where}</code>
                  </div>
                ))}
              </div>
            </section>

            <section className="delivery-section">
              <div className="search-section-head">
                <h2>30 秒上手</h2>
                <span>先让业务人员用起来，再谈配置</span>
              </div>
              <div className="delivery-quick-grid">
                {data.quick_start.map((q) => (
                  <button className="delivery-quick-card" key={q.step} onClick={() => onNavigate(q.action.replace(/^#/, ''))}>
                    <span className="delivery-step-no">{q.step}</span>
                    <strong>{q.title}</strong>
                    <p>{q.desc}</p>
                    <ArrowRight size={14} />
                  </button>
                ))}
              </div>
            </section>

            <section className="delivery-section">
              <div className="search-section-head">
                <h2>项目式开发五步法</h2>
                <span>每个阶段都有负责人、交付物与验收标准</span>
              </div>
              <div className="delivery-stages">
                {data.stages.map((s) => (
                  <div className={`delivery-stage status-${s.status}`} key={s.id}>
                    <div className="delivery-stage-head">
                      <span className="delivery-stage-week"><Clock size={13} /> {s.week}</span>
                      <span className={`tag ${statusClass(s.status)}`}>{s.status_label}</span>
                    </div>
                    <h3>{s.name}</h3>
                    <p className="delivery-stage-goal">{s.goal}</p>
                    <div className="delivery-stage-owner"><Users size={13} /> {s.owner}</div>
                    <div className="delivery-stage-deliverables">
                      {s.deliverables.map((d) => <span className="tag gray" key={d}>{d}</span>)}
                    </div>
                    <div className="delivery-stage-accept"><CheckCircle2 size={13} /> 验收：{s.acceptance}</div>
                  </div>
                ))}
              </div>
            </section>

            <div className="delivery-grid">
              <section className="delivery-section" id="delivery-acceptance">
                <div className="search-section-head">
                  <h2>验收清单</h2>
                  <span>已通过 / 待试点环境</span>
                </div>
                <div className="delivery-checklist">
                  {data.acceptance.map((a) => (
                    <div className="delivery-check-row" key={a.label}>
                      {a.status === 'passed' ? <CheckCircle2 size={17} color="#188038" /> : <Circle size={17} color="#b06000" />}
                      <div>
                        <strong>{a.label}</strong>
                        <p>{a.detail}</p>
                      </div>
                      <span className={`tag ${statusClass(a.status)}`}>{a.status === 'passed' ? '已通过' : '待环境'}</span>
                    </div>
                  ))}
                </div>
              </section>

              <section className="delivery-section">
                <div className="search-section-head">
                  <h2>交付物清单</h2>
                  <span>代码、配置、文档、测试与运维</span>
                </div>
                <div className="delivery-deliverables">
                  {data.deliverables.map((d) => (
                    <div className="delivery-deliverable" key={d.name}>
                      <div className="delivery-deliverable-icon">{d.status === 'ready' ? <CheckCircle2 size={16} /> : <Clock size={16} />}</div>
                      <div className="grow">
                        <strong>{d.name}</strong>
                        <p>{d.desc}</p>
                        <span className="delivery-where">{d.where}</span>
                      </div>
                      <span className={`tag ${statusClass(d.status)}`}>{d.status === 'ready' ? '已具备' : '待环境'}</span>
                    </div>
                  ))}
                </div>
              </section>
            </div>

            <section className="delivery-section" data-testid="human-checks">
              <div className="search-section-head">
                <h2>真人验收脚本</h2>
                <span>按真实用户的操作路径逐项验收；真实手机与真实环境待试点</span>
              </div>
              <div className="delivery-checklist">
                {(data.human_checks || []).map((h) => (
                  <div className="delivery-check-row" key={h.id}>
                    {h.status === 'passed' ? <CheckCircle2 size={17} color="#188038" /> : <Circle size={17} color="#b06000" />}
                    <div>
                      <strong>{h.title}</strong>
                      <p>{h.desc}</p>
                      <p className="delivery-evidence">证据：{h.evidence}</p>
                    </div>
                    <span className={`tag ${statusClass(h.status)}`}>{h.status === 'passed' ? '已通过' : '待环境'}</span>
                  </div>
                ))}
              </div>
            </section>

            <section className="delivery-section">
              <div className="search-section-head">
                <h2>五分钟演示脚本</h2>
                <span>汇报时照着点即可</span>
              </div>
              <div className="delivery-demo-grid">
                {data.demo_script.map((d) => (
                  <div className="delivery-demo-card" key={d.step}>
                    <div className="delivery-demo-head"><span>{d.step}</span><strong>{d.title}</strong></div>
                    <div className="delivery-demo-q">{d.question}</div>
                    <p>{d.expect}</p>
                  </div>
                ))}
              </div>
            </section>

            <section className="delivery-section">
              <div className="search-section-head">
                <h2>交付包内容</h2>
                <span>下载后可直接用于项目启动会与验收</span>
              </div>
              <div className="delivery-package-grid">
                <div className="delivery-package-card"><FileText size={18} /><strong>项目计划</strong><p>五步法、阶段、里程碑、交付物、风险与 RACI</p></div>
                <div className="delivery-package-card"><ShieldCheck size={18} /><strong>验收清单</strong><p>自动化验收、上线前检查与验收口径</p></div>
                <div className="delivery-package-card"><Rocket size={18} /><strong>演示脚本</strong><p>五分钟/三分钟演示与常见问答</p></div>
                <div className="delivery-package-card"><Database size={18} /><strong>配置包与 manifest</strong><p>当前业务配置包导出、06-企业级决策引擎.md、文件清单与 SHA-256</p></div>
              </div>
            </section>

            <section className="delivery-section">
              <div className="search-section-head">
                <h2>快速入口</h2>
                <span>交付相关的常用页面</span>
              </div>
              <div className="delivery-links">
                {data.links.map((l) => (
                  <button className="btn" key={l.path} onClick={() => onNavigate(l.path.replace(/^#/, ''))}>{l.label} <ArrowRight size={13} /></button>
                ))}
              </div>
            </section>
          </>
        )}
      </main>
      <MobileTabbar active="delivery" onNavigate={onNavigate} />
    </div>
  );
}

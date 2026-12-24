import { useEffect, useMemo, useState } from 'react';
import { BarChart3, Boxes, Compass, LayoutDashboard, MessageSquareText, Search, Settings2, Sparkles } from 'lucide-react';
import { api } from './api';
import type { Role } from './types';
import ChatPage from './pages/ChatPage';
import DashboardPage from './pages/DashboardPage';
import AdminPage from './pages/AdminPage';
import SubModulePage from './pages/SubModulePage';
import ArchitecturePage from './pages/ArchitecturePage';
import { ToastHost, toast } from './components/ui';

function parseHash(): string {
  const h = window.location.hash.replace(/^#/, '');
  return h || '/chat';
}

function PackNotice({ packName, onSwitch }: { packName: string; onSwitch: () => void }) {
  return (
    <div className="pack-notice">
      <div className="pack-notice-icon"><Compass size={24} /></div>
      <h3>当前业务包「{packName}」不包含这个演示宿主页面</h3>
      <p>
        监管大屏和车辆/企业子模块是「陕西省两客一危一重安全监测」演示包的业务宿主。切回交通演示包即可查看；
        当前业务包下的智能搜索、管理后台和效果评测都可以正常使用。
      </p>
      <button className="btn primary" onClick={onSwitch}>切回交通演示包</button>
    </div>
  );
}

export default function App() {
  const [route, setRoute] = useState(parseHash());
  const [roles, setRoles] = useState<Role[]>([]);
  const [roleId, setRoleId] = useState<string>(() => localStorage.getItem('zw_role') || 'province');
  const [health, setHealth] = useState<any>(null);
  const [packs, setPacks] = useState<any[]>([]);
  const [pack, setPack] = useState<any>(null);
  const [pendingAsk, setPendingAsk] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => setRoute(parseHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    api.get<any>('/api/health').then(setHealth).catch(() => {});
    api.get<any[]>('/api/packs').then(setPacks).catch(() => {});
    api.get<any>('/api/packs/active').then((p) => {
      setPack(p);
      const rs: Role[] = p.roles || [];
      setRoles(rs);
      if (rs.length && !rs.some((r) => r.id === (localStorage.getItem('zw_role') || 'province'))) {
        setRoleId(rs[0].id);
        localStorage.setItem('zw_role', rs[0].id);
      }
    }).catch(() => {});
  }, []);

  const navigate = (path: string) => {
    window.location.hash = '#' + path;
    setRoute(path);
  };

  const changeRole = (id: string) => {
    setRoleId(id);
    localStorage.setItem('zw_role', id);
  };

  const switchPack = async (id: string) => {
    if (!id || id === activePackId) return;
    try {
      await api.post(`/api/packs/${id}/activate`);
      window.location.reload();
    } catch (e: any) {
      toast(e.message || '切换业务包失败', 'error');
    }
  };

  const currentRole = useMemo(() => roles.find((r) => r.id === roleId), [roles, roleId]);
  const llmReady = health?.llm?.available;
  const activePackId = pack?.id || health?.active_pack?.id || '';
  const activePackName = pack?.name || health?.active_pack?.name || '加载中…';
  const isTrafficPack = activePackId === 'pack-demo';

  const title = useMemo(() => {
    if (route.startsWith('/dashboard')) return { t: '监管大屏（示例宿主）', c: '业务宿主系统 · 运行态势' };
    if (route.startsWith('/admin')) return { t: '问数管理后台', c: '业务配置 · 路由策略 · 评测 · 审计' };
    if (route.startsWith('/arch')) return { t: '方案架构', c: '总体设计与核心链路' };
    if (route.startsWith('/sub/')) return { t: '业务子模块', c: '由问数结果深链跳转进入' };
    return { t: '智能搜索', c: '对话式搜索 · 指标 / 实体 / 接口 / 知识 / 功能' };
  }, [route]);

  const subMatch = route.match(/^\/sub\/(vehicle|enterprise)\/(.+)$/);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo">智</div>
          <div>
            <div className="brand-name">智问 ZhiWen</div>
            <div className="brand-sub">通用智能搜索与问数平台</div>
          </div>
        </div>
        <div className="nav-section">工作区</div>
        <button className={`nav-item ${route.startsWith('/chat') ? 'active' : ''}`} onClick={() => navigate('/chat')}>
          <Search size={17} /> <span>智能搜索</span>
        </button>
        <button className={`nav-item ${route.startsWith('/dashboard') ? 'active' : ''}`} onClick={() => navigate('/dashboard')}>
          <LayoutDashboard size={17} /> <span>示例宿主 · 监管大屏</span>
        </button>
        <button className={`nav-item ${route.startsWith('/admin') ? 'active' : ''}`} onClick={() => navigate('/admin')}>
          <Boxes size={17} /> <span>管理后台</span>
        </button>
        <div className="nav-section">方案</div>
        <button className={`nav-item ${route.startsWith('/arch') ? 'active' : ''}`} onClick={() => navigate('/arch')}>
          <BarChart3 size={17} /> <span>方案架构</span>
        </button>
        <div className="sidebar-spacer" />
        <div className="sidebar-card">
          <div className="label">引擎状态</div>
          <div className="value">
            <span className={`dot ${llmReady ? 'ok' : 'warn'}`} />
            {llmReady ? `LLM 已就绪 · ${health?.llm?.model}` : '本地确定性引擎（可离线）'}
          </div>
        </div>
        <div className="sidebar-card">
          <div className="label">当前身份（数据权限演示）</div>
          <select className="role-select" value={roleId} onChange={(e) => changeRole(e.target.value)}>
            {roles.map((r) => (
              <option key={r.id} value={r.id}>{r.name}</option>
            ))}
          </select>
        </div>
        <div className="sidebar-card" style={{ marginBottom: 0 }}>
          <div className="label">数据截至</div>
          <div className="value"><Sparkles size={13} /> {health?.data_as_of || '2026-11-30'}</div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <h1>{title.t}</h1>
          <span className="crumb">{title.c}</span>
          <div className="topbar-right">
            <span className="pack-label">业务频道</span>
            <select className="pack-select" value={activePackId} onChange={(e) => switchPack(e.target.value)} title="切换业务配置包（换包即换业务）">
              {packs.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
              {!packs.length && <option value={activePackId}>{activePackName}</option>}
            </select>
            <span className="pill">{currentRole?.name || roleId}</span>
            <span className={`pill ${llmReady ? 'ok' : 'warn'}`}>{llmReady ? 'LLM 已配置' : '离线模式'}</span>
            <button className="btn sm ghost" onClick={() => navigate('/admin/settings')} title="模型设置"><Settings2 size={15} /></button>
          </div>
        </header>
        <div className="page" style={route.startsWith('/chat') ? { padding: 0, overflow: 'hidden', display: 'flex', flexDirection: 'column' } : undefined}>
          {route.startsWith('/chat') && (
            <div style={{ flex: 1, minHeight: 0 }}>
              <ChatPage
                roleId={roleId}
                roles={roles}
                pack={pack}
                packId={activePackId}
                packs={packs}
                onSwitchPack={switchPack}
                onNavigate={navigate}
                initialQuestion={pendingAsk}
                onConsumed={() => setPendingAsk(null)}
              />
            </div>
          )}
          {route.startsWith('/dashboard') && (
            isTrafficPack
              ? <DashboardPage onAsk={(q) => { setPendingAsk(q); navigate('/chat'); }} />
              : <PackNotice packName={activePackName} onSwitch={() => switchPack('pack-demo')} />
          )}
          {route.startsWith('/admin') && <AdminPage initialSection={route.split('/')[2]} />}
          {route.startsWith('/arch') && <ArchitecturePage />}
          {subMatch && (
            isTrafficPack
              ? <SubModulePage kind={subMatch[1] as 'vehicle' | 'enterprise'} id={subMatch[2]} onNavigate={navigate} onBack={() => navigate('/chat')} />
              : <PackNotice packName={activePackName} onSwitch={() => switchPack('pack-demo')} />
          )}
        </div>
      </div>
      <ToastHost />
    </div>
  );
}

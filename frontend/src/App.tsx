import { useEffect, useMemo, useState } from 'react';
import { BarChart3, Boxes, ClipboardCheck, Command, Compass, FileBarChart, FileText, Layers, LayoutDashboard, LogIn, LogOut, Maximize2, MessageSquareText, MoreHorizontal, Plug, Scale, Search, Settings2, ShieldAlert, Sparkles } from 'lucide-react';
import { api, setTenant } from './api';
import type { CatalogResult, Role } from './types';
import ChatPage from './pages/ChatPage';
import DashboardPage from './pages/DashboardPage';
import AdminPage from './pages/AdminPage';
import SubModulePage from './pages/SubModulePage';
import GenericSubModulePage from './pages/GenericSubModulePage';
import SubModulesPage from './pages/SubModulesPage';
import ScenarioGalleryPage from './pages/ScenarioGalleryPage';
import SearchPage from './pages/SearchPage';
import EnginesPage from './pages/EnginesPage';
import EnginePage from './pages/EnginePage';
import JudgePage from './pages/JudgePage';
import ApiHubPage from './pages/ApiHubPage';
import ArchitecturePage from './pages/ArchitecturePage';
import ActionsPage from './pages/ActionsPage';
import JimuReportPage from './pages/JimuReportPage';
import DocumentPage from './pages/DocumentPage';
import MorePage from './pages/MorePage';
import DeliveryPage from './pages/DeliveryPage';
import NotFoundPage from './pages/NotFoundPage';
import DecisionPage from './pages/DecisionPage';
import RunsPage from './pages/RunsPage';
import ConnectPage from './pages/ConnectPage';
import DecisionShell from './components/DecisionShell';
import MobileTabbar from './components/MobileTabbar';
import CommandPalette from './components/CommandPalette';
import { OfflineBanner, SkipLink, ToastHost, toast } from './components/ui';

function parseHash(): string {
  const h = window.location.hash.replace(/^#/, '');
  if (h) return h;
  const p = new URLSearchParams(window.location.search);
  return p.get('embed') === '1' ? '/chat' : '/';
}

function parseEmbed() {
  const p = new URLSearchParams(window.location.search);
  return {
    enabled: p.get('embed') === '1',
    packId: p.get('pack') || '',
    roleId: p.get('role') || '',
    token: p.get('token') || '',
    theme: p.get('theme') || '',
    hostOrigin: p.get('hostOrigin') || '',
  };
}

function safeOrigin(value: string): string {
  if (!value) return '*';
  try {
    const u = new URL(value);
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.origin : '*';
  } catch {
    return '*';
  }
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

function isEngineRoute(route: string): boolean {
  return route === '/engine' || route.startsWith('/engine?') || route.startsWith('/engine/');
}

function isKnownAppRoute(route: string): boolean {
  return route === '/' || route.startsWith('/runs') || route.startsWith('/connect') || route.startsWith('/chat') || route.startsWith('/dashboard') || route.startsWith('/admin') || route.startsWith('/actions')
    || route.startsWith('/jimu') || route.startsWith('/apis') || route.startsWith('/arch') || route.startsWith('/scenarios')
    || route.startsWith('/submodules') || route.startsWith('/engine') || route.startsWith('/judge') || route.startsWith('/doc/') || route.startsWith('/sub/');
}

export default function App() {
  const embed = useMemo(parseEmbed, []);
  const [route, setRoute] = useState(parseHash());
  const [roles, setRoles] = useState<Role[]>([]);
  const [roleId, setRoleId] = useState<string>(() => embed.roleId || localStorage.getItem('zw_role') || 'province');
  const [health, setHealth] = useState<any>(null);
  const [packs, setPacks] = useState<any[]>([]);
  const [pack, setPack] = useState<any>(null);
  const [pendingAsk, setPendingAsk] = useState<string | null>(() => localStorage.getItem('zw_pending_question') || null);
  const [embedCtx, setEmbedCtx] = useState({ roleId: embed.roleId, packId: embed.packId, user: '', tenantId: '' });
  const [authReady, setAuthReady] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [authConfig, setAuthConfig] = useState<any>(null);
  const [authUser, setAuthUser] = useState<any>(null);
  const [embedAuth, setEmbedAuth] = useState<'pending' | 'ok' | 'error'>(() => (embed.enabled ? 'pending' : 'ok'));
  const [embedError, setEmbedError] = useState('');
  const hostOrigin = useMemo(() => safeOrigin(embed.hostOrigin), [embed.hostOrigin]);
  const postToHost = (payload: Record<string, any>) => {
    if (embed.enabled) window.parent.postMessage({ source: 'zhiwen', ...payload }, hostOrigin);
  };

  useEffect(() => {
    const onHash = () => setRoute(parseHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    const page = document.querySelector('.page') as HTMLElement | null;
    if (page) page.scrollTop = 0;
    const chat = document.querySelector('.chat-scroll') as HTMLElement | null;
    if (chat) chat.scrollTop = 0;
    window.scrollTo(0, 0);
  }, [route]);

  useEffect(() => {
    if (!embed.enabled) {
      setEmbedAuth('ok');
      return;
    }
    let cancelled = false;
    const init = async () => {
      try {
        const cfg = await api.get<any>('/api/embed/config');
        if (embed.token) {
          const s = await api.post<any>('/api/embed/session', { token: embed.token });
          if (cancelled) return;
          setTenant(s.tenant_id || '');
          setEmbedCtx({ roleId: s.role_id || embed.roleId, packId: s.pack_id || embed.packId, user: s.user || '', tenantId: s.tenant_id || '' });
          setEmbedAuth('ok');
        } else if (cfg.secret_configured) {
          if (cancelled) return;
          setEmbedError('当前为生产嵌入模式（已配置 ZHIWEN_EMBED_SECRET），需要宿主后端签发 token 后通过 ?token=... 打开。');
          setEmbedAuth('error');
        } else {
          if (cancelled) return;
          setEmbedAuth('ok');
        }
      } catch (e: any) {
        if (cancelled) return;
        setEmbedError(e.message || '嵌入令牌无效');
        setEmbedAuth('error');
        toast(e.message || '嵌入令牌无效', 'error');
      }
    };
    init();
    return () => { cancelled = true; };
  }, [embed.enabled, embed.token, embed.roleId, embed.packId]);

  useEffect(() => {
    if (embed.enabled) { setAuthReady(true); return; }
    let cancelled = false;
    (async () => {
      try {
        const cfg = await api.get<any>('/api/auth/config');
        const me = await api.get<any>('/api/auth/me');
        if (cancelled) return;
        setAuthConfig(cfg);
        setAuthRequired(!!cfg.auth_required);
        if (me.authenticated && me.user) {
          setAuthUser(me.user);
          setTenant(me.user.tenant_id || '');
          if (me.user.role_id) setRoleId(me.user.role_id);
        } else {
          setAuthUser(null);
          setTenant('');
        }
      } catch {
        // auth endpoints unavailable: keep demo mode
      } finally {
        if (!cancelled) setAuthReady(true);
      }
    })();
    return () => { cancelled = true; };
  }, [embed.enabled]);

  useEffect(() => {
    if (!authReady) return;
    if (embed.enabled && embedAuth !== 'ok') return;
    if (!embed.enabled && authRequired && !authUser) return;
    let cancelled = false;
    const load = async () => {
      api.get<any>('/api/health').then(setHealth).catch(() => {});
      api.get<any[]>('/api/packs').then(setPacks).catch(() => {});
      let p: any = null;
      if (embed.enabled && embedCtx.packId) {
        try { p = await api.get<any>(`/api/packs/${embedCtx.packId}/export`); } catch { p = null; }
      }
      if (!p) p = await api.get<any>('/api/packs/active');
      if (cancelled) return;
      setPack(p);
      const rs: Role[] = p.roles || [];
      setRoles(rs);
      const wanted = embed.enabled ? (embedCtx.roleId || embed.roleId || 'province') : (authUser?.role_id || localStorage.getItem('zw_role') || 'province');
      if (rs.length && !rs.some((r) => r.id === wanted)) {
        setRoleId(rs[0].id);
        if (!embed.enabled) localStorage.setItem('zw_role', rs[0].id);
      } else {
        setRoleId(wanted);
        if (!embed.enabled) localStorage.setItem('zw_role', wanted);
      }
    };
    load().catch(() => {});
    return () => { cancelled = true; };
  }, [embed.enabled, embedAuth, embedCtx.packId, embedCtx.roleId, embed.roleId, authReady, authRequired, authUser]);

  const navigate = (path: string) => {
    window.location.hash = '#' + path;
    setRoute(path);
    postToHost({ type: 'navigate', path });
  };

  const changeRole = (id: string) => {
    setRoleId(id);
    if (!embed.enabled) localStorage.setItem('zw_role', id);
    postToHost({ type: 'role', roleId: id });
  };

  const switchPack = async (id: string) => {
    if (!id || id === activePackId) return;
    if (embed.enabled) {
      try {
        const p = await api.get<any>(`/api/packs/${id}/export`);
        setPack(p);
        const rs: Role[] = p.roles || [];
        setRoles(rs);
        if (rs.length && !rs.some((r) => r.id === roleId)) {
          setRoleId(rs[0].id);
          postToHost({ type: 'role', roleId: rs[0].id });
        }
        postToHost({ type: 'pack', packId: id });
      } catch (e: any) {
        toast(e.message || '切换业务包失败', 'error');
      }
      return;
    }
    try {
      await api.post(`/api/packs/${id}/activate`);
      window.location.reload();
    } catch (e: any) {
      toast(e.message || '切换业务包失败', 'error');
    }
  };

  useEffect(() => {
    if (!embed.enabled) return;
    const onMsg = (ev: MessageEvent) => {
      if (ev.source !== window.parent) return;
      if (hostOrigin !== '*' && ev.origin !== hostOrigin) return;
      const d = ev.data;
      if (!d || d.source !== 'zhiwen-host') return;
      if (d.type === 'zhiwen:ask' && d.question) {
        setPendingAsk(String(d.question));
        navigate('/chat');
      } else if (d.type === 'zhiwen:navigate' && d.path) {
        navigate(String(d.path));
      } else if (d.type === 'zhiwen:setRole' && d.roleId) {
        changeRole(String(d.roleId));
      } else if (d.type === 'zhiwen:setPack' && d.packId) {
        switchPack(String(d.packId));
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [embed.enabled, embedAuth, hostOrigin, embedCtx.packId, embedCtx.roleId, pack?.id, roleId]);

  useEffect(() => {
    if (!embed.enabled || embedAuth !== 'ok' || !pack) return;
    postToHost({ type: 'ready', packId: pack.id, roleId, user: embedCtx.user });
  }, [embed.enabled, embedAuth, hostOrigin, pack, roleId, embedCtx.user]);

  const currentRole = useMemo(() => roles.find((r) => r.id === roleId), [roles, roleId]);
  const ssoLocked = !!(authUser && ['oidc', 'saml'].includes(authUser.auth_method));
  const llmReady = health?.llm?.available;
  const activePackId = pack?.id || health?.active_pack?.id || '';
  const openScenario = async (packId: string, question?: string, target: 'chat' | 'submodules' = 'chat') => {
    const go = () => {
      if (question) localStorage.setItem('zw_pending_question', question);
      window.location.hash = '#' + (target === 'submodules' ? '/submodules' : '/chat');
      window.location.reload();
    };
    if (packId && packId !== activePackId) {
      try {
        await api.post(`/api/packs/${packId}/activate`);
        go();
      } catch (e: any) {
        toast(e.message || '切换业务包失败', 'error');
      }
      return;
    }
    if (question) setPendingAsk(question);
    navigate(target === 'submodules' ? '/submodules' : '/chat');
  };

  const openSearchResult = async (item: CatalogResult) => {
    if (item.link_type === 'external' || item.action === 'external') {
      if (item.link) window.open(item.link, '_blank', 'noopener,noreferrer');
      return;
    }
    const packId = item.pack_id || '';
    const question = item.question || '';
    if (item.action === 'ask') {
      if (packId && packId !== activePackId) {
        try {
          await api.post(`/api/packs/${packId}/activate`);
        } catch (e: any) {
          toast(e.message || '切换业务包失败', 'error');
          return;
        }
        if (question) localStorage.setItem('zw_pending_question', question);
        window.location.hash = '#/chat';
        window.location.reload();
        return;
      }
      if (question) setPendingAsk(question);
      navigate('/chat');
      return;
    }
    if (item.action === 'scenario') {
      await openScenario(packId, question || undefined, 'chat');
      return;
    }
    const link = item.link || '/#/chat';
    if (link.startsWith('http')) {
      window.open(link, '_blank', 'noopener,noreferrer');
      return;
    }
    const path = link.replace(/^#/, '').replace(/^\/#/, '');
    if (packId && packId !== activePackId) {
      try {
        await api.post(`/api/packs/${packId}/activate`);
      } catch (e: any) {
        toast(e.message || '切换业务包失败', 'error');
        return;
      }
      window.location.hash = '#' + path;
      window.location.reload();
      return;
    }
    navigate(path);
  };

  const activePackName = pack?.name || health?.active_pack?.name || '加载中…';
  const isTrafficPack = activePackId === 'pack-demo' || activePackId.endsWith('-pack-demo');
  const trafficPackId = packs.find((p) => p.id === 'pack-demo' || String(p.id).endsWith('-pack-demo'))?.id || 'pack-demo';

  const title = useMemo(() => {
    if (route === '/') return { t: '决策台', c: 'Jev-native Decision OS · State → Questions → Policy → Handler' };
    if (route.startsWith('/runs')) return { t: '运行与校准', c: 'Replay · Outcome · Calibration' };
    if (route.startsWith('/connect')) return { t: '架构与接入', c: 'Architecture · Contract · Integration' };
    if (route.startsWith('/search')) return { t: '通用搜索', c: '问 · 统一搜索与问数' };
    if (route.startsWith('/judge')) return { t: '判断台', c: '判 · 结构化判断 · 决策在代码' };
    if (route.startsWith('/more')) return { t: '更多功能', c: '能力地图 · 配置 · 集成 · 交付' };
    if (route.startsWith('/delivery')) return { t: '交付中心', c: '办 · 项目式交付与一键交付包' };
    if (isEngineRoute(route)) return { t: '决策引擎', c: '办 · 企业级决策引擎 · 业务系统在上层' };
    if (route.startsWith('/engines')) return { t: '检索引擎', c: '查询理解 · 9 引擎并行召回 · 融合排序 · 直达链接' };
    if (route.startsWith('/apis')) return { t: 'API 接入', c: '在线搜索 · 大模型 API · 业务系统 API · 外部窗口' };
    if (route.startsWith('/dashboard')) return { t: '监管大屏（示例宿主）', c: '业务宿主系统 · 运行态势' };
    if (route.startsWith('/admin')) return { t: '问数管理后台', c: '业务配置 · 路由策略 · 评测 · 审计' };
    if (route.startsWith('/actions')) return { t: '写操作 Action 网关', c: '申请 · 审批 · 执行 · 回滚 · 审计' };
    if (route.startsWith('/jimu')) return { t: 'JimuReport 并排集成', c: '报表服务并排嵌入 · 不修改源码' };
    if (route.startsWith('/arch')) return { t: '方案架构', c: '总体设计与核心链路' };
    if (route.startsWith('/scenarios')) return { t: '场景中心', c: '全部业务场景 · 插件来源 · 指标维度 · 子模块 · 闭卷基准' };
    if (route.startsWith('/submodules')) return { t: '子模块中心', c: '当前业务包的全部子模块与实体入口' };
    if (route.startsWith('/sub/')) return { t: '业务子模块', c: '由问数结果深链跳转进入' };
    if (route.startsWith('/doc/')) return { t: '文档知识库', c: '上传文档 · 全文检索 · 直达原文' };
    return { t: '智能问数', c: '对话式检索 · 指标 / 实体 / 接口 / 知识 / 功能' };
  }, [route]);

  const subMatch = route.match(/^\/sub\/([^/]+)\/(.+)$/);
  const docMatch = route.match(/^\/doc\/([^/?]+)/);

  if (!embed.enabled && (!authReady || (authRequired && !authUser))) {
    if (!authReady) {
      return (
        <div className="app-shell">
          <div className="embed-auth-card">
            <div className="brand-logo">智</div>
            <h3>正在检查登录状态…</h3>
            <p>正在读取企业 SSO 配置与会话。</p>
          </div>
        </div>
      );
    }
    const providers = authConfig?.providers || {};
    return (
      <div className="app-shell" data-testid="auth-login">
        <div className="embed-auth-card" style={{ maxWidth: 460 }}>
          <div className="brand-logo">智</div>
          <h3>登录智问 ZhiWen</h3>
          <p>当前为企业 SSO 模式，请通过组织身份提供方登录；登录后角色与租户由 SSO 断言映射，不能在页面自行切换。</p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 16 }}>
            {providers.oidc?.enabled && (
              <button className="btn primary" onClick={() => { window.location.href = '/api/auth/oidc/login?redirect=' + encodeURIComponent('/'); }}>
                <LogIn size={15} /> 使用 OIDC 登录
              </button>
            )}
            {providers.saml?.enabled && (
              <button className="btn primary" onClick={() => { window.location.href = '/api/auth/saml/login?redirect=' + encodeURIComponent('/'); }}>
                <ShieldAlert size={15} /> 使用 SAML 2.0 登录
              </button>
            )}
            {!providers.oidc?.enabled && !providers.saml?.enabled && (
              <div className="small muted">尚未配置 OIDC 或 SAML 身份提供方，请联系管理员配置 ZHIWEN_OIDC_* 或 ZHIWEN_SAML_* 环境变量。</div>
            )}
          </div>
        </div>
        <ToastHost />
      </div>
    );
  }

  if (embed.enabled && embedAuth !== 'ok') {
    return (
      <div className="app-shell embed-mode">
        <div className="embed-auth-card">
          <div className="brand-logo">智</div>
          <h3>{embedAuth === 'pending' ? '正在验证嵌入令牌…' : '无法进入嵌入工作台'}</h3>
          <p>{embedAuth === 'pending' ? '正在与宿主系统校验身份与业务配置包。' : embedError || '嵌入令牌无效或已过期。'}</p>
          {embedAuth === 'error' && <p className="small muted">请由宿主后端使用共享密钥重新签发短时 token，或联系管理员检查 ZHIWEN_EMBED_SECRET 配置。</p>}
        </div>
        <ToastHost />
      </div>
    );
  }

  const isDecisionRoute = route === '/' || route.startsWith('/runs') || route.startsWith('/connect');
  if (isDecisionRoute && !embed.enabled) {
    const active = route.startsWith('/runs') ? 'runs' : route.startsWith('/connect') ? 'connect' : 'decision';
    return (
      <DecisionShell
        active={active}
        roleId={roleId}
        roles={roles}
        onChangeRole={changeRole}
        onNavigate={navigate}
        llmReady={llmReady}
        version={health?.version}
      >
        {route.startsWith('/runs') ? (
          <RunsPage roleId={roleId} roles={roles} onChangeRole={changeRole} onNavigate={navigate} llmReady={llmReady} />
        ) : route.startsWith('/connect') ? (
          <ConnectPage roleId={roleId} roles={roles} onChangeRole={changeRole} onNavigate={navigate} llmReady={llmReady} />
        ) : (
          <DecisionPage roleId={roleId} roles={roles} onChangeRole={changeRole} onNavigate={navigate} llmReady={llmReady} />
        )}
        <ToastHost />
      </DecisionShell>
    );
  }

  if ((route.startsWith('/search') || route.startsWith('/judge') || isEngineRoute(route) || route.startsWith('/engines') || route.startsWith('/apis') || route.startsWith('/more') || route.startsWith('/delivery')) && !embed.enabled) {
    return (
      <div className="search-shell">
        {isEngineRoute(route) ? (
          <EnginePage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onNavigate={navigate}
            llmReady={llmReady}
          />
        ) : route.startsWith('/judge') ? (
          <JudgePage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onNavigate={navigate}
            llmReady={llmReady}
          />
        ) : route.startsWith('/apis') ? (
          <ApiHubPage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onNavigate={navigate}
            llmReady={llmReady}
          />
        ) : route.startsWith('/engines') ? (
          <EnginesPage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onOpenResult={openSearchResult}
            onNavigate={navigate}
            llmReady={llmReady}
          />
        ) : route.startsWith('/more') ? (
          <MorePage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onNavigate={navigate}
            llmReady={llmReady}
          />
        ) : route.startsWith('/delivery') ? (
          <DeliveryPage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onNavigate={navigate}
            llmReady={llmReady}
          />
        ) : (
          <SearchPage
            roleId={roleId}
            roles={roles}
            onChangeRole={changeRole}
            onOpenResult={openSearchResult}
            onOpenScenario={openScenario}
            onNavigate={navigate}
            onAsk={(q) => { setPendingAsk(q); navigate('/chat'); }}
            llmReady={llmReady}
          />
        )}
        <ToastHost />
        <CommandPalette onNavigate={navigate} />
      </div>
    );
  }

  return (
    <div className={`app-shell ${embed.enabled ? 'embed-mode' : ''}`}>
      {!embed.enabled && <SkipLink />}
      {!embed.enabled && <OfflineBanner />}
      {!embed.enabled && <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo">智</div>
          <div>
            <div className="brand-name">智问 ZhiWen</div>
            <div className="brand-sub">Jev-native Decision OS · 4.0</div>
          </div>
        </div>
        <div className="nav-section">工作区</div>
        <button className={`nav-item ${route.startsWith('/search') ? 'active' : ''}`} onClick={() => navigate('/search')} title="通用搜索" aria-label="通用搜索">
          <Search size={17} /> <span>通用搜索</span>
        </button>
        <button className={`nav-item ${route.startsWith('/chat') ? 'active' : ''}`} onClick={() => navigate('/chat')} title="智能问数" aria-label="智能问数">
          <MessageSquareText size={17} /> <span>智能问数</span>
        </button>
        <button className={`nav-item ${route.startsWith('/judge') ? 'active' : ''}`} onClick={() => navigate('/judge')} title="判断台" aria-label="判断台">
          <Scale size={17} /> <span>判断台</span>
        </button>
        <button className={`nav-item ${route.startsWith('/admin/documents') || route.startsWith('/doc/') ? 'active' : ''}`} onClick={() => navigate('/admin/documents')} title="文档知识库" aria-label="文档知识库">
          <FileText size={17} /> <span>文档知识库</span>
        </button>
        <button className={`nav-item ${route.startsWith('/admin') && !route.startsWith('/admin/documents') ? 'active' : ''}`} onClick={() => navigate('/admin/overview')} title="管理后台" aria-label="管理后台">
          <Settings2 size={17} /> <span>管理后台</span>
        </button>
        <button className={`nav-item ${route.startsWith('/delivery') ? 'active' : ''}`} onClick={() => navigate('/delivery')} title="交付中心" aria-label="交付中心">
          <ClipboardCheck size={17} /> <span>交付中心</span>
        </button>
        <button className={`nav-item ${(route.startsWith('/more') || isEngineRoute(route) || route.startsWith('/engines') || route.startsWith('/apis') || route.startsWith('/scenarios') || route.startsWith('/submodules') || route.startsWith('/dashboard') || route.startsWith('/actions') || route.startsWith('/jimu') || route.startsWith('/arch')) ? 'active' : ''}`} onClick={() => navigate('/more')} title="更多功能" aria-label="更多功能">
          <MoreHorizontal size={17} /> <span>更多功能</span>
        </button>
        <div className="sidebar-spacer" />
        {authUser && (
          <div className="sidebar-card" data-testid="auth-user-card">
            <div className="label">当前登录用户（SSO）</div>
            <div className="value" style={{ display: 'block' }}>
              <div style={{ fontWeight: 700 }}>{authUser.name || authUser.email || authUser.sub}</div>
              <div className="small muted">{authUser.email || authUser.sub}</div>
              <div className="small muted">角色：{authUser.role_id} · 租户：{authUser.tenant_id}</div>
            </div>
            <button className="btn sm ghost" style={{ marginTop: 8 }} onClick={async () => { try { await api.post('/api/auth/logout'); } catch { /* ignore */ } setTenant(''); window.location.reload(); }}>
              <LogOut size={13} /> 退出登录
            </button>
          </div>
        )}
        <div className="sidebar-card">
          <div className="label">引擎状态</div>
          <div className="value">
            <span className={`dot ${llmReady ? 'ok' : 'warn'}`} />
            {llmReady ? `LLM 已就绪 · ${health?.llm?.model}` : '本地确定性引擎（可离线）'}
          </div>
        </div>
        <div className="sidebar-card">
          <div className="label">当前身份（数据权限演示）</div>
          {ssoLocked ? (
            <div className="value">{currentRole?.name || roleId}</div>
          ) : (
            <select className="role-select" value={roleId} onChange={(e) => changeRole(e.target.value)} title="当前数据权限角色" aria-label="当前数据权限角色">
              {roles.map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
          )}
        </div>
        <div className="sidebar-card" style={{ marginBottom: 0 }}>
          <div className="label">数据截至</div>
          <div className="value"><Sparkles size={13} /> {health?.data_as_of || '2026-11-30'}</div>
          <div className="sidebar-version">智问 {health?.version || '4.0.0'}</div>
        </div>
      </aside>}

      <div className="main">
        {embed.enabled && (
          <header className="embed-topbar">
            <div className="embed-brand">
              <div className="brand-logo">智</div>
              <div>
                <div className="brand-name">智问 ZhiWen</div>
                <div className="brand-sub">{activePackName} · 嵌入模式{embedCtx.user ? ` · ${embedCtx.user}` : ''}</div>
              </div>
            </div>
            <div className="topbar-right">
              <select className="role-select" value={roleId} onChange={(e) => changeRole(e.target.value)} aria-label="当前数据权限角色">
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
              <button className="btn sm ghost" onClick={() => window.open(window.location.pathname + '#/chat', '_blank')} title="在新窗口打开完整工作台">
                <Maximize2 size={14} /> 全屏
              </button>
            </div>
          </header>
        )}
        {!embed.enabled && <header className="topbar">
          <h1>{title.t}</h1>
          <span className="crumb">{title.c}</span>
          <div className="topbar-right">
            <button className="command-trigger" onClick={() => window.dispatchEvent(new Event('zw:open-command-palette'))} title="快速导航（Ctrl/Cmd + K）" data-testid="command-trigger">
              <Command size={14} /><span>快速导航</span><kbd>⌘K</kbd>
            </button>
            <span className="pack-label">示例配置包</span>
            <select className="pack-select" value={activePackId} onChange={(e) => switchPack(e.target.value)} title="切换业务配置包（换包即换业务）" aria-label="切换业务配置包">
              {packs.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
              {!packs.length && <option value={activePackId}>{activePackName}</option>}
            </select>
            {ssoLocked ? (
              <span className="topbar-role-static">{currentRole?.name || roleId}</span>
            ) : (
              <select className="role-select topbar-role-select" value={roleId} onChange={(e) => changeRole(e.target.value)} title="当前数据权限角色" aria-label="当前数据权限角色">
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
            )}
            <span className="pill">{currentRole?.name || roleId}</span>
            <span className={`pill ${llmReady ? 'ok' : 'warn'}`}>{llmReady ? 'LLM 已配置' : '离线模式'}</span>
            <button className="btn sm ghost" onClick={() => navigate('/admin/settings')} title="模型设置"><Settings2 size={15} /></button>
          </div>
        </header>}
        <div id="main-content" tabIndex={0} role="main" aria-label="页面主要内容" className={`page ${route.startsWith('/chat') ? 'chat-page' : ''}`}>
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
                hostOrigin={hostOrigin}
                initialQuestion={pendingAsk}
                onConsumed={() => { setPendingAsk(null); localStorage.removeItem('zw_pending_question'); }}
              />
            </div>
          )}
          {route.startsWith('/dashboard') && (
            isTrafficPack
              ? <DashboardPage onAsk={(q) => { setPendingAsk(q); navigate('/chat'); }} />
              : <PackNotice packName={activePackName} onSwitch={() => switchPack(trafficPackId)} />
          )}
          {route.startsWith('/admin') && <AdminPage initialSection={route.split('/')[2]} />}
          {route.startsWith('/actions') && <ActionsPage roleId={roleId} />}
          {route.startsWith('/jimu') && <JimuReportPage />}
          {route.startsWith('/apis') && <ApiHubPage roleId={roleId} roles={roles} onChangeRole={changeRole} onNavigate={navigate} llmReady={llmReady} embedded />}
          {route.startsWith('/arch') && <ArchitecturePage />}
          {route.startsWith('/scenarios') && <ScenarioGalleryPage activePackId={activePackId} onOpen={openScenario} />}
          {route.startsWith('/submodules') && <SubModulesPage onNavigate={navigate} />}
          {docMatch && <DocumentPage key={docMatch[1]} docId={docMatch[1]} onNavigate={navigate} />}
          {subMatch && (
            (subMatch[1] === 'vehicle' || subMatch[1] === 'enterprise')
              ? (isTrafficPack
                  ? <SubModulePage key={`${subMatch[1]}:${subMatch[2]}`} kind={subMatch[1] as 'vehicle' | 'enterprise'} id={subMatch[2]} onNavigate={navigate} onBack={() => navigate('/chat')} />
                  : <PackNotice packName={activePackName} onSwitch={() => switchPack(trafficPackId)} />)
              : <GenericSubModulePage key={`${subMatch[1]}:${subMatch[2]}`} submoduleId={subMatch[1]} entityId={subMatch[2]} onBack={() => navigate('/chat')} />
          )}
          {!isKnownAppRoute(route) && <NotFoundPage onNavigate={navigate} />}
        </div>
      </div>
      {!embed.enabled && <MobileTabbar active={route.startsWith('/search') ? 'search' : route.startsWith('/chat') ? 'chat' : (route.startsWith('/admin/documents') || route.startsWith('/doc/')) ? 'documents' : route.startsWith('/delivery') ? 'delivery' : 'more'} onNavigate={navigate} />}
      <ToastHost />
      <CommandPalette onNavigate={navigate} />
    </div>
  );
}

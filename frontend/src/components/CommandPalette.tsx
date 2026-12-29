import { useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent } from 'react';
import {
  Activity, ArrowRight, BarChart3, Boxes, ClipboardCheck, Compass, Cpu, FileBarChart,
  FileQuestion, FileText, GitBranch, Layers, LayoutDashboard, ListChecks, MessageSquareText,
  MoreHorizontal, Plug, Scale, Search, Settings2, ShieldAlert, ShieldCheck, Wrench,
} from 'lucide-react';

type Item = {
  group: string;
  label: string;
  desc: string;
  path: string;
  icon: typeof Search;
  keywords?: string;
};

const ITEMS: Item[] = [
  { group: '工作区', label: '通用搜索', desc: '问：多引擎融合搜索、结果直达对应系统', path: '/search', icon: Search, keywords: 'search 搜索 首页 问' },
  { group: '工作区', label: '判断台', desc: '判：结构化判断，State + Questions → Noul/Score/Choice', path: '/judge', icon: Scale, keywords: 'judge 判断 判断台 结构化 判' },
  { group: '工作区', label: '决策引擎', desc: '办：企业级决策引擎在线调试台', path: '/engine', icon: Cpu, keywords: 'engine decide 决策 调试 办' },
  { group: '工作区', label: '智能问数', desc: '对话式指标、实体、接口与知识问答', path: '/chat', icon: MessageSquareText, keywords: 'chat 问数 对话' },
  { group: '工作区', label: '文档知识库', desc: '上传文档、全文检索、原文高亮', path: '/admin/documents', icon: FileText, keywords: 'document 文档 知识库' },
  { group: '工作区', label: '交付中心', desc: '五步法、验收清单、一键交付包', path: '/delivery', icon: ClipboardCheck, keywords: 'delivery 交付 验收' },
  { group: '工作区', label: '更多功能', desc: '企业级能力地图：配置、集成与交付', path: '/more', icon: MoreHorizontal, keywords: 'more 更多 功能' },
  { group: '平台与集成', label: '检索引擎', desc: '9 个可插拔检索引擎与融合排序', path: '/engines', icon: Layers, keywords: 'engines 引擎 架构' },
  { group: '平台与集成', label: 'API 接入', desc: '在线搜索、大模型 API、业务系统 API', path: '/apis', icon: Plug, keywords: 'api 接入 大模型 在线搜索' },
  { group: '平台与集成', label: '方案架构', desc: '总体设计与核心链路', path: '/arch', icon: Boxes, keywords: 'arch 架构 方案' },
  { group: '平台与集成', label: '场景中心', desc: '13 个业务场景与闭卷基准', path: '/scenarios', icon: Compass, keywords: 'scenario 场景' },
  { group: '平台与集成', label: '子模块中心', desc: '业务子模块与实体入口', path: '/submodules', icon: LayoutDashboard, keywords: 'submodule 子模块' },
  { group: '平台与集成', label: '监管大屏', desc: '演示宿主运行态势', path: '/dashboard', icon: BarChart3, keywords: 'dashboard 大屏 监管' },
  { group: '平台与集成', label: 'JimuReport 集成', desc: '报表服务并排嵌入，不修改源码', path: '/jimu', icon: FileBarChart, keywords: 'jimu 报表' },
  { group: '平台与集成', label: '写操作网关', desc: '申请、审批、执行、回滚、审计', path: '/actions', icon: ShieldAlert, keywords: 'action 写操作 审批' },
  { group: '管理后台', label: '运营概览', desc: '后台运营指标与待办', path: '/admin/overview', icon: Activity, keywords: 'admin overview 运营' },
  { group: '管理后台', label: '搜索运营', desc: '零结果词、同义词、自定义收录', path: '/admin/searchops', icon: Search, keywords: 'admin searchops 搜索运营' },
  { group: '管理后台', label: '效果评测', desc: '闭卷基准与评测结果', path: '/admin/eval', icon: ListChecks, keywords: 'admin eval 评测' },
  { group: '管理后台', label: '审计与缺口', desc: '访问审计与能力缺口', path: '/admin/logs', icon: ShieldCheck, keywords: 'admin logs 审计' },
  { group: '管理后台', label: '模型设置', desc: 'LLM 与离线模式配置', path: '/admin/settings', icon: Settings2, keywords: 'admin settings 模型' },
  { group: '管理后台', label: '路由配置', desc: '路由与决策引擎配置', path: '/admin/routing', icon: GitBranch, keywords: 'admin routing 路由' },
  { group: '管理后台', label: '业务配置包', desc: '导入、导出与切换业务包', path: '/admin/packs', icon: Boxes, keywords: 'admin packs 配置包' },
  { group: '管理后台', label: '数据接入', desc: '数据源接入与自动建模', path: '/admin/ingest', icon: Layers, keywords: 'admin ingest 数据接入' },
  { group: '管理后台', label: '插件与子模块', desc: '目录插件与子模块管理', path: '/admin/plugins', icon: Wrench, keywords: 'admin plugins 插件' },
  { group: '管理后台', label: '知识问答', desc: 'FAQ 与知识条目维护', path: '/admin/faqs', icon: FileQuestion, keywords: 'admin faqs 知识问答' },
];

export default function CommandPalette({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen((v) => !v);
      } else if (e.key === 'Escape') {
        setOpen(false);
      }
    };
    const onOpen = () => setOpen(true);
    window.addEventListener('keydown', onKey);
    window.addEventListener('zw:open-command-palette', onOpen as EventListener);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('zw:open-command-palette', onOpen as EventListener);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setActive(0);
    const t = window.setTimeout(() => inputRef.current?.focus(), 20);
    return () => window.clearTimeout(t);
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return ITEMS;
    return ITEMS.filter((it) => `${it.label} ${it.desc} ${it.path} ${it.keywords || ''}`.toLowerCase().includes(q));
  }, [query]);

  useEffect(() => { setActive(0); }, [query]);

  const choose = (item: Item) => {
    setOpen(false);
    onNavigate(item.path);
  };

  const onInputKeyDown = (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, Math.max(filtered.length - 1, 0)));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const it = filtered[active];
      if (it) choose(it);
    }
  };

  if (!open) return null;

  const groups: [string, Item[]][] = [];
  for (const it of filtered) {
    const last = groups[groups.length - 1];
    if (last && last[0] === it.group) last[1].push(it);
    else groups.push([it.group, [it]]);
  }

  return (
    <div className="cmdk-mask" onMouseDown={(e) => { if (e.target === e.currentTarget) setOpen(false); }}>
      <div className="cmdk" role="dialog" aria-modal="true" aria-label="快速导航" data-testid="command-palette">
        <div className="cmdk-head">
          <Search size={17} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onInputKeyDown}
            placeholder="搜索页面、功能或接口…"
            aria-label="搜索页面、功能或接口"
            data-testid="command-input"
          />
          <span className="cmdk-esc">ESC</span>
        </div>
        <div className="cmdk-list">
          {filtered.length === 0 ? (
            <div className="cmdk-empty">没有匹配的页面或功能</div>
          ) : groups.map(([group, items]) => (
            <div key={group}>
              <div className="cmdk-group">{group}</div>
              {items.map((it) => {
                const idx = filtered.indexOf(it);
                const Icon = it.icon;
                return (
                  <button
                    key={`${it.group}-${it.label}`}
                    className={`cmdk-item ${idx === active ? 'active' : ''}`}
                    onMouseEnter={() => setActive(idx)}
                    onClick={() => choose(it)}
                  >
                    <span className="cmdk-item-icon"><Icon size={16} /></span>
                    <span className="cmdk-item-body"><strong>{it.label}</strong><span>{it.desc}</span></span>
                    <ArrowRight size={14} />
                  </button>
                );
              })}
            </div>
          ))}
        </div>
        <div className="cmdk-foot">
          <span><kbd>↑</kbd> <kbd>↓</kbd> 选择</span>
          <span><kbd>Enter</kbd> 打开</span>
          <span><kbd>Esc</kbd> 关闭</span>
          <span style={{ marginLeft: 'auto' }}>智问 3.0 · 问 → 判 → 办</span>
        </div>
      </div>
    </div>
  );
}

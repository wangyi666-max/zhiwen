import { useEffect, useState } from 'react';
import { Activity, BookOpen, Boxes, Cpu, Database, FileQuestion, GitBranch, History, Layers, ListChecks, Package, Puzzle, Ruler, ShieldCheck, Table2, Tags, Wrench } from 'lucide-react';
import { api } from '../api';
import Overview from '../admin/Overview';
import Packs from '../admin/Packs';
import Schema from '../admin/Schema';
import { Apis, Dimensions, Examples, Faqs, Metrics, Roles, Routing, Terms } from '../admin/ConfigSections';
import { Eval, Logs, Settings } from '../admin/OpsSections';
import Plugins from '../admin/Plugins';
import Ingest from '../admin/Ingest';

const NAV = [
  { group: '运营', items: [
    { key: 'overview', label: '运营概览', icon: Activity },
    { key: 'eval', label: '效果评测', icon: ListChecks },
    { key: 'logs', label: '审计与缺口', icon: History },
  ]},
  { group: '业务配置', items: [
    { key: 'packs', label: '业务配置包', icon: Package },
    { key: 'ingest', label: '数据接入', icon: Database },
    { key: 'plugins', label: '插件与子模块', icon: Puzzle },
    { key: 'schema', label: '数据字典', icon: Table2 },
    { key: 'metrics', label: '指标管理', icon: Ruler },
    { key: 'dimensions', label: '维度管理', icon: Layers },
    { key: 'terms', label: '术语与规则', icon: Tags },
    { key: 'examples', label: '示例问答', icon: BookOpen },
    { key: 'apis', label: 'API 工具', icon: Wrench },
    { key: 'faqs', label: '知识问答', icon: FileQuestion },
    { key: 'routing', label: '路由配置', icon: GitBranch },
    { key: 'roles', label: '角色权限', icon: ShieldCheck },
  ]},
  { group: '系统', items: [
    { key: 'settings', label: '模型设置', icon: Cpu },
  ]},
];

export default function AdminPage({ initialSection }: { initialSection?: string }) {
  const [section, setSection] = useState(initialSection || 'overview');
  const [packId, setPackId] = useState<string>('');

  useEffect(() => {
    if (initialSection) setSection(initialSection);
  }, [initialSection]);

  useEffect(() => {
    api.get<any[]>('/api/packs').then((packs) => {
      const active = packs.find((p) => p.is_active);
      if (active) setPackId(active.id);
    }).catch(() => {});
  }, [section === 'packs']);

  const render = () => {
    if (!packId && !['overview', 'eval', 'logs', 'packs', 'settings', 'plugins', 'ingest'].includes(section)) return <div className="card card-pad">加载配置包…</div>;
    switch (section) {
      case 'overview': return <Overview onJump={setSection} />;
      case 'packs': return <Packs />;
      case 'ingest': return <Ingest onJump={setSection} />;
      case 'plugins': return <Plugins />;
      case 'schema': return <Schema packId={packId} />;
      case 'metrics': return <Metrics packId={packId} />;
      case 'dimensions': return <Dimensions packId={packId} />;
      case 'terms': return <Terms packId={packId} />;
      case 'examples': return <Examples packId={packId} />;
      case 'apis': return <Apis packId={packId} />;
      case 'faqs': return <Faqs packId={packId} />;
      case 'routing': return <Routing packId={packId} />;
      case 'roles': return <Roles packId={packId} />;
      case 'eval': return <Eval />;
      case 'logs': return <Logs />;
      case 'settings': return <Settings />;
      default: return null;
    }
  };

  return (
    <div className="admin-layout">
      <aside className="subnav">
        {NAV.map((g) => (
          <div key={g.group}>
            <div className="subnav-group">{g.group}</div>
            {g.items.map((it) => {
              const Icon = it.icon;
              return (
                <button key={it.key} className={`subnav-item ${section === it.key ? 'active' : ''}`} onClick={() => setSection(it.key)}>
                  <Icon size={15} /> {it.label}
                </button>
              );
            })}
          </div>
        ))}
      </aside>
      <div className="admin-content">{render()}</div>
    </div>
  );
}

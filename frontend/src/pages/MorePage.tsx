import {
  Activity, ArrowRight, BarChart3, BookOpen, Boxes, ClipboardCheck, Compass, Cpu, Database, Download,
  FileBarChart, FileQuestion, FileText, History, Layers, LayoutDashboard, ListChecks, Package, Plug,
  Puzzle, Rocket, Search, Settings2, ShieldAlert, Smartphone, Table2, Tags, Wrench,
} from 'lucide-react';
import type { Role } from '../types';
import SearchTopbar from '../components/SearchTopbar';
import MobileTabbar from '../components/MobileTabbar';
import { useInstallPrompt } from '../pwa';
import { toast } from '../components/ui';

const GROUPS = [
  {
    title: '搜索与知识',
    items: [
      { label: '通用搜索', desc: '一个搜索框，搜指标、档案、文档、接口与网页', path: '/search', icon: Search },
      { label: '智能问数', desc: '直接问指标，看图表、结论与溯源', path: '/chat', icon: BookOpen },
      { label: '文档知识库', desc: '上传制度、口径、手册，全文检索并高亮原文', path: '/admin/documents', icon: FileText },
      { label: '检索引擎', desc: '9 个可插拔引擎如何并行召回与融合排序', path: '/engines', icon: Layers },
      { label: '场景中心', desc: '13 个业务场景，一键切换并带入示例问题', path: '/scenarios', icon: Compass },
      { label: '子模块中心', desc: '当前业务包的全部实体档案与子模块入口', path: '/submodules', icon: Layers },
    ],
  },
  {
    title: '管理与运营',
    items: [
      { label: '管理后台', desc: '配置包、指标、维度、术语、示例、API、FAQ、角色', path: '/admin', icon: Boxes },
      { label: '搜索运营', desc: '搜索分析、零结果词、同义词、自定义收录、置顶', path: '/admin/searchops', icon: Search },
      { label: '效果评测', desc: '13 个场景 160 题闭卷基准与搜索边界基准', path: '/admin/eval', icon: ListChecks },
      { label: '审计与缺口', desc: '问数审计、反馈纠正与能力缺口闭环', path: '/admin/logs', icon: History },
      { label: '业务配置包', desc: '导入导出、校验、快照与回滚', path: '/admin/packs', icon: Package },
      { label: '数据接入', desc: '上传 CSV/JSON 自动建模并生成配置包', path: '/admin/ingest', icon: Database },
      { label: '插件与子模块', desc: '安装、启停、卸载声明式插件', path: '/admin/plugins', icon: Puzzle },
      { label: '模型设置', desc: '配置 OpenAI 兼容模型与运行模式', path: '/admin/settings', icon: Cpu },
    ],
  },
  {
    title: '集成与交付',
    items: [
      { label: '决策引擎', desc: '只交付引擎：/api/engine/decide 与独立调试台', path: '/engine', icon: Cpu },
      { label: '交付中心', desc: '项目式开发五步法、验收清单与一键交付包', path: '/delivery', icon: ClipboardCheck },
      { label: 'API 接入', desc: '在线搜索、大模型 API、业务系统 API 连接器', path: '/apis', icon: Plug },
      { label: '写操作网关', desc: '申请、审批、执行、回滚与审计', path: '/actions', icon: ShieldAlert },
      { label: '报表并排', desc: 'JimuReport 并排集成，不修改源码', path: '/jimu', icon: FileBarChart },
      { label: '方案架构', desc: '总体设计、能力地图与多系统接入', path: '/arch', icon: BarChart3 },
      { label: '示例宿主大屏', desc: '陕西省两客一危一重监管大屏示例', path: '/dashboard', icon: LayoutDashboard },
    ],
  },
];

export default function MorePage({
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
  const { canInstall, installed, promptInstall } = useInstallPrompt();
  const install = async () => {
    if (canInstall) {
      const accepted = await promptInstall();
      if (accepted) toast('已开始安装智问到手机/电脑');
      return;
    }
    if (installed) {
      toast('智问已安装到当前设备');
      return;
    }
    toast('在浏览器菜单选择「安装应用 / 添加到主屏幕」即可安装到手机或电脑');
  };

  return (
    <div className="search-page more-page" data-testid="more-page">
      <SearchTopbar
        active="more"
        roleId={roleId}
        roles={roles}
        onChangeRole={onChangeRole}
        onNavigate={onNavigate}
        llmReady={llmReady}
      />
      <main id="main-content" tabIndex={-1} className="search-main more-main">
        <section className="more-hero">
          <div className="eng-hero-kicker"><Rocket size={14} /> 更多功能</div>
          <h1>常用功能放前面，高级能力放这里</h1>
          <p>首页只保留搜索框、语音和常用入口；需要配置、运营、集成或交付时，再从下面进入。手机端同样可以从底部「更多」打开。</p>
        </section>

        <section className="more-install-card">
          <div className="more-install-icon"><Smartphone size={22} /></div>
          <div className="grow">
            <strong>安装到手机 / 电脑</strong>
            <p>像 App 一样从桌面或主屏幕打开智问；支持离线壳与全屏体验。语音搜索使用浏览器原生识别，不会把音频上传到智问服务器。</p>
          </div>
          <button className="btn primary" onClick={install} data-testid="more-install-btn">
            {canInstall ? <Download size={15} /> : <Smartphone size={15} />}
            {installed ? '已安装' : canInstall ? '立即安装' : '安装说明'}
          </button>
        </section>

        <section className="more-onboarding">
          <div className="more-onboarding-title">30 秒上手</div>
          <div className="more-onboarding-steps">
            <div><span>1</span><b>输入或说话</b><p>在搜索框输入问题，或点右侧麦克风直接说。</p></div>
            <div><span>2</span><b>看结果</b><p>指标、档案、文档、接口、网页结果统一排序。</p></div>
            <div><span>3</span><b>点直达</b><p>点结果直接去问数、档案、原文或外部系统。</p></div>
          </div>
        </section>

        {GROUPS.map((group) => (
          <section className="more-section" key={group.title}>
            <div className="search-section-head">
              <h2>{group.title}</h2>
              <span>{group.items.length} 个入口</span>
            </div>
            <div className="more-grid">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <button className="more-card" key={item.path} onClick={() => onNavigate(item.path)}>
                    <span className="more-card-icon"><Icon size={18} /></span>
                    <span className="more-card-body">
                      <strong>{item.label}</strong>
                      <span>{item.desc}</span>
                    </span>
                    <ArrowRight size={15} />
                  </button>
                );
              })}
            </div>
          </section>
        ))}

        <section className="more-section">
          <div className="search-section-head">
            <h2>帮助与说明</h2>
            <span>遇到问题先看这里</span>
          </div>
          <div className="more-help-grid">
            <div className="more-help-card"><Wrench size={17} /><div><strong>搜不到？</strong><p>试试更短的关键词，或到「搜索运营」补充文档、同义词与自定义收录。</p></div></div>
            <div className="more-help-card"><FileQuestion size={17} /><div><strong>问数不准？</strong><p>在结果卡点「不准确」或「纠正 SQL」，纠正后的口径会回流为已验证示例。</p></div></div>
            <div className="more-help-card"><Settings2 size={17} /><div><strong>只要决策引擎？</strong><p>业务系统调用 <code>/api/engine/decide</code> 拿结果与链接；不需要业务后台或大屏。</p></div></div>
            <div className="more-help-card"><Activity size={17} /><div><strong>要汇报交付？</strong><p>去「交付中心」下载项目计划、验收清单、演示脚本与上线检查。</p></div></div>
          </div>
        </section>
      </main>
      <MobileTabbar active="more" onNavigate={onNavigate} />
    </div>
  );
}

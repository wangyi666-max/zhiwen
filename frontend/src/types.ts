export type Role = {
  id: string;
  name: string;
  description: string;
  row_rules: any[];
  col_rules: any[];
};

export type Candidate = {
  path: string;
  score: number;
  reason: string;
  api_name?: string;
  faq_question?: string;
  example_question?: string;
  plan?: any;
};

export type Block = {
  kind: string;
  title: string;
  result_type: string;
  insight: string;
  columns: string[];
  rows: any[][];
  row_count: number;
  chart: { type?: string; x?: string; y?: string[]; horizontal?: boolean };
  sql: string;
  explanation: string;
  followups?: string[];
  status?: string;
  engine?: string;
  confidence?: number;
  elapsed_ms?: number;
  score?: number;
  trace?: Trace;
  context?: Record<string, any>;
};

export type Trace = {
  decision?: string;
  chosen?: string;
  candidates?: Candidate[];
  thresholds?: { route: number; clarify: number };
  rules_hit?: { id: string; name: string; target: string; hits: string[] }[];
  plan?: any;
  entities?: Record<string, any>;
  llm_available?: boolean;
  engine_mode?: string;
  role?: { id: string; name: string };
  options?: { label: string; force: string; score: number }[];
  api?: { name: string; params: any; deep_link: string; data: any; fields: any[] };
  faq?: { question: string; answer: string };
  masked_columns?: string[];
  comparison?: { prev_value: number; prev_label: string; change_pct: number };
  repair_note?: string;
  llm_fallback?: string;
  elapsed_ms?: number;
  blocks?: Block[];
  context?: Record<string, any>;
  capabilities?: {
    pack: string;
    metrics: number;
    dimensions: number;
    entities: string[];
    knowledge: number;
    documents?: number;
    document_chunks?: number;
    apis: number;
    modules: string[];
    examples: string[];
  };
  analysis?: { metric: string; cur_total: number; prev_total: number; change_pct: number | null; cur_label: string; prev_label: string };
  search?: { query: string; total: number };
  entity?: { name: string; id: string; label: string; subtitle: string; fields: { label: string; value: any }[]; route: string; description: string };
  knowledge?: { title: string; content: string; snippet: string; source: string };
  module?: { name: string; route: string; description: string };
  pack?: { id: string; name: string; description: string; question: string; hits: { kind: string; title: string; snippet: string; score: number }[] };
};

export type Message = {
  id: string;
  session_id: string;
  seq: number;
  question: string;
  path: string;
  sql: string;
  explanation: string;
  columns: string[];
  rows: any[][];
  row_count: number;
  elapsed_ms: number;
  chart: { type?: string; x?: string; y?: string[]; horizontal?: boolean };
  insight: string;
  followups: string[];
  engine: string;
  confidence: number;
  trace: Trace;
  result_type: string;
  status: string;
  error: string;
  created_at: string;
  role_id?: string;
  session_title?: string;
};

export type Session = {
  id: string;
  title: string;
  pack_id: string;
  role_id: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
};

export type PackMeta = {
  id: string;
  name: string;
  version: string;
  description: string;
  datasource_id: string;
  is_builtin: boolean;
  is_active: boolean;
  metric_count: number;
  dimension_count: number;
  api_count: number;
  example_count: number;
  term_count: number;
  created_at: string;
  updated_at: string;
};

export type Metric = {
  id?: number;
  name: string;
  aliases: string[];
  description: string;
  expression: string;
  base_table: string;
  format: string;
  unit: string;
  sort_no: number;
};

export type Dimension = {
  id?: number;
  name: string;
  aliases: string[];
  column_ref: string;
  kind: string;
  values: string[];
  value_aliases: Record<string, string>;
  description: string;
  sort_no: number;
};

export type Term = {
  id?: number;
  name: string;
  aliases: string[];
  description: string;
  apply_kind: string;
  apply_value: string;
  sort_no: number;
};

export type Example = {
  id?: number;
  question: string;
  sql: string;
  path: string;
  verified: boolean;
  source?: string;
  created_at?: string;
};

export type ApiTool = {
  id?: number;
  name: string;
  aliases: string[];
  description: string;
  method: string;
  url: string;
  params: any[];
  response_fields: any[];
  deep_link_template: string;
  enabled: boolean;
  sort_no: number;
};

export type Faq = {
  id?: number;
  question: string;
  answer: string;
  aliases: string[];
  sort_no: number;
};

export type SubmoduleMeta = {
  id: string;
  name: string;
  type: string;
  entity_type?: string;
  route?: string;
  url_template?: string;
  description?: string;
  icon?: string;
  pack_id?: string;
};

export type PluginMeta = {
  id: string;
  name: string;
  version: string;
  description: string;
  kind: string;
  source: string;
  path?: string;
  pack_id: string;
  enabled: boolean;
  installed_at?: string;
  updated_at?: string;
  pack?: any;
  pack_exists?: boolean;
  submodules?: SubmoduleMeta[];
  manifest?: any;
};

export type ScenarioItem = {
  id: string;
  pack_id: string;
  plugin_id: string;
  name: string;
  description: string;
  source: string;
  category: string;
  tags: string[];
  highlights: string[];
  metrics: number;
  dimensions: number;
  terms: number;
  examples: number;
  apis: number;
  faqs: number;
  roles: number;
  submodules: SubmoduleMeta[];
  benchmark_total: number;
  last_eval: { total: number; passed: number; accuracy: number; routing_accuracy: number; created_at?: string } | null;
  home_title: string;
  home_examples: { q: string; tag?: string }[];
};


export type CatalogResult = {
  id: string;
  kind: string;
  kind_label: string;
  title: string;
  snippet: string;
  pack_id: string;
  scenario: string;
  category: string;
  tags: string[];
  link: string;
  link_type: 'internal' | 'external' | string;
  action: 'ask' | 'open' | 'scenario' | 'navigate' | 'external' | string;
  question: string;
  meta?: Record<string, any>;
  score?: number;
  pinned?: boolean;
  matched_engines?: string[];
  engine_scores?: Record<string, number>;
};

export type CatalogOverview = {
  stats: {
    total_entries: number;
    by_kind: Record<string, number>;
    scenarios: number;
    metrics: number;
    entities: number;
    knowledge: number;
    documents?: number;
    document_chunks?: number;
    apis: number;
    submodules: number;
    external: number;
    build_ms: number;
    last_indexed: string;
  };
  kinds: { id: string; label: string; count: number }[];
  hot_queries: string[];
  scenarios: {
    id: string;
    name: string;
    category: string;
    description: string;
    source: string;
    metrics: number;
    dimensions: number;
    benchmark_total: number;
    home_examples: { q: string; tag?: string }[];
    submodules: any[];
  }[];
  external_sources: CatalogResult[];
};


export type SearchEngine = {
  id: string;
  name: string;
  description: string;
  weight: number;
  kinds: string[];
  entries: number;
  status: string;
  providers?: string[];
};


export type OnlineProvider = {
  id: string;
  name: string;
  kind: string;
  description: string;
  docs_url: string;
  requires_key: boolean;
  configurable_base: boolean;
  base_url: string;
  api_key_set: boolean;
  api_key_masked: string;
  enabled: boolean;
  configured: boolean;
  status: string;
  env_key: boolean;
};

export type BusinessConnection = {
  id: string;
  name: string;
  base_url: string;
  path: string;
  method: string;
  auth_type: string;
  auth_header: string;
  api_key_set: boolean;
  api_key_masked: string;
  description: string;
  tags: string[];
  enabled: boolean;
  link: string;
};

export type ConnectionsOverview = {
  online: {
    enabled: boolean;
    providers: OnlineProvider[];
    llm_available: boolean;
    llm_model: string;
    llm_base_url: string;
  };
  business: { total: number; enabled: number; connections: BusinessConnection[] };
  llm: {
    base_url: string;
    model: string;
    mode: string;
    available: boolean;
    api_key_masked: string;
    api_key_set: boolean;
    env_api_key: boolean;
  };
  endpoints: Record<string, string>;
};

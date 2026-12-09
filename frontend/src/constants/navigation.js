import {
  Activity,
  BrainCircuit,
  FileSearch,
  FlaskConical,
  Gauge,
  Layers3,
  LineChart,
  ListTree,
  MessageSquareText,
  Wrench,
} from 'lucide-react';

export const NAV = [
  {
    label: 'Workspace',
    items: [
      { id: 'overview', label: 'Overview', icon: Gauge },
      { id: 'prompts', label: 'Prompts', icon: MessageSquareText },
      { id: 'runs', label: 'Runs', icon: Activity },
      { id: 'analysis', label: 'Analysis', icon: BrainCircuit },
    ],
  },
  {
    label: 'Insights',
    items: [
      { id: 'sources', label: 'Sources', icon: FileSearch },
      { id: 'competitors', label: 'Competitors', icon: Layers3 },
      { id: 'intent', label: 'Prompt intent', icon: ListTree },
      { id: 'model-lab', label: 'Model lab', icon: FlaskConical },
    ],
  },
  {
    label: 'Admin',
    adminOnly: true,
    items: [
      { id: 'diagnostics', label: 'Admin', icon: Wrench },
      { id: 'observability', label: 'Observability', icon: LineChart },
    ],
  },
];

const EXTRA_PAGES = { settings: 'Project settings', profile: 'Profile', notifications: 'Notifications' };

export const PAGE_LABELS = {
  ...Object.fromEntries(NAV.flatMap((g) => g.items).map((i) => [i.id, i.label])),
  ...EXTRA_PAGES,
};

export const PAGE_IDS = Object.keys(PAGE_LABELS);

export function pageFromPath(pathname) {
  const slug = pathname.replace(/^\/+|\/+$/g, '');
  if (!slug || slug === 'dashboard') return 'overview';
  return PAGE_IDS.includes(slug) ? slug : 'overview';
}

export const pathForPage = (id) => (id === 'overview' ? '/dashboard' : `/${id}`);

export const AUTH_PATHS = { landing: '/', login: '/login', register: '/register', forgot: '/forgot-password', reset: '/reset-password' };

export function authViewFromPath(pathname) {
  return Object.entries(AUTH_PATHS).find(([, p]) => p === pathname)?.[0] || 'landing';
}

import {
  Activity,
  BrainCircuit,
  FileSearch,
  Gauge,
  Layers3,
  MessageSquareText,
  Wrench,
} from 'lucide-react';

export const NAV = [
  {
    label: 'WORKSPACE',
    items: [
      { id: 'overview', label: 'Overview', icon: Gauge },
      { id: 'prompts', label: 'Prompt library', icon: MessageSquareText },
      { id: 'runs', label: 'Tracking', icon: Activity },
      { id: 'analysis', label: 'Run analysis', icon: BrainCircuit },
    ],
  },
  {
    label: 'INTELLIGENCE',
    items: [
      { id: 'sources', label: 'Sources & citations', icon: FileSearch },
      { id: 'competitors', label: 'Competitors', icon: Layers3 },
      { id: 'diagnostics', label: 'Diagnostics', icon: Wrench },
    ],
  },
];

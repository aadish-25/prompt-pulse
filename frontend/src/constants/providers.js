// AI engines offered in the UI. `keyProvider` is the BYOK key a run bills to.
// An engine is usable when the server lists its model in /models (server-funded) or
// when the user has entered their own key for `keyProvider` in My Profile.
export const PROVIDER_PRESETS = [
  { id: 'openai', name: 'ChatGPT', model: 'OR: openai/gpt-4o-mini', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'O', icon: 'openai' },
  { id: 'gemini', name: 'Gemini', model: 'OR: google/gemini-2.5-flash', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'G', icon: 'googlegemini' },
  { id: 'claude', name: 'Claude', model: 'OR: anthropic/claude-3.5-sonnet', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'C', icon: 'claude' },
  { id: 'perplexity', name: 'Perplexity', model: 'OR: perplexity/sonar-pro', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'P', icon: 'perplexity' },
  { id: 'llama', name: 'Llama 3.3', model: 'GROQ: llama-3.3-70b-versatile', route: 'Groq', keyProvider: 'groq', mark: 'L', icon: 'meta' },
  { id: 'deepseek', name: 'DeepSeek', model: 'DS: deepseek-chat', route: 'DeepSeek', keyProvider: 'deepseek', mark: 'D', icon: 'deepseek' },
];

export const DEFAULT_ENGINE = PROVIDER_PRESETS[0].model;

export function engineAvailability(preset, supportedModels = [], byokKeys = {}) {
  if (byokKeys[preset.keyProvider]) return { available: true, reason: 'Your key' };
  if (supportedModels.includes(preset.model)) return { available: true, reason: preset.route };
  return { available: false, reason: `Needs your ${preset.route} key` };
}

const stripPrefix = (model) => String(model || '').replace(/^(OR|GROQ|DS|AR):\s*/, '');

/** Human name for a model ID: the preset's name if known, else the ID without its vendor path. */
export const shortModel = (model = '') => {
  const id = stripPrefix(model);
  if (!id) return '';
  const preset = PROVIDER_PRESETS.find((p) => stripPrefix(p.model) === id);
  return preset ? preset.name : id.split('/').pop();
};

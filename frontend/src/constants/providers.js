// AI engines offered in the UI. `keyProvider` is the BYOK key a run bills to.
// See engineAvailability() for when each one can be picked.
export const PROVIDER_PRESETS = [
  { id: 'openai', name: 'ChatGPT', model: 'OR: openai/gpt-4o-mini', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'O', icon: null } /* simpleicons no longer serves the OpenAI logo */,
  { id: 'gemini', name: 'Gemini', model: 'GM: gemini-2.5-flash', route: 'Google', keyProvider: 'gemini', mark: 'G', icon: 'googlegemini' },
  { id: 'claude', name: 'Claude', model: 'OR: anthropic/claude-3.5-sonnet', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'C', icon: 'claude' },
  { id: 'perplexity', name: 'Perplexity', model: 'OR: perplexity/sonar-pro', route: 'OpenRouter', keyProvider: 'openrouter', mark: 'P', icon: 'perplexity' },
  { id: 'llama', name: 'Llama 3.3', model: 'GROQ: llama-3.3-70b-versatile', route: 'Groq', keyProvider: 'groq', mark: 'L', icon: 'meta' },
  { id: 'deepseek', name: 'DeepSeek', model: 'DS: deepseek-chat', route: 'DeepSeek', keyProvider: 'deepseek', mark: 'D', icon: 'deepseek' },
];

export const DEFAULT_ENGINE = PROVIDER_PRESETS[0].model;

const AI_PROVIDERS = ['openrouter', 'groq', 'gemini', 'deepseek'];

/**
 * True when the user has their own web-search key and at least one AI key. Runs then
 * use only their keys, with no trial limits, on the engines those keys cover.
 */
export const usesOwnKeys = (byokKeys = {}) => Boolean(byokKeys.tavily) && AI_PROVIDERS.some((p) => byokKeys[p]);

/**
 * Whether an engine can be picked, and the short label shown under it.
 * - With the user's own key for its provider it's always available.
 * - With their own AI + Tavily keys, only the engines those keys cover.
 * - Otherwise (free trial) the trial's cheap models, plus engines they have a key for.
 * - The unlimited administrator can use whatever the server supports.
 */
export function engineAvailability(preset, supportedModels = [], byokKeys = {}, trial = null) {
  if (byokKeys[preset.keyProvider]) return { available: true, reason: 'Your key' };
  const locked = { available: false, locked: true, reason: `Needs your ${preset.route} key` };
  if (trial?.is_unlimited) return supportedModels.includes(preset.model) ? { available: true, reason: preset.route } : locked;
  // With your own keys you pick from your own engines; trial engines aren't mixed in.
  if (usesOwnKeys(byokKeys)) return locked;
  if (trial) {
    return (trial.trial_models || []).includes(preset.model) ? { available: true, freeTrial: true, reason: 'Free trial' } : locked;
  }
  if (supportedModels.includes(preset.model)) return { available: true, reason: preset.route };
  return locked;
}

const presetFor = (model) => PROVIDER_PRESETS.find((p) => p.model === model);

/** Provider key name a model bills to ('openrouter', 'groq', ...), from its prefix. */
export function providerForModel(model = '') {
  const preset = presetFor(model);
  if (preset) return preset.keyProvider;
  const prefix = String(model).split(':')[0].trim().toUpperCase();
  return { GROQ: 'groq', DS: 'deepseek', AR: 'agentrouter', GM: 'gemini' }[prefix] || 'openrouter';
}

/** True when the user's own keys pay for every engine and for web search, so no trial limits apply. */
export const ownKeysCoverRun = (models = [], byokKeys = {}) =>
  models.length > 0 && Boolean(byokKeys.tavily) && models.every((m) => byokKeys[providerForModel(m)]);

/** First of `models` the user can run now (own key, or included in the trial); else the trial's first model. */
export function pickUsableModel(models = [], trial = null, byokKeys = {}) {
  const usable = (m) =>
    byokKeys[providerForModel(m)] || !trial || trial.is_unlimited || (!usesOwnKeys(byokKeys) && (trial.trial_models || []).includes(m));
  return models.find(usable) || (trial && !trial.is_unlimited ? trial.trial_models?.[0] : models[0]);
}

const stripPrefix = (model) => String(model || '').replace(/^(OR|GROQ|DS|AR|GM):\s*/, '');

/** Human name for a model ID: the preset's name if known, else the ID without its vendor path. */
export const shortModel = (model = '') => {
  const id = stripPrefix(model);
  if (!id) return '';
  const preset = PROVIDER_PRESETS.find((p) => stripPrefix(p.model) === id);
  return preset ? preset.name : id.split('/').pop();
};

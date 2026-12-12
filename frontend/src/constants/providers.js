// AI engines offered in the UI. `keyProvider` is the BYOK key a run bills to.
// See engineAvailability() for when each one can be picked.
// The name is what people see; the model is what answers. Most engines run on free
// OpenRouter models (":free"); Gemini uses Google's free API.
// Keep in step with ENGINES and RETIRED_MODELS in backend/app/config.py.
const CHATGPT = 'GROQ: openai/gpt-oss-120b';
const PERPLEXITY = 'GM: gemini-flash-lite-latest';
const GEMINI = 'GM: gemini-3-flash-preview';
const CLAUDE = 'OR: meta/muse-ember-1.1:free';
const AI_MODE = 'GM: gemini-3.5-flash-lite';
const DEEPSEEK = 'OR: liquid/lfm-3-1.7b:free';

export const PROVIDER_PRESETS = [
  { id: 'openai', name: 'ChatGPT', model: CHATGPT, route: 'Groq', keyProvider: 'groq', mark: 'O', icon: null } /* simpleicons no longer serves the OpenAI logo */,
  { id: 'perplexity', name: 'Perplexity', model: PERPLEXITY, route: 'Google', keyProvider: 'gemini', mark: 'P', icon: 'perplexity' },
  { id: 'gemini', name: 'Gemini', model: GEMINI, route: 'Google', keyProvider: 'gemini', mark: 'G', icon: 'googlegemini' },
  { id: 'claude', name: 'Claude', model: CLAUDE, route: 'OpenRouter', keyProvider: 'openrouter', mark: 'C', icon: 'claude' },
  { id: 'aimode', name: 'AI Mode', model: AI_MODE, route: 'Google', keyProvider: 'gemini', mark: 'A', icon: 'google' },
  { id: 'deepseek', name: 'DeepSeek', model: DEEPSEEK, route: 'OpenRouter', keyProvider: 'openrouter', mark: 'D', icon: 'deepseek' },
];

// Engines saved under a paid, removed or no-longer-tracked model.
export const RETIRED_MODELS = {
  'OR: openai/gpt-4o-mini': CHATGPT,
  'OR: openai/gpt-4o': CHATGPT,
  'OR: google/gemini-2.5-flash': GEMINI,
  'OR: google/gemini-2.5-flash-lite': GEMINI,
  'GM: gemini-2.5-flash': GEMINI,
  'GM: gemini-2.5-flash-lite': GEMINI,
  'OR: anthropic/claude-haiku-5.5': CLAUDE,
  'OR: anthropic/claude-3.5-sonnet': CLAUDE,
  'OR: perplexity/sonar': PERPLEXITY,
  'OR: perplexity/sonar-pro': PERPLEXITY,
  'OR: deepseek/deepseek-v4-flash': DEEPSEEK,
  'DS: deepseek-chat': DEEPSEEK,
  'DS: deepseek-reasoner': DEEPSEEK,
  'OR: meta-llama/llama-3.3-70b-instruct': CHATGPT,
  'GROQ: llama-3.3-70b-versatile': CHATGPT,
  'GROQ: llama-3.1-8b-instant': CHATGPT,
  'GROQ: mixtral-8x7b-32768': CHATGPT,
  'OR: nvidia/nemotron-3.5-super-vl:free': CHATGPT,
  'OR: nvidia/nemotron-3-ultra-550b-a55b:free': CLAUDE,
  'OR: nvidia/nemotron-3.5-lightning:free': DEEPSEEK,
  'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free': CHATGPT,
};

/** The model to use for a saved engine id, following RETIRED_MODELS. */
export const currentModel = (model = '') => RETIRED_MODELS[String(model).trim()] || model;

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

const presetFor = (model) => PROVIDER_PRESETS.find((p) => p.model === currentModel(model));

/** The engine preset (name, logo) a saved model id belongs to, if any. */
export const engineFor = presetFor;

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
  const id = stripPrefix(currentModel(model));
  if (!id) return '';
  const preset = PROVIDER_PRESETS.find((p) => stripPrefix(p.model) === id);
  return preset ? preset.name : id.split('/').pop();
};

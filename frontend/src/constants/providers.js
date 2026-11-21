export const PROVIDER_PRESETS = [
  { id: 'openai', name: 'ChatGPT', model: 'OR: openai/gpt-4o-mini', route: 'OpenRouter', mark: 'O', icon: 'openai' },
  { id: 'gemini', name: 'Gemini', model: 'OR: google/gemini-2.5-flash', route: 'OpenRouter', mark: '✦', icon: 'googlegemini' },
  { id: 'claude', name: 'Claude', model: 'OR: anthropic/claude-3.5-sonnet', route: 'OpenRouter', mark: 'A', icon: 'claude' },
  { id: 'perplexity', name: 'Perplexity', model: 'OR: perplexity/sonar-pro', route: 'OpenRouter', mark: 'P', icon: 'perplexity' },
  { id: 'groq', name: 'Groq', model: 'GROQ: llama-3.3-70b-versatile', route: 'Groq', mark: 'G', iconUrl: 'https://groq.com/favicon.ico' },
  { id: 'deepseek', name: 'DeepSeek', model: 'DS: deepseek-chat', route: 'DeepSeek', mark: 'D', icon: 'deepseek' },
];

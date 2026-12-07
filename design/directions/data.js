// Shared sample data so every direction shows the same project.
window.PP_DATA = {
  brand: 'Northstar Audio',
  trend: [
    { d: 'Nov 25', v: 75 }, { d: 'Nov 26', v: 67 }, { d: 'Nov 27', v: 50 }, { d: 'Nov 28', v: 50 },
    { d: 'Nov 29', v: 67 }, { d: 'Nov 30', v: 50 }, { d: 'Dec 1', v: 50 }, { d: 'Dec 2', v: 50 },
    { d: 'Dec 3', v: 67 }, { d: 'Dec 4', v: 100 }, { d: 'Dec 5', v: 25 }, { d: 'Dec 6', v: 100 }, { d: 'Dec 7', v: 50 },
  ],
  runs: [
    { q: 'Best headphones for working from home with a good microphone', engine: 'Llama 3.3', mentioned: false, date: 'Dec 7' },
    { q: 'Which headphones have the longest battery life?', engine: 'ChatGPT', mentioned: true, date: 'Dec 7' },
    { q: 'Most comfortable over-ear headphones for long sessions', engine: 'Gemini', mentioned: true, date: 'Dec 7' },
    { q: 'Best audiophile wireless headphones', engine: 'Gemini', mentioned: false, date: 'Dec 7' },
    { q: 'Northstar Audio vs Sony WH-1000XM6 — which is better?', engine: 'ChatGPT', mentioned: true, date: 'Dec 6' },
  ],
  sources: [
    { domain: 'reddit.com', cited: 19, retrieved: 32 },
    { domain: 'rtings.com', cited: 16, retrieved: 30 },
    { domain: 'soundguys.com', cited: 15, retrieved: 24 },
    { domain: 'techradar.com', cited: 14, retrieved: 24 },
    { domain: 'northstaraudio.com', cited: 16, retrieved: 22, own: true },
  ],
  competitors: [
    { brand: 'Bose', count: 29 }, { brand: 'Apple', count: 25 }, { brand: 'Sony', count: 24 },
    { brand: 'Sennheiser', count: 23 }, { brand: 'Soundhaus', count: 22 }, { brand: 'Acme Audio', count: 21 },
  ],
  engines: [
    { name: 'ChatGPT', rate: 72, n: 18 }, { name: 'Gemini', rate: 58, n: 12 },
    { name: 'Llama 3.3', rate: 50, n: 10 }, { name: 'DeepSeek', rate: 50, n: 8 },
  ],
};

import { useState } from 'react';
import { AlertCircle, Search, Sparkles } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { EmptyState } from '../components/common/EmptyState';
import { pct } from '../utils/formatters';

export function IntentPage({
  prompts = [],
  onClassify,
  classifications = {},
  loading,
}) {
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState('all');

  const rows = prompts.map((p) => ({
    ...p,
    detail: classifications[p.id] || null,
  }));

  const categories = [
    'all',
    ...new Set(
      rows.map((p) => p.intent_display || p.intent || 'Unclassified')
    ),
  ];

  const filtered = rows.filter(
    (p) =>
      (selected === 'all' ||
        (p.intent_display || p.intent || 'Unclassified') === selected) &&
      p.text.toLowerCase().includes(search.toLowerCase())
  );

  const ready = rows.filter((p) => p.detail).length;

  return (
    <>
      <SectionHeading
        eyebrow="QUERY UNDERSTANDING"
        title="Prompt intent"
        description="Inspect the intent behind every tracked question, including confidence, language signals and classification rationale."
        action={
          <button
            type="button"
            className="wp-primary"
            onClick={() => onClassify()}
            disabled={loading || !prompts.length}
          >
            <Sparkles size={15} />
            {loading ? 'Classifying…' : 'Classify all prompts'}
          </button>
        }
      />

      <div className="wp-kpis">
        <div>
          <span>Tracked prompts</span>
          <strong>{prompts.length}</strong>
        </div>
        <div>
          <span>Classified details</span>
          <strong>{ready}</strong>
        </div>
        <div>
          <span>Intent categories</span>
          <strong>{Math.max(0, categories.length - 1)}</strong>
        </div>
        <div>
          <span>Awaiting detail</span>
          <strong>{prompts.length - ready}</strong>
        </div>
      </div>

      <section className="wp-panel">
        <header>
          <div>
            <h2>Intent classification</h2>
            <p>
              Detailed confidence and signal analysis for each tracked prompt.
            </p>
          </div>
        </header>

        <div className="wp-toolbar">
          <label className="wp-search">
            <Search size={15} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Find a customer question"
            />
          </label>
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            <option value="all">All intent types</option>
            {categories.slice(1).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <span>{filtered.length} prompts</span>
        </div>

        {filtered.length ? (
          <div className="wp-intents">
            {filtered.map((p) => (
              <article key={p.id}>
                <div className="wp-intent-title">
                  <strong>{p.text}</strong>
                  <span className="wp-badge wp-blue">
                    {p.intent_display || p.intent || 'Unclassified'}
                  </span>
                </div>
                {p.detail ? (
                  <>
                    <div className="wp-confidence">
                      <div>
                        <span>Classification confidence</span>
                        <strong>
                          {pct((p.detail.confidence || 0) * 100)}
                        </strong>
                      </div>
                      <div className="wp-meter">
                        <i
                          style={{
                            width: `${Math.max(
                              0,
                              Math.min(100, (p.detail.confidence || 0) * 100)
                            )}%`,
                          }}
                        />
                      </div>
                    </div>
                    <p className="wp-explain">
                      {p.detail.description || 'No classifier description returned.'}
                    </p>
                    <div className="wp-tags">
                      {(p.detail.signals_detected || []).map((s) => (
                        <span className="wp-badge" key={s}>
                          {s}
                        </span>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="wp-pending">
                    <AlertCircle size={14} /> Detailed classification has not been requested for this prompt.
                  </div>
                )}
              </article>
            ))}
          </div>
        ) : (
          <EmptyState
            title="No prompts match"
            description="Try another search or category."
          />
        )}
      </section>
    </>
  );
}

export default IntentPage;

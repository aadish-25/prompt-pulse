import { useMemo, useState } from 'react';
import { ListTree, Sparkles } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Field, PageHeader, SearchField } from '../components/common/ui';
import { includesText, pct } from '../utils/formatters';

export function IntentPage({ prompts = [], classifications = {}, onClassify, loading }) {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const label = (p) => p.intent_display || p.intent || 'Unclassified';

  const breakdown = useMemo(() => {
    const counts = new Map();
    prompts.forEach((p) => counts.set(label(p), (counts.get(label(p)) || 0) + 1));
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [prompts]);

  const rows = prompts.filter((p) => (category === 'all' || label(p) === category) && includesText(p.text, search));

  if (!prompts.length) {
    return (
      <>
        <PageHeader title="Prompt intent" />
        <EmptyState icon={ListTree} title="No prompts to classify" description="Add prompts first, then see what kind of question each one is." />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Prompt intent"
        description="What kind of question each prompt is. A balanced mix gives a fairer read on visibility."
        actions={
          <Button variant="secondary" icon={Sparkles} onClick={onClassify} loading={loading}>
            Explain classifications
          </Button>
        }
      />

      <Card title="Mix" description={`${prompts.length} prompts`}>
        <ul className="mix">
          {breakdown.map(([name, count]) => (
            <li key={name}>
              <button type="button" className="mix-item" aria-pressed={category === name} onClick={() => setCategory(category === name ? 'all' : name)}>
                <span>{name}</span>
                <span className="bar bar-thin">
                  <span className="bar-retrieved" style={{ width: `${(count / prompts.length) * 100}%` }} />
                </span>
                <span className="num">{count}</span>
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <Card flush>
        <div className="toolbar">
          <Field label="Intent" className="field-inline">
            <select className="input input-sm" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="all">All</option>
              {breakdown.map(([name]) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </Field>
          <SearchField value={search} onChange={setSearch} placeholder="Search prompts" className="toolbar-search" />
        </div>
        <ul className="intent-list">
          {rows.map((p) => {
            const d = classifications[p.id];
            return (
              <li key={p.id}>
                <div className="intent-head">
                  <p>{p.text}</p>
                  <Badge>{label(p)}</Badge>
                </div>
                {d && (
                  <div className="intent-detail">
                    <span className="muted small">
                      Confidence <strong className="num">{pct((d.confidence || 0) * 100)}</strong>
                    </span>
                    {d.description && <p className="small">{d.description}</p>}
                    {d.signals_detected?.length > 0 && (
                      <ul className="chips chips-sm">
                        {d.signals_detected.map((s) => (
                          <li key={s}>{s}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </li>
            );
          })}
          {!rows.length && <li className="muted rail-empty">No prompts match.</li>}
        </ul>
      </Card>
    </>
  );
}

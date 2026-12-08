import { useState } from 'react';
import { FlaskConical } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Field, PageHeader } from '../components/common/ui';
import { MarkdownAnswer } from '../components/common/MarkdownAnswer';
import { pct, sentimentTone } from '../utils/formatters';

const TONE = { positive: 'ok', negative: 'bad', neutral: 'muted' };

export function ModelLabPage({ prompts = [], report, loading, onCompare, hasOwnKeys, onNavigate }) {
  const [text, setText] = useState('');

  return (
    <>
      <PageHeader
        title="Model lab"
        description="Ask four engines the same question side by side. Results aren’t saved to your run history."
      />

      <Card>
        <form
          className="lab-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) onCompare(text.trim());
          }}
        >
          <Field label="Start from a saved prompt" hint="Optional">
            <select className="input" value="" onChange={(e) => e.target.value && setText(e.target.value)}>
              <option value="">Choose…</option>
              {prompts.map((p) => (
                <option key={p.id} value={p.text}>
                  {p.text}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Question">
            <textarea className="input" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Which brands offer the best value in this category?" />
          </Field>
          <div className="form-foot">
            <span className="muted small">
              {hasOwnKeys ? (
                'Billed to your own keys.'
              ) : (
                <>
                  Not part of the free trial: needs your own OpenRouter and Groq keys.{' '}
                  {onNavigate && (
                    <button type="button" className="link" onClick={() => onNavigate('profile')}>
                      Add keys
                    </button>
                  )}
                </>
              )}
            </span>
            <Button type="submit" icon={FlaskConical} loading={loading} disabled={!text.trim() || !hasOwnKeys}>
              {loading ? 'Asking 4 engines…' : 'Compare engines'}
            </Button>
          </div>
        </form>
      </Card>

      {report ? (
        <>
          <div className="stats stats-3">
            <div className="stat">
              <span className="stat-label">Engines mentioning you</span>
              <strong className="stat-value num">
                {report.models_mentioning_brand} / {report.models_evaluated}
              </strong>
            </div>
            <div className="stat">
              <span className="stat-label">Mention rate</span>
              <strong className="stat-value num">{pct(report.visibility_score_pct)}</strong>
            </div>
            <div className="stat">
              <span className="stat-label">Question</span>
              <span className="stat-detail clamp-2">{report.prompt_text}</span>
            </div>
          </div>

          <div className="grid grid-2">
            {(report.evaluations || []).map((e) => (
              <Card key={e.model_id} className="lab-result">
                <header className="lab-result-head">
                  <div>
                    <h3>{e.display_name || e.model_id}</h3>
                    <small className="muted">{e.provider}</small>
                  </div>
                  {e.error ? <Badge tone="bad">Failed</Badge> : <Badge tone={e.mentioned ? 'ok' : 'muted'}>{e.mentioned ? `Mentioned${e.rank ? ` · #${e.rank}` : ''}` : 'Not mentioned'}</Badge>}
                </header>
                {e.error ? (
                  <p className="error-text">{e.error}</p>
                ) : (
                  <>
                    <dl className="facts facts-row">
                      <div>
                        <dt>Sentiment</dt>
                        <dd>
                          <Badge tone={TONE[sentimentTone(e.sentiment)]}>{e.sentiment || '—'}</Badge>
                        </dd>
                      </div>
                      <div>
                        <dt>Latency</dt>
                        <dd className="num">{e.latency_ms ? `${(e.latency_ms / 1000).toFixed(1)}s` : '—'}</dd>
                      </div>
                      <div>
                        <dt>Citations</dt>
                        <dd className="num">{e.citations?.length || 0}</dd>
                      </div>
                    </dl>
                    {e.summary && <p>{e.summary}</p>}
                    {e.full_response && (
                      <details className="disclosure">
                        <summary>Full answer</summary>
                        <MarkdownAnswer text={e.full_response} />
                      </details>
                    )}
                  </>
                )}
              </Card>
            ))}
          </div>
        </>
      ) : (
        !loading && <EmptyState compact title="No comparison yet" description="Results appear here after you compare." />
      )}
    </>
  );
}

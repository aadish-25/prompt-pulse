import { useState } from 'react';
import { FlaskConical } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Field, PageHeader, Spinner } from '../components/common/ui';
import { Modal } from '../components/common/Modal';
import { MarkdownAnswer } from '../components/common/MarkdownAnswer';
import { ProviderMark } from '../components/common/brand';
import { PROVIDER_PRESETS, engineFor } from '../constants/providers';
import { domainName, pct, sentimentTone } from '../utils/formatters';

const TONE = { positive: 'ok', negative: 'bad', neutral: 'muted' };
const SENTIMENT_LABEL = { positive: 'Positive', neutral: 'Neutral', negative: 'Negative', not_mentioned: 'Not mentioned' };

function EngineHead({ modelId, name, children }) {
  const preset = engineFor(modelId);
  return (
    <header className="lab-result-head">
      <span className="lab-engine">
        {preset && <ProviderMark provider={preset} />}
        <strong>{preset?.name || name || modelId}</strong>
      </span>
      {children}
    </header>
  );
}

function SkeletonCard({ preset }) {
  return (
    <Card className="lab-result lab-skeleton" aria-busy="true">
      <EngineHead modelId={preset.model} name={preset.name}>
        <Spinner label="Asking…" />
      </EngineHead>
      <span className="skeleton-line" />
      <span className="skeleton-line" />
      <span className="skeleton-line is-short" />
    </Card>
  );
}

function ResultCard({ e, onOpen }) {
  return (
    <button type="button" className="card lab-result lab-result-button" onClick={onOpen} aria-label={`Open the full ${engineFor(e.model_id)?.name || e.display_name} answer`}>
      <EngineHead modelId={e.model_id} name={e.display_name}>
        {e.error ? (
          <Badge tone="bad">Failed</Badge>
        ) : (
          <Badge tone={e.mentioned ? 'ok' : 'muted'}>{e.mentioned ? (e.rank ? `Named #${e.rank}` : 'Mentioned') : 'Not mentioned'}</Badge>
        )}
      </EngineHead>
      {e.error ? (
        <p className="error-text clamp-3">{e.error}</p>
      ) : (
        <>
          <dl className="facts facts-row">
            <div>
              <dt>Sentiment</dt>
              <dd>
                <Badge tone={TONE[sentimentTone(e.sentiment)]}>{SENTIMENT_LABEL[e.sentiment] || e.sentiment || 'Unknown'}</Badge>
              </dd>
            </div>
            <div>
              <dt>Time</dt>
              <dd className="num">{e.latency_ms ? `${(e.latency_ms / 1000).toFixed(1)}s` : 'Unknown'}</dd>
            </div>
            <div>
              <dt>Sources</dt>
              <dd className="num">{e.citations?.length || 0}</dd>
            </div>
          </dl>
          <p className="lab-summary clamp-3">{e.summary || e.full_response}</p>
          <span className="link lab-open">Read the full answer</span>
        </>
      )}
    </button>
  );
}

function AnswerPanel({ e, onClose }) {
  const preset = engineFor(e.model_id);
  return (
    <Modal title={preset?.name || e.display_name} subtitle={e.mentioned ? (e.rank ? `Named you #${e.rank}` : 'Mentioned you') : 'Did not mention you'} onClose={onClose} className="modal-side" size="lg">
      <div className="panel-sections">
        <dl className="facts facts-row">
          <div>
            <dt>Sentiment</dt>
            <dd>
              <Badge tone={TONE[sentimentTone(e.sentiment)]}>{SENTIMENT_LABEL[e.sentiment] || e.sentiment}</Badge>
            </dd>
          </div>
          <div>
            <dt>Time</dt>
            <dd className="num">{e.latency_ms ? `${(e.latency_ms / 1000).toFixed(1)}s` : 'Unknown'}</dd>
          </div>
        </dl>
        {e.summary && (
          <section>
            <h3>How it describes you</h3>
            <p>{e.summary}</p>
          </section>
        )}
        <section>
          <h3>Answer</h3>
          <MarkdownAnswer text={e.full_response || ''} />
        </section>
        {e.citations?.length > 0 && (
          <section>
            <h3>Sources</h3>
            <ol className="panel-sources">
              {e.citations.map((url) => (
                <li key={url}>
                  <a href={url} target="_blank" rel="noreferrer noopener">
                    {domainName(url)}
                  </a>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </Modal>
  );
}

export function ModelLabPage({ prompts = [], report, loading, onCompare, hasOwnKeys, onNavigate }) {
  const [text, setText] = useState('');
  const [openId, setOpenId] = useState(null);
  const evaluations = report?.evaluations || [];
  const open = evaluations.find((e) => e.model_id === openId);

  return (
    <div className="lab">
      <PageHeader title="Model lab" description="Ask every engine the same question side by side. Results aren’t saved to your run history." />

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
                'Runs on the engines your keys cover.'
              ) : (
                <>
                  Not part of the free trial: needs your own API keys.{' '}
                  {onNavigate && (
                    <button type="button" className="link" onClick={() => onNavigate('profile')}>
                      Add keys
                    </button>
                  )}
                </>
              )}
            </span>
            <Button type="submit" icon={FlaskConical} loading={loading} disabled={!text.trim() || !hasOwnKeys}>
              {loading ? 'Asking the engines…' : 'Compare engines'}
            </Button>
          </div>
        </form>
      </Card>

      {loading ? (
        <div className="grid grid-3">
          {PROVIDER_PRESETS.map((p) => (
            <SkeletonCard key={p.id} preset={p} />
          ))}
        </div>
      ) : report ? (
        <>
          <div className="stats stats-3">
            <div className="stat">
              <span className="stat-label">Engines mentioning you</span>
              <strong className="stat-value num">
                {report.models_mentioning_brand} of {report.models_evaluated}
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

          <div className="grid grid-3">
            {evaluations.map((e) => (
              <ResultCard key={e.model_id} e={e} onOpen={() => setOpenId(e.model_id)} />
            ))}
          </div>
        </>
      ) : (
        <EmptyState compact title="No comparison yet" description="Ask a question above to see how each engine answers it." />
      )}

      {open && <AnswerPanel e={open} onClose={() => setOpenId(null)} />}
    </div>
  );
}

import { useEffect, useState } from 'react';
import { AlertTriangle, ExternalLink } from 'lucide-react';
import { Badge, Tabs } from './common/ui';
import { Favicon } from './common/brand';
import { MarkdownAnswer } from './common/MarkdownAnswer';
import { cx, domainName, matchesOwnDomain, sentimentTone } from '../utils/formatters';

const SENTIMENT_TONE = { positive: 'ok', negative: 'bad', neutral: 'muted' };

/** Everything recorded for one run: the answer and the evidence behind it. */
export function RunEvidence({ run, ownDomains = [] }) {
  const [tab, setTab] = useState('answer');
  useEffect(() => setTab('answer'), [run?.id]);

  const sources = run.web_search_results || [];
  const queries = run.search_queries || [];
  const mentions = run.brand_mentions || [];
  const others = run.analysis?.other_brands || [];
  const cited = sources.filter((s) => s.cited).length;

  return (
    <div className="evidence">
      {run.error && (
        <div className="alert alert-error" role="alert">
          <AlertTriangle size={15} aria-hidden />
          <span>{run.error}</span>
        </div>
      )}

      <Tabs
        label="Run evidence"
        value={tab}
        onChange={setTab}
        tabs={[
          { id: 'answer', label: 'Answer' },
          { id: 'brand', label: 'Brand', count: mentions.length },
          { id: 'competitors', label: 'Competitors', count: others.length },
          { id: 'sources', label: 'Sources', count: sources.length },
          { id: 'queries', label: 'Searches', count: queries.length },
        ]}
      />

      <div className="evidence-body" role="tabpanel">
        {tab === 'answer' &&
          (run.raw_answer ? <MarkdownAnswer text={run.raw_answer} /> : <p className="muted">No answer was stored for this run.</p>)}

        {tab === 'brand' && (
          <div className="stack">
            <dl className="facts">
              <div>
                <dt>Sentiment toward your brand</dt>
                <dd>
                  {run.analysis?.target_sentiment ? (
                    <Badge tone={SENTIMENT_TONE[sentimentTone(run.analysis.target_sentiment)]}>{run.analysis.target_sentiment}</Badge>
                  ) : (
                    <span className="muted">Not classified</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>Summary</dt>
                <dd>{run.analysis?.target_remark || <span className="muted">No remark recorded.</span>}</dd>
              </div>
            </dl>
            {mentions.length ? (
              <ul className="quotes">
                {mentions.map((m, i) => (
                  <li key={i}>
                    <blockquote>{m.sentence}</blockquote>
                    <small className="muted">Matched “{m.matched_as}”</small>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">Your brand wasn’t mentioned in this answer.</p>
            )}
          </div>
        )}

        {tab === 'competitors' &&
          (others.length ? (
            <ul className="chips">
              {others.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">No other brands were named.</p>
          ))}

        {tab === 'sources' &&
          (sources.length ? (
            <>
              <p className="muted small num">
                {cited} of {sources.length} retrieved pages were cited in the answer.
              </p>
              <ol className="source-list">
                {sources.map((s, i) => {
                  const own = matchesOwnDomain(s.domain || s.url, ownDomains);
                  const domain = domainName(s.domain || s.url);
                  return (
                    <li key={`${s.url}-${i}`} className={cx(own && 'is-own')}>
                      <Favicon domain={domain} />
                      <a href={s.url} target="_blank" rel="noreferrer noopener" className="source-link">
                        <span className="truncate">{s.title || domain}</span>
                        <small className="muted truncate">{domain}</small>
                      </a>
                      {own && <Badge tone="brand">You</Badge>}
                      <Badge tone={s.cited ? 'ok' : 'muted'}>{s.cited ? 'Cited' : 'Retrieved'}</Badge>
                      <ExternalLink size={13} aria-hidden className="muted" />
                    </li>
                  );
                })}
              </ol>
            </>
          ) : (
            <p className="muted">No sources were stored for this run.</p>
          ))}

        {tab === 'queries' &&
          (queries.length ? (
            <ol className="query-list">
              {queries.map((q, i) => (
                <li key={i} className="mono">
                  {q.query}
                </li>
              ))}
            </ol>
          ) : (
            <p className="muted">The engine didn’t run any web searches.</p>
          ))}
      </div>
    </div>
  );
}

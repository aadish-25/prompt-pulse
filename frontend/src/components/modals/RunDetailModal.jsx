import { useState } from 'react';
import { AlertTriangle, ExternalLink, Trash2 } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { StatusPill } from '../common/StatusPill';
import { MarkdownAnswer } from '../common/MarkdownAnswer';
import { dateTime, domainName, matchesOwnDomain, sentimentTone, cx } from '../../utils/formatters';

export function RunDetailModal({ run, ownDomains = [], onClose, onDelete }) {
  const [tab, setTab] = useState('answer');

  return (
    <Modal
      title={`Execution #${run.id}`}
      subtitle={`${run.prompt_text || `Prompt #${run.prompt_id}`} · ${dateTime(run.created_at)}`}
      onClose={onClose}
      wide
    >
      <div className="run-detail-meta">
        <StatusPill status={run.status} />
        <span>{run.model || 'Model not recorded'}</span>
        <span>
          {run.duration_ms
            ? `${(run.duration_ms / 1000).toFixed(2)}s`
            : 'Duration unavailable'}
        </span>
        <span>Round {run.round}</span>
        {run.batch_id && <span>Batch {run.batch_id}</span>}
      </div>

      {run.error && (
        <div className="alert alert-error">
          <AlertTriangle size={15} />
          <span>{run.error}</span>
        </div>
      )}

      <div className="detail-tabs">
        {[
          ['answer', 'Final answer'],
          ['sources', `Sources (${run.web_search_results?.length || 0})`],
          ['searches', `Search queries (${run.search_queries?.length || 0})`],
          ['analysis', 'Brand analysis'],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={tab === id ? 'detail-tab-active' : ''}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="run-detail-content">
        {tab === 'answer' && (
          <div className="answer-content">
            {run.raw_answer ? (
              <MarkdownAnswer text={run.raw_answer} />
            ) : (
              <div className="muted-empty">No final answer was stored for this execution.</div>
            )}
          </div>
        )}

        {tab === 'sources' &&
          (run.web_search_results?.length ? (
            <div className="detail-source-list">
              {run.web_search_results.map((s, i) => {
                const isOwn = matchesOwnDomain(s.domain || s.url, ownDomains);
                return (
                  <a
                    href={s.url}
                    target="_blank"
                    rel="noreferrer"
                    className={cx('detail-source', isOwn && 'own-source-row')}
                    key={`${s.url}-${i}`}
                  >
                    <span className="source-favicon">
                      <img
                        src={`https://www.google.com/s2/favicons?domain=${encodeURIComponent(
                          domainName(s.domain)
                        )}&sz=32`}
                        alt=""
                        onError={(e) => {
                          e.currentTarget.style.display = 'none';
                        }}
                      />
                      <b>{String(i + 1).padStart(2, '0')}</b>
                    </span>
                    <span>
                      <strong>
                        {s.title || s.domain}
                        {isOwn && <em>Your brand</em>}
                      </strong>
                      <small>{s.cited ? 'Cited' : 'Retrieved'}</small>
                    </span>
                    <span className={cx('citation-state', s.cited ? 'citation-yes' : 'citation-no')}>
                      {s.cited ? 'Cited' : 'Retrieved'}
                    </span>
                    <ExternalLink size={14} />
                  </a>
                );
              })}
            </div>
          ) : (
            <div className="muted-empty">No web sources were stored.</div>
          ))}

        {tab === 'searches' &&
          (run.search_queries?.length ? (
            <ol className="search-query-list">
              {run.search_queries.map((s, i) => (
                <li key={i}>{s.query}</li>
              ))}
            </ol>
          ) : (
            <div className="muted-empty">No search queries were stored.</div>
          ))}

        {tab === 'analysis' &&
          (run.analysis ? (
            <div className="analysis-detail">
              <div className="analysis-stat">
                <span>Target sentiment</span>
                <strong
                  className={`sentiment-chip ${sentimentTone(run.analysis.target_sentiment)}`}
                >
                  {run.analysis.target_sentiment}
                </strong>
              </div>
              <div className="analysis-remark">
                <span>Brand remark</span>
                <p>{run.analysis.target_remark || 'No remark recorded.'}</p>
              </div>
              {run.brand_mentions?.length > 0 && (
                <div className="analysis-remark">
                  <span>Matched brand mentions</span>
                  {run.brand_mentions.map((m, i) => (
                    <blockquote key={i}>
                      {m.sentence}
                      <small>Matched as: {m.matched_as}</small>
                    </blockquote>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="muted-empty">No structured brand analysis was stored.</div>
          ))}
      </div>

      <div className="modal-actions">
        <Button variant="danger" icon={Trash2} onClick={onDelete}>
          Delete execution
        </Button>
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </div>
    </Modal>
  );
}

export default RunDetailModal;

import { useState, useEffect } from 'react';
import {
  Loader2,
  MessageSquareText,
  Play,
  Plus,
  Search,
  Settings2,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Button } from '../components/common/Button';
import { IconButton } from '../components/common/IconButton';
import { Pagination } from '../components/common/Pagination';
import { EmptyState } from '../components/common/EmptyState';
import { cx } from '../utils/formatters';

export function PromptsPage({
  prompts = [],
  allCount = 0,
  activeCount = 0,
  search,
  setSearch,
  onBulk,
  onGenerate,
  onToggle,
  onRun,
  onDelete,
  onEdit,
  loading,
}) {
  const [showActive, setShowActive] = useState(true);
  const [showPaused, setShowPaused] = useState(true);
  const [pageNumber, setPageNumber] = useState(1);

  useEffect(() => {
    setPageNumber(1);
  }, [search, showActive, showPaused]);

  const filtered = prompts.filter(
    (p) => (p.active && showActive) || (!p.active && showPaused)
  );
  const pages = Math.max(1, Math.ceil(filtered.length / 10));
  const rows = filtered.slice((pageNumber - 1) * 10, pageNumber * 10);

  return (
    <>
      <SectionHeading
        eyebrow="PROMPT MANAGEMENT"
        title="Prompt library"
        description="The questions your customers ask and the prompts you use to measure your visibility."
        action={
          <div className="button-row">
            <Button variant="secondary" icon={Sparkles} onClick={onGenerate}>
              Generate ideas
            </Button>
            <Button icon={Plus} onClick={onBulk}>
              Add Prompt(s)
            </Button>
          </div>
        }
      />

      <section className="panel prompt-library-panel">
        <div className="prompt-library-toolbar">
          <label className="search-field prompt-library-search">
            <Search size={17} />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPageNumber(1);
              }}
              placeholder="Search your prompt library…"
            />
            {search && (
              <span
                className="search-clear"
                onClick={() => {
                  setSearch('');
                  setPageNumber(1);
                }}
                role="button"
                aria-label="Clear search"
              >
                ×
              </span>
            )}
          </label>
          <strong className="prompt-count">
            <b>{filtered.length}</b>
            <span>prompts</span>
          </strong>
          <label className="prompt-check-filter">
            <input
              type="checkbox"
              checked={showActive}
              onChange={(e) => {
                setShowActive(e.target.checked);
                setPageNumber(1);
              }}
            />{' '}
            Active
          </label>
          <label className="prompt-check-filter">
            <input
              type="checkbox"
              checked={showPaused}
              onChange={(e) => {
                setShowPaused(e.target.checked);
                setPageNumber(1);
              }}
            />{' '}
            Paused
          </label>
        </div>

        {rows.length ? (
          <>
            <div className="prompt-list">
              {rows.map((p, i) => (
                <article className="prompt-item" key={p.id}>
                  <span className="prompt-index">
                    {String((pageNumber - 1) * 10 + i + 1).padStart(2, '0')}
                  </span>
                  <div className="prompt-main">
                    <p>{p.text}</p>
                    <div className="prompt-tags">
                      <span className="intent-tag">
                        {p.intent_display || p.intent || 'Customer query'}
                      </span>
                      <span
                        className={cx(
                          'prompt-state',
                          p.active ? 'state-active' : 'state-paused'
                        )}
                      >
                        {p.active ? 'Active' : 'Paused'}
                      </span>
                    </div>
                  </div>
                  <div className="prompt-actions">
                    <button
                      type="button"
                      className="subtle-action"
                      onClick={() => onRun(p)}
                      title="Run this prompt"
                    >
                      <Play size={15} />
                      <span>Run</span>
                    </button>
                    <button
                      type="button"
                      className="subtle-action"
                      onClick={() => onEdit(p)}
                      title="Edit prompt"
                    >
                      <Settings2 size={14} />
                      <span>Edit</span>
                    </button>
                    <button
                      type="button"
                      className={cx('toggle-switch', p.active && 'toggle-on')}
                      onClick={() => onToggle(p)}
                      aria-label={p.active ? 'Pause prompt' : 'Activate prompt'}
                    >
                      <i />
                    </button>
                    <IconButton
                      icon={Trash2}
                      label="Delete prompt"
                      onClick={() => onDelete(p)}
                      className="danger-icon"
                    />
                  </div>
                </article>
              ))}
            </div>

            <div className="prompt-pagination">
              <span>
                {filtered.length} prompts · {activeCount} active of {allCount}
              </span>
              <Pagination page={pageNumber} pages={pages} onChange={setPageNumber} />
            </div>
          </>
        ) : (
          <EmptyState
            icon={MessageSquareText}
            title={allCount ? 'No prompts match these filters' : 'Your prompt library is empty'}
            description={
              allCount
                ? 'Adjust the search text or turn Active/Paused back on.'
                : 'Add customer questions or generate a starting set of prompts for this brand.'
            }
            action={
              !search && (
                <div className="button-row">
                  <Button variant="secondary" icon={Sparkles} onClick={onGenerate}>
                    Generate ideas
                  </Button>
                  <Button icon={Plus} onClick={onBulk}>
                    Add Prompt(s)
                  </Button>
                </div>
              )
            }
          />
        )}
      </section>

      {loading && (
        <div className="page-loading">
          <Loader2 size={15} /> Updating prompts…
        </div>
      )}
    </>
  );
}

export default PromptsPage;

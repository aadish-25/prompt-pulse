import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronDown, MessageSquareText, Pencil, Play, Plus, Sparkles, Trash2 } from 'lucide-react';
import { Badge, Button, Card, EmptyState, IconButton, PageHeader, Pagination, SearchField, Spinner, Switch, Tabs, paginate, useDismiss } from '../components/common/ui';
import { shortModel } from '../constants/providers';
import { ALL_ENGINES } from '../hooks/useWorkspace';
import { includesText } from '../utils/formatters';

const PAGE_SIZE = 12;

/** "Run" asks which engine to use: one engine, or all of the project's engines at once. */
function RunMenu({ engines, onRun, busy }) {
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(null);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  // The list sits in a card that clips overflow, so the menu is placed against the window.
  const toggle = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const below = window.innerHeight - r.bottom > 320;
    setAt(below ? { top: r.bottom + 4, right: window.innerWidth - r.right } : { bottom: window.innerHeight - r.top + 4, right: window.innerWidth - r.right });
    setOpen((v) => !v);
  };
  useEffect(() => {
    if (!open) return undefined;
    window.addEventListener('scroll', close, true);
    window.addEventListener('resize', close);
    return () => {
      window.removeEventListener('scroll', close, true);
      window.removeEventListener('resize', close);
    };
  }, [open, close]);
  const pick = (model) => {
    close();
    onRun(model);
  };
  if (engines.length <= 1) {
    return (
      <Button variant="ghost" size="sm" icon={Play} onClick={() => onRun(engines[0])}>
        Run
      </Button>
    );
  }
  return (
    <div className="run-menu" ref={ref}>
      <Button variant="ghost" size="sm" icon={Play} aria-haspopup="menu" aria-expanded={open} onClick={toggle}>
        Run <ChevronDown size={13} aria-hidden />
      </Button>
      {open && (
        <div className="menu run-menu-list" role="menu" style={at || undefined}>
          <p className="menu-label">Run this prompt on</p>
          {engines.map((m) => (
            <button key={m} type="button" role="menuitem" className="menu-item" onClick={() => pick(m)}>
              {shortModel(m)}
            </button>
          ))}
          <div className="menu-sep" />
          <button type="button" role="menuitem" className="menu-item" disabled={busy} onClick={() => pick(ALL_ENGINES)}>
            All {engines.length} engines
            {busy && <small className="muted">a run is in progress</small>}
          </button>
        </div>
      )}
    </div>
  );
}

export function PromptsPage({ prompts = [], engines = [], cycleActive = false, search, setSearch, runningIds = [], onAdd, onGenerate, onToggle, onRun, onEdit, onDelete }) {
  const [filter, setFilter] = useState('all');
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [search, filter]);

  const counts = useMemo(
    () => ({ all: prompts.length, active: prompts.filter((p) => p.active).length, paused: prompts.filter((p) => !p.active).length }),
    [prompts]
  );
  const filtered = prompts.filter(
    (p) => (filter === 'all' || (filter === 'active') === Boolean(p.active)) && includesText(`${p.text} ${p.intent_display || ''}`, search)
  );
  const view = paginate(filtered, page, PAGE_SIZE);

  return (
    <>
      <PageHeader
        title="Prompts"
        description="The questions customers ask AI. Active prompts run in every tracking cycle."
        actions={
          <>
            <Button variant="secondary" icon={Sparkles} onClick={onGenerate}>
              Suggest prompts
            </Button>
            <Button icon={Plus} onClick={onAdd}>
              Add prompts
            </Button>
          </>
        }
      />

      <Card flush>
        <div className="toolbar">
          <Tabs
            label="Filter prompts"
            value={filter}
            onChange={setFilter}
            tabs={[
              { id: 'all', label: 'All', count: counts.all },
              { id: 'active', label: 'Active', count: counts.active },
              { id: 'paused', label: 'Paused', count: counts.paused },
            ]}
          />
          <SearchField value={search} onChange={setSearch} placeholder="Search prompts" className="toolbar-search" />
        </div>

        {view.rows.length ? (
          <ul className="prompt-list">
            {view.rows.map((p) => {
              const running = runningIds.includes(p.id);
              return (
                <li key={p.id} className={p.active ? undefined : 'is-paused'}>
                  <div className="prompt-text">
                    <p>{p.text}</p>
                    <div className="prompt-meta">
                      {p.intent_display && <Badge>{p.intent_display}</Badge>}
                      {!p.active && <Badge tone="warn">Paused</Badge>}
                    </div>
                  </div>
                  <div className="prompt-actions">
                    {running ? (
                      <Spinner label="Running…" />
                    ) : (
                      <RunMenu engines={engines} busy={cycleActive} onRun={(model) => onRun(p, model)} />
                    )}
                    <IconButton icon={Pencil} label="Edit prompt" onClick={() => onEdit(p)} />
                    <IconButton icon={Trash2} label="Delete prompt" className="is-danger" onClick={() => onDelete(p)} />
                    <Switch checked={Boolean(p.active)} onChange={() => onToggle(p)} label={p.active ? 'Pause prompt' : 'Activate prompt'} />
                  </div>
                </li>
              );
            })}
          </ul>
        ) : prompts.length ? (
          <EmptyState compact title="No prompts match" description="Try a different search or filter." />
        ) : (
          <EmptyState
            icon={MessageSquareText}
            title="No prompts yet"
            description="Add the questions your customers ask, or let PromptPulse suggest some."
            action={
              <Button icon={Plus} onClick={onAdd}>
                Add prompts
              </Button>
            }
          />
        )}

        {view.pages > 1 && (
          <div className="card-foot">
            <span className="muted num">
              {filtered.length} prompt{filtered.length === 1 ? '' : 's'}
            </span>
            <Pagination page={view.page} pages={view.pages} onChange={setPage} />
          </div>
        )}
      </Card>
    </>
  );
}

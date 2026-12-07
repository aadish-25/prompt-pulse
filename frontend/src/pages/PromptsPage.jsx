import { useEffect, useMemo, useState } from 'react';
import { MessageSquareText, Pencil, Play, Plus, Sparkles, Trash2 } from 'lucide-react';
import { Badge, Button, Card, EmptyState, IconButton, PageHeader, Pagination, SearchField, Spinner, Switch, Tabs, paginate } from '../components/common/ui';
import { includesText } from '../utils/formatters';

const PAGE_SIZE = 12;

export function PromptsPage({ prompts = [], search, setSearch, runningIds = [], onAdd, onGenerate, onToggle, onRun, onEdit, onDelete }) {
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
                      <Button variant="ghost" size="sm" icon={Play} onClick={() => onRun(p)}>
                        Run
                      </Button>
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

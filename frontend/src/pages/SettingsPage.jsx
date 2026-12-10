import { useEffect, useState } from 'react';
import { Pencil, Trash2 } from 'lucide-react';
import { Button, Card, Field, PageHeader } from '../components/common/ui';
import { EngineGrid } from '../components/EngineGrid';
import { dateTime, splitList } from '../utils/formatters';
import { browserTimeZone } from '../context/ProjectContext';

const FREQUENCIES = [
  ['manual', 'Manual only'],
  ['daily', 'Every day'],
  ['weekly', 'Every week'],
  ['monthly', 'Every 30 days'],
];

/**
 * Who can schedule: the admin, or anyone with a saved Tavily key and a saved key for an
 * engine. Scheduled runs happen while nobody is signed in, so they can't use the free trial.
 */
export function scheduleBlocker({ isAdmin, keyStorage, byokKeys }) {
  if (isAdmin) return '';
  if (!keyStorage) return 'Scheduled runs need saved API keys, and this server isn’t set up to store them.';
  const hasAiKey = ['openrouter', 'groq', 'gemini', 'deepseek'].some((p) => byokKeys[p]);
  if (!byokKeys.tavily || !hasAiKey) return 'Scheduled runs use your own keys. Save a Tavily key and a key for at least one engine in Profile.';
  return '';
}

// The quarter-hour minute ("00", "15", "30" or "45") for a saved "HH:MM" time. Older times snap down.
function quarterMinute(time) {
  const minutes = Number((time || '09:00').split(':')[1]) || 0;
  return String(Math.floor(minutes / 15) * 15).padStart(2, '0');
}

export function ScheduleFields({ draft, setDraft, blocker, schedulesRunning, onNavigate }) {
  const on = draft.frequency && draft.frequency !== 'manual';
  const setSchedule = (patch) => setDraft((d) => ({ ...d, ...patch, timezone: browserTimeZone() }));
  return (
    <div className="schedule">
      <div className="form-grid form-grid-tight">
        <Field label="Automatic runs">
          <select className="input" value={blocker && !on ? 'manual' : draft.frequency || 'manual'} disabled={Boolean(blocker) && !on} onChange={(e) => setSchedule({ frequency: e.target.value })}>
            {FREQUENCIES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        {on && (
          <Field label="At" hint={draft.timezone || browserTimeZone()}>
            {/* Runs start on the 15-minute scheduler tick, so only quarter-hour minutes are offered. */}
            <div className="form-grid form-grid-tight">
              <select
                className="input"
                aria-label="Hour"
                value={(draft.scheduleTime || '09:00').split(':')[0]}
                onChange={(e) => setSchedule({ scheduleTime: `${e.target.value}:${quarterMinute(draft.scheduleTime)}` })}
              >
                {Array.from({ length: 24 }, (_, h) => String(h).padStart(2, '0')).map((h) => (
                  <option key={h} value={h}>
                    {h}
                  </option>
                ))}
              </select>
              <select
                className="input"
                aria-label="Minute"
                value={quarterMinute(draft.scheduleTime)}
                onChange={(e) => setSchedule({ scheduleTime: `${(draft.scheduleTime || '09:00').split(':')[0]}:${e.target.value}` })}
              >
                {['00', '15', '30', '45'].map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          </Field>
        )}
      </div>
      {blocker && (
        <p className="muted small">
          {blocker}{' '}
          {onNavigate && (
            <button type="button" className="link" onClick={() => onNavigate('profile')}>
              Go to Profile
            </button>
          )}
        </p>
      )}
      {on && !blocker && <p className="muted small">Runs every active prompt on the engines above that you have a key for. Uses your keys, not free runs.</p>}
      {on && draft.scheduleStatus && (
        <p className="alert alert-error small" role="status">
          <span>Last scheduled run skipped: {draft.scheduleStatus}</span>
        </p>
      )}
      {on && draft.lastScheduledRunAt && !draft.scheduleStatus && <p className="muted small">Last scheduled run or schedule change: {dateTime(draft.lastScheduledRunAt)}.</p>}
      {on && !schedulesRunning && (
        <p className="muted small">The scheduler hasn’t checked in recently, so runs may be late. An admin can see its status on the Admin page.</p>
      )}
    </div>
  );
}

function TagList({ items, empty }) {
  return items?.length ? (
    <ul className="chips">
      {items.map((x) => (
        <li key={x}>{x}</li>
      ))}
    </ul>
  ) : (
    <span className="muted">{empty}</span>
  );
}

export function SettingsPage({
  project,
  projectConfig,
  supportedModels,
  byokKeys,
  trial,
  isAdmin = false,
  serverConfig = {},
  onSaveConfig,
  onEditProject,
  onDeleteProject,
  onNavigate,
}) {
  const blocker = scheduleBlocker({ isAdmin, keyStorage: serverConfig.key_storage_enabled, byokKeys });
  const [draft, setDraft] = useState(projectConfig);
  const [topics, setTopics] = useState('');
  const [saving, setSaving] = useState('');
  useEffect(() => {
    setDraft(projectConfig);
    setTopics((projectConfig.brandContext?.topics || []).join(', '));
  }, [projectConfig]);

  const setContext = (key, value) => setDraft((d) => ({ ...d, brandContext: { ...(d.brandContext || {}), [key]: value } }));
  const save = async (section, next) => {
    setSaving(section);
    try {
      await onSaveConfig(next);
    } finally {
      setSaving('');
    }
  };
  const ctx = draft.brandContext || {};

  return (
    <>
      <PageHeader title="Project settings" description={`Configuration for ${project.brand_name}.`} />

      <div className="settings">
        <Card
          title="Brand identity"
          description="How PromptPulse recognises your brand in answers and sources."
          actions={
            <Button variant="secondary" size="sm" icon={Pencil} onClick={onEditProject}>
              Edit
            </Button>
          }
        >
          <dl className="facts">
            <div>
              <dt>Brand name</dt>
              <dd>{project.brand_name}</dd>
            </div>
            <div>
              <dt>Main website</dt>
              <dd>
                <TagList items={(project.domain || []).slice(0, 1)} empty="None set, so your site can’t be spotted in sources." />
              </dd>
            </div>
            <div>
              <dt>Other domains</dt>
              <dd>
                <TagList items={(project.domain || []).slice(1)} empty="None" />
              </dd>
            </div>
            <div>
              <dt>Other brand names</dt>
              <dd>
                <TagList items={project.aliases} empty="None" />
              </dd>
            </div>
            <div>
              <dt>Known competitors</dt>
              <dd>
                <TagList items={project.competitors} empty="None" />
              </dd>
            </div>
          </dl>
        </Card>

        <Card title="Brand context" description="Background used when generating and analysing prompts.">
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              save('context', { ...draft, brandContext: { ...ctx, topics: splitList(topics) } });
            }}
          >
            <Field label="Description">
              <textarea className="input" rows={3} value={ctx.description || ''} onChange={(e) => setContext('description', e.target.value)} placeholder="What the brand offers and what sets it apart." />
            </Field>
            <div className="form-grid">
              <Field label="Industry">
                <input className="input" value={ctx.industry || ''} onChange={(e) => setContext('industry', e.target.value)} placeholder="Consumer audio" />
              </Field>
              <Field label="Primary market">
                <input className="input" value={ctx.market || ''} onChange={(e) => setContext('market', e.target.value)} placeholder="India" />
              </Field>
              <Field label="Audience">
                <input className="input" value={ctx.audience || ''} onChange={(e) => setContext('audience', e.target.value)} placeholder="Frequent travellers" />
              </Field>
              <Field label="Topics" hint="Comma separated">
                <input className="input" value={topics} onChange={(e) => setTopics(e.target.value)} placeholder="ANC, battery life" />
              </Field>
            </div>
            <div className="form-foot">
              <span />
              <Button type="submit" loading={saving === 'context'}>
                Save context
              </Button>
            </div>
          </form>
        </Card>

        <Card title="Engines and schedule" description="Engines used by default when you start a tracking cycle, and for scheduled runs.">
          <EngineGrid
            selected={draft.models || []}
            onChange={(models) => setDraft((d) => ({ ...d, models }))}
            supportedModels={supportedModels}
            byokKeys={byokKeys}
            trial={trial}
          />
          <ScheduleFields draft={draft} setDraft={setDraft} blocker={blocker} schedulesRunning={serverConfig.schedules_running} onNavigate={onNavigate} />
          <div className="form-foot">
            <span className="muted small">
              {(draft.models || []).length} {(draft.models || []).length === 1 ? 'engine' : 'engines'} selected
            </span>
            <Button onClick={() => save('engines', draft)} loading={saving === 'engines'} disabled={!(draft.models || []).length}>
              Save
            </Button>
          </div>
        </Card>

        <Card
          title="Delete project"
          description="Removes this project with all prompts, runs and analysis. This can’t be undone."
          className="card-danger card-compact"
          actions={
            <Button variant="danger" icon={Trash2} onClick={onDeleteProject}>
              Delete project
            </Button>
          }
        />
      </div>
    </>
  );
}

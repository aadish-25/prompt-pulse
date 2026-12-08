import { useEffect, useState } from 'react';
import { Pencil, Trash2 } from 'lucide-react';
import { Badge, Button, Card, Field, PageHeader } from '../components/common/ui';
import { EngineGrid } from '../components/EngineGrid';
import { splitList } from '../utils/formatters';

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

export function SettingsPage({ project, projectConfig, supportedModels, byokKeys, trial, onSaveConfig, onEditProject, onDeleteProject }) {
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
              <dt>Domains</dt>
              <dd>
                <TagList items={project.domain} empty="None set — your site can’t be detected in sources." />
              </dd>
            </div>
            <div>
              <dt>Aliases</dt>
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

        <Card title="Engines & schedule" description="Engines used by default when you start a tracking cycle.">
          <EngineGrid
            selected={draft.models || []}
            onChange={(models) => setDraft((d) => ({ ...d, models }))}
            supportedModels={supportedModels}
            byokKeys={byokKeys}
            trial={trial}
          />
          <div className="form-grid form-grid-tight">
            <Field label="Frequency">
              <select className="input" value={draft.frequency || 'manual'} onChange={(e) => setDraft((d) => ({ ...d, frequency: e.target.value }))}>
                <option value="manual">Manual only</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </Field>
            {draft.frequency !== 'manual' && (
              <Field label="Time of day">
                <input className="input" type="time" value={draft.scheduleTime || '09:00'} onChange={(e) => setDraft((d) => ({ ...d, scheduleTime: e.target.value }))} />
              </Field>
            )}
          </div>
          {draft.frequency !== 'manual' && (
            <p className="note">
              <Badge tone="warn">Heads up</Badge> The schedule is saved, but automatic runs need a scheduler service that this deployment doesn’t run yet.
            </p>
          )}
          <div className="form-foot">
            <span className="muted small">{(draft.models || []).length} engines selected</span>
            <Button onClick={() => save('engines', draft)} loading={saving === 'engines'} disabled={!(draft.models || []).length}>
              Save engines & schedule
            </Button>
          </div>
        </Card>

        <Card title="Delete project" className="card-danger">
          <div className="form-foot">
            <p className="muted">Removes this project with all prompts, runs and analysis. This can’t be undone.</p>
            <Button variant="danger" icon={Trash2} onClick={onDeleteProject}>
              Delete project
            </Button>
          </div>
        </Card>
      </div>
    </>
  );
}

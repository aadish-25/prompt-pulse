import { useState } from 'react';
import { Modal } from '../common/Modal';
import { Button, Field } from '../common/ui';
import { EngineGrid } from '../EngineGrid';
import { DEFAULT_ENGINE } from '../../constants/providers';

const STEPS = ['Brand', 'Context', 'Engines'];

export function CreateProjectModal({ onClose, onSubmit, supportedModels, byokKeys, trial }) {
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ brand_name: '', domain: '', aliases: '', competitors: '', description: '', industry: '', market: '', audience: '', topics: '' });
  const [models, setModels] = useState([DEFAULT_ENGINE]);
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const canContinue = step !== 0 || (form.brand_name.trim() && form.domain.trim());

  const submit = async () => {
    setBusy(true);
    try {
      await onSubmit({ form, config: { models, frequency: 'manual', scheduleTime: '09:00' } });
    } finally {
      setBusy(false);
    }
  };

  const footer = (
    <>
      <ol className="steps" aria-label="Progress">
        {STEPS.map((s, i) => (
          <li key={s} aria-current={i === step ? 'step' : undefined} className={i < step ? 'is-done' : undefined}>
            {s}
          </li>
        ))}
      </ol>
      {step > 0 && (
        <Button variant="secondary" onClick={() => setStep((s) => s - 1)}>
          Back
        </Button>
      )}
      {step < STEPS.length - 1 ? (
        <Button type="submit" form="create-project" disabled={!canContinue}>
          Continue
        </Button>
      ) : (
        <Button type="submit" form="create-project" loading={busy} disabled={!models.length}>
          Create project
        </Button>
      )}
    </>
  );

  return (
    <Modal title="New project" subtitle="One project tracks one brand." onClose={onClose} footer={footer} size="lg">
      <form
        id="create-project"
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (step < STEPS.length - 1) setStep((s) => s + 1);
          else submit();
        }}
      >
        {step === 0 && (
          <>
            <div className="form-grid">
              <Field label="Brand name">
                <input className="input" autoFocus required value={form.brand_name} onChange={set('brand_name')} placeholder="Northstar Audio" />
              </Field>
              <Field label="Website" hint="Used to spot your site in sources">
                <input className="input" required value={form.domain} onChange={set('domain')} placeholder="northstaraudio.com" />
              </Field>
            </div>
            <Field label="Other names" hint="Comma separated, optional">
              <input className="input" value={form.aliases} onChange={set('aliases')} placeholder="Northstar, NSA" />
            </Field>
            <Field label="Competitors" hint="Comma separated, optional">
              <input className="input" value={form.competitors} onChange={set('competitors')} placeholder="Sony, Bose" />
            </Field>
          </>
        )}
        {step === 1 && (
          <>
            <p className="muted small">Optional, but it makes suggested prompts and analysis sharper. You can change it later in Settings.</p>
            <Field label="Description">
              <textarea className="input" rows={2} autoFocus value={form.description} onChange={set('description')} placeholder="What the brand offers and what sets it apart." />
            </Field>
            <div className="form-grid">
              <Field label="Industry">
                <input className="input" value={form.industry} onChange={set('industry')} placeholder="Consumer audio" />
              </Field>
              <Field label="Primary market">
                <input className="input" value={form.market} onChange={set('market')} placeholder="India" />
              </Field>
              <Field label="Audience">
                <input className="input" value={form.audience} onChange={set('audience')} placeholder="Frequent travellers" />
              </Field>
              <Field label="Topics" hint="Comma separated">
                <input className="input" value={form.topics} onChange={set('topics')} placeholder="ANC, battery life" />
              </Field>
            </div>
          </>
        )}
        {step === 2 && (
          <>
            <p className="muted small">Pick the engines to track. Greyed-out engines need your own API key (Profile → API keys).</p>
            <EngineGrid selected={models} onChange={setModels} supportedModels={supportedModels} byokKeys={byokKeys} trial={trial} />
            <p className="muted small">We’ll add three starter prompts so you can run right away.</p>
          </>
        )}
      </form>
    </Modal>
  );
}

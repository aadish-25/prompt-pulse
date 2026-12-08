import { useState } from 'react';
import { Modal } from '../common/Modal';
import { Button, Field } from '../common/ui';
import { EngineGrid } from '../EngineGrid';
import { DEFAULT_ENGINE } from '../../constants/providers';
import { ScheduleFields, scheduleBlocker } from '../../pages/SettingsPage';

const STEP_TITLES = ['Your brand', 'About it (optional)', 'Engines and runs'];

export function CreateProjectModal({ onClose, onSubmit, supportedModels, byokKeys = {}, trial, isAdmin = false, serverConfig = {} }) {
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    brand_name: '',
    domain: '',
    other_domains: '',
    aliases: '',
    competitors: '',
    description: '',
    industry: '',
    market: '',
    audience: '',
    topics: '',
  });
  const [models, setModels] = useState([DEFAULT_ENGINE]);
  const [schedule, setSchedule] = useState({ frequency: 'manual', scheduleTime: '09:00' });
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const last = step === STEP_TITLES.length - 1;
  const canContinue = step !== 0 || (form.brand_name.trim() && form.domain.trim());
  const blocker = scheduleBlocker({ isAdmin, keyStorage: serverConfig.key_storage_enabled, byokKeys });

  const submit = async () => {
    setBusy(true);
    try {
      await onSubmit({ form, config: { models, frequency: blocker ? 'manual' : schedule.frequency, scheduleTime: schedule.scheduleTime } });
    } finally {
      setBusy(false);
    }
  };

  const footer = (
    <>
      <div className="stepper" aria-label={`Step ${step + 1} of ${STEP_TITLES.length}`}>
        <span className="stepper-label">
          Step {step + 1} of {STEP_TITLES.length}: {STEP_TITLES[step]}
        </span>
        <span className="stepper-track" aria-hidden>
          <span style={{ width: `${((step + 1) / STEP_TITLES.length) * 100}%` }} />
        </span>
      </div>
      {step > 0 && (
        <Button variant="secondary" onClick={() => setStep((s) => s - 1)}>
          Back
        </Button>
      )}
      {last ? (
        <Button type="submit" form="create-project" loading={busy} disabled={!models.length}>
          Create project
        </Button>
      ) : (
        <Button type="submit" form="create-project" disabled={!canContinue}>
          Next
        </Button>
      )}
    </>
  );

  return (
    <Modal title="Track a new brand" subtitle="Three quick steps. You can change everything later." onClose={onClose} footer={footer} size="lg">
      <form
        id="create-project"
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!last) setStep((s) => s + 1);
          else submit();
        }}
      >
        {step === 0 && (
          <>
            <div className="form-grid">
              <Field label="Brand name">
                <input className="input" autoFocus required value={form.brand_name} onChange={set('brand_name')} placeholder="Lenovo" />
              </Field>
              <Field label="Main website" hint="Your site is highlighted wherever it appears in sources">
                <input className="input" required value={form.domain} onChange={set('domain')} placeholder="lenovo.com" />
              </Field>
            </div>
            <Field label="Other domains" hint="Optional, comma separated. Regional sites and shops count as yours too.">
              <input className="input" value={form.other_domains} onChange={set('other_domains')} placeholder="lenovo.in, shop.lenovo.com" />
            </Field>
            <Field label="Other brand names" hint="Optional, comma separated. Product lines or short names answers might use.">
              <input className="input" value={form.aliases} onChange={set('aliases')} placeholder="ThinkPad, Legion" />
            </Field>
            <Field label="Competitors" hint="Optional, comma separated">
              <input className="input" value={form.competitors} onChange={set('competitors')} placeholder="Dell, HP, Asus" />
            </Field>
          </>
        )}
        {step === 1 && (
          <>
            <p className="muted small">This sharpens suggested prompts and the analysis. Skip it if you like.</p>
            <Field label="Description">
              <textarea className="input" rows={2} autoFocus value={form.description} onChange={set('description')} placeholder="What the brand offers and what sets it apart." />
            </Field>
            <div className="form-grid">
              <Field label="Industry">
                <input className="input" value={form.industry} onChange={set('industry')} placeholder="Laptops and PCs" />
              </Field>
              <Field label="Primary market">
                <input className="input" value={form.market} onChange={set('market')} placeholder="India" />
              </Field>
              <Field label="Audience">
                <input className="input" value={form.audience} onChange={set('audience')} placeholder="Students and professionals" />
              </Field>
              <Field label="Topics" hint="Comma separated">
                <input className="input" value={form.topics} onChange={set('topics')} placeholder="battery life, gaming" />
              </Field>
            </div>
          </>
        )}
        {step === 2 && (
          <>
            <p className="muted small">Pick the engines to track. Greyed-out engines need your own API key (Profile, API keys).</p>
            <EngineGrid selected={models} onChange={setModels} supportedModels={supportedModels} byokKeys={byokKeys} trial={trial} />
            <ScheduleFields draft={schedule} setDraft={setSchedule} blocker={blocker} schedulesRunning />
            <p className="muted small">We’ll add three starter prompts so you can run right away.</p>
          </>
        )}
      </form>
    </Modal>
  );
}

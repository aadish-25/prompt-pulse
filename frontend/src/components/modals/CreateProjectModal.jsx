import { useState } from 'react';
import { ArrowRight, Check, KeyRound, Plus } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { ProviderMark } from '../common/ProviderMark';
import { PROVIDER_PRESETS } from '../../constants/providers';

export function CreateProjectModal({ onClose, onSubmit }) {
  const [projectStep, setProjectStep] = useState(1);
  const [projectForm, setProjectForm] = useState({
    brand_name: '',
    domain: '',
    aliases: '',
    competitors: '',
    description: '',
    industry: '',
    market: '',
    audience: '',
    topics: '',
  });
  const [projectConfig, setProjectConfig] = useState({
    frequency: 'manual',
    models: ['OR: openai/gpt-4o-mini'],
    autoRun: false,
    scheduleTime: '09:00',
  });

  const handleCreate = () => {
    onSubmit({ form: projectForm, config: projectConfig });
  };

  return (
    <Modal
      title="Set up a brand workspace"
      subtitle={`Step ${projectStep} of 3 · Configure the identity and engines you want to track.`}
      onClose={onClose}
      wide
    >
      <div className="onboarding-progress">
        <i style={{ width: `${(projectStep / 3) * 100}%` }} />
      </div>

      {projectStep === 1 && (
        <div className="project-wizard">
          <div className="wizard-intro">
            <span className="wizard-step">01 / BRAND IDENTITY</span>
            <h3>Tell us what to look for.</h3>
            <p>These details help PromptPulse recognise your brand across AI-generated answers and cited sources.</p>
          </div>
          <div className="form-grid project-identity-grid">
            <label>
              Brand name <b>*</b>
              <input
                value={projectForm.brand_name}
                onChange={(e) => setProjectForm({ ...projectForm, brand_name: e.target.value })}
                placeholder="e.g. Northstar Audio"
                autoFocus
              />
            </label>
            <label>
              Primary website <b>*</b>
              <input
                value={projectForm.domain}
                onChange={(e) => setProjectForm({ ...projectForm, domain: e.target.value })}
                placeholder="northstaraudio.com"
              />
            </label>
            <label>
              Industry / category
              <input
                value={projectForm.industry}
                onChange={(e) => setProjectForm({ ...projectForm, industry: e.target.value })}
                placeholder="Consumer electronics"
              />
            </label>
            <label>
              Primary market
              <input
                value={projectForm.market}
                onChange={(e) => setProjectForm({ ...projectForm, market: e.target.value })}
                placeholder="India, United States, Global…"
              />
            </label>
            <label className="identity-wide">
              Brand description
              <textarea
                rows="2"
                value={projectForm.description}
                onChange={(e) => setProjectForm({ ...projectForm, description: e.target.value })}
                placeholder="What does your brand offer, and what makes it distinct?"
              />
            </label>
            <label>
              Target audience
              <input
                value={projectForm.audience}
                onChange={(e) => setProjectForm({ ...projectForm, audience: e.target.value })}
                placeholder="Students, professionals, SMBs…"
              />
            </label>
            <label>
              Core topics / product areas <span className="field-hint">Comma separated</span>
              <input
                value={projectForm.topics}
                onChange={(e) => setProjectForm({ ...projectForm, topics: e.target.value })}
                placeholder="wireless audio, travel, ANC"
              />
            </label>
            <label>
              Brand aliases <span className="field-hint">Optional · comma separated</span>
              <input
                value={projectForm.aliases}
                onChange={(e) => setProjectForm({ ...projectForm, aliases: e.target.value })}
                placeholder="Northstar, Northstar Audio Co."
              />
            </label>
            <label>
              Known competitors <span className="field-hint">Optional · comma separated</span>
              <input
                value={projectForm.competitors}
                onChange={(e) => setProjectForm({ ...projectForm, competitors: e.target.value })}
                placeholder="Acme Audio, Soundhaus"
              />
            </label>
          </div>
          <div className="wizard-footer">
            <span>* Required fields</span>
            <Button
              icon={ArrowRight}
              onClick={() => setProjectStep(2)}
              disabled={!projectForm.brand_name.trim() || !projectForm.domain.trim()}
            >
              Continue to AI engines
            </Button>
          </div>
        </div>
      )}

      {projectStep === 2 && (
        <div className="project-wizard">
          <div className="wizard-intro">
            <span className="wizard-step">02 / AI ENGINES</span>
            <h3>Choose where your brand should appear.</h3>
            <p>Select the AI engines you want to include in each tracking cycle. You can change this later in settings.</p>
          </div>
          <div className="provider-choice-grid">
            {PROVIDER_PRESETS.map((provider) => (
              <button
                key={provider.id}
                type="button"
                className={`provider-choice ${
                  projectConfig.models.includes(provider.model) ? 'provider-choice-active' : ''
                }`}
                onClick={() =>
                  setProjectConfig((old) => ({
                    ...old,
                    models: old.models.includes(provider.model)
                      ? old.models.filter((x) => x !== provider.model)
                      : [...old.models, provider.model],
                  }))
                }
              >
                <ProviderMark provider={provider} />
                <span>
                  <strong>{provider.name}</strong>
                  <small>{provider.route} connection</small>
                </span>
                <i>
                  {projectConfig.models.includes(provider.model) ? <Check size={15} /> : <Plus size={15} />}
                </i>
              </button>
            ))}
          </div>
          <div className="wizard-key-note">
            <KeyRound size={16} />
            <span>
              Provider credentials belong to your account. Add or update them under My Profile → Provider API keys. You can configure engines here without entering credentials during project setup.
            </span>
          </div>
          <div className="wizard-footer">
            <Button variant="secondary" onClick={() => setProjectStep(1)}>
              Back
            </Button>
            <Button
              icon={ArrowRight}
              onClick={() => setProjectStep(3)}
              disabled={!projectConfig.models.length}
            >
              Set tracking schedule
            </Button>
          </div>
        </div>
      )}

      {projectStep === 3 && (
        <div className="project-wizard">
          <div className="wizard-intro">
            <span className="wizard-step">03 / TRACKING SCHEDULE</span>
            <h3>Choose how often to check.</h3>
            <p>Choose a preferred cadence for this project. Automated tracking runs automatically on schedule; manual runs remain available anytime.</p>
          </div>
          <div className="schedule-options">
            {[
              { id: 'manual', title: 'Manual only', desc: 'Run a tracking cycle whenever you choose.' },
              { id: 'daily', title: 'Every day', desc: 'Automatically check your brand once per day.' },
              { id: 'weekly', title: 'Every week', desc: 'A weekly pulse across your selected AI engines.' },
              { id: 'monthly', title: 'Every month', desc: 'A monthly snapshot of your AI visibility.' },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                className={`schedule-option ${
                  projectConfig.frequency === item.id ? 'schedule-option-active' : ''
                }`}
                onClick={() =>
                  setProjectConfig((old) => ({
                    ...old,
                    frequency: item.id,
                    autoRun: item.id !== 'manual',
                  }))
                }
              >
                <span className="schedule-radio" />
                <span>
                  <strong>{item.title}</strong>
                  <small>{item.desc}</small>
                </span>
              </button>
            ))}
          </div>
          {projectConfig.frequency !== 'manual' && (
            <label className="schedule-time-field">
              Preferred run time
              <input
                type="time"
                value={projectConfig.scheduleTime || '09:00'}
                onChange={(e) =>
                  setProjectConfig((old) => ({ ...old, scheduleTime: e.target.value }))
                }
              />
            </label>
          )}
          <div className="wizard-summary">
            <strong>Workspace summary</strong>
            <span>
              {projectForm.brand_name} · {projectConfig.models.length} AI engines ·{' '}
              {projectConfig.frequency === 'manual'
                ? 'Manual runs'
                : `${projectConfig.frequency} schedule`}
            </span>
          </div>
          <div className="wizard-footer">
            <Button variant="secondary" onClick={() => setProjectStep(2)}>
              Back
            </Button>
            <Button icon={Check} onClick={handleCreate}>
              Create workspace
            </Button>
          </div>
        </div>
      )}
    </Modal>
  );
}

export default CreateProjectModal;

import { Activity, AlertTriangle, Check, Gauge, Globe2, ShieldCheck, Trash2 } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Button } from '../components/common/Button';
import { ProviderMark } from '../components/common/ProviderMark';
import { PROVIDER_PRESETS } from '../constants/providers';

export function SettingsPage({
  project,
  canViewDiagnostics,
  projectConfig,
  setProjectConfig,
  onSaveProjectConfig,
  onDeleteProject,
  onEditProject,
  onNavigate,
}) {
  return (
    <>
      <SectionHeading
        eyebrow="WORKSPACE CONFIGURATION"
        title="Project Settings"
        description="Configure the brand identity, context, AI engines and tracking schedule for the selected project."
        action={
          canViewDiagnostics && (
            <Button
              variant="secondary"
              icon={Gauge}
              onClick={() => onNavigate('diagnostics')}
            >
              Diagnostics
            </Button>
          )
        }
      />

      <div className="settings-layout">
        <div className="settings-main">
          <section className="panel settings-panel">
            <div className="settings-section-head">
              <div>
                <h2>Brand identity</h2>
                <p>These details are used to identify your brand in AI-generated answers.</p>
              </div>
              <button
                type="button"
                className="button button-secondary button-small"
                onClick={onEditProject}
              >
                Edit brand identity
              </button>
            </div>
            <div className="settings-field-grid">
              <div>
                <span>Brand name</span>
                <strong>{project.brand_name}</strong>
              </div>
              <div>
                <span>Project ID</span>
                <strong>#{project.id}</strong>
              </div>
              <div className="settings-field-full">
                <span>Website domains</span>
                <div className="tag-list">
                  {project.domain?.length ? (
                    project.domain.map((d) => <span key={d}>{d}</span>)
                  ) : (
                    <em>No domains configured</em>
                  )}
                </div>
              </div>
              <div className="settings-field-full">
                <span>Brand aliases</span>
                <div className="tag-list">
                  {project.aliases?.length ? (
                    project.aliases.map((d) => <span key={d}>{d}</span>)
                  ) : (
                    <em>No aliases configured</em>
                  )}
                </div>
              </div>
              <div className="settings-field-full">
                <span>Known competitors</span>
                <div className="tag-list">
                  {project.competitors?.length ? (
                    project.competitors.map((d) => <span key={d}>{d}</span>)
                  ) : (
                    <em>No competitors configured</em>
                  )}
                </div>
              </div>
            </div>
          </section>

          <section className="panel settings-panel">
            <div className="settings-section-head">
              <div>
                <h2>Brand context</h2>
                <p>Give the analysis engine useful category, market and audience context for this project.</p>
              </div>
              <Globe2 size={19} />
            </div>
            <div className="form-stack brand-context-form">
              <label>
                Brand description
                <textarea
                  rows="3"
                  value={projectConfig?.brandContext?.description || ''}
                  onChange={(e) =>
                    setProjectConfig((old) => ({
                      ...old,
                      brandContext: {
                        ...(old.brandContext || {}),
                        description: e.target.value,
                      },
                    }))
                  }
                  placeholder="What does the brand offer, and what makes it distinct?"
                />
              </label>
              <div className="form-grid">
                <label>
                  Industry / category
                  <input
                    value={projectConfig?.brandContext?.industry || ''}
                    onChange={(e) =>
                      setProjectConfig((old) => ({
                        ...old,
                        brandContext: {
                          ...(old.brandContext || {}),
                          industry: e.target.value,
                        },
                      }))
                    }
                    placeholder="Consumer electronics"
                  />
                </label>
                <label>
                  Primary market
                  <input
                    value={projectConfig?.brandContext?.market || ''}
                    onChange={(e) =>
                      setProjectConfig((old) => ({
                        ...old,
                        brandContext: {
                          ...(old.brandContext || {}),
                          market: e.target.value,
                        },
                      }))
                    }
                    placeholder="India, Global…"
                  />
                </label>
                <label>
                  Target audience
                  <input
                    value={projectConfig?.brandContext?.audience || ''}
                    onChange={(e) =>
                      setProjectConfig((old) => ({
                        ...old,
                        brandContext: {
                          ...(old.brandContext || {}),
                          audience: e.target.value,
                        },
                      }))
                    }
                    placeholder="Students, professionals…"
                  />
                </label>
                <label>
                  Core topics / product areas
                  <input
                    value={(projectConfig?.brandContext?.topics || []).join(', ')}
                    onChange={(e) =>
                      setProjectConfig((old) => ({
                        ...old,
                        brandContext: {
                          ...(old.brandContext || {}),
                          topics: e.target.value
                            .split(',')
                            .map((x) => x.trim())
                            .filter(Boolean),
                        },
                      }))
                    }
                    placeholder="wireless audio, travel, ANC"
                  />
                </label>
              </div>
              <div className="settings-actions">
                <Button icon={Check} onClick={onSaveProjectConfig}>
                  Save brand context
                </Button>
              </div>
              <div className="settings-note">
                <ShieldCheck size={15} /> Brand context is saved to this project and shared by its tracking and analysis workflows.
              </div>
            </div>
          </section>

          <section className="panel settings-panel">
            <div className="settings-section-head">
              <div>
                <h2>Tracking engines & schedule</h2>
                <p>Choose the AI engines included in every new tracking cycle and how often the project should run.</p>
              </div>
              <Activity size={19} />
            </div>
            <div className="settings-provider-grid">
              {PROVIDER_PRESETS.map((provider) => (
                <label key={provider.id}>
                  <input
                    type="checkbox"
                    checked={(projectConfig?.models || []).includes(provider.model)}
                    onChange={(e) =>
                      setProjectConfig((old) => ({
                        ...old,
                        models: e.target.checked
                          ? [...(old.models || []), provider.model]
                          : (old.models || []).filter((x) => x !== provider.model),
                      }))
                    }
                  />
                  <ProviderMark provider={provider} />
                  <strong>{provider.name}</strong>
                </label>
              ))}
            </div>
            <div className="settings-schedule-row">
              <label>
                Automatic tracking frequency
                <select
                  value={projectConfig?.frequency || 'manual'}
                  onChange={(e) =>
                    setProjectConfig((old) => ({
                      ...old,
                      frequency: e.target.value,
                      autoRun: e.target.value !== 'manual',
                    }))
                  }
                >
                  <option value="manual">Manual only</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </label>
              <label>
                Preferred run time
                <input
                  type="time"
                  value={projectConfig?.scheduleTime || '09:00'}
                  onChange={(e) =>
                    setProjectConfig((old) => ({
                      ...old,
                      scheduleTime: e.target.value,
                    }))
                  }
                />
              </label>
              <span>
                {projectConfig?.frequency === 'manual'
                  ? 'No automatic runs configured.'
                  : `Recurring tracking runs ${projectConfig?.frequency} at ${
                      projectConfig?.scheduleTime || '09:00'
                    }.`}
              </span>
            </div>
            <div className="settings-actions">
              <Button icon={Check} onClick={onSaveProjectConfig}>
                Save tracking preferences
              </Button>
            </div>
            <div className="settings-note">
              <ShieldCheck size={15} /> Engine and schedule preferences are stored with this project.
            </div>
          </section>
        </div>

        <aside className="settings-aside">
          <section className="panel danger-zone">
            <div className="settings-section-head">
              <div>
                <h2>Danger zone</h2>
                <p>Permanent project actions</p>
              </div>
              <AlertTriangle size={18} />
            </div>
            <p>
              Deleting this project permanently removes its prompts, tracking batches, executions and associated analysis.
            </p>
            <Button variant="danger" icon={Trash2} onClick={onDeleteProject}>
              Delete project
            </Button>
          </section>
        </aside>
      </div>
    </>
  );
}

export default SettingsPage;

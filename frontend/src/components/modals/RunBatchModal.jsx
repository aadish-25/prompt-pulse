import { useState } from 'react';
import { ArrowRight, Check, Play, ShieldCheck, Activity } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { ProviderMark } from '../common/ProviderMark';
import { PROVIDER_PRESETS } from '../../constants/providers';

export function RunBatchModal({
  activePromptsCount,
  selectedModels,
  setSelectedModels,
  models,
  selectedModel,
  quota,
  activeBatch,
  onStart,
  onNavigate,
  onClose,
}) {
  const [rounds, setRounds] = useState(1);
  const [fallbackModel, setFallbackModel] = useState(selectedModel || '');

  const handleStart = () => {
    onStart({ rounds, model: fallbackModel });
  };

  return (
    <Modal
      title="Start a tracking cycle"
      subtitle={`Run all ${activePromptsCount} active prompts across every selected AI engine.`}
      onClose={onClose}
      wide
    >
      <div className="run-setup">
        <div className="run-setup-summary">
          <div>
            <span>Active prompts</span>
            <strong>{activePromptsCount}</strong>
          </div>
          <div>
            <span>AI engines</span>
            <strong>{selectedModels.length}</strong>
          </div>
          <div>
            <span>Estimated executions</span>
            <strong>{activePromptsCount * selectedModels.length * rounds}</strong>
          </div>
        </div>

        <div className="run-setup-heading">
          <h3>AI engines in this cycle</h3>
          <div className="run-setup-links">
            <button type="button" onClick={() => onNavigate('settings')}>
              Manage engines <ArrowRight size={13} />
            </button>
            <button type="button" onClick={() => onNavigate('profile')}>
              API keys <ArrowRight size={13} />
            </button>
          </div>
        </div>

        <div className="provider-run-grid">
          {PROVIDER_PRESETS.map((provider) => {
            const isSelected = selectedModels.includes(provider.model);
            return (
              <button
                key={provider.id}
                type="button"
                className={`provider-run-choice ${isSelected ? 'selected' : ''}`}
                onClick={() => {
                  const next = isSelected
                    ? selectedModels.filter((x) => x !== provider.model)
                    : [...selectedModels, provider.model];
                  setSelectedModels(next);
                }}
              >
                <ProviderMark provider={provider} />
                <span>
                  <strong>{provider.name}</strong>
                  <small>{provider.route}</small>
                </span>
                <i>{isSelected ? <Check size={15} /> : null}</i>
              </button>
            );
          })}
        </div>

        <div className="form-grid run-options">
          <label>
            Rounds per prompt
            <select
              value={rounds}
              onChange={(e) => setRounds(Number(e.target.value))}
            >
              {[1, 2, 3].map((n) => (
                <option value={n} key={n}>
                  {n} {n === 1 ? 'round' : 'rounds'}
                </option>
              ))}
            </select>
          </label>
          <label>
            Fallback model
            <select
              value={fallbackModel || selectedModel}
              onChange={(e) => setFallbackModel(e.target.value)}
            >
              {(models?.supported_models || []).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="run-engine-note">
          <Activity size={16} />
          <span>
            Runs your active prompts across all selected AI engines with real-time progress tracking.
          </span>
        </div>

        {quota && !quota.is_unlimited && (
          <div className="quota-warning">
            <ShieldCheck size={16} />
            <span>
              {quota.remaining} free executions remaining. Your current quota may not cover all selected engines and prompts.
            </span>
          </div>
        )}

        <div className="modal-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            icon={Play}
            onClick={handleStart}
            disabled={!activePromptsCount || !selectedModels.length || !!activeBatch}
          >
            Start {selectedModels.length} engine cycle
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export default RunBatchModal;

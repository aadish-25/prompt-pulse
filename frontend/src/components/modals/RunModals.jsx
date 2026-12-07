import { useState } from 'react';
import { Play, Trash2 } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button, Field, StatusPill } from '../common/ui';
import { EngineGrid } from '../EngineGrid';
import { RunEvidence } from '../RunEvidence';
import { engineAvailability, PROVIDER_PRESETS, shortModel } from '../../constants/providers';
import { dateTime, seconds } from '../../utils/formatters';

export function RunCycleModal({ activePrompts, defaultModels, supportedModels, byokKeys, quota, onStart, onClose, onNavigate }) {
  const usable = (m) => {
    const preset = PROVIDER_PRESETS.find((p) => p.model === m);
    return preset ? engineAvailability(preset, supportedModels, byokKeys).available : supportedModels.includes(m);
  };
  const [models, setModels] = useState(() => (defaultModels || []).filter(usable));
  const [rounds, setRounds] = useState(1);
  const [busy, setBusy] = useState(false);
  const total = activePrompts * models.length * rounds;
  const ownKeysCoverAll = models.length > 0 && models.every((m) => {
    const p = PROVIDER_PRESETS.find((x) => x.model === m);
    return p && byokKeys[p.keyProvider];
  });
  const overQuota = quota && !quota.is_unlimited && !ownKeysCoverAll && total > quota.remaining;

  return (
    <Modal
      title="Run tracking"
      subtitle="Send every active prompt to each selected engine."
      onClose={onClose}
      size="lg"
      footer={
        <>
          <span className="muted small num modal-foot-note">
            {activePrompts} prompts × {models.length} engines{rounds > 1 ? ` × ${rounds} rounds` : ''} = <strong>{total} runs</strong>
          </span>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            icon={Play}
            loading={busy}
            disabled={!total || overQuota}
            onClick={async () => {
              setBusy(true);
              try {
                await onStart({ rounds, models });
              } finally {
                setBusy(false);
              }
            }}
          >
            Start {total || ''} runs
          </Button>
        </>
      }
    >
      {!activePrompts && <p className="alert alert-error">No active prompts. Activate or add prompts first.</p>}
      <EngineGrid selected={models} onChange={setModels} supportedModels={supportedModels} byokKeys={byokKeys} />
      <div className="form-grid form-grid-tight">
        <Field label="Rounds per prompt" hint="Repeat to smooth out randomness">
          <select className="input" value={rounds} onChange={(e) => setRounds(Number(e.target.value))}>
            {[1, 2, 3].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {overQuota && (
        <p className="alert alert-error">
          This needs {total} runs but you have {quota.remaining} free runs left.{' '}
          <button type="button" className="link" onClick={() => onNavigate('profile')}>
            Add your own API keys
          </button>{' '}
          or select fewer engines.
        </p>
      )}
    </Modal>
  );
}

export function RunDetailModal({ run, ownDomains, onClose, onDelete }) {
  return (
    <Modal
      title={run.prompt_text || `Prompt #${run.prompt_id}`}
      subtitle={`${shortModel(run.model) || 'Unknown engine'} · ${dateTime(run.created_at)} · ${seconds(run.duration_ms)}`}
      onClose={onClose}
      size="lg"
      footer={
        <>
          <StatusPill status={run.status} />
          <span className="modal-foot-note" />
          <Button variant="ghost" icon={Trash2} onClick={onDelete}>
            Delete run
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </>
      }
    >
      <RunEvidence run={run} ownDomains={ownDomains} />
    </Modal>
  );
}

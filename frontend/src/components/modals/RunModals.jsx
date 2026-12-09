import { useState } from 'react';
import { Play, Trash2 } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button, Field, Spinner, StatusPill, Tabs } from '../common/ui';
import { apiGetExecution } from '../../services/api';
import { useProjectQuery } from '../../hooks/useProjectQuery';
import { EngineGrid } from '../EngineGrid';
import { RunEvidence } from '../RunEvidence';
import { engineAvailability, ownKeysCoverRun, PROVIDER_PRESETS, shortModel } from '../../constants/providers';
import { cx, dateTime, seconds } from '../../utils/formatters';

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/**
 * Starts a tracking cycle. On the free trial a run is capped (prompts, engines, one
 * round) and uses one of the account's free runs however small it is, so the dialog
 * says so and lets the user pick which prompts go in.
 */
export function RunCycleModal({ prompts = [], defaultModels, supportedModels, byokKeys, trial, onStart, onClose, onNavigate }) {
  const usable = (m) => {
    const preset = PROVIDER_PRESETS.find((p) => p.model === m);
    return preset ? engineAvailability(preset, supportedModels, byokKeys, trial).available : supportedModels.includes(m);
  };
  const onTrialPlan = Boolean(trial && !trial.is_unlimited);
  const engineCap = onTrialPlan ? trial.engines_per_run : 0;
  const promptCap = onTrialPlan ? trial.prompts_per_run : 0;

  const [models, setModels] = useState(() => {
    const picked = (defaultModels || []).filter(usable);
    return engineCap ? picked.slice(0, engineCap) : picked;
  });
  const [promptIds, setPromptIds] = useState(() => prompts.slice(0, promptCap || prompts.length).map((p) => p.id));
  const [rounds, setRounds] = useState(1);
  const [busy, setBusy] = useState(false);
  // 'all' sends every active prompt; 'pick' is a one-off run of the ticked prompts.
  const [scope, setScope] = useState('all');

  const trialRun = onTrialPlan && !ownKeysCoverRun(models, byokKeys);
  const picking = trialRun ? prompts.length > promptCap : scope === 'pick';
  const choosePrompts = picking;
  const promptCount = trialRun || picking ? promptIds.length : prompts.length;
  const effectiveRounds = trialRun ? 1 : rounds;
  const total = promptCount * models.length * effectiveRounds;
  const outOfRuns = trialRun && trial.runs_left <= 0;
  const tooManyEngines = trialRun && models.length > engineCap;
  const unusedSlots = trialRun ? Math.max(0, promptCap - promptCount) : 0;

  const cap = trialRun ? promptCap : prompts.length;
  const togglePrompt = (id) =>
    setPromptIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : ids.length < cap ? [...ids, id] : ids));

  return (
    <Modal
      title="Run tracking"
      subtitle={
        trialRun
          ? 'Send your prompts to each selected engine, on your free trial.'
          : picking
            ? 'Send the prompts you pick to each selected engine, once.'
            : 'Send every active prompt to each selected engine.'
      }
      onClose={onClose}
      size="lg"
      footer={
        <>
          <span className="muted small num modal-foot-note">
            {plural(promptCount, 'prompt')} × {plural(models.length, 'engine')}{effectiveRounds > 1 ? ` × ${effectiveRounds} rounds` : ''} = <strong>{plural(total, 'answer')}</strong>
            {trialRun && !outOfRuns && (
              <>
                {' · '}
                <strong>uses 1 of your {plural(trial.runs_left, 'free run')} left</strong>
              </>
            )}
          </span>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            icon={Play}
            loading={busy}
            disabled={!total || outOfRuns || tooManyEngines}
            onClick={async () => {
              setBusy(true);
              try {
                await onStart({ rounds: effectiveRounds, models, promptIds: trialRun || picking ? promptIds : null });
              } finally {
                setBusy(false);
              }
            }}
          >
            {trialRun ? 'Start free run' : `Start ${total || ''} runs`}
          </Button>
        </>
      }
    >
      {!prompts.length && <p className="alert alert-error">No active prompts. Activate or add prompts first.</p>}

      {trialRun && (
        <div className="trial-note">
          <p>
            <strong>Free trial:</strong> each run tracks up to {plural(promptCap, 'prompt')} on up to {plural(engineCap, 'engine')}, once. A run with
            fewer prompts still uses a whole run.{' '}
            <button type="button" className="link" onClick={() => onNavigate('profile')}>
              Add your own AI and Tavily keys
            </button>{' '}
            to remove the limits.
          </p>
        </div>
      )}

      {outOfRuns && (
        <p className="alert alert-error">
          <span>
            You&rsquo;ve used all your free runs.{' '}
            <button type="button" className="link" onClick={() => onNavigate('profile')}>
              Add your own AI and Tavily keys
            </button>{' '}
            to keep tracking.
          </span>
        </p>
      )}

      <EngineGrid
        selected={models}
        onChange={setModels}
        supportedModels={supportedModels}
        byokKeys={byokKeys}
        trial={trial}
        max={trialRun ? engineCap : 0}
      />

      {!trialRun && prompts.length > 1 && (
        <div className="prompt-scope">
          <span className="field-label">Prompts</span>
          <Tabs
            label="Which prompts"
            value={scope}
            onChange={(next) => {
              setScope(next);
              if (next === 'pick') setPromptIds(prompts.map((p) => p.id));
            }}
            tabs={[
              { id: 'all', label: 'All active', count: prompts.length },
              { id: 'pick', label: 'Choose prompts' },
            ]}
          />
        </div>
      )}

      {choosePrompts && (
        <fieldset className="prompt-pick">
          <legend>
            Prompts in this run{' '}
            <span className="muted num">
              ({promptIds.length} of {cap})
            </span>
            {!trialRun && (
              <span className="prompt-pick-bulk">
                <button type="button" className="link" onClick={() => setPromptIds(prompts.map((p) => p.id))}>
                  Select all
                </button>
                <button type="button" className="link" onClick={() => setPromptIds([])}>
                  Clear
                </button>
              </span>
            )}
          </legend>
          {prompts.map((p) => {
            const on = promptIds.includes(p.id);
            return (
              <label key={p.id} className={cx('prompt-pick-row', !on && promptIds.length >= cap && 'is-full')}>
                <input type="checkbox" checked={on} disabled={!on && promptIds.length >= cap} onChange={() => togglePrompt(p.id)} />
                <span>{p.text}</span>
              </label>
            );
          })}
        </fieldset>
      )}

      {unusedSlots > 0 && promptCount > 0 && !outOfRuns && (
        <p className="alert alert-warn">
          <span>{plural(unusedSlots, 'prompt slot')} will go unused: this run still counts as one of your free runs.</span>
        </p>
      )}

      {!trialRun && (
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
      )}
    </Modal>
  );
}

/** One answer. List rows are light, so the full answer is fetched when it isn't already here. */
export function RunDetailModal({ run: row, ownDomains, onClose, onDelete }) {
  const complete = Array.isArray(row.web_search_results);
  const detail = useProjectQuery(() => apiGetExecution(row.id), [row.id], { enabled: !complete });
  const run = complete ? row : detail.data || row;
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
      {complete || detail.data ? (
        <RunEvidence run={run} ownDomains={ownDomains} />
      ) : detail.error ? (
        <p className="alert alert-error">
          <span>{detail.error}</span>
        </p>
      ) : (
        <div className="page-loading">
          <Spinner label="Loading answer…" />
        </div>
      )}
    </Modal>
  );
}

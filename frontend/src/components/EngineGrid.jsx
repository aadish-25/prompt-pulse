import { Check, Lock } from 'lucide-react';
import { ProviderMark } from './common/brand';
import { PROVIDER_PRESETS, engineAvailability } from '../constants/providers';
import { cx } from '../utils/formatters';

function EngineButton({ preset, info, on, full, onToggle }) {
  const blocked = (!info.available || full) && !on;
  const title = info.locked
    ? `Add your own ${preset.route} key in My Profile to use ${preset.name}.`
    : full && !on
      ? 'The free trial runs a limited number of engines at once.'
      : preset.model;
  return (
    <button
      type="button"
      className={cx('engine', on && 'is-on', info.locked && 'is-locked')}
      aria-pressed={on}
      disabled={blocked}
      title={title}
      onClick={() => onToggle(preset.model)}
    >
      <ProviderMark provider={preset} />
      <span className="engine-copy">
        <strong>{preset.name}</strong>
        <small className={cx(info.locked && 'is-warn', info.freeTrial && 'is-trial')}>{info.reason}</small>
      </span>
      <span className="engine-check" aria-hidden>
        {on ? <Check size={13} /> : info.locked ? <Lock size={11} /> : null}
      </span>
    </button>
  );
}

/**
 * Multi-select of AI engines. Engines the user can't run (not in the free trial and
 * no key of their own) are grouped under "Needs your own key". `max` caps the
 * selection, e.g. the free trial's engines per run.
 */
export function EngineGrid({ selected = [], onChange, supportedModels = [], byokKeys = {}, trial = null, max = 0 }) {
  const toggle = (model) => onChange(selected.includes(model) ? selected.filter((m) => m !== model) : [...selected, model]);
  const full = max > 0 && selected.length >= max;
  const rows = PROVIDER_PRESETS.map((p) => ({ preset: p, info: engineAvailability(p, supportedModels, byokKeys, trial) }));
  const render = (r) => (
    <EngineButton key={r.preset.id} preset={r.preset} info={r.info} on={selected.includes(r.preset.model)} full={full} onToggle={toggle} />
  );
  const open = rows.filter((r) => !r.info.locked);
  const locked = rows.filter((r) => r.info.locked);

  return (
    <div className="engine-groups">
      {open.length > 0 && (
        <div className="engines" role="group" aria-label="AI engines">
          {open.map(render)}
        </div>
      )}
      {locked.length > 0 && (
        <div className="engine-group">
          <p className="engine-group-label">
            <Lock size={12} aria-hidden /> Needs your own key
          </p>
          <div className="engines" role="group" aria-label="Engines that need your own key">
            {locked.map(render)}
          </div>
        </div>
      )}
    </div>
  );
}

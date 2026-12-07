import { Check } from 'lucide-react';
import { ProviderMark } from './common/brand';
import { PROVIDER_PRESETS, engineAvailability } from '../constants/providers';
import { cx } from '../utils/formatters';

/** Multi-select of AI engines. Engines without server support or a user key are disabled. */
export function EngineGrid({ selected = [], onChange, supportedModels = [], byokKeys = {} }) {
  const toggle = (model) => onChange(selected.includes(model) ? selected.filter((m) => m !== model) : [...selected, model]);

  return (
    <div className="engines" role="group" aria-label="AI engines">
      {PROVIDER_PRESETS.map((p) => {
        const { available, reason } = engineAvailability(p, supportedModels, byokKeys);
        const on = selected.includes(p.model);
        return (
          <button
            key={p.id}
            type="button"
            className={cx('engine', on && 'is-on')}
            aria-pressed={on}
            disabled={!available && !on}
            title={available ? p.model : `${reason}. Add it under Profile → API keys.`}
            onClick={() => toggle(p.model)}
          >
            <ProviderMark provider={p} />
            <span className="engine-copy">
              <strong>{p.name}</strong>
              <small className={available ? undefined : 'is-warn'}>{reason}</small>
            </span>
            <span className="engine-check" aria-hidden>
              {on && <Check size={13} />}
            </span>
          </button>
        );
      })}
    </div>
  );
}

import { useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Badge, Button, Field, Spinner } from '../common/ui';
import { cx } from '../../utils/formatters';

export function GeneratePromptsModal({ variantData, loading, onGenerate, onSave, onClose, hasOwnKey, trial }) {
  // Suggestions are one AI call each; on the free trial there's a small separate allowance.
  const suggestionsLeft = trial && !trial.is_unlimited ? Math.max(0, trial.suggestions_limit - trial.suggestions_used) : null;
  const [count, setCount] = useState(5);
  const [topic, setTopic] = useState('');
  const [picked, setPicked] = useState([]);
  const variants = variantData?.variants || [];
  useEffect(() => setPicked(variants.map((_, i) => i)), [variantData]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (i) => setPicked((p) => (p.includes(i) ? p.filter((x) => x !== i) : [...p, i]));
  const [saving, setSaving] = useState(false);

  return (
    <Modal
      title="Suggest prompts"
      subtitle="Questions a buyer in your category might ask, without naming your brand."
      onClose={onClose}
      size="lg"
      footer={
        variants.length ? (
          <>
            <Button variant="secondary" onClick={() => onGenerate({ count, topic })} loading={loading}>
              Suggest again
            </Button>
            <Button
              loading={saving}
              disabled={!picked.length}
              onClick={async () => {
                setSaving(true);
                try {
                  await onSave(variants.filter((_, i) => picked.includes(i)));
                } finally {
                  setSaving(false);
                }
              }}
            >
              Add {picked.length}
            </Button>
          </>
        ) : null
      }
    >
      <form
        className="form-inline"
        onSubmit={(e) => {
          e.preventDefault();
          onGenerate({ count, topic });
        }}
      >
        <Field label="Focus" hint="Optional">
          <input className="input" autoFocus value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="travel headphones" />
        </Field>
        <Field label="How many">
          <select className="input" value={count} onChange={(e) => setCount(Number(e.target.value))}>
            {[3, 5, 8, 10].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </Field>
        <Button type="submit" variant={variants.length ? 'secondary' : 'primary'} icon={Sparkles} loading={loading}>
          Suggest
        </Button>
      </form>
      {!hasOwnKey && suggestionsLeft !== null && !variants.length && (
        <p className="muted small">
          {suggestionsLeft > 0
            ? `Free trial: ${suggestionsLeft} of ${trial.suggestions_limit} suggestion requests left. Doesn't use your free tracking runs.`
            : 'You’ve used your free suggestion requests. Add your own AI key in My Profile for more.'}
        </p>
      )}

      {loading && !variants.length && <Spinner label="Thinking up questions…" />}
      {variants.length > 0 && (
        <ul className="pick-list">
          {variants.map((v, i) => (
            <li key={`${v.text}-${i}`}>
              <label className={cx('pick', picked.includes(i) && 'is-on')}>
                <input type="checkbox" checked={picked.includes(i)} onChange={() => toggle(i)} />
                <span>
                  <strong>{v.text}</strong>
                  <span className="pick-meta">
                    {v.intent_category && <Badge>{v.intent_category.replace(/_/g, ' ')}</Badge>}
                    {v.rationale && <small className="muted">{v.rationale}</small>}
                  </span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

import { useState } from 'react';
import { Sparkles, Loader2, Check } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { cx } from '../../utils/formatters';

export function GeneratePromptsModal({
  selectedModel,
  variantData,
  loading,
  onGenerate,
  onSave,
  onReset,
  onClose,
}) {
  const [variantCount, setVariantCount] = useState(5);
  const [variantTopic, setVariantTopic] = useState('');
  const [variantSelected, setVariantSelected] = useState([]);

  const handleGenerate = () => {
    onGenerate({ count: variantCount, topic: variantTopic });
  };

  const handleToggleSelect = (index) => {
    setVariantSelected((prev) =>
      prev.includes(index) ? prev.filter((i) => i !== index) : [...prev, index]
    );
  };

  const handleSelectAll = () => {
    if (!variantData?.variants) return;
    if (variantSelected.length === variantData.variants.length) {
      setVariantSelected([]);
    } else {
      setVariantSelected(variantData.variants.map((_, i) => i));
    }
  };

  const handleSaveSelected = () => {
    if (!variantData?.variants) return;
    const chosen = variantData.variants.filter((_, i) => variantSelected.includes(i));
    onSave(chosen);
  };

  return (
    <Modal
      title="Discover customer prompts"
      subtitle="Generate brand-agnostic questions based on your market and customer intent."
      onClose={onClose}
      wide
    >
      <div className="form-stack">
        <div className="form-grid">
          <label>
            Number of ideas
            <select
              value={variantCount}
              onChange={(e) => setVariantCount(Number(e.target.value))}
            >
              {[3, 5, 8, 10].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Seed topic <span className="field-hint">Optional</span>
            <input
              value={variantTopic}
              onChange={(e) => setVariantTopic(e.target.value)}
              placeholder="e.g. travel headphones"
            />
          </label>
        </div>
        <div className="modal-actions modal-actions-start">
          <Button icon={Sparkles} onClick={handleGenerate} disabled={loading}>
            {loading ? 'Generating…' : 'Generate ideas'}
          </Button>
        </div>
        {loading && (
          <div className="inline-loading">
            <Loader2 size={18} /> Generating prompt ideas with {selectedModel}…
          </div>
        )}
        {variantData?.variants && (
          <>
            <div className="variant-toolbar">
              <span>{variantData.variants.length} ideas generated</span>
              <button type="button" onClick={handleSelectAll}>
                {variantSelected.length === variantData.variants.length
                  ? 'Deselect all'
                  : 'Select all'}
              </button>
            </div>
            <div className="variant-list">
              {variantData.variants.map((v, i) => (
                <label
                  className={cx('variant-item', variantSelected.includes(i) && 'variant-selected')}
                  key={`${v.text}-${i}`}
                >
                  <input
                    type="checkbox"
                    checked={variantSelected.includes(i)}
                    onChange={() => handleToggleSelect(i)}
                  />
                  <span className="variant-body">
                    <strong>{v.text}</strong>
                    <span className="variant-meta">
                      <span>{v.intent_category || 'Query'}</span>
                      {v.rationale && <span>{v.rationale}</span>}
                    </span>
                  </span>
                </label>
              ))}
            </div>
            <div className="modal-actions">
              <Button variant="secondary" onClick={onReset}>
                Regenerate
              </Button>
              <Button
                icon={Check}
                onClick={handleSaveSelected}
                disabled={!variantSelected.length}
              >
                Add {variantSelected.length} selected
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}

export default GeneratePromptsModal;

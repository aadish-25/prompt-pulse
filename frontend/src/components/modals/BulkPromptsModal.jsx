import { useState } from 'react';
import { Plus } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';

export function BulkPromptsModal({ onClose, onAdd }) {
  const [bulkText, setBulkText] = useState('');

  const handleSubmit = () => {
    const texts = bulkText.split('\n').map((s) => s.trim()).filter(Boolean);
    if (!texts.length) return;
    onAdd(texts);
  };

  return (
    <Modal
      title="Add Prompt(s)"
      subtitle="Enter one prompt per line. Use Shift + Enter to add another prompt."
      onClose={onClose}
    >
      <div className="form-stack">
        <label>
          Prompt list
          <textarea
            className="bulk-prompt-textarea"
            rows="8"
            value={bulkText}
            onChange={(e) => setBulkText(e.target.value)}
            placeholder="Enter your prompt. Press Shift + Enter to add individual prompts on individual lines."
            autoFocus
          />
        </label>
        <div className="modal-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button icon={Plus} onClick={handleSubmit} disabled={!bulkText.trim()}>
            Add Prompt(s)
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export default BulkPromptsModal;

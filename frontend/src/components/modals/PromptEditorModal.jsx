import { useState, useEffect } from 'react';
import { X } from 'lucide-react';
import { Button } from '../common/Button';

export function PromptEditorModal({ prompt, onClose, onSave }) {
  const [text, setText] = useState(prompt?.text || '');

  useEffect(() => {
    setText(prompt?.text || '');
  }, [prompt]);

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  if (!prompt) return null;

  return (
    <div
      className="wp-modal-backdrop"
      role="presentation"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <section className="wp-modal" role="dialog" aria-modal="true" aria-label="Edit prompt">
        <header>
          <div>
            <span>EDIT PROMPT</span>
            <h2>Refine customer question</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </header>
        <label>
          Prompt text
          <textarea
            className="bulk-prompt-textarea"
            rows="5"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Edit the prompt text here…"
            autoFocus
          />
        </label>
        <p className="wp-modal-note">Save updates the prompt text in this project.</p>
        <footer>
          <button type="button" className="wp-secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="wp-primary"
            onClick={() => onSave(text)}
            disabled={!text.trim()}
          >
            Save prompt
          </button>
        </footer>
      </section>
    </div>
  );
}

export default PromptEditorModal;

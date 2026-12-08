import { useState } from 'react';
import { Modal } from '../common/Modal';
import { Button, Field } from '../common/ui';

export function EditProjectModal({ project, onClose, onSave }) {
  const [form, setForm] = useState({
    brand_name: project?.brand_name || '',
    domain: project?.domain?.[0] || '',
    other_domains: (project?.domain || []).slice(1).join(', '),
    aliases: (project?.aliases || []).join(', '),
    competitors: (project?.competitors || []).join(', '),
  });
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <Modal
      title="Edit brand identity"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="edit-project" loading={busy} disabled={!form.brand_name.trim()}>
            Save
          </Button>
        </>
      }
    >
      <form
        id="edit-project"
        className="form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await onSave({ ...form, domain: [form.domain, form.other_domains].filter((s) => s.trim()).join(', ') });
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Brand name">
          <input className="input" autoFocus required value={form.brand_name} onChange={set('brand_name')} />
        </Field>
        <Field label="Main website" hint="Highlighted wherever it appears in sources">
          <input className="input" value={form.domain} onChange={set('domain')} placeholder="example.com" />
        </Field>
        <Field label="Other domains" hint="Optional, comma separated">
          <input className="input" value={form.other_domains} onChange={set('other_domains')} placeholder="example.in, shop.example.com" />
        </Field>
        <Field label="Other brand names" hint="Optional, comma separated">
          <input className="input" value={form.aliases} onChange={set('aliases')} />
        </Field>
        <Field label="Competitors" hint="Comma separated">
          <input className="input" value={form.competitors} onChange={set('competitors')} />
        </Field>
      </form>
    </Modal>
  );
}

export function AddPromptsModal({ onClose, onAdd }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const lines = text.split('\n').map((s) => s.trim()).filter(Boolean);

  return (
    <Modal
      title="Add prompts"
      subtitle="One prompt per line. Write them the way a customer would ask."
      onClose={onClose}
      footer={
        <>
          <span className="muted small num modal-foot-note">{lines.length ? `${lines.length} prompt${lines.length === 1 ? '' : 's'}` : ''}</span>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="add-prompts" loading={busy} disabled={!lines.length}>
            Add {lines.length || ''}
          </Button>
        </>
      }
    >
      <form
        id="add-prompts"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await onAdd(lines);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Prompts">
          <textarea
            className="input"
            rows={8}
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={'best noise-cancelling headphones for flights\nis Northstar better than Sony?'}
          />
        </Field>
      </form>
    </Modal>
  );
}

export function EditPromptModal({ prompt, onClose, onSave }) {
  const [text, setText] = useState(prompt?.text || '');
  const [busy, setBusy] = useState(false);
  return (
    <Modal
      title="Edit prompt"
      subtitle="Past runs keep the answers they got; new runs use the new wording."
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="edit-prompt" loading={busy} disabled={!text.trim() || text.trim() === prompt?.text}>
            Save
          </Button>
        </>
      }
    >
      <form
        id="edit-prompt"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await onSave(text.trim());
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Prompt">
          <textarea className="input" rows={4} autoFocus value={text} onChange={(e) => setText(e.target.value)} />
        </Field>
      </form>
    </Modal>
  );
}

import { useState } from 'react';
import { Check } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';

export function EditProjectModal({ project, onClose, onSave }) {
  const [projectEdit, setProjectEdit] = useState({
    brand_name: project?.brand_name || '',
    domain: (project?.domain || []).join(', '),
    aliases: (project?.aliases || []).join(', '),
    competitors: (project?.competitors || []).join(', '),
  });

  const handleSave = () => {
    onSave(projectEdit);
  };

  return (
    <Modal
      title="Edit brand identity"
      subtitle="Update the brand details used throughout this project."
      onClose={onClose}
    >
      <div className="form-stack">
        <label>
          Brand name
          <input
            value={projectEdit.brand_name}
            onChange={(e) => setProjectEdit({ ...projectEdit, brand_name: e.target.value })}
          />
        </label>
        <label>
          Website domains
          <input
            value={projectEdit.domain}
            onChange={(e) => setProjectEdit({ ...projectEdit, domain: e.target.value })}
            placeholder="domain.com, sub.domain.com"
          />
        </label>
        <label>
          Brand aliases
          <input
            value={projectEdit.aliases}
            onChange={(e) => setProjectEdit({ ...projectEdit, aliases: e.target.value })}
            placeholder="Alias 1, Alias 2"
          />
        </label>
        <label>
          Known competitors
          <input
            value={projectEdit.competitors}
            onChange={(e) => setProjectEdit({ ...projectEdit, competitors: e.target.value })}
            placeholder="Competitor A, Competitor B"
          />
        </label>
        <div className="modal-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button icon={Check} onClick={handleSave}>
            Save brand details
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export default EditProjectModal;

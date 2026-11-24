import { FileSearch } from 'lucide-react';

export function EmptyState({ icon: Icon = FileSearch, title, description, action }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">
        <Icon size={22} />
      </div>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

export default EmptyState;

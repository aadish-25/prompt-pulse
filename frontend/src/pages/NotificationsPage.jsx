import { Bell, CheckCheck, X } from 'lucide-react';
import { Button, Card, EmptyState, IconButton, PageHeader } from '../components/common/ui';
import { cx, dateTime } from '../utils/formatters';

export function NotificationsPage({ items = [], onRead, onReadAll, onDismiss }) {
  const unread = items.filter((n) => !n.read).length;

  return (
    <>
      <PageHeader
        title="Notifications"
        description="Updates from your tracking cycles."
        actions={
          <Button variant="secondary" icon={CheckCheck} onClick={onReadAll} disabled={!unread}>
            Mark all read
          </Button>
        }
      />
      <Card flush>
        {items.length ? (
          <ul className="notif-list">
            {items.map((n) => (
              <li key={n.id} className={cx(!n.read && 'is-unread')}>
                <span className={cx('notif-dot', n.tone && `is-${n.tone}`)} aria-hidden />
                <div className="notif-copy">
                  <strong>{n.title}</strong>
                  <p>{n.message}</p>
                  <small className="muted">{dateTime(n.created_at)}</small>
                </div>
                <div className="notif-actions">
                  {!n.read && (
                    <Button variant="ghost" size="sm" onClick={() => onRead(n.id)}>
                      Mark read
                    </Button>
                  )}
                  <IconButton icon={X} label="Dismiss notification" onClick={() => onDismiss(n.id)} />
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState icon={Bell} title="No notifications" description="You’ll hear here when a tracking cycle finishes." />
        )}
      </Card>
    </>
  );
}

import { useState } from 'react';
import {
  Activity,
  AlertCircle,
  Bell,
  Check,
  CheckCheck,
  X,
} from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { EmptyState } from '../components/common/EmptyState';
import { shortDate, cx } from '../utils/formatters';

export function NotificationsPage({
  items = [],
  onRead,
  onReadAll,
  onDismiss,
  onSavePreferences,
}) {
  const [preferences, setPreferences] = useState(() => {
    try {
      return JSON.parse(
        localStorage.getItem('pp_notification_preferences') ||
          '{"batch_complete":true,"batch_failed":true,"visibility_change":true}'
      );
    } catch {
      return {
        batch_complete: true,
        batch_failed: true,
        visibility_change: true,
      };
    }
  });

  const savePreferences = () => {
    try {
      localStorage.setItem(
        'pp_notification_preferences',
        JSON.stringify(preferences)
      );
    } catch (e) {
      console.warn('Could not save notification preferences to localStorage:', e);
    }
    if (onSavePreferences) {
      onSavePreferences(preferences);
    }
  };

  const unreadCount = items.filter((x) => !x.read).length;

  return (
    <>
      <SectionHeading
        eyebrow="WORKSPACE ACTIVITY"
        title="Notifications"
        description="A unified activity stream for completed tracking cycles, visibility alerts and workspace updates."
        action={
          <button
            type="button"
            className="wp-secondary"
            onClick={onReadAll}
            disabled={!unreadCount}
          >
            <CheckCheck size={15} /> Mark all read
          </button>
        }
      />

      <section className="wp-panel">
        <header>
          <div>
            <h2>Notification preferences</h2>
            <p>Customize which events trigger activity updates.</p>
          </div>
        </header>
        <div className="wp-pref-grid">
          {[
            ['batch_complete', 'Batch completed'],
            ['batch_failed', 'Batch failed'],
            ['visibility_change', 'Visibility changes'],
          ].map(([key, label]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={!!preferences[key]}
                onChange={(e) =>
                  setPreferences((old) => ({
                    ...old,
                    [key]: e.target.checked,
                  }))
                }
              />
              <span>{label}</span>
            </label>
          ))}
          <button
            type="button"
            className="wp-secondary"
            onClick={savePreferences}
          >
            Save preferences
          </button>
        </div>
      </section>

      <section className="wp-panel">
        <header>
          <div>
            <h2>
              {unreadCount > 0
                ? `${unreadCount} unread update${unreadCount === 1 ? '' : 's'}`
                : 'All caught up'}
            </h2>
            <p>Most recent activity first.</p>
          </div>
        </header>

        {items.length ? (
          <div className="wp-notifications">
            {items.map((item) => (
              <article
                key={item.id}
                className={cx(!item.read && 'wp-unread')}
              >
                <div
                  className={`wp-notice-icon wp-notice-${
                    item.type || 'info'
                  }`}
                >
                  {item.type === 'success' ? (
                    <Check size={17} />
                  ) : item.type === 'warning' ? (
                    <AlertCircle size={17} />
                  ) : (
                    <Activity size={17} />
                  )}
                </div>
                <div className="wp-notice-copy">
                  <div>
                    <strong>{item.title}</strong>
                    <span
                      className={`wp-badge ${
                        item.read ? 'wp-neutral' : 'wp-blue'
                      }`}
                    >
                      {item.read ? 'Read' : 'New'}
                    </span>
                  </div>
                  <p>{item.message}</p>
                  <small>{shortDate(item.created_at)}</small>
                </div>
                <div className="wp-notice-actions">
                  {!item.read && (
                    <button
                      type="button"
                      onClick={() => onRead(item.id)}
                    >
                      Mark read
                    </button>
                  )}
                  <button
                    type="button"
                    className="wp-icon-danger"
                    onClick={() => onDismiss(item.id)}
                    aria-label="Dismiss notification"
                  >
                    <X size={15} />
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <EmptyState
            icon={Bell}
            title="You're all caught up"
            description="New activity will appear here as your workspace tracking cycles run."
          />
        )}
      </section>
    </>
  );
}

export default NotificationsPage;

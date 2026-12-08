import { useCallback, useMemo, useState } from 'react';
import { Activity, Bell, FileSearch, Layers3, Menu, MessageSquareText, RefreshCw, Search } from 'lucide-react';
import { ThemeToggle } from '../common/ThemeToggle';
import { IconButton, useDismiss } from '../common/ui';
import { PAGE_LABELS } from '../../constants/navigation';
import { cx, includesText, shortDate } from '../../utils/formatters';

function WorkspaceSearch({ data, onSearch }) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  const q = query.trim();

  const groups = useMemo(() => {
    if (!q) return [];
    return [
      { page: 'prompts', label: 'Prompts', icon: MessageSquareText, count: data.prompts.filter((p) => includesText(p.text, q)).length },
      // Runs are searched on the server (the browser no longer holds every run), so no count here.
      { page: 'runs', label: 'Runs', icon: Activity, count: null },
      { page: 'sources', label: 'Sources', icon: FileSearch, count: data.citations.filter((c) => includesText(c.domain, q)).length },
      { page: 'competitors', label: 'Competitors', icon: Layers3, count: data.competitors.filter((c) => includesText(c.brand, q)).length },
    ];
  }, [q, data]);

  const pick = (page) => {
    onSearch(page, q);
    setQuery('');
    close();
  };

  return (
    <div className="topbar-search" ref={ref}>
      <label className="search">
        <Search size={15} aria-hidden />
        <input
          type="search"
          value={query}
          placeholder="Search this project"
          aria-label="Search this project"
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && q) pick(groups.find((g) => g.count)?.page || 'prompts');
          }}
        />
      </label>
      {open && q && (
        <div className="menu search-menu" role="listbox" aria-label="Search results">
          {groups.map((g) => (
            <button key={g.page} type="button" role="option" aria-selected={false} className="menu-item" disabled={g.count === 0} onClick={() => pick(g.page)}>
              <g.icon size={14} aria-hidden />
              <span>{g.label}</span>
              <span className="menu-meta num">{g.count === null ? 'Search' : g.count ? `${g.count} match${g.count === 1 ? '' : 'es'}` : 'No matches'}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function NotificationsMenu({ items, onNavigate }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  const unread = items.filter((n) => !n.read).length;

  return (
    <div className="popover-anchor" ref={ref}>
      <button
        type="button"
        className="icon-btn"
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        title="Notifications"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <Bell size={16} aria-hidden />
        {unread > 0 && <i className="unread-dot" aria-hidden />}
      </button>
      {open && (
        <div className="menu notif-menu">
          <div className="menu-head">
            <strong>Notifications</strong>
            <button
              type="button"
              className="link"
              onClick={() => {
                close();
                onNavigate('notifications');
              }}
            >
              View all
            </button>
          </div>
          {items.length ? (
            items.slice(0, 5).map((n) => (
              <div key={n.id} className={cx('notif-row', !n.read && 'is-unread')}>
                <strong>{n.title}</strong>
                <span>{n.message}</span>
                <small>{shortDate(n.created_at)}</small>
              </div>
            ))
          ) : (
            <p className="menu-empty">Nothing new.</p>
          )}
        </div>
      )}
    </div>
  );
}

export function TopBar({ project, page, onNavigate, onRefresh, refreshing, notifications, onOpenNav, searchData, onSearch }) {
  return (
    <header className="topbar">
      <IconButton icon={Menu} label="Open menu" className="nav-toggle" onClick={onOpenNav} />
      <div className="crumbs">
        {project && <span className="truncate">{project.brand_name}</span>}
        <strong>{PAGE_LABELS[page]}</strong>
      </div>
      {project && <WorkspaceSearch data={searchData} onSearch={onSearch} />}
      <div className="topbar-actions">
        {project && (
          <IconButton icon={RefreshCw} label="Refresh data" className={cx(refreshing && 'is-spinning')} onClick={onRefresh} disabled={refreshing} />
        )}
        <ThemeToggle variant="icon" />
        <NotificationsMenu items={notifications} onNavigate={onNavigate} />
      </div>
    </header>
  );
}

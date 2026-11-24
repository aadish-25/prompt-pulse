import { useState } from 'react';
import {
  Activity,
  Bell,
  FileSearch,
  Layers3,
  LogOut,
  Menu,
  MessageSquareText,
  RefreshCw,
  Search,
} from 'lucide-react';
import { ThemeToggle } from '../common/ThemeToggle';
import { NAV } from '../../constants/navigation';

export function TopBar({
  project,
  page,
  onNavigate,
  onRefresh,
  profile,
  onSignOut,
  notifications = [],
  onOpenMobileNav,
  onSearchSelect,
}) {
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [notificationMenuOpen, setNotificationMenuOpen] = useState(false);
  const [workspaceSearch, setWorkspaceSearch] = useState('');
  const [globalSearchOpen, setGlobalSearchOpen] = useState(false);

  const currentPageLabel =
    NAV.flatMap((g) => g.items).find((n) => n.id === page)?.label ||
    (page === 'settings'
      ? 'Project Settings'
      : page === 'profile'
      ? 'My Profile'
      : page === 'notifications'
      ? 'Notifications'
      : page === 'model-lab'
      ? 'Model Lab'
      : page === 'intent'
      ? 'Prompt Intent'
      : 'Overview');

  const handleSearchSubmit = (query) => {
    onSearchSelect(query);
    setGlobalSearchOpen(false);
  };

  const unreadCount = notifications.filter((n) => !n.read).length;

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button
          type="button"
          className="mobile-menu"
          onClick={onOpenMobileNav}
          aria-label="Open navigation"
        >
          <Menu size={20} />
        </button>
        <div className="top-project-context">
          <span>{project?.brand_name || 'Workspace setup'}</span>
          <strong>{currentPageLabel}</strong>
        </div>
      </div>

      <div className="workspace-search-wrap">
        <label className="workspace-global-search">
          <Search size={16} />
          <input
            value={workspaceSearch}
            onFocus={() => setGlobalSearchOpen(true)}
            onChange={(e) => {
              setWorkspaceSearch(e.target.value);
              setGlobalSearchOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleSearchSubmit(workspaceSearch);
              if (e.key === 'Escape') setGlobalSearchOpen(false);
            }}
            placeholder="Search workspace…"
          />
          <kbd>↵</kbd>
        </label>
        {globalSearchOpen && workspaceSearch.trim() && (
          <div className="workspace-search-results">
            <button
              type="button"
              onClick={() => handleSearchSubmit(workspaceSearch)}
            >
              <Search size={14} />
              <span>
                Search for <strong>{workspaceSearch}</strong>
              </span>
            </button>
            <button
              type="button"
              onClick={() => {
                handleSearchSubmit(workspaceSearch);
                onNavigate('prompts');
              }}
            >
              <MessageSquareText size={14} />
              <span>Search prompts</span>
            </button>
            <button
              type="button"
              onClick={() => {
                handleSearchSubmit(workspaceSearch);
                onNavigate('sources');
              }}
            >
              <FileSearch size={14} />
              <span>Search sources & citations</span>
            </button>
            <button
              type="button"
              onClick={() => {
                handleSearchSubmit(workspaceSearch);
                onNavigate('runs');
              }}
            >
              <Activity size={14} />
              <span>Search tracking runs</span>
            </button>
            <button
              type="button"
              onClick={() => {
                handleSearchSubmit(workspaceSearch);
                onNavigate('competitors');
              }}
            >
              <Layers3 size={14} />
              <span>Search competitors</span>
            </button>
          </div>
        )}
      </div>

      <div className="topbar-actions">
        <ThemeToggle variant="icon" />

        <button
          type="button"
          className="top-icon"
          title="Refresh data"
          onClick={onRefresh}
        >
          <RefreshCw size={16} />
        </button>

        <div className="top-popover-wrap">
          <button
            type="button"
            className="top-icon notification-button"
            title="Notifications"
            onClick={() => {
              setNotificationMenuOpen((v) => !v);
              setProfileMenuOpen(false);
            }}
          >
            <Bell size={17} />
            {unreadCount > 0 && <i />}
          </button>
          {notificationMenuOpen && (
            <div className="top-popover notification-popover">
              <div className="popover-head">
                <div>
                  <strong>Notifications</strong>
                  <small>{unreadCount} unread updates</small>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setNotificationMenuOpen(false);
                    onNavigate('notifications');
                  }}
                >
                  View all
                </button>
              </div>
              {notifications.length ? (
                notifications.slice(0, 4).map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    className="popover-notice"
                    onClick={() => {
                      setNotificationMenuOpen(false);
                      onNavigate('notifications');
                    }}
                  >
                    <i className={`notice-dot ${n.type || 'info'}`} />
                    <span>
                      <strong>{n.title}</strong>
                      <small>{n.message}</small>
                    </span>
                  </button>
                ))
              ) : (
                <div className="popover-empty">You're all caught up.</div>
              )}
            </div>
          )}
        </div>

        <div className="top-popover-wrap">
          <button
            type="button"
            className="top-avatar"
            onClick={() => {
              setProfileMenuOpen((v) => !v);
              setNotificationMenuOpen(false);
            }}
          >
            {profile?.avatar_url ? (
              <img src={profile.avatar_url} alt="" />
            ) : (
              (profile?.username || 'D').slice(0, 1).toUpperCase()
            )}
          </button>
          {profileMenuOpen && (
            <div className="top-popover profile-popover">
              <div className="profile-popover-user">
                <span className="profile-avatar">
                  {profile?.avatar_url ? (
                    <img src={profile.avatar_url} alt="" />
                  ) : (
                    (profile?.username || 'D').slice(0, 1).toUpperCase()
                  )}
                </span>
                <div>
                  <strong>{profile?.username || 'Account'}</strong>
                  <small>
                    {profile?.is_admin
                      ? 'Administrator'
                      : profile?.is_demo
                      ? 'Demo account'
                      : profile?.role || 'Member'}
                  </small>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setProfileMenuOpen(false);
                  onNavigate('profile');
                }}
              >
                Profile
              </button>
              <button
                type="button"
                onClick={() => {
                  setProfileMenuOpen(false);
                  onNavigate('settings');
                }}
              >
                Settings
              </button>
              <button
                type="button"
                className="profile-signout"
                onClick={() => {
                  setProfileMenuOpen(false);
                  onSignOut();
                }}
              >
                <LogOut size={15} /> Logout
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

export default TopBar;

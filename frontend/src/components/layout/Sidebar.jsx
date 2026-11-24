import { useState } from 'react';
import { ChevronDown, MoreHorizontal, Plus, X } from 'lucide-react';
import { BrandMark } from '../common/BrandMark';
import { NAV } from '../../constants/navigation';
import { domainName, cx } from '../../utils/formatters';

export function Sidebar({
  mobileNav,
  setMobileNav,
  project,
  projects,
  projectId,
  setProjectId,
  page,
  onNavigate,
  activeBatch,
  quota,
  profile,
  onSignOut,
  onOpenCreateProject,
  projectMenuOpen,
  setProjectMenuOpen,
  projectMenuRef,
}) {
  const [sidebarProfileOpen, setSidebarProfileOpen] = useState(false);

  return (
    <aside className={cx('sidebar', mobileNav && 'sidebar-open')}>
      <div className="brand-lockup">
        <button
          type="button"
          className="brand-home-hit"
          onClick={() => onNavigate('overview')}
          aria-label="PromptPulse home"
        >
          <BrandMark />
        </button>
        <button
          type="button"
          className="brand-home-text"
          onClick={() => onNavigate('overview')}
        >
          <strong>
            prompt<span>pulse</span>
          </strong>
          <small>AI visibility workspace</small>
        </button>
        <button
          type="button"
          className="mobile-close"
          onClick={() => setMobileNav(false)}
          aria-label="Close menu"
        >
          <X size={18} />
        </button>
      </div>

      <div className="workspace-label">PROJECT</div>
      <div className="project-switch-wrap" ref={projectMenuRef}>
        <button
          type="button"
          className="workspace-select"
          onClick={() => setProjectMenuOpen((v) => !v)}
          aria-expanded={projectMenuOpen}
        >
          <span className="workspace-avatar">
            {project?.brand_name?.slice(0, 1)?.toUpperCase() || 'P'}
          </span>
          <span className="workspace-copy">
            <strong>{project?.brand_name || 'Choose a project'}</strong>
            <small>
              {project ? domainName(project.domain?.[0] || 'Brand workspace') : 'No active project'}
            </small>
          </span>
          <ChevronDown size={15} />
        </button>

        {projectMenuOpen && (
          <div className="project-switch-menu">
            {projects.map((item) => (
              <button
                key={item.id}
                type="button"
                className={String(item.id) === String(projectId) ? 'selected' : ''}
                onClick={() => {
                  setProjectId(String(item.id));
                  setProjectMenuOpen(false);
                  onNavigate('overview');
                }}
              >
                {item.brand_name}
                <small>{item.domain?.[0] || 'Brand workspace'}</small>
              </button>
            ))}
            <button
              type="button"
              className="project-create-option"
              onClick={() => {
                setProjectMenuOpen(false);
                onOpenCreateProject();
              }}
            >
              <Plus size={14} /> Create new project
            </button>
          </div>
        )}
      </div>

      <nav className="side-nav">
        {NAV.map((group) => (
          <div className="nav-group" key={group.label}>
            <div className="nav-group-label">{group.label}</div>
            {group.items
              .filter(
                (item) =>
                  item.id !== 'diagnostics' || profile?.is_admin
              )
              .map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onNavigate(item.id)}
                  className={cx('nav-item', page === item.id && 'nav-active')}
                >
                  <item.icon size={17} strokeWidth={1.8} />
                  <span>{item.label}</span>
                  {item.id === 'runs' && activeBatch && <i className="nav-live-dot" />}
                </button>
              ))}
          </div>
        ))}
      </nav>

      <div className="sidebar-spacer" />

      <div className="sidebar-bottom">
        <div className="quota-card">
          <div className="quota-top">
            <span>Tracking allowance</span>
            <span>
              {quota?.is_unlimited ? 'Unlimited' : `${quota?.remaining ?? 0} left`}
            </span>
          </div>
          <div className="quota-track">
            <span
              style={{
                width: quota?.is_unlimited
                  ? '100%'
                  : `${Math.min(
                      100,
                      ((quota?.used_prompts || 0) / Math.max(1, quota?.limit || 5)) * 100
                    )}%`,
              }}
            />
          </div>
          <p>
            {quota?.is_unlimited
              ? 'Your workspace has no run limit.'
              : `${quota?.used_prompts || 0} of ${quota?.limit || 5} tracked executions used`}
          </p>
        </div>

        <div className="sidebar-profile-wrap">
          <button
            type="button"
            className="profile-row"
            onClick={() => setSidebarProfileOpen((v) => !v)}
            aria-expanded={sidebarProfileOpen}
          >
            <span className="profile-avatar">
              {profile?.avatar_url ? (
                <img src={profile.avatar_url} alt="" />
              ) : (
                (profile?.username || 'D').slice(0, 1).toUpperCase()
              )}
            </span>
            <span className="profile-copy">
              <strong>{profile?.username || 'Demo user'}</strong>
              <small>
                {profile?.is_admin
                  ? 'Administrator'
                  : profile?.is_demo
                  ? 'Demo workspace'
                  : 'Workspace member'}
              </small>
            </span>
            <MoreHorizontal size={17} />
          </button>
          {sidebarProfileOpen && (
            <div className="sidebar-profile-menu">
              <button
                type="button"
                onClick={() => {
                  setSidebarProfileOpen(false);
                  onNavigate('profile');
                }}
              >
                My Profile
              </button>
              <button
                type="button"
                onClick={() => {
                  setSidebarProfileOpen(false);
                  onNavigate('settings');
                }}
              >
                Project Settings
              </button>
              <button
                type="button"
                className="profile-signout"
                onClick={() => {
                  setSidebarProfileOpen(false);
                  onSignOut();
                }}
              >
                Logout
              </button>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}

export default Sidebar;

import { useCallback, useEffect, useState } from 'react';
import { Check, ChevronsUpDown, LogOut, PanelLeftClose, PanelLeftOpen, Plus, Settings, UserRound, X } from 'lucide-react';
import { BrandMark, Wordmark } from '../common/brand';
import { IconButton, useDismiss } from '../common/ui';
import { NAV } from '../../constants/navigation';
import { cx, domainName } from '../../utils/formatters';

function ProjectSwitcher({ project, projects, projectId, onSelect, onCreate }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);

  return (
    <div className="switcher" ref={ref}>
      <button type="button" className="switcher-trigger" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-haspopup="listbox" title={project?.brand_name}>
        <span className="avatar avatar-square">{project?.brand_name?.[0]?.toUpperCase() || '·'}</span>
        <span className="switcher-copy">
          <strong className="truncate">{project?.brand_name || (projects.length ? 'Loading…' : 'No project')}</strong>
          <small className="truncate">{project?.domain?.[0] ? domainName(project.domain[0]) : 'Brand project'}</small>
        </span>
        <ChevronsUpDown size={15} aria-hidden />
      </button>
      {open && (
        <div className="menu switcher-menu">
          <button
            type="button"
            className="menu-item switcher-new"
            onClick={() => {
              close();
              onCreate();
            }}
          >
            <Plus size={14} aria-hidden /> New project
          </button>
          <div className="menu-sep" />
          <div className="switcher-list" role="listbox" aria-label="Projects">
          {projects.map((p) => {
            const selected = String(p.id) === String(projectId);
            return (
              <button
                key={p.id}
                type="button"
                role="option"
                aria-selected={selected}
                className="menu-item"
                onClick={() => {
                  onSelect(p.id);
                  close();
                }}
              >
                <span className="truncate">{p.brand_name}</span>
                {selected && <Check size={14} aria-hidden />}
              </button>
            );
          })}
          </div>
        </div>
      )}
    </div>
  );
}

function AccountMenu({ profile, onNavigate, onSignOut }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  const role = profile?.is_admin ? 'Administrator' : 'Member';
  const go = (id) => {
    close();
    onNavigate(id);
  };

  return (
    <div className="account" ref={ref}>
      {open && (
        <div className="menu account-menu">
          <button type="button" className="menu-item" onClick={() => go('profile')}>
            <UserRound size={14} aria-hidden /> Profile & API keys
          </button>
          <button type="button" className="menu-item" onClick={() => go('settings')}>
            <Settings size={14} aria-hidden /> Project settings
          </button>
          <div className="menu-sep" />
          <button type="button" className="menu-item" onClick={() => { close(); onSignOut(); }}>
            <LogOut size={14} aria-hidden /> Log out
          </button>
        </div>
      )}
      <button type="button" className="account-trigger" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-haspopup="menu">
        <span className="avatar">
          {profile?.avatar_url ? <img src={profile.avatar_url} alt="" /> : (profile?.username || '?')[0].toUpperCase()}
        </span>
        <span className="switcher-copy">
          <strong className="truncate">{profile?.username}</strong>
          <small>{role}</small>
        </span>
      </button>
    </div>
  );
}

function TrialMeter({ trial, ownKeys, onNavigate }) {
  if (!trial || trial.is_unlimited) return null;
  if (ownKeys) {
    return (
      <div className="quota">
        <div className="quota-row">
          <span>Using your own keys</span>
        </div>
        <p>
          No run limits on engines your keys cover.{' '}
          <button type="button" className="link" onClick={() => onNavigate('profile')}>
            Manage keys
          </button>
        </p>
      </div>
    );
  }
  const used = Math.min(trial.runs_used || 0, trial.runs_limit || 0);
  const ratio = trial.runs_limit ? used / trial.runs_limit : 1;
  return (
    <div className="quota">
      <div className="quota-row">
        <span>Free runs</span>
        <span className="num">
          {trial.runs_left} of {trial.runs_limit} left
        </span>
      </div>
      <div className={cx('meter', ratio >= 1 && 'is-full')} role="meter" aria-valuemin={0} aria-valuemax={trial.runs_limit} aria-valuenow={used} aria-label="Free runs used">
        <span style={{ width: `${ratio * 100}%` }} />
      </div>
      <p>
        {trial.runs_left === 0 ? 'Out of free runs. ' : `Up to ${trial.prompts_per_run} prompts per run. `}
        <button type="button" className="link" onClick={() => onNavigate('profile')}>
          Add your own keys
        </button>{' '}
        to remove limits.
      </p>
    </div>
  );
}

const COLLAPSE_KEY = 'pp-sidebar-collapsed';

/** Whether the sidebar shows icons only; remembered in this browser. */
function useCollapsed() {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(COLLAPSE_KEY) === '1';
    } catch {
      return false;
    }
  });
  useEffect(() => {
    document.documentElement.dataset.sidebar = collapsed ? 'collapsed' : 'open';
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? '1' : '0');
    } catch {
      /* private mode: not remembered */
    }
  }, [collapsed]);
  return [collapsed, setCollapsed];
}

export function Sidebar({ open, onClose, project, projects, projectId, onSelectProject, onCreateProject, page, onNavigate, cycleActive, trial, ownKeys = false, profile, onSignOut }) {
  const [collapsed, setCollapsed] = useCollapsed();
  return (
    <aside className={cx('sidebar', open && 'is-open')} aria-label="Main">
      <div className="sidebar-top">
        <button type="button" className="brand" onClick={() => onNavigate('overview')} title="Overview">
          <BrandMark />
          <Wordmark />
        </button>
        <IconButton
          icon={collapsed ? PanelLeftOpen : PanelLeftClose}
          label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="sidebar-collapse"
          onClick={() => setCollapsed((v) => !v)}
        />
        <IconButton icon={X} label="Close menu" className="sidebar-close" onClick={onClose} />
      </div>

      <ProjectSwitcher project={project} projects={projects} projectId={projectId} onSelect={onSelectProject} onCreate={onCreateProject} />

      <nav className="nav">
        {NAV.filter((g) => !g.adminOnly || profile?.is_admin).map((group) => (
          <div className="nav-group" key={group.label}>
            <div className="nav-label">{group.label}</div>
            {group.items.map((item) => (
              <button
                key={item.id}
                type="button"
                className="nav-item"
                aria-current={page === item.id ? 'page' : undefined}
                title={item.label}
                onClick={() => onNavigate(item.id)}
              >
                <item.icon size={16} strokeWidth={1.9} aria-hidden />
                <span>{item.label}</span>
                {item.id === 'runs' && cycleActive && <i className="live-dot" title="Tracking in progress" />}
              </button>
            ))}
          </div>
        ))}
      </nav>

      <div className="sidebar-foot">
        <TrialMeter trial={trial} ownKeys={ownKeys} onNavigate={onNavigate} />
        <AccountMenu profile={profile} onNavigate={onNavigate} onSignOut={onSignOut} />
      </div>
    </aside>
  );
}

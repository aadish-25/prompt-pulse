import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { OverviewPage } from '../pages/OverviewPage';
import { DiagnosticsPage } from '../pages/DiagnosticsPage';
import { NotificationsPage } from '../pages/NotificationsPage';
import { ProfilePage } from '../pages/ProfilePage';

describe('Modular Page Rendering & Role Guarding', () => {
  it('renders OverviewPage with brand KPIs, chart, and citations', () => {
    const mockProject = { brand_name: 'Acme AI', domain: ['acme.ai'] };
    const mockSummary = { visibility_percentage: 65.5, own_domain_citation_percentage: 42.0 };
    const mockPrompts = [{ id: 1, text: 'Top AI tools', active: true }];
    const mockResults = [
      { id: 101, prompt_text: 'Top AI tools', model: 'gpt-4o', status: 'done', duration_ms: 1200 },
    ];
    const mockCitations = [{ domain: 'acme.ai', retrieved: 10, cited: 5 }];

    render(
      <OverviewPage
        project={mockProject}
        summary={mockSummary}
        prompts={mockPrompts}
        results={mockResults}
        citations={mockCitations}
        onRun={vi.fn()}
        onNavigate={vi.fn()}
        onOpenRun={vi.fn()}
      />
    );

    expect(screen.getByText('Acme AI')).toBeInTheDocument();
    expect(screen.getByText('65.5%')).toBeInTheDocument();
    expect(screen.getByText('Top AI tools')).toBeInTheDocument();
  });

  it('restricts DiagnosticsPage for non-admin users', () => {
    render(
      <DiagnosticsPage
        profile={{ username: 'regular_user', is_admin: false, is_demo: false }}
        cacheStats={{ hits: 10, misses: 2 }}
        onRefresh={vi.fn()}
      />
    );

    expect(screen.getByText('Administrator Access Required')).toBeInTheDocument();
    expect(
      screen.getByText(/restricted to authorized administrators/i)
    ).toBeInTheDocument();
    // Raw JSON or sensitive metrics must NOT be visible
    expect(screen.queryByText(/cache telemetry/i)).not.toBeInTheDocument();
  });

  it('renders DiagnosticsPage for admin users with clean subsystem cards', () => {
    render(
      <DiagnosticsPage
        profile={{ username: 'admin', is_admin: true, is_demo: false }}
        cacheStats={{ hits: 45, misses: 5 }}
        apiHealth={{ status: 'Healthy' }}
        keys={{ openrouter: 'key-set' }}
        onRefresh={vi.fn()}
      />
    );

    expect(screen.getByText('SYSTEM OBSERVABILITY')).toBeInTheDocument();
    expect(screen.getByText('Cache telemetry')).toBeInTheDocument();
    expect(screen.getByText('Service subsystems')).toBeInTheDocument();
    expect(screen.getByText('API Gateway & Router')).toBeInTheDocument();
    expect(screen.getByText('Configured and active in current session')).toBeInTheDocument();
  });

  it('renders NotificationsPage without developer contract footnotes', () => {
    const items = [
      {
        id: 'n_1',
        title: 'Weekly tracking cycle finished',
        message: 'Completed 5 prompt evaluations',
        type: 'success',
        read: false,
        created_at: new Date().toISOString(),
      },
    ];

    render(
      <NotificationsPage
        items={items}
        onRead={vi.fn()}
        onReadAll={vi.fn()}
        onDismiss={vi.fn()}
        onSavePreferences={vi.fn()}
      />
    );

    expect(screen.getByText('Weekly tracking cycle finished')).toBeInTheDocument();
    expect(screen.getByText('Completed 5 prompt evaluations')).toBeInTheDocument();
    // Must NOT contain internal developer footnotes or contract warnings
    expect(screen.queryByText(/Future backend contract/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Local notification centre.*Preview/i)).not.toBeInTheDocument();
  });

  it('ensures admin users are not locked out in ProfilePage', () => {
    const handleSave = vi.fn();
    const handlePasswordChange = vi.fn();

    render(
      <ProfilePage
        profile={{ username: 'admin', is_admin: true, is_demo: false }}
        profileEdit={{ username: 'admin', email: 'admin@promptpulse.local' }}
        setProfileEdit={vi.fn()}
        passwordChange={{ current_password: 'oldpass123', new_password: 'newpassword123' }}
        setPasswordChange={vi.fn()}
        keys={{}}
        setKeys={vi.fn()}
        onSave={handleSave}
        onChangePassword={handlePasswordChange}
        onSaveKeys={vi.fn()}
      />
    );

    const saveBtn = screen.getByRole('button', { name: /save profile/i });
    const updatePassBtn = screen.getByRole('button', { name: /update password/i });

    // Buttons must NOT be disabled for admin
    expect(saveBtn).not.toBeDisabled();
    expect(updatePassBtn).not.toBeDisabled();

    // Copy must not claim it's a demo account
    expect(screen.queryByText(/demo accounts cannot change/i)).not.toBeInTheDocument();
    expect(screen.getByText(/administrator account/i)).toBeInTheDocument();
  });
});

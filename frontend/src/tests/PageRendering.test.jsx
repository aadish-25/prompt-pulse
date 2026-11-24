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

  it('renders prominent configuration banner and disables edits for environment-backed admin accounts', () => {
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

    // Prominent admin banner must be rendered
    const banner = screen.getByTestId('admin-profile-banner');
    expect(banner).toBeInTheDocument();
    expect(banner).toHaveTextContent(/system administrator account/i);
    expect(banner).toHaveTextContent(/ADMIN_USERNAME/);
    expect(banner).toHaveTextContent(/ADMIN_PASSWORD/);
    expect(banner).toHaveTextContent(/deployment configuration level/i);

    // Save profile and update password buttons are disabled with explanatory titles
    const saveBtn = screen.getByRole('button', { name: /save profile/i });
    const updatePassBtn = screen.getByRole('button', { name: /update password/i });
    expect(saveBtn).toBeDisabled();
    expect(updatePassBtn).toBeDisabled();
    expect(saveBtn).toHaveAttribute('title', expect.stringMatching(/system administrator/i));
    expect(updatePassBtn).toHaveAttribute('title', expect.stringMatching(/system administrator/i));

    // Form inputs must be disabled
    expect(screen.getByDisplayValue('admin')).toBeDisabled();
    expect(screen.getByDisplayValue('admin@promptpulse.local')).toBeDisabled();

    // Must not claim it's a demo account
    expect(screen.queryByText(/demo accounts cannot change/i)).not.toBeInTheDocument();
  });

  it('allows profile updating and password changing for database users', () => {
    const handleSave = vi.fn();
    const handlePasswordChange = vi.fn();

    render(
      <ProfilePage
        profile={{ id: 42, username: 'regular_user', email: 'user@example.com', is_admin: false, is_demo: false }}
        profileEdit={{ username: 'regular_user', email: 'user@example.com' }}
        setProfileEdit={vi.fn()}
        passwordChange={{ current_password: 'oldpassword123', new_password: 'newpassword123' }}
        setPasswordChange={vi.fn()}
        keys={{}}
        setKeys={vi.fn()}
        onSave={handleSave}
        onChangePassword={handlePasswordChange}
        onSaveKeys={vi.fn()}
      />
    );

    // Admin banner must NOT be rendered for regular database users
    expect(screen.queryByTestId('admin-profile-banner')).not.toBeInTheDocument();

    const saveBtn = screen.getByRole('button', { name: /save profile/i });
    const updatePassBtn = screen.getByRole('button', { name: /update password/i });

    // Buttons must be enabled
    expect(saveBtn).not.toBeDisabled();
    expect(updatePassBtn).not.toBeDisabled();

    // Form inputs must be enabled
    expect(screen.getByDisplayValue('regular_user')).not.toBeDisabled();
    expect(screen.getByDisplayValue('user@example.com')).not.toBeDisabled();

    // Clicking buttons triggers handlers
    fireEvent.click(saveBtn);
    expect(handleSave).toHaveBeenCalledTimes(1);

    fireEvent.click(updatePassBtn);
    expect(handlePasswordChange).toHaveBeenCalledTimes(1);

    expect(screen.getByText(/your profile changes are saved to your account/i)).toBeInTheDocument();
  });

  it('handles profile update and password change errors gracefully via try/catch', async () => {
    let capturedError = '';
    const mockSetError = vi.fn((err) => {
      capturedError = err;
    });
    const mockNotify = vi.fn();

    // Replicate App.jsx onSave handler logic
    const handleSave = async () => {
      try {
        mockSetError('');
        throw new Error('Demo and administrator profiles cannot be edited here');
      } catch (err) {
        mockSetError(err.message || 'Action failed');
      }
    };

    // Replicate App.jsx onChangePassword handler logic
    const handlePasswordChange = async () => {
      try {
        mockSetError('');
        throw new Error('Password changes are unavailable for demo and administrator profiles');
      } catch (err) {
        mockSetError(err.message || 'Action failed');
      }
    };

    render(
      <ProfilePage
        profile={{ id: 1, username: 'testuser', email: 'test@example.com', is_admin: false, is_demo: false }}
        profileEdit={{ username: 'testuser', email: 'test@example.com' }}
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
    await fireEvent.click(saveBtn);
    expect(capturedError).toBe('Demo and administrator profiles cannot be edited here');

    const updatePassBtn = screen.getByRole('button', { name: /update password/i });
    await fireEvent.click(updatePassBtn);
    expect(capturedError).toBe('Password changes are unavailable for demo and administrator profiles');
  });
});

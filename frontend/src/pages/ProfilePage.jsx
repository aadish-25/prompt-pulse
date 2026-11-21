import { useState } from 'react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Button } from '../components/common/Button';

export function ProfilePage({
  profile = {},
  profileEdit,
  setProfileEdit,
  passwordChange,
  setPasswordChange,
  keys,
  setKeys,
  onSave,
  onChangePassword,
  onSaveKeys,
}) {
  const [avatarPreview, setAvatarPreview] = useState(profile.avatar_url || '');
  const [avatarError, setAvatarError] = useState('');

  const handleAvatar = (file) => {
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setAvatarError('Choose a JPG, PNG or WebP image.');
      return;
    }
    if (file.size > 1_500_000) {
      setAvatarError('Choose an image smaller than 1.5 MB.');
      return;
    }
    setAvatarError('');
    const reader = new FileReader();
    reader.onload = () => {
      const value = String(reader.result || '');
      setAvatarPreview(value);
      setProfileEdit((old) => ({ ...old, avatar_url: value }));
    };
    reader.readAsDataURL(file);
  };

  const isDemo = !!profile.is_demo;
  const isAdmin = !!profile.is_admin;

  return (
    <>
      <SectionHeading
        eyebrow="ACCOUNT"
        title="My Profile"
        description="Manage the personal details and sign-in credentials for your PromptPulse account."
      />

      <div className="profile-page-grid">
        <section className="panel profile-page-card">
          <div className="profile-page-heading">
            <div>
              <h2>Personal information</h2>
              <p>These details belong to your account, not an individual project.</p>
            </div>
          </div>

          <div className="profile-avatar-editor">
            <span className="profile-avatar profile-avatar-large">
              {avatarPreview ? (
                <img src={avatarPreview} alt="Profile avatar" />
              ) : (
                (profile.username || 'U').slice(0, 1).toUpperCase()
              )}
            </span>
            <label className="button button-secondary button-small">
              Upload photo
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => handleAvatar(e.target.files?.[0])}
                hidden
              />
            </label>
            <small>JPG, PNG or WebP · up to 1.5 MB</small>
            {avatarError && <small className="field-error">{avatarError}</small>}
          </div>

          <div className="form-stack">
            <label>
              Username
              <input
                value={profileEdit.username || ''}
                onChange={(e) =>
                  setProfileEdit((old) => ({ ...old, username: e.target.value }))
                }
                pattern="[A-Za-z0-9_.-]{3,80}"
                minLength={3}
                maxLength={80}
                placeholder="3–80 characters; letters, numbers, . _ -"
              />
            </label>
            <label>
              Email address
              <input
                type="email"
                value={profileEdit.email || ''}
                onChange={(e) =>
                  setProfileEdit((old) => ({ ...old, email: e.target.value }))
                }
                placeholder="you@company.com"
              />
            </label>
            <Button
              onClick={onSave}
              disabled={
                isDemo ||
                !profileEdit.username?.trim() ||
                !profileEdit.email?.trim()
              }
            >
              Save profile
            </Button>
          </div>
        </section>

        <section className="panel profile-page-card">
          <div className="profile-page-heading">
            <div>
              <h2>Change password</h2>
              <p>Choose a new password with at least eight characters.</p>
            </div>
          </div>

          <div className="form-stack">
            <label>
              Current password
              <input
                type="password"
                autoComplete="current-password"
                value={passwordChange.current_password}
                onChange={(e) =>
                  setPasswordChange((old) => ({
                    ...old,
                    current_password: e.target.value,
                  }))
                }
              />
            </label>
            <label>
              New password
              <input
                type="password"
                autoComplete="new-password"
                minLength={8}
                value={passwordChange.new_password}
                onChange={(e) =>
                  setPasswordChange((old) => ({
                    ...old,
                    new_password: e.target.value,
                  }))
                }
              />
            </label>
            <Button
              variant="secondary"
              onClick={onChangePassword}
              disabled={
                isDemo ||
                !passwordChange.current_password ||
                passwordChange.new_password.length < 8
              }
            >
              Update password
            </Button>
          </div>

          <div className="profile-access-note">
            {isDemo
              ? 'Demo accounts cannot change account details or passwords. Create an account to use these settings.'
              : isAdmin
              ? 'Administrator account: credentials and profile details are active across the system.'
              : 'Your profile changes are saved to your account.'}
          </div>
        </section>

        <section className="panel profile-page-card">
          <div className="profile-page-heading">
            <div>
              <h2>Provider API keys</h2>
              <p>
                These credentials belong to your account and are available across your projects in this browser session.
              </p>
            </div>
          </div>

          <div className="form-stack">
            {[
              ['openrouter', 'OpenRouter'],
              ['groq', 'Groq'],
              ['deepseek', 'DeepSeek'],
              ['tavily', 'Tavily Search'],
            ].map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  type="password"
                  autoComplete="off"
                  value={keys[key] || ''}
                  onChange={(e) =>
                    setKeys((old) => ({ ...old, [key]: e.target.value }))
                  }
                  placeholder={`Paste ${label} API key`}
                />
              </label>
            ))}
            <Button variant="secondary" onClick={onSaveKeys}>
              Apply provider keys
            </Button>
          </div>

          <div className="profile-access-note">
            Keys stay in memory for the current app session, are sent only with PromptPulse API requests, and are cleared when you log out or refresh.
          </div>
        </section>
      </div>
    </>
  );
}

export default ProfilePage;

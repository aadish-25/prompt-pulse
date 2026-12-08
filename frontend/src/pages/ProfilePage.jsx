import { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { Button, Card, Field, PageHeader } from '../components/common/ui';

const KEY_FIELDS = [
  ['openrouter', 'OpenRouter', 'sk-or-…'],
  ['groq', 'Groq', 'gsk_…'],
  ['deepseek', 'DeepSeek', 'sk-…'],
  ['tavily', 'Tavily (web search)', 'tvly-…'],
];

export function ProfilePage({ profile = {}, trial = null, sessionKeys = {}, onSaveProfile, onChangePassword, onSaveKeys }) {
  const locked = Boolean(profile.is_admin && !profile.id);
  const lockReason = 'The system administrator account is configured with ADMIN_USERNAME / ADMIN_PASSWORD on the server.';

  const [details, setDetails] = useState({ username: '', email: '', avatar_url: null });
  const [avatarError, setAvatarError] = useState('');
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '' });
  const [keys, setKeys] = useState(sessionKeys);
  const [busy, setBusy] = useState('');

  useEffect(() => {
    setDetails({ username: profile.username || '', email: profile.email || '', avatar_url: profile.avatar_url || null });
  }, [profile.username, profile.email, profile.avatar_url]);

  const run = async (name, fn) => {
    setBusy(name);
    try {
      return await fn();
    } finally {
      setBusy('');
    }
  };

  const pickAvatar = (file) => {
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) return setAvatarError('Use a JPG, PNG or WebP image.');
    if (file.size > 1_500_000) return setAvatarError('Use an image under 1.5 MB.');
    setAvatarError('');
    const reader = new FileReader();
    reader.onload = () => setDetails((d) => ({ ...d, avatar_url: String(reader.result || '') }));
    reader.readAsDataURL(file);
  };

  return (
    <>
      <PageHeader title="Profile" description="Your account and the API keys used in this browser session." />

      {locked && (
        <div className="alert alert-info" role="status" data-testid="locked-profile-note">
          <ShieldCheck size={16} aria-hidden />
          <span>{lockReason}</span>
        </div>
      )}

      <div className="grid grid-2">
        <Card title="Account">
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              run('profile', () => onSaveProfile(details));
            }}
          >
            <div className="avatar-row">
              <span className="avatar avatar-lg">
                {details.avatar_url ? <img src={details.avatar_url} alt="" /> : (details.username || '?')[0].toUpperCase()}
              </span>
              <label className={`btn btn-secondary btn-sm${locked ? ' is-disabled' : ''}`}>
                Upload photo
                <input type="file" accept="image/png,image/jpeg,image/webp" hidden disabled={locked} onChange={(e) => pickAvatar(e.target.files?.[0])} />
              </label>
              {avatarError && <small className="error-text">{avatarError}</small>}
            </div>
            <Field label="Username">
              <input
                className="input"
                value={details.username}
                onChange={(e) => setDetails((d) => ({ ...d, username: e.target.value }))}
                pattern="[A-Za-z0-9_.\-]{3,80}"
                title="3–80 characters: letters, numbers, dot, dash or underscore"
                required
                disabled={locked}
              />
            </Field>
            <Field label="Email">
              <input className="input" type="email" value={details.email} onChange={(e) => setDetails((d) => ({ ...d, email: e.target.value }))} required disabled={locked} />
            </Field>
            <div className="form-foot">
              <span />
              <Button type="submit" disabled={locked} loading={busy === 'profile'}>
                Save profile
              </Button>
            </div>
          </form>
        </Card>

        <Card title="Password">
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              const ok = await run('password', () => onChangePassword(passwords));
              if (ok) setPasswords({ current_password: '', new_password: '' });
            }}
          >
            <Field label="Current password">
              <input className="input" type="password" autoComplete="current-password" value={passwords.current_password} onChange={(e) => setPasswords((p) => ({ ...p, current_password: e.target.value }))} required disabled={locked} />
            </Field>
            <Field label="New password" hint="At least 8 characters">
              <input className="input" type="password" autoComplete="new-password" minLength={8} value={passwords.new_password} onChange={(e) => setPasswords((p) => ({ ...p, new_password: e.target.value }))} required disabled={locked} />
            </Field>
            <div className="form-foot">
              <span />
              <Button type="submit" variant="secondary" disabled={locked || passwords.new_password.length < 8 || !passwords.current_password} loading={busy === 'password'}>
                Update password
              </Button>
            </div>
          </form>
        </Card>
      </div>

      <Card
        title="API keys"
        description="With a key for every engine in a run plus a Tavily key, runs are billed to you and have no limits. Keys stay in this browser tab only."
      >
        {trial && !trial.is_unlimited && (
          <div className="trial-note">
            <p>
              <strong>Free trial:</strong> {trial.runs_left} of {trial.runs_limit} free runs left (up to {trial.prompts_per_run} prompts on{' '}
              {trial.engines_per_run} engines each). Add an AI key <em>and</em> a Tavily key to track without limits; with only an AI key, web search
              still uses your free runs.
            </p>
          </div>
        )}
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault();
            onSaveKeys(keys);
          }}
        >
          <div className="form-grid">
            {KEY_FIELDS.map(([id, label, placeholder]) => (
              <Field key={id} label={label}>
                <input className="input mono" type="password" autoComplete="off" spellCheck={false} value={keys[id] || ''} placeholder={placeholder} onChange={(e) => setKeys((k) => ({ ...k, [id]: e.target.value }))} />
              </Field>
            ))}
          </div>
          <div className="form-foot">
            <span className="muted small">Kept in memory only. Cleared when you refresh or log out; never stored by PromptPulse.</span>
            <Button type="submit" variant="secondary">
              Use these keys
            </Button>
          </div>
        </form>
      </Card>
    </>
  );
}

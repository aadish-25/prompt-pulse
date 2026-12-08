import { useState } from 'react';
import { ArrowLeft, Eye, EyeOff } from 'lucide-react';
import { BrandMark, ProviderMark, Wordmark } from '../components/common/brand';
import { PROVIDER_PRESETS } from '../constants/providers';
import { Button, Field } from '../components/common/ui';
import { ThemeToggle } from '../components/common/ThemeToggle';
import { apiRequestPasswordReset } from '../services/api';

// What each engine did with the example question, shown on the rings.
const RING_ENGINES = [
  { id: 'openai', status: 'Named you #2', tone: 'ok' },
  { id: 'perplexity', status: 'Cited your site', tone: 'brand' },
  { id: 'gemini', status: 'Named you #1', tone: 'ok' },
  { id: 'claude', status: "Didn't mention you", tone: 'muted' },
  { id: 'aimode', status: 'Named you #4', tone: 'ok' },
  { id: 'deepseek', status: 'Named a rival', tone: 'warn' },
];

function EngineRings() {
  const engines = RING_ENGINES.map((e) => ({ ...e, preset: PROVIDER_PRESETS.find((p) => p.id === e.id) })).filter((e) => e.preset);
  return (
    <div className="rings" role="img" aria-label="Six AI engines answering the same question about your brand">
      <span className="ring ring-1" aria-hidden />
      <span className="ring ring-2" aria-hidden />
      <span className="ring ring-3" aria-hidden />
      <span className="rings-core" aria-hidden>
        <BrandMark size="lg" />
      </span>
      <div className="rings-orbit" aria-hidden>
        {engines.map((e, i) => (
          <span key={e.id} className="ring-slot" style={{ '--angle': `${(360 / engines.length) * i - 90}deg` }}>
            <span className="ring-chip">
              <ProviderMark provider={e.preset} />
              <span className="ring-chip-text">
                <strong>{e.preset.name}</strong>
                <span className={`ring-status is-${e.tone}`}>{e.status}</span>
              </span>
            </span>
          </span>
        ))}
      </div>
    </div>
  );
}

function AnswerPreview() {
  return (
    <figure className="preview" aria-label="Example of a tracked answer">
      <div className="preview-head">
        <span className="preview-q">“best noise-cancelling headphones for travel”</span>
        <span className="badge badge-ok">ChatGPT</span>
      </div>
      <div className="preview-body">
        <p>
          For frequent flyers, the <mark>Northstar Voyager</mark> is the better value: 60-hour battery and a lighter frame<sup className="cite-ref">2</sup>. Sony still
          leads on pure noise cancelling<sup className="cite-ref">1</sup>.
        </p>
        <ol className="preview-sources">
          <li>
            <span>rtings.com</span>
            <span className="badge badge-ok">Cited</span>
          </li>
          <li className="is-own">
            <span>northstaraudio.com</span>
            <span className="badge badge-brand">Your site, cited</span>
          </li>
          <li>
            <span>reddit.com</span>
            <span className="badge badge-muted">Read, not cited</span>
          </li>
        </ol>
      </div>
    </figure>
  );
}

const SAMPLE_RATES = [
  ['openai', 72],
  ['perplexity', 81],
  ['gemini', 58],
  ['claude', 34],
  ['aimode', 66],
  ['deepseek', 19],
];

function RatePanel() {
  return (
    <figure className="rate-panel" aria-label="Example mention rate by engine">
      <figcaption>
        <strong>Northstar is named in 55% of answers</strong>
        <span className="muted">Last 30 days, 288 answers</span>
      </figcaption>
      <ul>
        {SAMPLE_RATES.map(([id, rate]) => {
          const preset = PROVIDER_PRESETS.find((p) => p.id === id);
          if (!preset) return null;
          return (
            <li key={id}>
              <span className="rate-name">{preset.name}</span>
              <span className="rate-track">
                <span className="rate-fill" style={{ width: `${rate}%`, background: `var(--eng-${id})` }} />
              </span>
              <span className="num">{rate}%</span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

function PasswordInput(props) {
  const [show, setShow] = useState(false);
  return (
    <span className="input-affix">
      <input className="input" type={show ? 'text' : 'password'} {...props} />
      <button type="button" className="input-eye" onClick={() => setShow((v) => !v)} aria-label={show ? 'Hide password' : 'Show password'} title={show ? 'Hide password' : 'Show password'}>
        {show ? <EyeOff size={16} aria-hidden /> : <Eye size={16} aria-hidden />}
      </button>
    </span>
  );
}

function ForgotPassword({ setView }) {
  const [address, setAddress] = useState('');
  const [state, setState] = useState({ busy: false, sent: false, error: '' });
  return (
    <>
      <h1>Reset your password</h1>
      {state.sent ? (
        <p className="auth-sub">
          If an account uses <strong>{address}</strong>, we’ve sent it a link to set a new password. The link works for 30 minutes. Check spam if it
          doesn’t arrive.
        </p>
      ) : (
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            setState({ busy: true, sent: false, error: '' });
            try {
              await apiRequestPasswordReset(address.trim());
              setState({ busy: false, sent: true, error: '' });
            } catch (err) {
              setState({ busy: false, sent: false, error: err.message || 'Could not send the email. Try again.' });
            }
          }}
        >
          <p className="muted auth-sub">Enter the email on your account and we’ll send you a link.</p>
          <Field label="Email">
            <input className="input" required autoFocus type="email" autoComplete="email" value={address} onChange={(e) => setAddress(e.target.value)} placeholder="you@company.com" />
          </Field>
          {state.error && <p className="error-text" role="alert">{state.error}</p>}
          <Button type="submit" loading={state.busy} className="btn-block">
            Send reset link
          </Button>
        </form>
      )}
      <p className="auth-alt">
        <button type="button" className="link" onClick={() => setView('login')}>
          Back to log in
        </button>
      </p>
    </>
  );
}

function ResetPassword({ setView, onReset, loading, error }) {
  const token = new URLSearchParams(window.location.search).get('token') || '';
  const [password, setPassword] = useState('');
  if (!token) {
    return (
      <>
        <h1>This link isn’t complete</h1>
        <p className="muted auth-sub">Open the link from the email again, or ask for a new one.</p>
        <Button className="btn-block" onClick={() => setView('forgot')}>
          Get a new link
        </Button>
      </>
    );
  }
  return (
    <>
      <h1>Choose a new password</h1>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          onReset({ token, password });
        }}
      >
        <Field label="New password" hint="8+ characters">
          <PasswordInput required autoFocus minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" />
        </Field>
        {error && <p className="error-text" role="alert">{error}</p>}
        <Button type="submit" loading={loading} className="btn-block">
          Set password and log in
        </Button>
      </form>
      <p className="muted small">This logs you out everywhere else.</p>
      {error && (
        <p className="auth-alt">
          <button type="button" className="link" onClick={() => setView('forgot')}>
            Get a new link
          </button>
        </p>
      )}
    </>
  );
}

function AuthForm({ view, setView, onSignIn, onRegister, onReset, resetEnabled, loading, error }) {
  const [login, setLogin] = useState({ username: '', password: '' });
  const [reg, setReg] = useState({ username: '', email: '', password: '' });

  return (
    <div className="auth-card">
      <button type="button" className="link auth-back" onClick={() => setView('landing')}>
        <ArrowLeft size={14} aria-hidden /> Back
      </button>

      {view === 'login' && (
        <>
          <h1>Log in</h1>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              onSignIn(login);
            }}
          >
            <Field label="Username">
              <input className="input" required autoFocus autoComplete="username" value={login.username} onChange={(e) => setLogin({ ...login, username: e.target.value })} placeholder="Enter your username" />
            </Field>
            <Field label="Password">
              <PasswordInput required autoComplete="current-password" value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} placeholder="Enter your password" />
            </Field>
            {error && <p className="error-text" role="alert">{error}</p>}
            <Button type="submit" loading={loading} className="btn-block">
              Log in
            </Button>
          </form>
          <p className="auth-alt">
            {resetEnabled ? (
              <button type="button" className="link" onClick={() => setView('forgot')}>
                Forgot password?
              </button>
            ) : (
              // Kept visible but disabled until the server can send email.
              <button type="button" className="link" disabled aria-disabled="true" title="Password reset is coming soon">
                Forgot password? <span className="muted">(coming soon)</span>
              </button>
            )}
            <span>
              New here?{' '}
              <button type="button" className="link" onClick={() => setView('register')}>
                Create an account
              </button>
            </span>
          </p>
        </>
      )}

      {view === 'register' && (
        <>
          <h1>Create your account</h1>
          <p className="muted auth-sub">Includes 2 free runs of up to 5 prompts. Add your own API keys later to remove the limits.</p>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              onRegister(reg);
            }}
          >
            <Field label="Username" hint="Letters, numbers, . _ -">
              <input className="input" required autoFocus autoComplete="username" pattern="[A-Za-z0-9_.\-]{3,80}" value={reg.username} onChange={(e) => setReg({ ...reg, username: e.target.value })} placeholder="Choose a username" />
            </Field>
            <Field label="Email">
              <input className="input" required type="email" autoComplete="email" value={reg.email} onChange={(e) => setReg({ ...reg, email: e.target.value })} placeholder="you@company.com" />
            </Field>
            <Field label="Password" hint="8+ characters">
              <PasswordInput required minLength={8} autoComplete="new-password" value={reg.password} onChange={(e) => setReg({ ...reg, password: e.target.value })} placeholder="At least 8 characters" />
            </Field>
            {error && <p className="error-text" role="alert">{error}</p>}
            <Button type="submit" loading={loading} className="btn-block">
              Create account
            </Button>
          </form>
          <p className="auth-alt">
            <span>
              Have an account?{' '}
              <button type="button" className="link" onClick={() => setView('login')}>
                Log in
              </button>
            </span>
          </p>
        </>
      )}

      {view === 'forgot' && <ForgotPassword setView={setView} />}
      {view === 'reset' && <ResetPassword setView={setView} onReset={onReset} loading={loading} error={error} />}
    </div>
  );
}

export function PublicLandingPage({ view, setView, onSignIn, onRegister, onReset, resetEnabled = false, loading, error }) {
  const isLanding = view === 'landing';
  return (
    <div className={isLanding ? 'public' : 'public public-auth'}>
      <header className="public-nav">
        <button type="button" className="brand" onClick={() => setView('landing')}>
          <BrandMark />
          <Wordmark />
        </button>
        <nav className="public-actions">
          <ThemeToggle />
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setView('login')}>
            Log in
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setView('register')}>
            Get started
          </button>
        </nav>
      </header>

      {isLanding ? (
        <main>
          <section className="hero">
            <div className="hero-copy">
              <h1>
                <span>See what AI says</span>
                <span className="hero-accent">about your brand.</span>
              </h1>
              <p className="lede">
                PromptPulse asks ChatGPT, Perplexity, Gemini, Claude, Google AI Mode and DeepSeek the questions your customers ask. You see who gets named,
                how you’re described and which pages the answers lean on.
              </p>
              <div className="hero-actions">
                <Button onClick={() => setView('register')}>Get started</Button>
              </div>
              {error && <p className="error-text" role="alert">{error}</p>}
            </div>
            <EngineRings />
          </section>

          <section className="land-section land-sample">
            <div className="land-intro">
              <h2>Every answer, with its sources</h2>
              <p>
                Each engine answers with a live web search. PromptPulse keeps the full answer, marks where your brand appears and lists the pages it read, so
                you can see which ones it trusted.
              </p>
            </div>
            <div className="land-sample-grid">
              <AnswerPreview />
              <RatePanel />
            </div>
          </section>

          <section className="land-section land-steps">
            <h2>How it works</h2>
            <ol>
              <li>
                <h3>Add the questions buyers ask</h3>
                <p>Write your own, or get suggestions from your category and competitors.</p>
              </li>
              <li>
                <h3>Run them on every engine</h3>
                <p>Once, or on a daily, weekly or monthly schedule. Each run asks every engine the same questions.</p>
              </li>
              <li>
                <h3>Watch what changes</h3>
                <p>Mention rate per engine, how you’re described, which rivals appear instead and which sites get cited.</p>
              </li>
            </ol>
          </section>

          <section className="land-close">
            <h2>Find out where you stand today.</h2>
            <Button onClick={() => setView('register')}>Get started</Button>
          </section>
        </main>
      ) : (
        <main className="auth">
          <AuthForm
            view={view}
            setView={setView}
            onSignIn={onSignIn}
            onRegister={onRegister}
            onReset={onReset}
            resetEnabled={resetEnabled}
            loading={loading}
            error={error}
          />
        </main>
      )}

      {isLanding && (
        <footer className="public-foot">
          <div className="foot-brand">
            <span className="brand">
              <BrandMark />
              <Wordmark />
            </span>
            <p className="muted">Tracks how AI answers talk about your brand. Built on live web search.</p>
          </div>
          <div className="foot-col">
            <h4>Product</h4>
            <span>Mention tracking</span>
            <span>Sources and citations</span>
            <span>Competitors</span>
            <span>Scheduled runs</span>
          </div>
          <div className="foot-col">
            <h4>Account</h4>
            <button type="button" className="link" onClick={() => setView('register')}>
              Create an account
            </button>
            <button type="button" className="link" onClick={() => setView('login')}>
              Log in to your account
            </button>
          </div>
          <small className="foot-copy muted">© {new Date().getFullYear()} PromptPulse</small>
        </footer>
      )}
    </div>
  );
}

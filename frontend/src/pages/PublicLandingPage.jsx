import { useState } from 'react';
import { ArrowLeft, ArrowRight, ListPlus, Repeat, TrendingUp } from 'lucide-react';
import { BrandMark, ProviderMark, Wordmark } from '../components/common/brand';
import { PROVIDER_PRESETS } from '../constants/providers';
import { Button, Field, PasswordInput } from '../components/common/ui';
import { ThemeToggle } from '../components/common/ThemeToggle';
import { apiRequestPasswordReset } from '../services/api';

const preset = (id) => PROVIDER_PRESETS.find((p) => p.id === id);

// Which engines named the example brand, for the strip under the hero card.
const HERO_ENGINES = [
  ['openai', true],
  ['perplexity', true],
  ['gemini', true],
  ['claude', false],
  ['aimode', true],
  ['deepseek', true],
];

function HeroVisual() {
  const engines = HERO_ENGINES.map(([id, named]) => ({ p: preset(id), named })).filter((e) => e.p);
  return (
    <div className="hero-visual">
      <div className="preview-ghost" aria-hidden>
        <span className="ghost-line" style={{ width: '38%' }} />
        <span className="ghost-line" style={{ width: '82%' }} />
        <span className="ghost-line" style={{ width: '64%' }} />
      </div>
      <AnswerPreview />
      <div className="hero-engines">
        <span className="hero-engines-marks" aria-hidden>
          {engines.map(({ p, named }) => (
            <span key={p.id} className={named ? 'is-named' : 'is-missed'} title={p.name}>
              <ProviderMark provider={p} />
            </span>
          ))}
        </span>
        <span>
          <strong>Named by 5 of 6 engines</strong>
          <span className="muted">same question, asked today</span>
        </span>
      </div>
    </div>
  );
}

function AnswerPreview() {
  const chatgpt = preset('openai');
  return (
    <figure className="preview" aria-label="Example of a tracked answer">
      <div className="preview-head">
        {chatgpt && <ProviderMark provider={chatgpt} />}
        <span className="preview-who">
          <strong>ChatGPT</strong>
          <span className="preview-q">“best noise-cancelling headphones for travel”</span>
        </span>
        <span className="preview-live">Live search</span>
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

const STEPS = [
  { icon: ListPlus, title: 'Add the questions buyers ask', body: 'Write your own, or get suggestions from your category and competitors.' },
  { icon: Repeat, title: 'Run them on every engine', body: 'Once, or daily, weekly or monthly. Each run asks every engine the same questions.' },
  { icon: TrendingUp, title: 'Watch what changes', body: 'Mention rate per engine, how you’re described, which rivals appear and which sites get cited.' },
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
            <HeroVisual />
          </section>

          <section className="land-section land-sample land-split">
            <div className="land-intro">
              <h2>
                Every answer, <span className="text-accent">with its sources</span>
              </h2>
              <p>
                Each engine answers with a live web search. PromptPulse keeps the full answer, marks where your brand appears and lists the pages it read, so
                you can see which ones it trusted.
              </p>
            </div>
            <div className="glow-wrap">
              <RatePanel />
            </div>
          </section>

          <section className="land-section land-steps">
            <h2>
              How it <span className="text-accent">works</span>
            </h2>
            <ol>
              {STEPS.map(({ icon: Icon, title, body }, i) => (
                <li key={title}>
                  <span className="step-top">
                    <span className="step-icon" aria-hidden>
                      <Icon size={17} strokeWidth={1.8} />
                    </span>
                    <span className="step-num">Step {i + 1}</span>
                  </span>
                  <h3>{title}</h3>
                  <p>{body}</p>
                </li>
              ))}
            </ol>
          </section>

          <section className="land-close">
            <div className="land-close-card">
              <div>
                <h2>Find out where you stand today.</h2>
                <p>Start with two free runs of up to 5 questions each.</p>
              </div>
              <Button onClick={() => setView('register')}>
                Get started <ArrowRight size={16} />
              </Button>
            </div>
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
          <span className="brand">
            <BrandMark />
            <Wordmark />
          </span>
          <small className="muted">
            © {new Date().getFullYear()} PromptPulse · Built by Aadish Sonawane
          </small>
        </footer>
      )}
    </div>
  );
}

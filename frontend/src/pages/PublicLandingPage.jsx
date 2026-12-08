import { useState } from 'react';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { BrandMark, Wordmark } from '../components/common/brand';
import { Button, Field } from '../components/common/ui';
import { ThemeToggle } from '../components/common/ThemeToggle';
import { apiRequestPasswordReset } from '../services/api';

function AnswerPreview() {
  return (
    <figure className="preview" aria-label="Example of a tracked answer">
      <div className="preview-head">
        <span className="mono muted">“best noise-cancelling headphones for travel”</span>
        <span className="preview-engines">
          <span className="badge badge-ok">GPT-4o mini</span>
          <span className="badge badge-muted">Gemini</span>
          <span className="badge badge-muted">Llama</span>
        </span>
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
            <span className="badge badge-brand">You · cited</span>
          </li>
          <li>
            <span>reddit.com</span>
            <span className="badge badge-muted">Retrieved</span>
          </li>
        </ol>
      </div>
      <figcaption className="preview-foot">
        <span>
          Mentioned in <strong className="num">31 of 48</strong> answers this week
        </span>
        <span className="num">65%</span>
      </figcaption>
    </figure>
  );
}

function PasswordInput(props) {
  const [show, setShow] = useState(false);
  return (
    <span className="input-affix">
      <input className="input" type={show ? 'text' : 'password'} {...props} />
      <button type="button" className="link" onClick={() => setShow((v) => !v)} aria-label={show ? 'Hide password' : 'Show password'}>
        {show ? 'Hide' : 'Show'}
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
          <p className="muted auth-sub">
            Includes 2 free runs of up to 5 prompts each. A run with fewer prompts still counts as one. Add your own API keys anytime to remove the limits.
          </p>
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
  return (
    <div className="public">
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
            Create account
          </button>
        </nav>
      </header>

      {view === 'landing' ? (
        <main>
          <section className="hero">
            <div className="hero-copy">
              <h1>See what AI says about your brand.</h1>
              <p className="lede">
                PromptPulse asks ChatGPT, Gemini, Llama and DeepSeek the questions your customers ask, then shows you whether you were mentioned, how you were described,
                and which sources the answer leaned on.
              </p>
              <div className="hero-actions">
                <Button onClick={() => setView('register')}>
                  Start free: 2 runs included <ArrowRight size={15} aria-hidden />
                </Button>
              </div>
              {error && <p className="error-text" role="alert">{error}</p>}
            </div>
            <AnswerPreview />
          </section>

          <section className="how">
            <div>
              <h2>Prompts in</h2>
              <p>Write the questions buyers ask, or have PromptPulse suggest them from your category and competitors.</p>
            </div>
            <div>
              <h2>Answers out</h2>
              <p>Each engine answers with live web search. Every answer is stored with the pages it read and cited.</p>
            </div>
            <div>
              <h2>What changed</h2>
              <p>Track your mention rate, sentiment and which competitors show up instead of you, run after run.</p>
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

      <footer className="public-foot">
        <Wordmark />
        <small className="muted">Start with 2 free runs; bring your own API keys to track without limits.</small>
      </footer>
    </div>
  );
}

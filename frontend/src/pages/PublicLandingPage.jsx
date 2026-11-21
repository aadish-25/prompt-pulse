import { useState } from 'react';
import {
  Activity,
  ArrowRight,
  BrainCircuit,
  CheckCircle2,
  Globe2,
  Play,
  TrendingUp,
} from 'lucide-react';
import { BrandMark } from '../components/common/BrandMark';
import { ThemeToggle } from '../components/common/ThemeToggle';

export function PublicLandingPage({
  view,
  setView,
  loginForm,
  setLoginForm,
  registerForm,
  setRegisterForm,
  resetEmail,
  setResetEmail,
  onSignIn,
  onDemo,
  onRegister,
  onReset,
  loading,
  error,
  message,
}) {
  const [showPassword, setShowPassword] = useState(false);

  return (
    <div className="public-site">
      <header className="public-nav">
        <button
          type="button"
          className="public-brand"
          onClick={() => setView('landing')}
        >
          <BrandMark />
          <span>
            prompt<strong>pulse</strong>
          </span>
        </button>
        <div className="public-nav-actions">
          <ThemeToggle />
          <button
            type="button"
            className="public-link"
            onClick={() => setView('login')}
          >
            Login
          </button>
          <button
            type="button"
            className="public-cta"
            onClick={() => setView('register')}
          >
            Create account <ArrowRight size={15} />
          </button>
        </div>
      </header>

      {view === 'landing' ? (
        <>
          <section className="hero-section">
            <div className="hero-copy">
              <span className="hero-kicker">
                <i /> THE AI VISIBILITY WORKSPACE
              </span>
              <h1>
                Be the brand
                <br />
                AI <em>chooses.</em>
              </h1>
              <p>
                Understand how AI engines discover, describe and recommend your brand. Track every answer, inspect the sources behind it, and understand visibility gaps.
              </p>
              <div className="hero-actions">
                <button
                  type="button"
                  className="public-cta public-cta-large"
                  onClick={() => setView('register')}
                >
                  Create your workspace <ArrowRight size={17} />
                </button>
                <button
                  type="button"
                  className="public-secondary"
                  onClick={onDemo}
                >
                  <Play size={15} /> Explore the demo
                </button>
              </div>
              <div className="hero-proof">
                <span>
                  <CheckCircle2 size={15} /> Multi-engine tracking
                </span>
                <span>
                  <CheckCircle2 size={15} /> Source-level evidence
                </span>
                <span>
                  <CheckCircle2 size={15} /> Clear visibility insights
                </span>
              </div>
            </div>

            <div className="hero-visual">
              <div className="visual-orbit orbit-one" />
              <div className="visual-orbit orbit-two" />
              <div className="visual-core">
                <BrandMark />
                <span>
                  prompt<strong>pulse</strong>
                </span>
                <small>AI visibility intelligence</small>
              </div>
              <div className="visual-float float-chatgpt">
                <b>O</b>
                <span>
                  ChatGPT<small>Brand mentioned</small>
                </span>
                <i />
              </div>
              <div className="visual-float float-gemini">
                <b>✦</b>
                <span>
                  Gemini<small>Source discovered</small>
                </span>
                <i />
              </div>
              <div className="visual-float float-claude">
                <b>A</b>
                <span>
                  Claude<small>Answer analysed</small>
                </span>
                <i />
              </div>
              <div className="visual-float float-perplexity">
                <b>P</b>
                <span>
                  Perplexity<small>Visibility tracked</small>
                </span>
                <i />
              </div>
            </div>
          </section>

          <section className="public-strip">
            <span>ONE WORKSPACE, FOUR LAYERS OF CLARITY</span>
            <div>
              <strong>01</strong> Track prompts
            </div>
            <div>
              <strong>02</strong> Compare AI engines
            </div>
            <div>
              <strong>03</strong> Inspect citations
            </div>
            <div>
              <strong>04</strong> Understand visibility
            </div>
          </section>

          <section className="public-feature-section">
            <div>
              <span className="hero-kicker">BUILT FOR THE WAY AI SEARCH WORKS</span>
              <h2>
                From one prompt to
                <br />
                <em>the complete picture.</em>
              </h2>
            </div>
            <div className="public-feature-grid">
              <article>
                <span>01</span>
                <Activity />
                <h3>Track at scale</h3>
                <p>Run an entire prompt set across the AI engines your team cares about.</p>
              </article>
              <article>
                <span>02</span>
                <Globe2 />
                <h3>See the evidence</h3>
                <p>Follow answers back to retrieved domains, cited sources and search queries.</p>
              </article>
              <article>
                <span>03</span>
                <BrainCircuit />
                <h3>Understand the story</h3>
                <p>Explore brand sentiment, competitor mentions and model-by-model differences.</p>
              </article>
              <article>
                <span>04</span>
                <TrendingUp />
                <h3>Know what to do next</h3>
                <p>Understand visibility gaps across your content and brand.</p>
              </article>
            </div>
          </section>

          <footer className="public-footer">
            <span>
              prompt<strong>pulse</strong>
            </span>
            <small>AI visibility, made observable.</small>
          </footer>
        </>
      ) : (
        <section className="auth-layout">
          <div className="auth-aside">
            <span className="hero-kicker">
              <i /> PROMPTPULSE WORKSPACE
            </span>
            <h1>
              {view === 'register' ? (
                'Start measuring your AI visibility.'
              ) : view === 'reset' ? (
                'Get back to your workspace.'
              ) : (
                <>
                  Welcome <em>back.</em>
                </>
              )}
            </h1>
            <p>
              {view === 'register'
                ? 'Create an account, set up your brand, choose your AI engines and start your first tracking cycle.'
                : 'Your prompts, AI answers and visibility history are ready when you are.'}
            </p>
            <div className="auth-aside-mark">
              <BrandMark />
              <span>
                prompt<strong>pulse</strong>
              </span>
            </div>
          </div>

          <div className="auth-card">
            <button
              type="button"
              className="auth-back"
              onClick={() => setView('landing')}
            >
              <ArrowRight size={14} /> Back to home
            </button>

            {view === 'login' && (
              <>
                <span className="auth-eyebrow">ACCOUNT ACCESS</span>
                <h2>Login</h2>
                <p>Continue to your PromptPulse workspace.</p>
                <form onSubmit={onSignIn}>
                  <label>
                    Username
                    <input
                      required
                      value={loginForm.username}
                      onChange={(e) =>
                        setLoginForm({ ...loginForm, username: e.target.value })
                      }
                      placeholder="Enter your username"
                      autoFocus
                    />
                  </label>
                  <label>
                    Password
                    <div className="password-field">
                      <input
                        required
                        type={showPassword ? 'text' : 'password'}
                        value={loginForm.password}
                        onChange={(e) =>
                          setLoginForm({ ...loginForm, password: e.target.value })
                        }
                        placeholder="Enter your password"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((v) => !v)}
                      >
                        {showPassword ? 'Hide' : 'Show'}
                      </button>
                    </div>
                  </label>
                  <button
                    type="submit"
                    className="auth-submit"
                    disabled={loading}
                  >
                    {loading ? 'Logging in…' : 'Login'} <ArrowRight size={16} />
                  </button>
                </form>
                <button
                  type="button"
                  className="auth-text-link"
                  onClick={() => setView('reset')}
                >
                  Forgot password?
                </button>
                <div className="auth-switch">
                  New to PromptPulse?{' '}
                  <button type="button" onClick={() => setView('register')}>
                    Create an account
                  </button>
                </div>
              </>
            )}

            {view === 'register' && (
              <>
                <span className="auth-eyebrow">GET STARTED</span>
                <h2>Create your account</h2>
                <p>Your workspace starts with a brand, a few prompts and the AI engines you choose.</p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    onRegister();
                  }}
                >
                  <label>
                    Username
                    <input
                      required
                      value={registerForm.username}
                      onChange={(e) =>
                        setRegisterForm({ ...registerForm, username: e.target.value })
                      }
                      placeholder="Choose a username"
                      pattern="[A-Za-z0-9_.-]{3,80}"
                      minLength={3}
                      maxLength={80}
                      autoFocus
                    />
                  </label>
                  <label>
                    Work email
                    <input
                      required
                      type="email"
                      value={registerForm.email}
                      onChange={(e) =>
                        setRegisterForm({ ...registerForm, email: e.target.value })
                      }
                      placeholder="you@company.com"
                    />
                  </label>
                  <label>
                    Password
                    <input
                      required
                      type="password"
                      minLength={8}
                      value={registerForm.password}
                      onChange={(e) =>
                        setRegisterForm({ ...registerForm, password: e.target.value })
                      }
                      placeholder="At least 8 characters"
                    />
                  </label>
                  <button
                    type="submit"
                    className="auth-submit"
                    disabled={loading}
                  >
                    {loading ? 'Creating account…' : 'Create account'} <ArrowRight size={16} />
                  </button>
                </form>
                <div className="auth-switch">
                  Already have an account?{' '}
                  <button type="button" onClick={() => setView('login')}>
                    Login
                  </button>
                </div>
              </>
            )}

            {view === 'reset' && (
              <>
                <span className="auth-eyebrow">ACCOUNT RECOVERY</span>
                <h2>Reset password</h2>
                <p>
                  Enter the email associated with your account. We will send you instructions to reset your password.
                </p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    onReset();
                  }}
                >
                  <label>
                    Email address
                    <input
                      required
                      type="email"
                      value={resetEmail}
                      onChange={(e) => setResetEmail(e.target.value)}
                      placeholder="you@company.com"
                      autoFocus
                    />
                  </label>
                  <button type="submit" className="auth-submit" disabled={loading}>
                    {loading ? 'Sending request…' : 'Request reset link'} <ArrowRight size={16} />
                  </button>
                </form>
                <div className="auth-switch">
                  <button type="button" onClick={() => setView('login')}>
                    Return to Login
                  </button>
                </div>
              </>
            )}

            {message && <div className="auth-message">{message}</div>}
            {error && <div className="auth-error">{error}</div>}
          </div>
        </section>
      )}
    </div>
  );
}

export default PublicLandingPage;

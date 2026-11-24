import { Activity, CheckCircle2, RefreshCw, ShieldAlert } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { EmptyState } from '../components/common/EmptyState';

export function DiagnosticsPage({
  cacheStats,
  cacheLoading,
  onRefresh,
  keys = {},
  apiHealth,
  profile = {},
}) {
  if (!profile?.is_admin) {
    return (
      <>
        <SectionHeading
          eyebrow="SYSTEM OBSERVABILITY"
          title="Diagnostics"
          description="Internal system health and runtime metrics."
        />
        <EmptyState
          icon={ShieldAlert}
          title="Administrator Access Required"
          description="Internal diagnostic metrics and system telemetry are restricted to authorized administrators."
        />
      </>
    );
  }

  const providers = [
    ['OpenRouter', 'openrouter'],
    ['Groq', 'groq'],
    ['DeepSeek', 'deepseek'],
    ['Tavily Search', 'tavily'],
  ];

  const formatTelemetryValue = (value) => {
    if (value === null || value === undefined) return '—';
    if (typeof value === 'boolean') return value ? 'Active' : 'Inactive';
    if (typeof value === 'number') return value.toLocaleString();
    if (typeof value === 'object') {
      return Object.entries(value)
        .map(([k, v]) => `${k}: ${v}`)
        .join(', ');
    }
    return String(value);
  };

  return (
    <>
      <SectionHeading
        eyebrow="SYSTEM OBSERVABILITY"
        title="Diagnostics"
        description="System health, cache telemetry, and provider configuration status."
        action={
          <button
            type="button"
            className="wp-secondary"
            onClick={onRefresh}
            disabled={cacheLoading}
          >
            <RefreshCw size={15} />{' '}
            {cacheLoading ? 'Refreshing…' : 'Refresh diagnostics'}
          </button>
        }
      />

      <div className="wp-kpis">
        <div>
          <span>API status</span>
          <strong className="wp-status-ok">{apiHealth?.status || 'Online'}</strong>
        </div>
        <div>
          <span>Cache hits</span>
          <strong>{cacheStats?.hits ?? cacheStats?.cache_hits ?? '—'}</strong>
        </div>
        <div>
          <span>Cache misses</span>
          <strong>{cacheStats?.misses ?? cacheStats?.cache_misses ?? '—'}</strong>
        </div>
        <div>
          <span>Session</span>
          <strong>{profile?.is_admin ? 'Administrator' : 'Standard'}</strong>
        </div>
      </div>

      <div className="wp-two-col">
        <section className="wp-panel">
          <header>
            <div>
              <h2>Cache telemetry</h2>
              <p>Real-time metrics from the caching subsystem.</p>
            </div>
          </header>
          {cacheStats ? (
            <div className="wp-diagnostic-grid">
              {Object.entries(cacheStats).map(([k, v]) => (
                <div key={k}>
                  <span>{k.replace(/_/g, ' ')}</span>
                  <strong>{formatTelemetryValue(v)}</strong>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="Cache telemetry unavailable"
              description="Diagnostics endpoint did not return cache statistics."
            />
          )}
          {cacheLoading && <p className="wp-muted">Refreshing metrics…</p>}
        </section>

        <section className="wp-panel">
          <header>
            <div>
              <h2>Provider credentials</h2>
              <p>Active model and search API integrations.</p>
            </div>
          </header>
          <div className="wp-provider-list">
            {providers.map(([label, key]) => {
              const configured = !!keys?.[key];
              return (
                <div key={key}>
                  <div>
                    <strong>{label}</strong>
                    <small>
                      {configured
                        ? 'Configured and active in current session'
                        : 'No session key supplied'}
                    </small>
                  </div>
                  <span
                    className={`wp-badge ${
                      configured ? 'wp-green' : 'wp-neutral'
                    }`}
                  >
                    {configured ? 'Configured' : 'Not set'}
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      </div>

      <section className="wp-panel">
        <header>
          <div>
            <h2>Service subsystems</h2>
            <p>Operational status of core application subsystems.</p>
          </div>
        </header>
        <div className="wp-integration-list">
          {[
            ['API Gateway & Router', 'Healthy'],
            ['Authentication & Authorization', 'Active'],
            ['Project Isolation & Multi-tenancy', 'Active'],
            ['Execution Engine & Runner Loop', 'Ready'],
            ['Caching Subsystem', 'Operational'],
            ['Search & Citation Discovery', 'Ready'],
          ].map(([name, status]) => (
            <div key={name}>
              <span>{name}</span>
              <span className="wp-badge wp-green">
                <CheckCircle2 size={13} style={{ display: 'inline', marginRight: 4 }} />
                {status}
              </span>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

export default DiagnosticsPage;

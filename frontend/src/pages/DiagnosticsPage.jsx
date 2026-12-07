import { RefreshCw, ShieldAlert } from 'lucide-react';
import { Badge, Button, Card, EmptyState, PageHeader } from '../components/common/ui';
import { PROVIDER_KEY_HEADERS } from '../services/api';

const LABELS = { openrouter: 'OpenRouter', groq: 'Groq', deepseek: 'DeepSeek', tavily: 'Tavily' };

function format(value) {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') return value.toLocaleString();
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

export function DiagnosticsPage({ profile, cacheStats, apiHealth, loading, onRefresh, sessionKeys = {} }) {
  if (!profile?.is_admin) {
    return (
      <>
        <PageHeader title="Diagnostics" />
        <EmptyState icon={ShieldAlert} title="Administrators only" description="Ask a workspace administrator if you need system diagnostics." />
      </>
    );
  }

  const healthy = apiHealth?.status === 'ok';
  return (
    <>
      <PageHeader
        title="Diagnostics"
        description="Live readings from the API. Nothing on this page is cached or assumed."
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={onRefresh} loading={loading}>
            Refresh
          </Button>
        }
      />

      <div className="grid grid-2">
        <Card title="API health">
          <dl className="facts">
            <div>
              <dt>Status</dt>
              <dd>{apiHealth ? <Badge tone={healthy ? 'ok' : 'bad'}>{apiHealth.status}</Badge> : <span className="muted">Not checked yet</span>}</dd>
            </div>
            {apiHealth?.service && (
              <div>
                <dt>Service</dt>
                <dd>{apiHealth.service}</dd>
              </div>
            )}
          </dl>
        </Card>

        <Card title="Your session keys" description="Provider keys entered in Profile for this browser session only.">
          <dl className="facts">
            {Object.keys(PROVIDER_KEY_HEADERS).map((k) => (
              <div key={k}>
                <dt>{LABELS[k]}</dt>
                <dd>{sessionKeys[k] ? <Badge tone="ok">Set</Badge> : <span className="muted">Not set</span>}</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>

      <Card title="Cache">
        {cacheStats ? (
          <dl className="facts facts-grid">
            {Object.entries(cacheStats).map(([k, v]) => (
              <div key={k}>
                <dt>{k.replace(/_/g, ' ')}</dt>
                <dd className="mono">{format(v)}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="muted">{loading ? 'Loading…' : 'Cache statistics are unavailable.'}</p>
        )}
      </Card>
    </>
  );
}

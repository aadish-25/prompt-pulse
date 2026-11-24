import { BrainCircuit, Eye, Loader2, ShieldCheck, Target, Zap } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Button } from '../components/common/Button';
import { MetricCard } from '../components/common/MetricCard';
import { pct, sentimentTone, cx } from '../utils/formatters';

export function ModelLabPage({
  prompts = [],
  comparePrompt,
  setComparePrompt,
  report,
  loading,
  onCompare,
}) {
  return (
    <>
      <SectionHeading
        eyebrow="MODEL INTELLIGENCE"
        title="Model comparison"
        description="Run the same customer question across multiple AI engines and compare how each one represents your brand."
      />

      <section className="panel compare-form-panel">
        <div className="compare-intro">
          <div className="compare-icon">
            <BrainCircuit size={21} />
          </div>
          <div>
            <h2>Set up an evaluation</h2>
            <p>Choose a saved prompt or enter a custom customer question.</p>
          </div>
        </div>

        <label>
          Prompt to evaluate
          <select
            value={comparePrompt}
            onChange={(e) => setComparePrompt(e.target.value)}
          >
            <option value="">Choose a saved prompt…</option>
            {prompts.map((p) => (
              <option value={p.text} key={p.id}>
                {p.text}
              </option>
            ))}
          </select>
        </label>

        <div className="or-divider">
          <span>OR WRITE YOUR OWN</span>
        </div>

        <label>
          Custom prompt
          <textarea
            rows="3"
            value={comparePrompt}
            onChange={(e) => setComparePrompt(e.target.value)}
            placeholder="Which brands offer the best value for money in this category?"
          />
        </label>

        <div className="compare-submit">
          <span>
            <ShieldCheck size={15} /> Evaluates mention presence, rank, sentiment, latency and citations.
          </span>
          <Button
            icon={Zap}
            onClick={onCompare}
            disabled={!comparePrompt.trim() || loading}
          >
            {loading ? 'Evaluating models…' : 'Compare AI models'}
          </Button>
        </div>

        {loading && (
          <div className="inline-loading">
            <Loader2 size={18} /> Running a cross-model evaluation. This may take a little while…
          </div>
        )}
      </section>

      {report && (
        <>
          <div className="compare-results-heading">
            <div>
              <div className="eyebrow">EVALUATION RESULTS</div>
              <h2>How the models responded</h2>
              <p>{report.prompt_text}</p>
            </div>
            <span className="panel-period">
              {report.models_evaluated} MODELS TESTED
            </span>
          </div>

          <div className="metric-grid metric-grid-three">
            <MetricCard
              label="Visibility score"
              value={pct(report.visibility_score_pct)}
              detail="Models that mentioned your brand"
              icon={Eye}
              accent="green"
            />
            <MetricCard
              label="Brand mentions"
              value={`${report.models_mentioning_brand} / ${report.models_evaluated}`}
              detail="AI engines that included your brand"
              icon={Target}
              accent="blue"
            />
            <MetricCard
              label="Models evaluated"
              value={report.models_evaluated}
              detail="Independent model responses"
              icon={BrainCircuit}
              accent="violet"
            />
          </div>

          <div className="model-result-grid">
            {(report.evaluations || []).map((e, i) => (
              <article
                className="panel model-result-card"
                key={`${e.model_id}-${i}`}
              >
                <div className="model-result-top">
                  <span className="model-provider">{e.provider}</span>
                  <span
                    className={cx(
                      'mention-badge',
                      e.mentioned ? 'mention-yes' : 'mention-no'
                    )}
                  >
                    {e.mentioned ? 'Brand mentioned' : 'Not mentioned'}
                  </span>
                </div>
                <h3>{e.display_name || e.model_id}</h3>
                <p>{e.summary || e.error || 'No summary available.'}</p>
                <div className="model-result-stats">
                  <div>
                    <span>Sentiment</span>
                    <strong
                      className={`sentiment-chip ${sentimentTone(e.sentiment)}`}
                    >
                      {e.sentiment || '—'}
                    </strong>
                  </div>
                  <div>
                    <span>Rank</span>
                    <strong>{e.rank ?? '—'}</strong>
                  </div>
                  <div>
                    <span>Latency</span>
                    <strong>
                      {e.latency_ms ? `${Math.round(e.latency_ms)} ms` : '—'}
                    </strong>
                  </div>
                  <div>
                    <span>Citations</span>
                    <strong>{e.citations?.length || 0}</strong>
                  </div>
                </div>
                <details>
                  <summary>Read full response</summary>
                  <div className="full-response">
                    {e.full_response || e.error || 'No response content.'}
                  </div>
                </details>
              </article>
            ))}
          </div>
        </>
      )}
    </>
  );
}

export default ModelLabPage;

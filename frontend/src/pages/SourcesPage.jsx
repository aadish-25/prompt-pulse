import { useState, useEffect } from 'react';
import { ChevronDown, ExternalLink, Loader2, Search } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Pagination } from '../components/common/Pagination';
import {
  domainName,
  matchesOwnDomain,
  number,
  cx,
} from '../utils/formatters';

export function SourcesPage({
  citations = [],
  allCitations = [],
  project,
  search,
  setSearch,
  results = [],
  loading,
}) {
  const [pageNumber, setPageNumber] = useState(1);
  const [domainOpen, setDomainOpen] = useState(true);

  useEffect(() => {
    setPageNumber(1);
  }, [search]);

  const totalRetrieved = allCitations.reduce((n, c) => n + (c.retrieved || 0), 0);
  const totalCited = allCitations.reduce((n, c) => n + (c.cited || 0), 0);

  const sourceRows = results.flatMap((r) =>
    (r.web_search_results || []).map((s) => ({
      ...s,
      execution: r.id,
      prompt: r.prompt_text,
      created_at: r.created_at,
      model: r.model,
    }))
  );

  const filteredRows = sourceRows.filter((s) =>
    `${s.domain} ${s.title || ''} ${s.snippet || ''}`
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  const pages = Math.max(1, Math.ceil(filteredRows.length / 10));
  const pageRows = filteredRows.slice((pageNumber - 1) * 10, pageNumber * 10);
  const ownDomains = project?.domain || [];

  const rankedDomains = allCitations
    .slice()
    .sort((a, b) => (b.retrieved || 0) - (a.retrieved || 0));
  const topDomains = rankedDomains.slice(0, 10);
  const ownCitation = rankedDomains.find((x) =>
    matchesOwnDomain(x.domain, [ownDomains[0]])
  );
  if (
    ownCitation &&
    !topDomains.some((x) => matchesOwnDomain(x.domain, [ownDomains[0]]))
  ) {
    if (topDomains.length === 10) topDomains[9] = ownCitation;
    else topDomains.push(ownCitation);
  }

  return (
    <>
      <SectionHeading
        eyebrow="SOURCE INTELLIGENCE"
        title="Sources & citations"
        description="Workspace-wide source intelligence across every completed tracking cycle."
      />

      <div className="source-overview-grid">
        <section
          className={`panel source-rank-panel ${
            domainOpen ? 'is-expanded' : 'is-collapsed'
          }`}
        >
          <div className="panel-heading">
            <div>
              <h2>Domain performance</h2>
              <p>Domains ranked by retrieved and cited appearances</p>
            </div>
            <div className="domain-heading-actions">
              <button
                type="button"
                className="collapse-control icon-collapse"
                aria-label={
                  domainOpen
                    ? 'Collapse domain performance'
                    : 'Expand domain performance'
                }
                onClick={() => setDomainOpen((v) => !v)}
              >
                <ChevronDown className={domainOpen ? 'rotated' : ''} size={17} />
              </button>
            </div>
          </div>

          {domainOpen && (
            <div className="citation-bars">
              {topDomains.length ? (
                topDomains.map((item) => {
                  const max = Math.max(
                    1,
                    ...rankedDomains.map((x) => x.retrieved || 0)
                  );
                  const isOwn = matchesOwnDomain(item.domain, ownDomains);
                  const rank =
                    rankedDomains.findIndex((x) => x.domain === item.domain) + 1;
                  return (
                    <div
                      className={`citation-bar-row ${
                        isOwn ? 'own-domain-row' : ''
                      }`}
                      key={item.domain}
                    >
                      <div className="citation-domain">
                        <span className="domain-rank">
                          {String(rank).padStart(2, '0')}
                        </span>
                        <span>
                          {domainName(item.domain)}
                          {isOwn && <em>Your brand</em>}
                        </span>
                      </div>
                      <div className="bar-track">
                        <span
                          style={{
                            width: `${Math.max(
                              3,
                              (item.retrieved / max) * 100
                            )}%`,
                          }}
                        />
                      </div>
                      <div className="bar-count">
                        {item.cited}
                        <small> / {item.retrieved}</small>
                      </div>
                    </div>
                  );
                })
              ) : (
                <div className="muted-empty">No source domain data yet.</div>
              )}
            </div>
          )}
        </section>

        <div className="source-summary-strip">
          <span>
            <strong>{number(allCitations.length)}</strong> domains observed
          </span>
          <span>
            <strong>{number(totalRetrieved)}</strong> retrieved appearances
          </span>
          <span>
            <strong>{number(totalCited)}</strong> cited appearances
          </span>
          <span>
            <strong>
              {allCitations.length
                ? Math.round((totalCited / Math.max(totalRetrieved, 1)) * 100)
                : 0}
              %
            </strong>{' '}
            citation rate
          </span>
        </div>
      </div>

      <section className="panel source-table-panel">
        <div className="panel-heading">
          <div>
            <h2>Observed sources</h2>
            <p>Individual pages referenced by AI answers</p>
          </div>
          <div className="source-heading-tools">
            <span className="toolbar-count">{filteredRows.length} sources</span>
          </div>
        </div>

        <div className="list-toolbar" id="observed-source-toolbar">
          <div className="search-field">
            <Search size={16} />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPageNumber(1);
              }}
              placeholder="Search domains or source titles…"
            />
          </div>
          <span className="toolbar-count">{pageRows.length} on this page</span>
        </div>

        {pageRows.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Reference</th>
                </tr>
              </thead>
              <tbody>
                {pageRows.map((src, i) => {
                  const isOwn = matchesOwnDomain(src.domain || src.url, ownDomains);
                  return (
                    <tr
                      className={isOwn ? 'own-source-row' : ''}
                      key={`${src.execution}-${src.url}-${i}`}
                    >
                      <td>
                        <a
                          className="source-title"
                          href={src.url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {src.title || src.url}
                          {isOwn && <em>Your brand</em>}
                          <ExternalLink size={12} />
                        </a>
                      </td>
                      <td>
                        <span
                          className={cx(
                            'citation-state',
                            src.cited ? 'citation-yes' : 'citation-no'
                          )}
                        >
                          {src.cited ? 'Cited' : 'Retrieved'}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="table-empty">No matching source records.</div>
        )}

        <Pagination page={pageNumber} pages={pages} onChange={setPageNumber} />

        {loading && (
          <div className="page-loading">
            <Loader2 size={15} /> Updating sources…
          </div>
        )}
      </section>
    </>
  );
}

export default SourcesPage;

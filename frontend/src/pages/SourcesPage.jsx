import { useEffect, useMemo, useState } from 'react';
import { ExternalLink, FileSearch } from 'lucide-react';
import { Badge, Card, EmptyState, PageHeader, Pagination, SearchField, Tabs, paginate } from '../components/common/ui';
import { BarLegend, DomainBars } from '../components/common/DomainBars';
import { Favicon } from '../components/common/brand';
import { cx, domainName, includesText, matchesOwnDomain, number, pct, shortDate } from '../utils/formatters';
import { apiGetSourcePages } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';

const PAGE_SIZE = 15;
const DOMAIN_PAGE_SIZE = 15;

export function SourcesPage({ citations = [], project, dataVersion, search, setSearch }) {
  const [kind, setKind] = useState('all');
  const [page, setPage] = useState(1);
  const [domainPage, setDomainPage] = useState(1);
  useEffect(() => setPage(1), [search, kind]);
  useEffect(() => setDomainPage(1), [search]);
  const ownDomains = project?.domain || [];

  const totals = useMemo(() => {
    const retrieved = citations.reduce((n, c) => n + (c.retrieved || 0), 0);
    const cited = citations.reduce((n, c) => n + (c.cited || 0), 0);
    return { retrieved, cited, rate: retrieved ? (cited / retrieved) * 100 : 0 };
  }, [citations]);

  // One row per page URL, aggregated on the server.
  const sourcePages = useProjectQuery(() => apiGetSourcePages(project.id), [project.id, dataVersion]);
  const pages = useMemo(
    () => (sourcePages.data || []).map((p) => ({ ...p, domain: domainName(p.domain || p.url), last: p.last_seen })),
    [sourcePages.data]
  );

  const filtered = pages.filter(
    (p) =>
      (kind === 'all' || (kind === 'cited' ? p.cited > 0 : matchesOwnDomain(p.domain, ownDomains))) &&
      includesText(`${p.domain} ${p.title}`, search)
  );
  const view = paginate(filtered, page, PAGE_SIZE);
  const rankedDomains = useMemo(() => citations.slice().sort((a, b) => (b.retrieved || 0) - (a.retrieved || 0)), [citations]);
  const domainMatches = rankedDomains.filter((c) => includesText(c.domain, search));
  const domainView = paginate(domainMatches, domainPage, DOMAIN_PAGE_SIZE);

  if (!citations.length) {
    return (
      <>
        <PageHeader title="Sources" />
        <EmptyState icon={FileSearch} title="No sources yet" description="When engines search the web to answer your prompts, the pages they read and cite appear here." />
      </>
    );
  }

  return (
    <>
      <PageHeader title="Sources" description="The sites AI engines read, and which ones they cite, across all runs." />

      <div className="stats stats-3">
        <div className="stat">
          <span className="stat-label">Domains seen</span>
          <strong className="stat-value num">{number(citations.length)}</strong>
        </div>
        <div className="stat">
          <span className="stat-label">Pages retrieved</span>
          <strong className="stat-value num">{number(totals.retrieved)}</strong>
          <span className="stat-detail">{number(totals.cited)} cited</span>
        </div>
        <div className="stat">
          <span className="stat-label">Citation rate</span>
          <strong className="stat-value num">{pct(totals.rate)}</strong>
          <span className="stat-detail">of retrieved pages</span>
        </div>
      </div>

      <div className="grid grid-side">
        <Card title="Domains" description={search ? `Matching “${search}”` : 'Ranked by how often search found them.'}>
          {domainView.rows.length ? (
            <DomainBars citations={domainView.rows} ranked={rankedDomains} ownDomains={ownDomains} showOwn={false} />
          ) : (
            <EmptyState compact title="No domains match" />
          )}
          <BarLegend />
          {domainView.pages > 1 && (
            <div className="card-foot card-foot-inline">
              <span className="muted num">{domainMatches.length} domains</span>
              <Pagination page={domainView.page} pages={domainView.pages} onChange={setDomainPage} />
            </div>
          )}
        </Card>

        <Card flush title="Pages" description="Individual pages, most cited first.">
          <div className="toolbar">
            <Tabs
              label="Filter pages"
              value={kind}
              onChange={setKind}
              tabs={[
                { id: 'all', label: 'All', count: pages.length },
                { id: 'cited', label: 'Cited', count: pages.filter((p) => p.cited).length },
                { id: 'own', label: 'Your site', count: pages.filter((p) => matchesOwnDomain(p.domain, ownDomains)).length },
              ]}
            />
            <SearchField value={search} onChange={setSearch} placeholder="Search domains or titles" className="toolbar-search" />
          </div>
          {view.rows.length ? (
            <div className="table-wrap">
              <table className="table table-sources">
                <colgroup>
                  <col />
                  <col className="col-num" />
                  <col className="col-num" />
                  <col className="col-date" />
                </colgroup>
                <thead>
                  <tr>
                    <th>Page</th>
                    <th className="num">Cited</th>
                    <th className="num">Found</th>
                    <th className="num">Last</th>
                  </tr>
                </thead>
                <tbody>
                  {view.rows.map((p) => {
                    const own = matchesOwnDomain(p.domain, ownDomains);
                    return (
                      <tr key={p.url} className={cx(own && 'is-own')}>
                        <td className="cell-main">
                          <a href={p.url} target="_blank" rel="noreferrer noopener" className="source-cell">
                            <Favicon domain={p.domain} />
                            <span className="truncate">{p.title || p.url}</span>
                            <ExternalLink size={12} aria-hidden className="muted" />
                          </a>
                          <small className="muted">
                            {p.domain} {own && <Badge tone="brand">Your site</Badge>}
                          </small>
                        </td>
                        <td className="num">{p.cited}</td>
                        <td className="num">{p.retrieved}</td>
                        <td className="num nowrap">{shortDate(p.last)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState compact title="No pages match" />
          )}
          {view.pages > 1 && (
            <div className="card-foot">
              <span className="muted num">{filtered.length} pages</span>
              <Pagination page={view.page} pages={view.pages} onChange={setPage} />
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

import { useState, useEffect } from 'react';
import { ChevronDown, Layers3, Loader2, Search } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Pagination } from '../components/common/Pagination';
import { EmptyState } from '../components/common/EmptyState';
import { pct } from '../utils/formatters';

export function CompetitorsPage({
  summary,
  results = [],
  project,
  search,
  setSearch,
  loading,
}) {
  const [pageNumber, setPageNumber] = useState(1);
  const [competitorsOpen, setCompetitorsOpen] = useState(true);

  const allCounts = summary?.top_competitors || [];
  const total = allCounts.reduce((s, c) => s + c.count, 0);
  const counts = allCounts.filter((c) =>
    c.brand.toLowerCase().includes((search || '').toLowerCase())
  );
  const pages = Math.max(1, Math.ceil(counts.length / 10));
  const pageRows = counts.slice((pageNumber - 1) * 10, pageNumber * 10);

  useEffect(() => {
    setPageNumber(1);
  }, [search, pages]);

  return (
    <>
      <SectionHeading
        eyebrow="COMPETITIVE LANDSCAPE"
        title="Competitor intelligence"
        description={`Understand which brands appear alongside ${project.brand_name} across AI-generated answers.`}
      />

      <div className="competitor-board">
        <section
          className={`panel competitor-rank-panel ${
            competitorsOpen ? 'is-expanded' : 'is-collapsed'
          }`}
        >
          <div className="panel-heading">
            <div>
              <h2>Most-mentioned competitors</h2>
              <p>Brands appearing in analysed answers</p>
            </div>
            <div className="competitor-heading-actions">
              <label className="competitor-search">
                <Search size={14} />
                <input
                  value={search || ''}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search competitors…"
                />
              </label>
              <span className="panel-period">{counts.length} BRANDS</span>
              {pages > 1 && (
                <Pagination page={pageNumber} pages={pages} onChange={setPageNumber} />
              )}
              <button
                type="button"
                className="collapse-control icon-collapse"
                aria-label={
                  competitorsOpen ? 'Collapse competitors' : 'Expand competitors'
                }
                onClick={() => setCompetitorsOpen((v) => !v)}
              >
                <ChevronDown
                  className={competitorsOpen ? 'rotated' : ''}
                  size={17}
                />
              </button>
            </div>
          </div>

          {competitorsOpen ? (
            pageRows.length ? (
              <>
                <div className="ranked-competitors">
                  {pageRows.map((c, i) => (
                    <div className="ranked-competitor" key={c.brand}>
                      <span className="competitor-rank">
                        {String((pageNumber - 1) * 10 + i + 1).padStart(2, '0')}
                      </span>
                      <div className="ranked-main">
                        <div>
                          <strong>{c.brand}</strong>
                          <span>{c.count} mentions</span>
                        </div>
                        <div className="rank-track">
                          <i
                            style={{
                              width: `${Math.max(
                                2,
                                (c.count / Math.max(total, 1)) * 100
                              )}%`,
                            }}
                          />
                        </div>
                      </div>
                      <strong className="rank-share">
                        {total ? pct((c.count / total) * 100) : '0%'}
                      </strong>
                    </div>
                  ))}
                </div>
                {pages > 1 && (
                  <Pagination
                    page={pageNumber}
                    pages={pages}
                    onChange={setPageNumber}
                  />
                )}
              </>
            ) : (
              <EmptyState
                icon={Layers3}
                title="No competitor mentions yet"
                description="Competitor co-mentions will appear after completed answers have been analysed."
              />
            )
          ) : null}
        </section>
      </div>

      {loading && (
        <div className="page-loading">
          <Loader2 size={15} /> Updating competitor data…
        </div>
      )}
    </>
  );
}

export default CompetitorsPage;

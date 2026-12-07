import { useEffect, useState } from 'react';
import { Layers3 } from 'lucide-react';
import { Badge, Card, EmptyState, PageHeader, Pagination, SearchField, paginate } from '../components/common/ui';
import { includesText, pct } from '../utils/formatters';

const PAGE_SIZE = 15;

export function CompetitorsPage({ summary, project, search, setSearch }) {
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [search]);

  const all = summary?.top_competitors || [];
  const total = all.reduce((s, c) => s + c.count, 0);
  const answers = summary?.total_runs || 0;
  const tracked = new Set((project?.competitors || []).map((c) => c.toLowerCase()));
  const max = Math.max(1, ...all.map((c) => c.count));
  const filtered = all.filter((c) => includesText(c.brand, search));
  const view = paginate(filtered, page, PAGE_SIZE);
  const missingTracked = (project?.competitors || []).filter((c) => !all.some((x) => x.brand.toLowerCase() === c.toLowerCase()));

  return (
    <>
      <PageHeader title="Competitors" description={`Brands AI engines name in the same answers as ${project.brand_name}.`} />

      {all.length ? (
        <Card flush>
          <div className="toolbar">
            <span className="muted num">
              {all.length} brands across {answers} answers
            </span>
            <SearchField value={search} onChange={setSearch} placeholder="Search brands" className="toolbar-search" />
          </div>
          {view.rows.length ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th className="num col-rank">#</th>
                    <th>Brand</th>
                    <th className="col-bar">
                      <span className="sr-only">Relative mentions</span>
                    </th>
                    <th className="num">Answers</th>
                    <th className="num">Share of mentions</th>
                  </tr>
                </thead>
                <tbody>
                  {view.rows.map((c) => (
                    <tr key={c.brand}>
                      <td className="num muted col-rank">{all.indexOf(c) + 1}</td>
                      <td className="cell-main">
                        {c.brand} {tracked.has(c.brand.toLowerCase()) && <Badge>Tracked</Badge>}
                      </td>
                      <td className="col-bar">
                        <span className="bar bar-thin">
                          <span className="bar-retrieved" style={{ width: `${(c.count / max) * 100}%` }} />
                        </span>
                      </td>
                      <td className="num">{c.count}</td>
                      <td className="num">{pct(total ? (c.count / total) * 100 : 0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState compact title="No brands match" />
          )}
          {view.pages > 1 && (
            <div className="card-foot">
              <span />
              <Pagination page={view.page} pages={view.pages} onChange={setPage} />
            </div>
          )}
        </Card>
      ) : (
        <EmptyState icon={Layers3} title="No competitor data yet" description="Other brands named in completed answers will be ranked here." />
      )}

      {missingTracked.length > 0 && all.length > 0 && (
        <p className="note">
          Not yet seen in any answer: {missingTracked.join(', ')}.
        </p>
      )}
    </>
  );
}

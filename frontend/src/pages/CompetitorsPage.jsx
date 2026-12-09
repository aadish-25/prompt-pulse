import { useEffect, useState } from 'react';
import { Layers3 } from 'lucide-react';
import { Badge, Card, EmptyState, PageHeader, Pagination, SearchField, paginate } from '../components/common/ui';
import { WeeklyRivals } from '../components/common/VisibilityScore';
import { apiGetVisibilityScore } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';
import { includesText, number, pct } from '../utils/formatters';

const PAGE_SIZE = 10;

// "codecademy.com" and "Codecademy" are the same tracked competitor.
const root = (s = '') => s.toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split(/[./]/)[0].replace(/[^a-z0-9]/g, '');

export function CompetitorsPage({ summary, project, search, setSearch, dataVersion }) {
  const [page, setPage] = useState(1);
  const week = useProjectQuery(() => apiGetVisibilityScore(project.id), [project?.id, dataVersion], { enabled: Boolean(project?.id) });
  useEffect(() => setPage(1), [search]);

  const all = summary?.top_competitors || [];
  const answers = summary?.total_runs || 0;
  const yours = summary?.mentioned_count || 0;
  const trackedRoots = new Set((project?.competitors || []).map(root).filter(Boolean));
  const isTracked = (brand) => trackedRoots.has(root(brand));
  const filtered = all.filter((c) => includesText(c.brand, search));
  const view = paginate(filtered, page, PAGE_SIZE);
  const missingTracked = (project?.competitors || []).filter((c) => !all.some((x) => root(x.brand) === root(c)));

  // Share of voice: you and the top rivals, out of all brand mentions in the answers.
  // Highest share first; on a tie, your brand goes first.
  const voiceRows = [{ brand: project.brand_name, count: yours, you: true }, ...all.slice(0, 6)];
  const voiceTotal = voiceRows.reduce((n, v) => n + v.count, 0) || 1;
  const voices = voiceRows
    .map((v) => ({ ...v, share: (v.count / voiceTotal) * 100 }))
    .sort((a, b) => b.share - a.share || Number(!!b.you) - Number(!!a.you));
  const yourRank = [{ brand: project.brand_name, count: yours }, ...all].sort((a, b) => b.count - a.count).findIndex((c) => c.brand === project.brand_name) + 1;
  const leader = all[0];

  if (!all.length) {
    return (
      <>
        <PageHeader title="Competitors" description={`Brands AI engines name in the same answers as ${project.brand_name}.`} />
        <EmptyState icon={Layers3} title="No competitor data yet" description="Other brands named in completed answers will be ranked here." />
      </>
    );
  }

  return (
    <>
      <PageHeader title="Competitors" description={`Brands AI engines name in the same answers as ${project.brand_name}.`} />

      <div className="stats stats-3">
        <div className="stat">
          <span className="stat-label">Your rank among all brands</span>
          <strong className="stat-value num">#{yourRank}</strong>
          <span className="stat-detail">of {number(all.length + 1)} brands named</span>
        </div>
        <div className="stat">
          <span className="stat-label">Named most often</span>
          <strong className="stat-value">{leader?.brand}</strong>
          <span className="stat-detail num">in {number(leader?.count || 0)} answers</span>
        </div>
        <div className="stat">
          <span className="stat-label">You were named in</span>
          <strong className="stat-value num">{number(yours)}</strong>
          <span className="stat-detail num">of {number(answers)} answers</span>
        </div>
      </div>

      <div className="grid grid-side">
        <div className="stack">
          <Card title="Share of voice" description="You and the most-named brands, as a share of their mentions together.">
            <ul className="voice-list">
              {voices.map((v) => (
                <li key={v.brand} className={v.you ? 'is-own' : undefined}>
                  <span className="voice-name truncate">
                    {v.brand} {v.you && <Badge tone="brand">You</Badge>}
                  </span>
                  <span className="voice-track">
                    <span className="voice-fill" style={{ width: `${v.share}%` }} />
                  </span>
                  <span className="num">{pct(v.share)}</span>
                </li>
              ))}
            </ul>
          </Card>
          <WeeklyRivals report={week.data} brand={project.brand_name} />
        </div>

        <Card flush title="All brands named" description="Every brand the answers named, most often first.">
          <div className="toolbar">
            <span className="muted num">
              {all.length} brands across {number(answers)} answers
            </span>
            <SearchField value={search} onChange={setSearch} placeholder="Search brands" className="toolbar-search" />
          </div>
          {view.rows.length ? (
            <div className="table-wrap">
              <table className="table table-competitors">
                <colgroup>
                  <col className="col-rank" />
                  <col />
                  <col className="col-tracked" />
                  <col className="col-answers" />
                  <col className="col-answers" />
                  <col className="col-share" />
                </colgroup>
                <thead>
                  <tr>
                    <th className="num">#</th>
                    <th>Brand</th>
                    <th>Tracked</th>
                    <th className="num" title="Answers that name this brand">Mentioned</th>
                    <th className="num" title="Answers that cite a page from this brand's own website">Cited</th>
                    <th className="num">Of all answers</th>
                  </tr>
                </thead>
                <tbody>
                  {view.rows.map((c) => (
                    <tr key={c.brand}>
                      <td className="num muted">{all.indexOf(c) + 1}</td>
                      <td className="cell-main truncate">{c.brand}</td>
                      <td>{isTracked(c.brand) ? <Badge tone="brand">Tracked</Badge> : <span className="muted">No</span>}</td>
                      <td className="num">{number(c.count)}</td>
                      <td className="num">{number(c.cited || 0)}</td>
                      <td className="num">
                        <span className="share-cell">
                          <span className="bar bar-thin">
                            <span className="bar-retrieved" style={{ width: `${answers ? (c.count / answers) * 100 : 0}%` }} />
                          </span>
                          {pct(answers ? (c.count / answers) * 100 : 0)}
                        </span>
                      </td>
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
      </div>

      {missingTracked.length > 0 && <p className="note">Tracked but not named in any answer yet: {missingTracked.join(', ')}.</p>}
    </>
  );
}

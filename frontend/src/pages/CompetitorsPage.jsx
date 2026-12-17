import { useEffect, useState } from 'react';
import { Layers3 } from 'lucide-react';
import { Badge, Card, EmptyState, PageHeader, Pagination, SearchField, Tabs, paginate } from '../components/common/ui';
import { includesText, number, pct } from '../utils/formatters';

const PAGE_SIZE = 10;
const VOICE_BRANDS = 6;

// "codecademy.com" and "Codecademy" are the same tracked competitor.
const root = (s = '') => s.toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split(/[./]/)[0].replace(/[^a-z0-9]/g, '');

const VOICE_BASES = [
  { id: 'mentions', label: 'Mentions' },
  { id: 'citations', label: 'Citations' },
];

/** A bar with its percent, and the raw count ("88/105") under it. */
function RateCell({ count, total, cite = false }) {
  const rate = total ? (count / total) * 100 : 0;
  return (
    <span className="rate">
      <span className={cite ? 'rate-track is-cite' : 'rate-track'} aria-hidden>
        <span style={{ width: `${Math.min(100, rate)}%` }} />
      </span>
      <span className="num rate-value">{pct(Math.round(rate))}</span>
      <span className="num rate-count">
        {number(count)}/{number(total)}
      </span>
    </span>
  );
}

export function CompetitorsPage({ summary, project, search, setSearch }) {
  const [page, setPage] = useState(1);
  const [voiceBasis, setVoiceBasis] = useState('mentions');
  useEffect(() => setPage(1), [search]);

  const all = summary?.top_competitors || [];
  const answers = summary?.total_runs || 0;
  const yours = summary?.mentioned_count || 0;
  const yourCited = summary?.own_domain_cited_count || 0;
  const rateOf = (n) => (answers ? (n / answers) * 100 : 0);
  const trackedRoots = new Set((project?.competitors || []).map(root).filter(Boolean));
  const isTracked = (brand) => trackedRoots.has(root(brand));
  const filtered = all.filter((c) => includesText(c.brand, search));
  const view = paginate(filtered, page, PAGE_SIZE);
  const missingTracked = (project?.competitors || []).filter((c) => !all.some((x) => root(x.brand) === root(c)));

  const you = { brand: project.brand_name, count: yours, cited: yourCited, you: true };
  const yourRank = [you, ...all].sort((a, b) => b.count - a.count).indexOf(you) + 1;
  const leader = all[0];

  // Share of voice: you and the most-named rivals, out of their mentions (or
  // citations) together. Highest share first; on a tie, your brand goes first.
  const voiceKey = voiceBasis === 'citations' ? 'cited' : 'count';
  const voiceRows = [you, ...all.slice(0, VOICE_BRANDS)];
  const voiceTotal = voiceRows.reduce((n, v) => n + (v[voiceKey] || 0), 0) || 1;
  const voices = voiceRows
    .map((v) => ({ ...v, share: ((v[voiceKey] || 0) / voiceTotal) * 100 }))
    .sort((a, b) => b.share - a.share || Number(!!b.you) - Number(!!a.you));

  // Cited when named: of the answers that name a brand, how many also cite its site.
  const conversion = voiceRows
    .filter((v) => v.count > 0)
    .map((v) => ({ ...v, rate: ((v.cited || 0) / v.count) * 100 }))
    .sort((a, b) => b.rate - a.rate || Number(!!b.you) - Number(!!a.you));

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

      <div className="stats">
        <div className="stat">
          <span className="stat-label">Your rank among all brands</span>
          <strong className="stat-value num">#{yourRank}</strong>
          <span className="stat-detail">one of {number(all.length + 1)} brands named</span>
        </div>
        <div className="stat">
          <span className="stat-label">Most mentioned competitor</span>
          <strong className="stat-value truncate">
            {leader?.brand}
            <small className="num">{pct(Math.round(rateOf(leader?.count || 0)))}</small>
          </strong>
          <span className="stat-detail num">
            Mentioned in {number(leader?.count || 0)} out of {number(answers)} answers
          </span>
        </div>
        <div className="stat">
          <span className="stat-label">Your mention rate</span>
          <strong className="stat-value num">{pct(Math.round(rateOf(yours)))}</strong>
          <span className="stat-detail num">
            Mentioned in {number(yours)} out of {number(answers)} answers
          </span>
        </div>
        <div className="stat">
          <span className="stat-label">Your citation rate</span>
          <strong className="stat-value num">{pct(Math.round(rateOf(yourCited)))}</strong>
          <span className="stat-detail num">
            Cited in {number(yourCited)} out of {number(answers)} answers
          </span>
        </div>
      </div>

      <div className="grid grid-side">
        <div className="stack">
          <Card
            className="card-voice"
            title="Share of voice"
            description={`You and the most-named brands, as a share of their ${voiceBasis === 'citations' ? 'citations' : 'mentions'} together.`}
            actions={<Tabs tabs={VOICE_BASES} value={voiceBasis} onChange={setVoiceBasis} label="Share of voice basis" />}
          >
            <ul className="voice-list">
              {voices.map((v) => (
                <li key={v.brand} className={v.you ? 'is-own' : undefined}>
                  <span className="voice-name truncate">
                    {v.brand} {v.you && <Badge tone="brand">You</Badge>}
                  </span>
                  <span className="voice-track">
                    <span className="voice-fill" style={{ width: `${v.share}%` }} />
                  </span>
                  <span className="num">{pct(Math.round(v.share))}</span>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Cited when named" description="Of the answers that name each brand, the share that also cite its own website.">
            <ul className="voice-list">
              {conversion.map((v) => (
                <li key={v.brand} className={v.you ? 'is-own' : undefined}>
                  <span className="voice-name truncate">
                    {v.brand} {v.you && <Badge tone="brand">You</Badge>}
                  </span>
                  <span className="voice-track">
                    <span className="voice-fill is-cite" style={{ width: `${v.rate}%` }} />
                  </span>
                  <span className="num" title={`${number(v.cited || 0)} of ${number(v.count)} answers that name it`}>
                    {pct(Math.round(v.rate))}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <Card flush className="card-brands" title="All brands named" description="Most often named first. Your brand stays pinned on top for comparison.">
          <div className="toolbar toolbar-tight">
            <span className="muted num">
              {all.length} brands across {number(answers)} answers
            </span>
            <span className="toolbar-end">
              <SearchField value={search} onChange={setSearch} placeholder="Search brands" className="toolbar-search" />
              <Pagination page={view.page} pages={view.pages} onChange={setPage} />
            </span>
          </div>
          <div className="table-wrap">
            <table className="table table-competitors">
              <colgroup>
                <col className="col-rank" />
                <col />
                <col className="col-tracked" />
                <col className="col-rate" />
                <col className="col-rate" />
              </colgroup>
              <thead>
                <tr>
                  <th className="num">#</th>
                  <th>Brand</th>
                  <th className="is-center" title="A competitor you added to this project">Tracked</th>
                  <th title="Share of all answers that name this brand">Mention rate</th>
                  <th title="Share of all answers that cite a page from this brand's own website">Citation rate</th>
                </tr>
              </thead>
              <tbody>
                <tr className="is-own">
                  <td className="num muted">{yourRank}</td>
                  <td className="cell-main truncate">
                    <b>{project.brand_name}</b> <Badge tone="brand">You</Badge>
                  </td>
                  <td className="is-center muted">-</td>
                  <td>
                    <RateCell count={yours} total={answers} />
                  </td>
                  <td>
                    <RateCell count={yourCited} total={answers} cite />
                  </td>
                </tr>
                {view.rows.map((c) => (
                  <tr key={c.brand}>
                    <td className="num muted">{all.indexOf(c) + 1 + (all.indexOf(c) + 1 >= yourRank ? 1 : 0)}</td>
                    <td className="cell-main truncate">{c.brand}</td>
                    <td className="is-center">{isTracked(c.brand) ? <Badge tone="brand">Tracked</Badge> : <span className="muted">No</span>}</td>
                    <td>
                      <RateCell count={c.count} total={answers} />
                    </td>
                    <td>
                      <RateCell count={c.cited || 0} total={answers} cite />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!view.rows.length && <EmptyState compact title="No brands match" />}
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

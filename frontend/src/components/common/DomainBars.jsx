import { domainName, matchesOwnDomain } from '../../utils/formatters';
import { Favicon } from './brand';

/**
 * Domains ranked by retrieved appearances, with the cited share drawn inside each bar.
 * The user's own domain is always shown, pinned into the last slot if it ranks lower.
 */
export function DomainBars({ citations = [], ownDomains = [], limit = 8, ranked: rankedIn, showOwn = true }) {
  const ranked = rankedIn || citations.slice().sort((a, b) => (b.retrieved || 0) - (a.retrieved || 0));
  let items = rankedIn ? citations : ranked.slice(0, limit);
  const own = ranked.find((c) => matchesOwnDomain(c.domain, ownDomains));
  if (showOwn && own && !items.includes(own)) items = [...items.slice(0, limit - 1), own];
  const mainDomain = ownDomains[0] ? domainName(ownDomains[0]) : '';
  if (!items.length && !mainDomain) return <p className="muted">No sources recorded yet.</p>;

  const max = Math.max(1, ...items.map((c) => c.retrieved || 0));
  return (
    <ol className="domain-bars">
      {items.map((c) => {
        const isOwn = matchesOwnDomain(c.domain, ownDomains);
        const name = domainName(c.domain);
        return (
          <li key={c.domain} className={isOwn ? 'is-own' : undefined}>
            <span className="domain-rank num">#{ranked.indexOf(c) + 1}</span>
            <span className="domain-name">
              <Favicon domain={name} />
              <span className="truncate" title={name}>
                {name}
              </span>
              {isOwn && <span className="badge badge-brand">Your site</span>}
            </span>
            <span className="bar" title={`Linked in ${c.cited} answers, returned by search ${c.retrieved} times`}>
              <span className="bar-retrieved" style={{ width: `${((c.retrieved || 0) / max) * 100}%` }}>
                <span className="bar-cited" style={{ width: `${c.retrieved ? (c.cited / c.retrieved) * 100 : 0}%` }} />
              </span>
            </span>
            <span className="num domain-count">
              <strong>{c.cited}</strong> cited <span className="muted">· {c.retrieved} found</span>
            </span>
          </li>
        );
      })}
      {showOwn && !own && mainDomain && (
        <li className="is-own is-unseen">
          <span className="domain-rank num">–</span>
          <span className="domain-name">
            <Favicon domain={mainDomain} />
            <span className="truncate">{mainDomain}</span>
            <span className="badge badge-brand">Your site</span>
          </span>
          <span className="muted domain-unseen">Not seen in any answer yet</span>
        </li>
      )}
    </ol>
  );
}

export function BarLegend() {
  return (
    <p className="legend">
      <span>
        <i className="legend-swatch is-cited" /> Cited: linked in the answer
      </span>
      <span>
        <i className="legend-swatch is-retrieved" /> Found: returned by search, not linked
      </span>
    </p>
  );
}

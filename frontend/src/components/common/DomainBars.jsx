import { domainName, matchesOwnDomain } from '../../utils/formatters';
import { Favicon } from './brand';

/**
 * Domains ranked by retrieved appearances, with the cited share drawn inside each bar.
 * The user's own domain is always shown, pinned into the last slot if it ranks lower.
 */
export function DomainBars({ citations = [], ownDomains = [], limit = 5 }) {
  const ranked = citations.slice().sort((a, b) => (b.retrieved || 0) - (a.retrieved || 0));
  let items = ranked.slice(0, limit);
  const own = ranked.find((c) => matchesOwnDomain(c.domain, ownDomains));
  if (own && !items.includes(own)) items = [...items.slice(0, limit - 1), own];
  if (!items.length) return <p className="muted">No sources recorded yet.</p>;

  const max = Math.max(1, ...items.map((c) => c.retrieved || 0));
  return (
    <ol className="domain-bars">
      {items.map((c) => {
        const isOwn = matchesOwnDomain(c.domain, ownDomains);
        const name = domainName(c.domain);
        return (
          <li key={c.domain} className={isOwn ? 'is-own' : undefined}>
            <span className="domain-rank">{ranked.indexOf(c) + 1}</span>
            <span className="domain-name">
              <Favicon domain={name} />
              <span className="truncate" title={name}>
                {name}
              </span>
              {isOwn && <span className="badge badge-brand">You</span>}
            </span>
            <span className="bar" title={`${c.cited} cited of ${c.retrieved} retrieved`}>
              <span className="bar-retrieved" style={{ width: `${((c.retrieved || 0) / max) * 100}%` }}>
                <span className="bar-cited" style={{ width: `${c.retrieved ? (c.cited / c.retrieved) * 100 : 0}%` }} />
              </span>
            </span>
            <span className="num domain-count">
              {c.cited}
              <span className="muted">/{c.retrieved}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function BarLegend() {
  return (
    <p className="legend">
      <span>
        <i className="legend-swatch is-cited" /> Cited
      </span>
      <span>
        <i className="legend-swatch is-retrieved" /> Retrieved only
      </span>
    </p>
  );
}

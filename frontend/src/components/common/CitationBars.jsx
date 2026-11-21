import { domainName, matchesOwnDomain } from '../../utils/formatters';

export function CitationBars({ citations = [], limit = 5, ownDomains = [] }) {
  const own = citations.find((x) => matchesOwnDomain(x.domain, [ownDomains[0]]));
  let items = citations.slice(0, limit);
  if (own && !items.some((x) => matchesOwnDomain(x.domain, [ownDomains[0]]))) {
    items = [...items.slice(0, Math.max(0, limit - 1)), own];
  }
  const max = Math.max(1, ...items.map((x) => x.retrieved || 0));

  if (!items.length) return <div className="muted-empty">No source data yet.</div>;

  return (
    <div className="citation-bars">
      {items.map((item) => {
        const isOwn = matchesOwnDomain(item.domain, ownDomains);
        return (
          <div
            className={`citation-bar-row ${isOwn ? 'own-domain-row' : ''}`}
            key={item.domain}
          >
            <div className={`citation-domain ${isOwn ? 'own-domain' : ''}`}>
              <span className="domain-rank">
                {String(citations.findIndex((x) => x.domain === item.domain) + 1).padStart(2, '0')}
              </span>
              <span>
                {domainName(item.domain)}
                {isOwn ? <em>Your brand</em> : null}
              </span>
            </div>
            <div className="bar-track">
              <span style={{ width: `${Math.max(3, (item.retrieved / max) * 100)}%` }} />
            </div>
            <div className="bar-count">
              {item.cited}
              <small> / {item.retrieved}</small>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default CitationBars;

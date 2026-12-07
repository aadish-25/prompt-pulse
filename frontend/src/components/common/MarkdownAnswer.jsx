// Small, safe markdown renderer for model answers: headings, lists, bold, inline code,
// [n] citation markers and http(s) links. Output is React elements only (no innerHTML).

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[0-9]+(?:[,\s]+[0-9]+)*\]|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g;

function inline(text) {
  return text
    .split(INLINE)
    .filter(Boolean)
    .map((part, i) => {
      if (part.startsWith('**') && part.endsWith('**')) return <strong key={i}>{part.slice(2, -2)}</strong>;
      if (part.startsWith('`') && part.endsWith('`')) return <code key={i}>{part.slice(1, -1)}</code>;
      if (/^\[[0-9]/.test(part)) return <sup key={i} className="cite-ref">{part.slice(1, -1)}</sup>;
      const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
      if (link)
        return (
          <a key={i} href={link[2]} target="_blank" rel="noreferrer noopener">
            {link[1]}
          </a>
        );
      return part;
    });
}

export function MarkdownAnswer({ text }) {
  const lines = String(text || '')
    .replace(/\r/g, '')
    .replace(/\n?CITED:[ \t]*[\d, ]+\s*$/i, '')
    .split('\n');

  const nodes = [];
  let list = null;
  const flush = () => {
    if (!list) return;
    const Tag = list.type;
    nodes.push(
      <Tag key={`l${nodes.length}`}>
        {list.items.map((item, i) => (
          <li key={i}>{inline(item)}</li>
        ))}
      </Tag>
    );
    list = null;
  };

  lines.forEach((line, i) => {
    const t = line.trim();
    if (!t) return flush();
    const heading = t.match(/^(#{1,4})\s+(.+)$/);
    const bullet = t.match(/^[-*+]\s+(.+)$/);
    const ordered = t.match(/^\d+[.)]\s+(.+)$/);
    if (heading) {
      flush();
      const Tag = `h${Math.min(heading[1].length + 2, 6)}`;
      nodes.push(<Tag key={i}>{inline(heading[2])}</Tag>);
    } else if (bullet || ordered) {
      const type = bullet ? 'ul' : 'ol';
      if (list && list.type !== type) flush();
      list = list || { type, items: [] };
      list.items.push((bullet || ordered)[1]);
    } else {
      flush();
      nodes.push(<p key={i}>{inline(t)}</p>);
    }
  });
  flush();
  return <div className="prose">{nodes}</div>;
}

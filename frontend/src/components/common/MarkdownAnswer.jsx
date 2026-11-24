export function MarkdownAnswer({ text }) {
  const inline = (value) =>
    value
      .split(
        /(\*\*[^*]+\*\*|`[^`]+`|\[[0-9]+(?:[,\s]+[0-9]+)*\]|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g
      )
      .filter(Boolean)
      .map((part, i) => {
        if (part.startsWith('**') && part.endsWith('**'))
          return <strong key={i}>{part.slice(2, -2)}</strong>;
        if (part.startsWith('`') && part.endsWith('`'))
          return <code key={i}>{part.slice(1, -1)}</code>;
        if (/^\[[0-9]/.test(part))
          return (
            <span className="answer-citation" key={i}>
              {part}
            </span>
          );
        const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
        if (link)
          return (
            <a key={i} href={link[2]} target="_blank" rel="noreferrer">
              {link[1]}
            </a>
          );
        return part;
      });

  const visibleText = String(text || '')
    .replace(/\r/g, '')
    .replace(/\n?CITED:[ \t]*[\d, ]+\s*$/i, '')
    .replace(/\n?Cited\s+\d+\s*$/i, '');

  const lines = visibleText.split('\n');
  const nodes = [];
  let list = [];
  let listType = '';

  const flush = () => {
    if (list.length) {
      const Tag = listType === 'ol' ? 'ol' : 'ul';
      nodes.push(
        <Tag key={`list-${nodes.length}`}>
          {list.map((item, i) => (
            <li key={i}>{inline(item)}</li>
          ))}
        </Tag>
      );
      list = [];
      listType = '';
    }
  };

  lines.forEach((line, i) => {
    const trimmed = line.trim();
    if (!trimmed) {
      flush();
      return;
    }
    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/);
    const bullet = trimmed.match(/^[-*+]\s+(.+)$/);
    const ordered = trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (heading) {
      flush();
      const level = heading[1].length;
      const Tag = `h${Math.min(level + 1, 5)}`;
      nodes.push(<Tag key={i}>{inline(heading[2])}</Tag>);
    } else if (bullet || ordered) {
      const type = bullet ? 'ul' : 'ol';
      if (listType && listType !== type) flush();
      listType = type;
      list.push((bullet || ordered)[1]);
    } else {
      flush();
      nodes.push(<p key={i}>{inline(trimmed)}</p>);
    }
  });

  flush();
  return <div className="markdown-answer">{nodes}</div>;
}

export default MarkdownAnswer;

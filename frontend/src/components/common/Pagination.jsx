export function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null;

  const values = [
    ...new Set([
      1,
      ...(page > 3 ? [null] : []),
      ...Array.from({ length: pages }, (_, i) => i + 1).filter(
        (n) => n >= Math.max(2, page - 1) && n <= Math.min(pages - 1, page + 1)
      ),
      ...(page < pages - 2 ? [null] : []),
      ...(pages > 1 ? [pages] : []),
    ]),
  ];

  return (
    <div className="pagination">
      <div>
        <button disabled={page <= 1} onClick={() => onChange(page - 1)}>
          Previous
        </button>
        {values.map((n, i) =>
          n === null ? (
            <span className="pagination-ellipsis" key={`e${i}`}>
              …
            </span>
          ) : (
            <button
              key={n}
              className={page === n ? 'current' : ''}
              aria-current={page === n ? 'page' : undefined}
              onClick={() => onChange(n)}
            >
              {n}
            </button>
          )
        )}
        <button disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Next
        </button>
      </div>
    </div>
  );
}

export default Pagination;

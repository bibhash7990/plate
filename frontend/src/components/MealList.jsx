function formatWhen(iso) {
  const d = new Date(iso)
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export default function MealList({
  data,
  loading,
  deletingId,
  onDelete,
  onPageChange,
  page,
}) {
  const { results, count, next, previous } = data

  return (
    <div className="panel">
      <h2>Meals {loading ? <span className="spinner" /> : null}</h2>

      {results.length === 0 ? (
        loading ? (
          <div className="loading-note">Loading…</div>
        ) : (
          <div className="empty">No meals match these filters.</div>
        )
      ) : (
        <div>
          {results.map((m) => (
            <div className="meal" key={m.id}>
              <div className="info">
                <div className="name">
                  {m.name}
                  {m.source === 'ai' ? <span className="badge ai">AI</span> : null}
                </div>
                <div className="sub">
                  {formatWhen(m.eaten_at)} · P{m.protein_g} C{m.carbs_g} F{m.fat_g}
                  {m.tags.length ? ` · ${m.tags.join(', ')}` : ''}
                </div>
              </div>
              <div className="cals">{m.calories} kcal</div>
              <button
                className="btn danger"
                disabled={deletingId === m.id}
                onClick={() => onDelete(m.id)}
              >
                {deletingId === m.id ? '…' : 'Delete'}
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="list-footer">
        <span>{count} total</span>
        <span>
          <button
            className="btn ghost"
            disabled={!previous || loading}
            onClick={() => onPageChange(page - 1)}
          >
            ‹ Prev
          </button>
          <span> page {page} </span>
          <button
            className="btn ghost"
            disabled={!next || loading}
            onClick={() => onPageChange(page + 1)}
          >
            Next ›
          </button>
        </span>
      </div>
    </div>
  )
}

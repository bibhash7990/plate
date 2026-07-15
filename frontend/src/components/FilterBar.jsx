import { useEffect, useState } from 'react'
import { ALLOWED_TAGS } from '../constants.js'

// Date + tag + search, all combinable. Search is debounced so typing doesn't
// fire a request per keystroke.
export default function FilterBar({ filters, onChange }) {
  const [search, setSearch] = useState(filters.search || '')

  useEffect(() => {
    const id = setTimeout(() => {
      if (search !== (filters.search || '')) onChange({ search })
    }, 300)
    return () => clearTimeout(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search])

  return (
    <div className="panel">
      <h2>Filters</h2>
      <div className="filters">
        <div className="field">
          <label>Date</label>
          <input
            type="date"
            value={filters.date || ''}
            onChange={(e) => onChange({ date: e.target.value })}
          />
        </div>
        <div className="field">
          <label>Tag</label>
          <select value={filters.tag || ''} onChange={(e) => onChange({ tag: e.target.value })}>
            <option value="">All tags</option>
            {ALLOWED_TAGS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label>Search name</label>
          <input
            type="text"
            placeholder="e.g. paneer"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="field">
          <button
            className="btn secondary"
            onClick={() => {
              setSearch('')
              onChange({ date: '', tag: '', search: '' })
            }}
          >
            Clear
          </button>
        </div>
      </div>
    </div>
  )
}

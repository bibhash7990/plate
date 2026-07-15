import { useCallback, useEffect, useState } from 'react'
import { deleteMeal, getSummary, getTrends, listMeals } from './api.js'
import SummaryBar from './components/SummaryBar.jsx'
import AddMealForm from './components/AddMealForm.jsx'
import FilterBar from './components/FilterBar.jsx'
import MealList from './components/MealList.jsx'
import TrendsPanel from './components/TrendsPanel.jsx'

function todayISO() {
  const d = new Date()
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
  return local.toISOString().slice(0, 10)
}

export default function App() {
  const [filters, setFilters] = useState({
    date: todayISO(),
    tag: '',
    search: '',
    page: 1,
  })
  const [meals, setMeals] = useState({ results: [], count: 0, next: null, previous: null })
  const [summary, setSummary] = useState(null)
  const [trends, setTrends] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [deletingId, setDeletingId] = useState(null)

  // One round-trip per view: list + summary + trends fetched in parallel.
  const fetchAll = useCallback(async (f) => {
    setLoading(true)
    setError(null)
    const date = f.date || todayISO()
    try {
      const [mealsRes, summaryRes, trendsRes] = await Promise.all([
        listMeals(f),
        getSummary(date),
        getTrends(7),
      ])
      setMeals(mealsRes)
      setSummary(summaryRes)
      setTrends(trendsRes)
    } catch (e) {
      setError(e.message || 'Failed to reach the API. Is the backend running?')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchAll(filters)
  }, [filters, fetchAll])

  const patchFilters = (patch) =>
    setFilters((prev) => ({ ...prev, ...patch, page: patch.page ?? 1 }))

  const handlePage = (p) => setFilters((prev) => ({ ...prev, page: p }))
  const handleSelectDate = (date) => setFilters((prev) => ({ ...prev, date, page: 1 }))

  // After add/delete we re-fetch everything so the summary bar and trends
  // update live, with no page reload.
  const handleSaved = () => fetchAll(filters)

  const handleDelete = async (id) => {
    setDeletingId(id)
    try {
      await deleteMeal(id)
      await fetchAll(filters)
    } catch (e) {
      setError(e.message)
    } finally {
      setDeletingId(null)
    }
  }

  const effectiveDate = filters.date || todayISO()

  return (
    <div className="app">
      <header className="app-header">
        <div>
          <h1>🍽️ Plate</h1>
          <div className="subtitle">
            Meal tracker · daily goal {summary?.goal_kcal ?? 2000} kcal
          </div>
        </div>
      </header>

      {error ? <div className="banner error">{error}</div> : null}

      <div className="stack">
        <SummaryBar summary={summary} loading={loading} />

        <div className="grid two-col">
          <div className="stack">
            <AddMealForm onSaved={handleSaved} />
            <FilterBar filters={filters} onChange={patchFilters} />
            <MealList
              data={meals}
              loading={loading}
              deletingId={deletingId}
              onDelete={handleDelete}
              onPageChange={handlePage}
              page={filters.page}
            />
          </div>

          <div className="stack">
            <TrendsPanel
              trends={trends}
              goalKcal={summary?.goal_kcal}
              loading={loading}
              activeDate={effectiveDate}
              onSelectDate={handleSelectDate}
            />
          </div>
        </div>
      </div>
    </div>
  )
}

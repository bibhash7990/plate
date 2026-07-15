// Live daily summary. Re-fetched by the parent after every add/delete, which
// is what makes the calories/goal bar update without a page reload.
export default function SummaryBar({ summary, loading }) {
  if (!summary) {
    return (
      <div className="panel">
        <h2>Daily Summary</h2>
        <div className="loading-note">Loading summary…</div>
      </div>
    )
  }

  const { date, total_calories, goal_kcal, remaining_kcal, macros, meal_count, top_tags } =
    summary
  const pct = goal_kcal > 0 ? Math.min(100, Math.round((total_calories / goal_kcal) * 100)) : 0
  const over = total_calories > goal_kcal

  return (
    <div className="panel">
      <h2>Daily Summary {loading ? <span className="spinner" /> : null}</h2>
      <div className="summary-top">
        <div className="summary-cals">
          {total_calories}
          <span className="goal"> / {goal_kcal} kcal</span>
        </div>
        <div style={{ color: over ? 'var(--red)' : 'var(--green)', fontWeight: 600 }}>
          {over ? `${Math.abs(remaining_kcal)} over` : `${remaining_kcal} left`}
        </div>
      </div>

      <div className={`progress ${over ? 'over' : ''}`}>
        <span style={{ width: `${pct}%` }} />
      </div>

      <div className="summary-meta">
        <span>{date}</span>
        <span>
          {meal_count} meal{meal_count === 1 ? '' : 's'}
        </span>
      </div>

      <div className="macros">
        <div className="macro">
          <div className="val">{macros.protein_g}g</div>
          <div className="lbl">Protein</div>
        </div>
        <div className="macro">
          <div className="val">{macros.carbs_g}g</div>
          <div className="lbl">Carbs</div>
        </div>
        <div className="macro">
          <div className="val">{macros.fat_g}g</div>
          <div className="lbl">Fat</div>
        </div>
      </div>

      {top_tags.length > 0 ? (
        <div className="chips">
          {top_tags.map((t) => (
            <span key={t} className="chip">
              {t}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  )
}

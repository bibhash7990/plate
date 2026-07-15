// Hand-rolled SVG bar chart — no chart library. Bars over the daily goal are
// marked red and sit above a dashed goal line. Clicking a bar filters the meal
// list (and summary) to that day.
export default function TrendsPanel({ trends, goalKcal, loading, activeDate, onSelectDate }) {
  if (!trends) {
    return (
      <div className="panel">
        <h2>7-Day Trends</h2>
        <div className="loading-note">Loading trends…</div>
      </div>
    )
  }

  const { series, avg_daily_kcal, best_day, days_over_goal } = trends
  const goal = goalKcal || 2000

  // Geometry (viewBox scales responsively to the container width).
  const W = 700
  const H = 200
  const padX = 14
  const padTop = 18
  const padBottom = 28
  const chartH = H - padTop - padBottom
  const maxVal = Math.max(goal, ...series.map((s) => s.calories), 1)
  const slot = (W - padX * 2) / series.length
  const barW = slot * 0.62
  const scaleY = (val) => padTop + chartH * (1 - val / maxVal)
  const goalY = scaleY(goal)

  return (
    <div className="panel">
      <h2>7-Day Trends {loading ? <span className="spinner" /> : null}</h2>

      {/* animate the wrapper, not the SVG element */}
      <div className={`chart-wrap ${loading ? 'dim' : ''}`}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          width="100%"
          role="img"
          aria-label="Daily calories over the last 7 days"
        >
          <line
            x1={padX}
            x2={W - padX}
            y1={goalY}
            y2={goalY}
            stroke="var(--amber)"
            strokeDasharray="4 4"
            strokeWidth="1"
          />
          <text x={W - padX} y={goalY - 4} textAnchor="end" className="bar-label">
            goal {goal}
          </text>

          {series.map((s, i) => {
            const over = s.calories > goal
            const bx = padX + i * slot + (slot - barW) / 2
            const barH = s.calories > 0 ? Math.max(2, chartH * (s.calories / maxVal)) : 0
            const by = padTop + chartH - barH
            const isActive = s.date === activeDate

            return (
              <g key={s.date} className="bar" onClick={() => onSelectDate(s.date)}>
                <title>
                  {s.date}: {s.calories} kcal, {s.meal_count} meals
                  {over ? ' (over goal)' : ''}
                </title>
                {/* full-height transparent hit area so empty days are clickable */}
                <rect x={bx} y={padTop} width={barW} height={chartH} fill="transparent" />
                <rect
                  x={bx}
                  y={by}
                  width={barW}
                  height={barH}
                  rx="3"
                  fill={over ? 'var(--red)' : 'var(--green)'}
                  stroke={isActive ? '#fff' : 'none'}
                  strokeWidth={isActive ? 2 : 0}
                />
                {s.calories > 0 ? (
                  <text x={bx + barW / 2} y={by - 4} textAnchor="middle" className="bar-value">
                    {s.calories}
                  </text>
                ) : null}
                <text x={bx + barW / 2} y={H - 10} textAnchor="middle" className="bar-label">
                  {s.date.slice(5)}
                </text>
              </g>
            )
          })}
        </svg>
      </div>

      <div className="sr-hint">
        Click a bar to filter the list to that day. Red bars exceed the {goal} kcal goal.
      </div>

      <div className="trend-stats">
        <div className="macro">
          <div className="val">{avg_daily_kcal}</div>
          <div className="lbl">Avg kcal/day</div>
        </div>
        <div className="macro">
          <div className="val">{best_day.calories}</div>
          <div className="lbl">Best · {best_day.date.slice(5)}</div>
        </div>
        <div className="macro">
          <div className="val">{days_over_goal}</div>
          <div className="lbl">Days over goal</div>
        </div>
      </div>
    </div>
  )
}

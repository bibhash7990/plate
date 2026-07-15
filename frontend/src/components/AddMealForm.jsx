import { useState } from 'react'
import {
  ALLOWED_TAGS,
  CALORIES_MAX,
  CALORIES_MIN,
  MACRO_MAX,
  MACRO_MIN,
  NAME_MAX_LEN,
} from '../constants.js'
import { createMeal, quickAdd } from '../api.js'

function nowLocalInput() {
  // datetime-local expects 'YYYY-MM-DDTHH:mm' in the browser's local time.
  const d = new Date()
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
  return local.toISOString().slice(0, 16)
}

const EMPTY = {
  name: '',
  calories: '',
  protein_g: '',
  carbs_g: '',
  fat_g: '',
  tags: [],
  eaten_at: nowLocalInput(),
}

export default function AddMealForm({ onSaved }) {
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [submitting, setSubmitting] = useState(false)
  const [banner, setBanner] = useState(null)

  const [qaText, setQaText] = useState('')
  const [qaBusy, setQaBusy] = useState(false)

  const set = (patch) => setForm((prev) => ({ ...prev, ...patch }))
  const toggleTag = (t) =>
    setForm((prev) => ({
      ...prev,
      tags: prev.tags.includes(t) ? prev.tags.filter((x) => x !== t) : [...prev.tags, t],
    }))

  // <input type="number"> still lets users type '-', '+', '.', 'e' and scroll
  // the value. Block those keys and wheel scrolling so the field can only ever
  // hold non-negative whole numbers — no negatives, no decimals.
  const blockNonInteger = (ev) => {
    if (['e', 'E', '+', '-', '.', ','].includes(ev.key)) ev.preventDefault()
  }
  const blockWheel = (ev) => ev.currentTarget.blur()

  // Validate one whole-number field. The backend stores calories/macros in
  // integer columns, so we reject blanks (when required), decimals, negatives
  // and out-of-range values here — mirroring the serializer exactly.
  function validateInt(raw, { min, max, required, label }) {
    const value = String(raw).trim()
    if (value === '') return required ? `${label} is required.` : null
    // Reject anything that isn't a plain optionally-signed integer: no
    // decimals ("12.5"), no exponents ("1e3"), no stray characters.
    if (!/^-?\d+$/.test(value)) return `${label} must be a whole number.`
    const n = Number(value)
    if (n < min || n > max) return `Must be ${min}–${max}.`
    return null
  }

  // Client-side validation mirrors the backend serializer rules so a bad
  // request never leaves the browser.
  function validate() {
    const e = {}

    const name = form.name.trim()
    if (!name) e.name = 'Name is required.'
    else if (name.length > NAME_MAX_LEN) e.name = `Max ${NAME_MAX_LEN} characters.`

    const calErr = validateInt(form.calories, {
      min: CALORIES_MIN,
      max: CALORIES_MAX,
      required: true,
      label: 'Calories',
    })
    if (calErr) e.calories = calErr

    ;[
      ['protein_g', 'Protein'],
      ['carbs_g', 'Carbs'],
      ['fat_g', 'Fat'],
    ].forEach(([key, label]) => {
      // Macros are optional (blank -> 0) but if present must be a whole
      // number in [MACRO_MIN, MACRO_MAX] — this is what blocks negatives.
      const err = validateInt(form[key], {
        min: MACRO_MIN,
        max: MACRO_MAX,
        required: false,
        label,
      })
      if (err) e[key] = err
    })

    if (!form.eaten_at) e.eaten_at = 'Time is required.'
    else {
      const t = new Date(form.eaten_at).getTime()
      if (Number.isNaN(t)) e.eaten_at = 'Enter a valid date and time.'
      else if (t > Date.now()) e.eaten_at = 'Cannot be in the future.'
    }

    return e
  }

  async function submit(ev) {
    ev.preventDefault()
    setBanner(null)
    const e = validate()
    setErrors(e)
    if (Object.keys(e).length) return

    const payload = {
      name: form.name.trim(),
      calories: Number(form.calories),
      protein_g: Number(form.protein_g || 0),
      carbs_g: Number(form.carbs_g || 0),
      fat_g: Number(form.fat_g || 0),
      tags: form.tags,
      eaten_at: new Date(form.eaten_at).toISOString(), // -> UTC ISO 8601
    }

    setSubmitting(true)
    try {
      await createMeal(payload)
      setForm({ ...EMPTY, eaten_at: nowLocalInput() })
      setErrors({})
      setBanner({ type: 'info', text: `Added “${payload.name}”.` })
      onSaved() // triggers live refresh of summary + list + trends
    } catch (err) {
      if (err.status === 400 && err.body) {
        const mapped = {}
        Object.entries(err.body).forEach(([k, v]) => {
          mapped[k] = Array.isArray(v) ? v.join(' ') : String(v)
        })
        setErrors(mapped)
      } else {
        // 409 duplicate guard and anything else surface as a banner.
        setBanner({ type: 'error', text: err.message })
      }
    } finally {
      setSubmitting(false)
    }
  }

  async function submitQuickAdd() {
    if (!qaText.trim()) return
    setBanner(null)
    setQaBusy(true)
    try {
      const res = await quickAdd(qaText.trim())
      setQaText('')
      setBanner({ type: 'info', text: `AI added ${res.created.length} meal(s).` })
      onSaved()
    } catch (err) {
      const msg =
        err.status === 503
          ? 'AI quick-add is not configured on the server (no GROQ_API_KEY).'
          : err.message
      setBanner({ type: 'error', text: msg })
    } finally {
      setQaBusy(false)
    }
  }

  return (
    <div className="panel">
      <h2>Add a Meal</h2>
      {banner ? <div className={`banner ${banner.type}`}>{banner.text}</div> : null}

      <form onSubmit={submit}>
        <div className="form-row">
          <div className="field">
            <label>Name</label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => set({ name: e.target.value })}
              placeholder="Paneer Tikka"
              maxLength={NAME_MAX_LEN}
            />
            {errors.name ? <div className="err">{errors.name}</div> : null}
          </div>
        </div>

        <div className="form-row cols-4">
          <div className="field">
            <label>Calories</label>
            <input
              type="number"
              inputMode="numeric"
              min={CALORIES_MIN}
              max={CALORIES_MAX}
              step={1}
              value={form.calories}
              onChange={(e) => set({ calories: e.target.value })}
              onKeyDown={blockNonInteger}
              onWheel={blockWheel}
            />
            {errors.calories ? <div className="err">{errors.calories}</div> : null}
          </div>
          <div className="field">
            <label>Protein (g)</label>
            <input
              type="number"
              inputMode="numeric"
              min={MACRO_MIN}
              max={MACRO_MAX}
              step={1}
              value={form.protein_g}
              onChange={(e) => set({ protein_g: e.target.value })}
              onKeyDown={blockNonInteger}
              onWheel={blockWheel}
            />
            {errors.protein_g ? <div className="err">{errors.protein_g}</div> : null}
          </div>
          <div className="field">
            <label>Carbs (g)</label>
            <input
              type="number"
              inputMode="numeric"
              min={MACRO_MIN}
              max={MACRO_MAX}
              step={1}
              value={form.carbs_g}
              onChange={(e) => set({ carbs_g: e.target.value })}
              onKeyDown={blockNonInteger}
              onWheel={blockWheel}
            />
            {errors.carbs_g ? <div className="err">{errors.carbs_g}</div> : null}
          </div>
          <div className="field">
            <label>Fat (g)</label>
            <input
              type="number"
              inputMode="numeric"
              min={MACRO_MIN}
              max={MACRO_MAX}
              step={1}
              value={form.fat_g}
              onChange={(e) => set({ fat_g: e.target.value })}
              onKeyDown={blockNonInteger}
              onWheel={blockWheel}
            />
            {errors.fat_g ? <div className="err">{errors.fat_g}</div> : null}
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label>Tags</label>
            <div className="chips">
              {ALLOWED_TAGS.map((t) => (
                <label key={t} className={`tag-toggle ${form.tags.includes(t) ? 'on' : ''}`}>
                  <input
                    type="checkbox"
                    checked={form.tags.includes(t)}
                    onChange={() => toggleTag(t)}
                  />
                  {t}
                </label>
              ))}
            </div>
          </div>
        </div>

        <div className="form-row cols-2">
          <div className="field">
            <label>Eaten at</label>
            <input
              type="datetime-local"
              value={form.eaten_at}
              max={nowLocalInput()}
              onChange={(e) => set({ eaten_at: e.target.value })}
            />
            {errors.eaten_at ? <div className="err">{errors.eaten_at}</div> : null}
          </div>
          <div className="field" style={{ display: 'flex', alignItems: 'flex-end' }}>
            <button type="submit" className="btn" disabled={submitting} style={{ width: '100%' }}>
              {submitting ? (
                <>
                  <span className="spinner" /> Saving…
                </>
              ) : (
                'Add Meal'
              )}
            </button>
          </div>
        </div>
      </form>

      <div style={{ borderTop: '1px solid var(--border)', marginTop: 8, paddingTop: 14 }}>
        <span style={{ fontSize: 12, color: 'var(--muted)' }}>
          AI Quick-Add — describe a meal in plain text
        </span>
        <div style={{ display: 'flex', gap: 8, marginTop: 6 }}>
          <input
            type="text"
            value={qaText}
            placeholder="2 rotis, a bowl of dal makhani and one lassi"
            maxLength={500}
            onChange={(e) => setQaText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') submitQuickAdd()
            }}
          />
          <button
            type="button"
            className="btn secondary"
            disabled={qaBusy || !qaText.trim()}
            onClick={submitQuickAdd}
          >
            {qaBusy ? <span className="spinner" /> : 'Parse'}
          </button>
        </div>
      </div>
    </div>
  )
}

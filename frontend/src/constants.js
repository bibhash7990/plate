// Mirrors the backend's fixed rules so the form can validate before submitting.
export const ALLOWED_TAGS = [
  'vegetarian',
  'non-vegetarian',
  'vegan',
  'high-protein',
  'low-carb',
  'snack',
]
export const CALORIES_MIN = 1
export const CALORIES_MAX = 5000
export const NAME_MAX_LEN = 100

// Macros are grams: non-negative integers. The backend stores them in a
// PositiveIntegerField (integer, >= 0). MACRO_MAX is a sane UI ceiling that
// still sits well under the DB column limit, so the field can't be abused.
export const MACRO_MIN = 0
export const MACRO_MAX = 2000

"""Fixed domain constants for the Plate module."""

# The allowed tag set is fixed by the spec. Serializer validation rejects
# anything outside it, and the GIN index on Meal.tags keeps tag filters fast.
ALLOWED_TAGS = [
    "vegetarian",
    "non-vegetarian",
    "vegan",
    "high-protein",
    "low-carb",
    "snack",
]
ALLOWED_TAGS_SET = frozenset(ALLOWED_TAGS)

# Validation bounds (mirrored on the frontend).
CALORIES_MIN = 1
CALORIES_MAX = 5000
NAME_MAX_LEN = 100

# Duplicate-guard window: a POST is a 409 if a meal with the same normalized
# name exists within +/- this many minutes of eaten_at.
DUPLICATE_WINDOW_MINUTES = 30

# --- Bonus: AI quick-add prompt ----------------------------------------
# Module-level constant, raw-JSON-only, schema inline, well under 200 tokens.
QUICK_ADD_PROMPT = """You convert a meal description into structured data.
Return ONLY raw JSON. No prose, no markdown, no code fences.
Schema: {"meals":[{"name":string,"calories":int,"protein_g":int,"carbs_g":int,"fat_g":int,"tags":[string]}]}
Rules:
- One object per distinct food item mentioned.
- Estimate typical calories and macros for the described quantity.
- calories must be between 1 and 5000; macros are grams, integers >= 0.
- tags only from: vegetarian, non-vegetarian, vegan, high-protein, low-carb, snack. Omit any tag you are unsure of.
- Output nothing but the JSON object."""

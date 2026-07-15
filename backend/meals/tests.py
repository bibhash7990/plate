"""Endpoint and data-discipline tests for the Plate meal API.

Run with:  python manage.py test meals

These use Django's built-in APITestCase (no extra dependency) so an evaluator
can run them with `docker compose run --rm web python manage.py test` — no pip
install of pytest required. A PostgreSQL test database is required because the
model relies on ArrayField + GinIndex (Postgres-only); docker-compose provides
it. Each test runs in its own transaction and rolls back, so they never touch
the seeded data.

The most important tests here are the query-count assertions
(`assertNumQueries`): they are what actually *prove* the README's claims that
`/summary/` is 2 queries, `/trends/` is 1 query regardless of N, and the list
endpoint has no N+1.
"""
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.test import SimpleTestCase
from django.test.utils import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Meal
from .views import normalize_name

UTC = dt_timezone.utc


def make_meal(name="Test Meal", calories=300, when=None, tags=None, **extra):
    """Create a Meal directly in the DB (bypasses the API) for fixtures."""
    return Meal.objects.create(
        name=name,
        calories=calories,
        protein_g=extra.get("protein_g", 10),
        carbs_g=extra.get("carbs_g", 20),
        fat_g=extra.get("fat_g", 5),
        tags=tags if tags is not None else ["vegetarian"],
        eaten_at=when or datetime(2026, 6, 12, 13, 0, tzinfo=UTC),
        source=extra.get("source", "manual"),
    )


VALID_PAYLOAD = {
    "name": "Paneer Tikka",
    "calories": 320,
    "protein_g": 24,
    "carbs_g": 12,
    "fat_g": 18,
    "tags": ["vegetarian", "high-protein"],
    "eaten_at": "2026-06-12T13:30:00Z",
}


# ---------------------------------------------------------------------------
# POST /api/meals/  — creation, validation (400), duplicate guard (409)
# ---------------------------------------------------------------------------
class CreateMealTests(APITestCase):
    url = "/api/meals/"

    def test_create_returns_201_and_persists(self):
        res = self.client.post(self.url, VALID_PAYLOAD, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Meal.objects.count(), 1)
        self.assertEqual(res.data["name"], "Paneer Tikka")
        # Manual entries are tagged source="manual".
        self.assertEqual(res.data["source"], "manual")

    def test_calories_below_min_is_400_on_that_field(self):
        payload = {**VALID_PAYLOAD, "calories": 0}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("calories", res.data)  # per-field error, not generic

    def test_calories_above_max_is_400(self):
        payload = {**VALID_PAYLOAD, "calories": 5001}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("calories", res.data)

    def test_name_over_100_chars_is_400(self):
        payload = {**VALID_PAYLOAD, "name": "x" * 101}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", res.data)

    def test_disallowed_tag_is_400(self):
        payload = {**VALID_PAYLOAD, "tags": ["vegetarian", "keto"]}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("tags", res.data)

    def test_future_eaten_at_is_400(self):
        future = (timezone.now() + timedelta(days=1)).isoformat()
        payload = {**VALID_PAYLOAD, "eaten_at": future}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("eaten_at", res.data)

    def test_multiple_bad_fields_each_reported(self):
        payload = {**VALID_PAYLOAD, "calories": 0, "name": "x" * 101}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        # Rule 4: 400 names *each* offending field.
        self.assertIn("calories", res.data)
        self.assertIn("name", res.data)

    def test_negative_macro_is_rejected(self):
        # PositiveIntegerField -> negative macros must not be stored.
        payload = {**VALID_PAYLOAD, "protein_g": -5}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("protein_g", res.data)

    def test_duplicate_within_window_returns_409(self):
        self.client.post(self.url, VALID_PAYLOAD, format="json")
        # Same normalized name, 20 min later -> inside the ±30 min window.
        dup = {**VALID_PAYLOAD, "name": "  paneer   TIKKA  ", "eaten_at": "2026-06-12T13:50:00Z"}
        res = self.client.post(self.url, dup, format="json")
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("existing_id", res.data)
        self.assertEqual(Meal.objects.count(), 1)  # no second row created

    def test_same_name_outside_window_is_allowed(self):
        self.client.post(self.url, VALID_PAYLOAD, format="json")
        # 40 min later -> outside the ±30 min window, so it's a distinct meal.
        later = {**VALID_PAYLOAD, "eaten_at": "2026-06-12T14:10:00Z"}
        res = self.client.post(self.url, later, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Meal.objects.count(), 2)


# ---------------------------------------------------------------------------
# GET /api/meals/  — filters, pagination, and the no-N+1 query budget
# ---------------------------------------------------------------------------
class ListMealTests(APITestCase):
    url = "/api/meals/"

    def setUp(self):
        base = datetime(2026, 6, 12, 8, 0, tzinfo=UTC)
        for i in range(15):
            make_meal(
                name=f"Meal {i}",
                when=base + timedelta(hours=i),
                tags=["vegetarian"] if i % 2 == 0 else ["vegan"],
            )
        # A meal on a different day, to prove the date filter isolates a day.
        make_meal(name="Other Day", when=datetime(2026, 6, 13, 9, 0, tzinfo=UTC))

    def test_pagination_page_size_10_with_count_and_next(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["results"]), 10)  # page_size=10 enforced
        self.assertEqual(res.data["count"], 16)
        self.assertIsNotNone(res.data["next"])  # more pages exist

    def test_date_filter_isolates_the_day(self):
        res = self.client.get(self.url, {"date": "2026-06-13"})
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["name"], "Other Day")

    def test_combined_date_tag_search_filters(self):
        # date + tag + search all in one request (Rule: combinable).
        res = self.client.get(
            self.url, {"date": "2026-06-12", "tag": "vegan", "search": "Meal 1"}
        )
        self.assertEqual(res.status_code, 200)
        for row in res.data["results"]:
            self.assertIn("vegan", row["tags"])
            self.assertIn("Meal 1", row["name"])

    def test_list_is_constant_queries_no_n_plus_1(self):
        # Rule 2 / Rule 5: the list endpoint must be a constant number of
        # queries regardless of how many rows it returns. Because `tags` is an
        # array column (not a related table), rendering N meals adds no
        # per-row query. Expected: 1 COUNT + 1 page fetch = 2.
        with self.assertNumQueries(2):
            self.client.get(self.url)


# ---------------------------------------------------------------------------
# GET /api/meals/summary/  — DB aggregation, 2-query budget
# ---------------------------------------------------------------------------
class SummaryTests(APITestCase):
    url = "/api/meals/summary/"

    def setUp(self):
        day = datetime(2026, 6, 12, 10, 0, tzinfo=UTC)
        make_meal("A", calories=500, when=day, tags=["vegetarian", "high-protein"],
                  protein_g=40, carbs_g=50, fat_g=10)
        make_meal("B", calories=700, when=day + timedelta(hours=2),
                  tags=["vegetarian"], protein_g=20, carbs_g=80, fat_g=30)

    def test_summary_totals_and_remaining(self):
        res = self.client.get(self.url, {"date": "2026-06-12"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["total_calories"], 1200)
        self.assertEqual(res.data["goal_kcal"], 2000)
        self.assertEqual(res.data["remaining_kcal"], 800)
        self.assertEqual(res.data["meal_count"], 2)
        self.assertEqual(res.data["macros"], {"protein_g": 60, "carbs_g": 130, "fat_g": 40})
        # Most common tag for the day is 'vegetarian' (appears twice).
        self.assertEqual(res.data["top_tags"][0], "vegetarian")

    def test_summary_empty_day_is_zeros_not_error(self):
        res = self.client.get(self.url, {"date": "2020-01-01"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["total_calories"], 0)
        self.assertEqual(res.data["meal_count"], 0)
        self.assertEqual(res.data["remaining_kcal"], 2000)

    def test_missing_date_is_400(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date", res.data)

    def test_bad_date_is_400(self):
        res = self.client.get(self.url, {"date": "not-a-date"})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date", res.data)

    def test_summary_is_two_queries(self):
        # Rule 1: the summary is computed in the DB. Query 1 = the numeric
        # aggregation (Sum/Count), query 2 = the day's tag arrays for top_tags.
        with self.assertNumQueries(2):
            self.client.get(self.url, {"date": "2026-06-12"})

    @override_settings(DAILY_GOAL_KCAL=1500)
    def test_goal_comes_from_env_not_hardcoded(self):
        res = self.client.get(self.url, {"date": "2026-06-12"})
        self.assertEqual(res.data["goal_kcal"], 1500)
        self.assertEqual(res.data["remaining_kcal"], 300)  # 1500 - 1200


# ---------------------------------------------------------------------------
# GET /api/meals/trends/  — gap fill, range guards, 1-query budget
# ---------------------------------------------------------------------------
class TrendsTests(APITestCase):
    url = "/api/meals/trends/"

    def setUp(self):
        # Put meals on "today" and 2 days ago so there is at least one gap day
        # in a 7-day window (the day in between).
        today = timezone.now().astimezone(UTC).date()
        d0 = datetime.combine(today, datetime.min.time(), tzinfo=UTC) + timedelta(hours=12)
        make_meal("Today A", calories=1200, when=d0)
        make_meal("Today B", calories=1500, when=d0 + timedelta(hours=1))  # today over goal
        make_meal("Two ago", calories=800, when=d0 - timedelta(days=2))

    def test_default_days_is_7_and_series_is_gap_filled(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["days"], 7)
        # Gap fill: the DB can't return empty days, so the series must still
        # contain exactly 7 entries with zeros where there were no meals.
        self.assertEqual(len(res.data["series"]), 7)
        zero_days = [s for s in res.data["series"] if s["calories"] == 0]
        self.assertTrue(zero_days, "expected at least one gap-filled zero day")

    def test_best_day_and_days_over_goal(self):
        res = self.client.get(self.url)
        # Today totals 2700 kcal -> over the 2000 goal.
        self.assertGreaterEqual(res.data["days_over_goal"], 1)
        self.assertEqual(res.data["best_day"]["calories"], 2700)

    def test_avg_is_over_all_n_days_including_empty(self):
        res = self.client.get(self.url, {"days": 7})
        total = sum(s["calories"] for s in res.data["series"])
        # avg averages over all N days, empty ones included (spec).
        self.assertEqual(res.data["avg_daily_kcal"], round(total / 7))

    def test_days_below_1_is_400(self):
        res = self.client.get(self.url, {"days": 0})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("days", res.data)

    def test_days_above_30_is_400(self):
        res = self.client.get(self.url, {"days": 31})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("days", res.data)

    def test_non_integer_days_is_400(self):
        res = self.client.get(self.url, {"days": "abc"})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_trends_is_one_query_regardless_of_n(self):
        # Rule 9: the whole gap-filled series must come from a *constant* number
        # of queries — one grouped aggregation, then Python fills the gaps.
        # The count must not grow with N (7 vs 30 -> same query count).
        with self.assertNumQueries(1):
            self.client.get(self.url, {"days": 7})
        with self.assertNumQueries(1):
            self.client.get(self.url, {"days": 30})


# ---------------------------------------------------------------------------
# DELETE /api/meals/{id}/
# ---------------------------------------------------------------------------
class DeleteMealTests(APITestCase):
    def test_delete_existing_returns_204(self):
        meal = make_meal()
        res = self.client.delete(f"/api/meals/{meal.id}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Meal.objects.count(), 0)

    def test_delete_missing_returns_404(self):
        res = self.client.delete("/api/meals/999999/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# Pure helpers (no DB) — normalize_name underpins the duplicate guard.
# SimpleTestCase needs no database, so these run anywhere (even without the
# Postgres test DB the API tests require).
# ---------------------------------------------------------------------------
class NormalizeNameTests(SimpleTestCase):
    def test_lowercases_trims_and_collapses_whitespace(self):
        self.assertEqual(normalize_name("  Paneer   TIKKA  "), "paneer tikka")
        self.assertEqual(normalize_name("Dal\tMakhani"), "dal makhani")
        self.assertEqual(normalize_name("A  B   C"), "a b c")

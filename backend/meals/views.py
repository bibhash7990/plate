import json
import re
from collections import Counter
from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .constants import DUPLICATE_WINDOW_MINUTES, QUICK_ADD_PROMPT
from .models import Meal
from .serializers import MealSerializer

UTC = dt_timezone.utc


def normalize_name(name: str) -> str:
    """lowercase, trimmed, internal whitespace collapsed."""
    return re.sub(r"\s+", " ", name.strip().lower())


def parse_iso_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def day_bounds_utc(d):
    start = datetime.combine(d, time.min, tzinfo=UTC)
    return start, start + timedelta(days=1)


class MealViewSet(viewsets.ModelViewSet):
    serializer_class = MealSerializer
    queryset = Meal.objects.all()
    http_method_names = ["get", "post", "delete", "head", "options"]

    # ---- GET /api/meals/  (combinable filters + pagination) ----------
    def get_queryset(self):
        qs = Meal.objects.all()
        params = self.request.query_params

        date_str = params.get("date")
        if date_str:
            d = parse_iso_date(date_str)
            if d is None:
                return Meal.objects.none()
            start, end = day_bounds_utc(d)
            qs = qs.filter(eaten_at__gte=start, eaten_at__lt=end)

        tag = params.get("tag")
        if tag:
            qs = qs.filter(tags__contains=[tag])  # @> containment, GIN-indexed

        search = params.get("search")
        if search:
            qs = qs.filter(name__icontains=search)

        return qs

    # ---- POST /api/meals/  (validation + 409 duplicate guard) --------
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # 400, per-field errors
        data = serializer.validated_data

        eaten_at = data["eaten_at"]
        window = timedelta(minutes=DUPLICATE_WINDOW_MINUTES)
        target = normalize_name(data["name"])
        # Range scan on the indexed eaten_at column -> tiny candidate set;
        # normalized-name equality is checked in Python. One extra query.
        candidates = Meal.objects.filter(
            eaten_at__gte=eaten_at - window,
            eaten_at__lte=eaten_at + window,
        ).only("id", "name")
        for candidate in candidates:
            if normalize_name(candidate.name) == target:
                return Response(
                    {
                        "detail": (
                            "A meal with the same name already exists within "
                            f"{DUPLICATE_WINDOW_MINUTES} minutes of this time."
                        ),
                        "existing_id": candidate.id,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        self.perform_create(serializer)  # source defaults to "manual"
        headers = self.get_success_headers(serializer.data)
        return Response(
            serializer.data, status=status.HTTP_201_CREATED, headers=headers
        )

    # ---- GET /api/meals/summary/?date=YYYY-MM-DD  (DB aggregation) ----
    @action(detail=False, methods=["get"])
    def summary(self, request):
        date_str = request.query_params.get("date")
        if not date_str:
            return Response(
                {"date": ["This query parameter is required (YYYY-MM-DD)."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        d = parse_iso_date(date_str)
        if d is None:
            return Response(
                {"date": ["Invalid date. Use YYYY-MM-DD."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        start, end = day_bounds_utc(d)
        day_qs = Meal.objects.filter(eaten_at__gte=start, eaten_at__lt=end)

        # Query 1: totals, macros and count aggregated in the database.
        agg = day_qs.aggregate(
            total_calories=Coalesce(Sum("calories"), 0),
            protein_g=Coalesce(Sum("protein_g"), 0),
            carbs_g=Coalesce(Sum("carbs_g"), 0),
            fat_g=Coalesce(Sum("fat_g"), 0),
            meal_count=Count("id"),
        )

        # Query 2: only the day's tag arrays, tallied in Python.
        tag_rows = day_qs.values_list("tags", flat=True)
        counter = Counter(tag for tags in tag_rows for tag in tags)
        top_tags = [tag for tag, _ in counter.most_common(3)]

        goal = settings.DAILY_GOAL_KCAL
        total = agg["total_calories"]
        return Response(
            {
                "date": d.isoformat(),
                "total_calories": total,
                "goal_kcal": goal,
                "remaining_kcal": goal - total,
                "macros": {
                    "protein_g": agg["protein_g"],
                    "carbs_g": agg["carbs_g"],
                    "fat_g": agg["fat_g"],
                },
                "meal_count": agg["meal_count"],
                "top_tags": top_tags,
            }
        )

    # ---- GET /api/meals/trends/?days=N  (gap-filled, <= 2 queries) ----
    @action(detail=False, methods=["get"])
    def trends(self, request):
        days_raw = request.query_params.get("days", "7")
        try:
            days = int(days_raw)
        except (ValueError, TypeError):
            return Response(
                {"days": ["Must be an integer between 1 and 30."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if days < 1 or days > 30:
            return Response(
                {"days": ["Must be between 1 and 30."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        today = timezone.now().astimezone(UTC).date()
        start_date = today - timedelta(days=days - 1)
        start_dt = datetime.combine(start_date, time.min, tzinfo=UTC)
        end_dt = start_dt + timedelta(days=days)

        # THE ONLY DB QUERY: one grouped aggregation over the whole window.
        # It returns rows only for days that actually have meals.
        rows = (
            Meal.objects.filter(eaten_at__gte=start_dt, eaten_at__lt=end_dt)
            .annotate(day=TruncDate("eaten_at", tzinfo=UTC))
            .values("day")
            .annotate(
                calories=Coalesce(Sum("calories"), 0),
                meal_count=Count("id"),
            )
        )
        by_day = {row["day"]: row for row in rows}

        # Gap-fill in Python: the DB cannot return rows that don't exist, so we
        # walk all N days and drop in zeros for the missing ones.
        series = []
        for offset in range(days):
            d = start_date + timedelta(days=offset)
            row = by_day.get(d)
            series.append(
                {
                    "date": d.isoformat(),
                    "calories": row["calories"] if row else 0,
                    "meal_count": row["meal_count"] if row else 0,
                }
            )

        goal = settings.DAILY_GOAL_KCAL
        total = sum(s["calories"] for s in series)
        avg = round(total / days)  # over all N days, empty days included
        best = max(series, key=lambda s: s["calories"])
        days_over_goal = sum(1 for s in series if s["calories"] > goal)

        return Response(
            {
                "days": days,
                "series": series,
                "avg_daily_kcal": avg,
                "best_day": {"date": best["date"], "calories": best["calories"]},
                "days_over_goal": days_over_goal,
            }
        )

    # ---- BONUS: POST /api/meals/quick-add/ ---------------------------
    @action(detail=False, methods=["post"], url_path="quick-add")
    def quick_add(self, request):
        text = request.data.get("text")
        if not text or not str(text).strip():
            return Response(
                {"text": ["This field is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not settings.GROQ_API_KEY:
            return Response(
                {"detail": "AI quick-add is not configured (missing GROQ_API_KEY)."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        parsed = self._call_llm(str(text))
        if parsed is None:  # unparseable LLM output -> 422, no retry
            return Response(
                {"detail": "Could not parse meals from the provided text."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        created, errors = [], []
        now_iso = timezone.now().isoformat()
        for item in parsed:
            if not isinstance(item, dict):
                errors.append({"item": item, "error": "not an object"})
                continue
            item.setdefault("eaten_at", now_iso)
            serializer = MealSerializer(data=item)
            if serializer.is_valid():
                serializer.save(source="ai")
                created.append(serializer.data)
            else:
                errors.append(serializer.errors)

        if not created:
            return Response(
                {"detail": "No valid meals could be created.", "errors": errors},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return Response(
            {"created": created, "errors": errors}, status=status.HTTP_201_CREATED
        )

    @staticmethod
    def _call_llm(text):
        """One LLM call, no retry. Returns list[dict] or None on any failure."""
        try:
            from groq import Groq

            client = Groq(api_key=settings.GROQ_API_KEY)
            completion = client.chat.completions.create(
                model=settings.GROQ_MODEL,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": QUICK_ADD_PROMPT},
                    {"role": "user", "content": text},
                ],
            )
            payload = json.loads(completion.choices[0].message.content)
            meals = payload.get("meals")
            if not isinstance(meals, list) or not meals:
                return None
            return meals
        except Exception:
            return None

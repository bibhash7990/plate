import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.dateparse import parse_datetime

from meals.models import Meal


class Command(BaseCommand):
    help = "Load seed_meals.json into the database. Idempotent by default."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Delete existing meals and reseed.",
        )

    def handle(self, *args, **options):
        force = options["force"]
        if Meal.objects.exists() and not force:
            self.stdout.write(
                "Meals already present; skipping seed (use --force to reseed)."
            )
            return
        if force:
            Meal.objects.all().delete()

        seed_path = Path(settings.BASE_DIR) / "seed_meals.json"
        if not seed_path.exists():
            self.stderr.write(self.style.ERROR(f"Seed file not found: {seed_path}"))
            return

        with open(seed_path, encoding="utf-8") as fh:
            records = json.load(fh)

        meals = [
            Meal(
                name=r["name"],
                calories=r["calories"],
                protein_g=r.get("protein_g", 0),
                carbs_g=r.get("carbs_g", 0),
                fat_g=r.get("fat_g", 0),
                tags=r.get("tags", []),
                eaten_at=parse_datetime(r["eaten_at"]),
                source=r.get("source", "manual"),
            )
            for r in records
        ]
        Meal.objects.bulk_create(meals)
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(meals)} meals."))

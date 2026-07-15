from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models


class Meal(models.Model):
    """A single logged meal.

    `tags` is a Postgres array column (not a related table) so listing meals
    never triggers an N+1: the tags travel with the row in one query, and the
    GIN index below keeps `tags__contains=[...]` filters off a full scan.
    """

    name = models.CharField(max_length=100)
    calories = models.PositiveIntegerField()
    protein_g = models.PositiveIntegerField(default=0)
    carbs_g = models.PositiveIntegerField(default=0)
    fat_g = models.PositiveIntegerField(default=0)
    tags = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    eaten_at = models.DateTimeField()
    # "manual" for user entries, "ai" for the bonus quick-add endpoint.
    source = models.CharField(max_length=10, default="manual")

    class Meta:
        ordering = ["-eaten_at", "-id"]
        indexes = [
            # B-tree on eaten_at: every date filter, /summary/ and /trends/
            # bounds a range on this column.
            models.Index(fields=["eaten_at"], name="meal_eaten_at_idx"),
            # GIN on tags: powers the `@>` containment used by tag filtering.
            GinIndex(fields=["tags"], name="meal_tags_gin_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.name} @ {self.eaten_at.isoformat()}"

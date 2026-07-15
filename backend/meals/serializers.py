import re

from django.utils import timezone
from rest_framework import serializers

from .constants import (
    ALLOWED_TAGS,
    ALLOWED_TAGS_SET,
    CALORIES_MAX,
    CALORIES_MIN,
    NAME_MAX_LEN,
)
from .models import Meal


class MealSerializer(serializers.ModelSerializer):
    """Validation lives here (not in the view): every rule returns a 400 keyed
    to the exact offending field so API consumers get an actionable message."""

    class Meta:
        model = Meal
        fields = [
            "id",
            "name",
            "calories",
            "protein_g",
            "carbs_g",
            "fat_g",
            "tags",
            "eaten_at",
            "source",
        ]
        read_only_fields = ["id", "source"]

    def validate_name(self, value):
        cleaned = re.sub(r"\s+", " ", value.strip())
        if not cleaned:
            raise serializers.ValidationError("Name cannot be blank.")
        if len(cleaned) > NAME_MAX_LEN:
            raise serializers.ValidationError(
                f"Name must be at most {NAME_MAX_LEN} characters."
            )
        return cleaned

    def validate_calories(self, value):
        if value < CALORIES_MIN or value > CALORIES_MAX:
            raise serializers.ValidationError(
                f"Calories must be between {CALORIES_MIN} and {CALORIES_MAX}."
            )
        return value

    def validate_tags(self, value):
        invalid = [t for t in value if t not in ALLOWED_TAGS_SET]
        if invalid:
            raise serializers.ValidationError(
                f"Invalid tag(s): {invalid}. Allowed: {ALLOWED_TAGS}."
            )
        # De-duplicate while preserving order.
        seen = set()
        return [t for t in value if not (t in seen or seen.add(t))]

    def validate_eaten_at(self, value):
        if value > timezone.now():
            raise serializers.ValidationError("eaten_at cannot be in the future.")
        return value

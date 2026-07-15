import django.contrib.postgres.indexes
from django.contrib.postgres.fields import ArrayField
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Meal",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=100)),
                ("calories", models.PositiveIntegerField()),
                ("protein_g", models.PositiveIntegerField(default=0)),
                ("carbs_g", models.PositiveIntegerField(default=0)),
                ("fat_g", models.PositiveIntegerField(default=0)),
                (
                    "tags",
                    ArrayField(
                        base_field=models.CharField(max_length=20),
                        blank=True,
                        default=list,
                        size=None,
                    ),
                ),
                ("eaten_at", models.DateTimeField()),
                ("source", models.CharField(default="manual", max_length=10)),
            ],
            options={
                "ordering": ["-eaten_at", "-id"],
            },
        ),
        migrations.AddIndex(
            model_name="meal",
            index=models.Index(fields=["eaten_at"], name="meal_eaten_at_idx"),
        ),
        migrations.AddIndex(
            model_name="meal",
            index=django.contrib.postgres.indexes.GinIndex(
                fields=["tags"], name="meal_tags_gin_idx"
            ),
        ),
    ]

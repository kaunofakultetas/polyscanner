############################################################
#  [*] 0024 — V3 conditions of the other two kinds
#
#  polyscanner_v3condition was made for the binary markets
#  of the 2026 contract generation. That generation has two
#  more kinds of condition (ingest/v3_ids.py), and both are
#  kept in the same table from here on:
#
#    a group's question  — a condition id that carries the
#                          group's count of questions and the
#                          question's index
#    a parlay            — a condition put together from
#                          positions of the other kinds: the
#                          new column legs holds them
#
#  So the check on the id's shape is replaced by one that
#  knows all three layouts (under a new name: it says what
#  it checks), and a second one keeps legs to parlays. The
#  column is added empty; the new check reads the rows there
#  are — a few seconds on the 2.8 million of 2026-12.
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0023_v3_conditions"),
    ]

    operations = [
        migrations.AddField(
            model_name="v3condition",
            name="legs",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.RemoveConstraint(
            model_name="v3condition",
            name="v3condition_id_valid",
        ),
        migrations.AddConstraint(
            model_name="v3condition",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("condition_id__regex",
                     "^0x(01[0-9a-f]{32}0{28}|02[0-9a-f]{36}0{20}[0-9a-f]{4}|03[0-9a-f]{32}0{28})00$")),
                name="v3condition_kind_valid"),
        ),
        migrations.AddConstraint(
            model_name="v3condition",
            constraint=models.CheckConstraint(
                condition=models.Q(("legs__isnull", True), ("condition_id__startswith", "0x03"), _connector="OR"),
                name="v3condition_legs_parlay"),
        ),
    ]

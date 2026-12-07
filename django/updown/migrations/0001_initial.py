############################################################
#  [*] 0001 — the series registry and the window map
#
#  UpdownAccount (sender → asset, horizon + the label's
#  evidence) and UpdownWindow (one row per crypto-resolver
#  market), with the window map's three indexes: creator +
#  time (the start tracker), start (the live scan) and
#  created_ts (the coverage monitors).
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="UpdownAccount",
            fields=[
                ("sender", models.CharField(max_length=42, primary_key=True, serialize=False)),
                ("asset", models.CharField(blank=True, max_length=16, null=True)),
                ("horizon", models.CharField(blank=True, max_length=8, null=True)),
                ("source", models.CharField(choices=[
                    ("research_slugs", "Research: catalog slug truth"),
                    ("research_outcomes", "Research: outcome matching on chain"),
                    ("learned", "learn_updown_accounts"),
                    ("unknown", "Seen, not labelled"),
                ], default="unknown", max_length=24)),
                ("margin_nats", models.FloatField(blank=True, null=True)),
                ("windows", models.IntegerField(blank=True, null=True)),
                ("first_seen_block", models.BigIntegerField(blank=True, null=True)),
                ("last_seen_block", models.BigIntegerField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "updown_account"},
        ),
        migrations.CreateModel(
            name="UpdownWindow",
            fields=[
                ("condition_id", models.CharField(max_length=66, primary_key=True, serialize=False)),
                ("asset", models.CharField(blank=True, max_length=16, null=True)),
                ("horizon", models.CharField(blank=True, max_length=8, null=True)),
                ("start", models.DateTimeField(blank=True, null=True)),
                ("end", models.DateTimeField(blank=True, null=True)),
                ("method", models.CharField(max_length=24)),
                ("confidence", models.FloatField(default=0)),
                ("ambiguous", models.BooleanField(default=False)),
                ("creator", models.CharField(blank=True, max_length=42, null=True)),
                ("created_block", models.BigIntegerField()),
                ("created_ts", models.DateTimeField()),
                ("created_log_index", models.IntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "updown_window",
                "indexes": [
                    models.Index(fields=["creator", "created_ts"], name="updown_window_creator_ts"),
                    models.Index(fields=["start"], name="updown_window_start"),
                    models.Index(fields=["created_ts"], name="updown_window_created_ts"),
                ],
            },
        ),
    ]

############################################################
#  [*] 0006 — the P5 efficiency monitor
#
#  updown_efficiency: one row per UTC day × asset × horizon
#  (refresh_updown_efficiency). Additive: one new table.
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0005_blend"),
    ]

    operations = [
        migrations.CreateModel(
            name="UpdownEfficiency",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField()),
                ("asset", models.CharField(max_length=16)),
                ("horizon", models.CharField(max_length=8)),
                ("windows", models.IntegerField(default=0)),
                ("events", models.IntegerField(default=0)),
                ("absorbed_2", models.FloatField(blank=True, null=True)),
                ("absorbed_4", models.FloatField(blank=True, null=True)),
                ("absorbed_6", models.FloatField(blank=True, null=True)),
                ("absorbed_30", models.FloatField(blank=True, null=True)),
                ("pickoff_usd", models.FloatField(default=0)),
                ("pickoff_pnl_per_usd", models.FloatField(blank=True, null=True)),
                ("taker_usd", models.FloatField(default=0)),
                ("mispriced_share_05", models.FloatField(blank=True, null=True)),
                ("mispriced_share_20", models.FloatField(blank=True, null=True)),
                ("fv_version", models.CharField(max_length=16)),
                ("computed_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "updown_efficiency",
                "constraints": [models.UniqueConstraint(fields=["day", "asset", "horizon"],
                                                        name="updown_efficiency_cell")],
            },
        ),
    ]

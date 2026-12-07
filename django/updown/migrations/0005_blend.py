############################################################
#  [*] 0005 — the market + fair value blend
#
#  updown_checkpoint (the checkpoint panel the nightly
#  refit_updown_blend job builds and fits on) and
#  updown_blend (every fit, its TEST scores and whether it
#  was adopted). Additive: two new tables.
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0004_market_crypto_index"),
    ]

    operations = [
        migrations.CreateModel(
            name="UpdownCheckpoint",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("condition_id", models.CharField(max_length=66)),
                ("f", models.FloatField()),
                ("asset", models.CharField(max_length=16)),
                ("horizon", models.CharField(max_length=8)),
                ("phase", models.CharField(max_length=8)),
                ("start", models.DateTimeField()),
                ("tau", models.DateTimeField()),
                ("up", models.BooleanField()),
                ("fv_cal", models.FloatField(blank=True, null=True)),
                ("p_mkt", models.FloatField(blank=True, null=True)),
                ("age_s", models.IntegerField(blank=True, null=True)),
                ("fv_version", models.CharField(max_length=16)),
                ("built_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "updown_checkpoint",
                "indexes": [models.Index(fields=["start"], name="updown_checkpoint_start")],
                "constraints": [models.UniqueConstraint(fields=["condition_id", "f"], name="updown_checkpoint_cid_f")],
            },
        ),
        migrations.CreateModel(
            name="UpdownBlend",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("horizon", models.CharField(max_length=8)),
                ("phase", models.CharField(max_length=8)),
                ("b0", models.FloatField(blank=True, null=True)),
                ("b_m", models.FloatField(blank=True, null=True)),
                ("b_f", models.FloatField(blank=True, null=True)),
                ("n_train", models.IntegerField(default=0)),
                ("n_test", models.IntegerField(default=0)),
                ("days_test", models.IntegerField(default=0)),
                ("ll_blend", models.FloatField(blank=True, null=True)),
                ("ll_market", models.FloatField(blank=True, null=True)),
                ("ll_fv", models.FloatField(blank=True, null=True)),
                ("d_market", models.FloatField(blank=True, null=True)),
                ("d_market_lo", models.FloatField(blank=True, null=True)),
                ("d_market_hi", models.FloatField(blank=True, null=True)),
                ("d_fv", models.FloatField(blank=True, null=True)),
                ("d_fv_lo", models.FloatField(blank=True, null=True)),
                ("d_fv_hi", models.FloatField(blank=True, null=True)),
                ("adopted", models.BooleanField(default=False)),
                ("reason", models.TextField(blank=True, default="")),
                ("fv_version", models.CharField(max_length=16)),
                ("train_start", models.DateTimeField(blank=True, null=True)),
                ("train_end", models.DateTimeField(blank=True, null=True)),
                ("test_start", models.DateTimeField(blank=True, null=True)),
                ("test_end", models.DateTimeField(blank=True, null=True)),
                ("fitted_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "db_table": "updown_blend",
                "indexes": [models.Index(fields=["horizon", "phase", "fitted_at"], name="updown_blend_cell")],
            },
        ),
    ]

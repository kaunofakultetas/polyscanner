############################################################
#  [*] 0010 — the code columns accept their codes only
#
#  CHECK constraints on the columns that hold a code of the
#  app — what the jobs write and the readers branch on:
#
#    updown_account    source  — models.SOURCES
#                      horizon — the series' horizons, or NULL
#                                until the cadence shows one
#    updown_window     horizon — the same, NULL while unknown
#                      method  — models.METHODS (all seven
#                                the jobs write)
#    updown_checkpoint phase   — early / mid / late
#    updown_blend      horizon — a horizon; phase — a phase
#                                or the pooled fit's "all"
#    updown_efficiency horizon — a horizon
#
#  The horizons are identify.HORIZON_S's five (5m, 15m, 1h,
#  4h, 1d) although the blend and the efficiency monitor
#  only ever price 5m / 15m / 4h — a CHECK says what the
#  column can mean, not which rows a job makes. Asset names
#  get none: new assets appear (an 8th did in August 2026).
#  On production (2026-11-03) every row passes — each column
#  held only codes of these lists.
#
#  Django's own AddConstraint, one ALTER TABLE … ADD
#  CONSTRAINT … CHECK per constraint, each a pass over its
#  table under its exclusive lock, held to the commit
#  (updown_checkpoint 1.3M rows, updown_window 0.7M:
#  seconds) — with ingestion paused. The reverse drops them.
############################################################


from django.db import migrations, models


# The series' horizons as of this migration (identify.HORIZON_S)
HORIZONS = ["5m", "15m", "1h", "4h", "1d"]


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0009_checkpoint_window"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="updownaccount",
            constraint=models.CheckConstraint(
                condition=models.Q(source__in=["research_slugs", "research_outcomes", "learned", "unknown"]),
                name="updown_account_source_valid"),
        ),
        migrations.AddConstraint(
            model_name="updownaccount",
            constraint=models.CheckConstraint(
                condition=models.Q(horizon__isnull=True) | models.Q(horizon__in=HORIZONS),
                name="updown_account_horizon_valid"),
        ),
        migrations.AddConstraint(
            model_name="updownwindow",
            constraint=models.CheckConstraint(
                condition=models.Q(horizon__isnull=True) | models.Q(horizon__in=HORIZONS),
                name="updown_window_horizon_valid"),
        ),
        migrations.AddConstraint(
            model_name="updownwindow",
            constraint=models.CheckConstraint(
                condition=models.Q(method__in=["slug", "registry", "outcome_match", "slot_elimination", "unknown",
                                               "no_sender", "no_preparation"]),
                name="updown_window_method_valid"),
        ),
        migrations.AddConstraint(
            model_name="updowncheckpoint",
            constraint=models.CheckConstraint(condition=models.Q(phase__in=["early", "mid", "late"]),
                                              name="updown_checkpoint_phase_valid"),
        ),
        migrations.AddConstraint(
            model_name="updownblend",
            constraint=models.CheckConstraint(condition=models.Q(horizon__in=HORIZONS),
                                              name="updown_blend_horizon_valid"),
        ),
        migrations.AddConstraint(
            model_name="updownblend",
            constraint=models.CheckConstraint(condition=models.Q(phase__in=["early", "mid", "late", "all"]),
                                              name="updown_blend_phase_valid"),
        ),
        migrations.AddConstraint(
            model_name="updownefficiency",
            constraint=models.CheckConstraint(condition=models.Q(horizon__in=HORIZONS),
                                              name="updown_efficiency_horizon_valid"),
        ),
    ]

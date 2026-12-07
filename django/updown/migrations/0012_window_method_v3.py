############################################################
#  [*] 0012 — a window may be a V3 request's own
#
#  The 2026 contract generation (V3) took the crypto Up/Down
#  series over on 2026-12-01, and its markets need no
#  identifying: the request that makes one names the feed
#  and the window (polyscanner_v3condition, polyscanner
#  0023). The identify job writes their rows with the method
#  v3_request, which the CHECK on updown_window.method must
#  allow first — the constraint is replaced by one with that
#  code added. Replacing it reads the table once (about a
#  million rows) under its lock: a second or two.
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0023_v3_conditions"),
        ("updown", "0011_drop_window_pattern_index"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="updownwindow",
            name="updown_window_method_valid",
        ),
        migrations.AddConstraint(
            model_name="updownwindow",
            constraint=models.CheckConstraint(
                condition=models.Q(("method__in", ["slug", "v3_request", "registry", "outcome_match",
                                                   "slot_elimination", "unknown", "no_sender", "no_preparation"])),
                name="updown_window_method_valid"),
        ),
    ]

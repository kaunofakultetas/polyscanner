############################################################
#  [*] 0023 — the 2026 contract generation's two tables
#
#  Polymarket's third generation of contracts (V3: its own
#  exchange, outcome tokens, condition contracts and oracle)
#  took over the crypto Up/Down markets on 2026-12-01 and
#  trades tokens the catalog cannot map. Two tables let it:
#
#    polyscanner_v3condition  what the chain has said about
#                             each binary V3 condition, kept
#                             fact by fact so that the events
#                             may be read in any order; the
#                             catalog is written from it
#    polyscanner_tokenalias   the V3 token ids of a CTF
#                             market that was moved over —
#                             a second pair of ids for the
#                             same two outcomes
#
#  and ScanSegment learns the names of the two streams that
#  read V3's history (fills_v3, discovery_v3). Both tables
#  start empty; the unique keys are constraints, so Django
#  adds no pattern-ops twin indexes.
############################################################


import django.db.models.deletion

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0022_trades_old_drop"),
    ]

    operations = [
        migrations.AlterField(
            model_name="scansegment",
            name="stream",
            field=models.CharField(
                choices=[("fills", "Exchange fills"), ("discovery", "Market discovery & resolution"),
                         ("fills_v3", "V3 exchange fills (history)"),
                         ("discovery_v3", "V3 market discovery (history)")],
                max_length=16),
        ),
        migrations.CreateModel(
            name="V3Condition",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("condition_id", models.CharField(max_length=66)),
                ("reporter", models.CharField(blank=True, max_length=42, null=True)),
                ("created_block", models.BigIntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(blank=True, null=True)),
                ("ctf_condition_id", models.CharField(blank=True, max_length=66, null=True)),
                ("feed", models.CharField(blank=True, max_length=32, null=True)),
                ("window_seconds", models.IntegerField(blank=True, null=True)),
                ("window_start", models.DateTimeField(blank=True, null=True)),
                ("open_price", models.DecimalField(blank=True, decimal_places=18, max_digits=38, null=True)),
                ("close_price", models.DecimalField(blank=True, decimal_places=18, max_digits=38, null=True)),
                ("payout_numerators", models.JSONField(blank=True, null=True)),
                ("resolved_block", models.BigIntegerField(blank=True, null=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "indexes": [
                    models.Index(condition=models.Q(("feed__isnull", False)), fields=["feed", "window_start"],
                                 name="v3condition_feed_start_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("condition_id",), name="v3condition_condition_key"),
                    models.UniqueConstraint(fields=("ctf_condition_id",), name="v3condition_ctf_condition_key"),
                    models.CheckConstraint(condition=models.Q(("condition_id__regex", "^0x01[0-9a-f]{32}0{30}$")),
                                           name="v3condition_id_valid"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("feed__isnull", True), ("window_seconds__isnull", True),
                                     ("window_start__isnull", True)),
                            models.Q(("feed__isnull", False), ("window_seconds__gt", 0),
                                     ("window_start__isnull", False)),
                            _connector="OR"),
                        name="v3condition_window_whole"),
                ],
            },
        ),
        migrations.CreateModel(
            name="TokenAlias",
            fields=[
                ("token_id", models.DecimalField(decimal_places=0, max_digits=78, primary_key=True,
                                                 serialize=False)),
                ("outcome_index", models.SmallIntegerField()),
                ("market", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                             related_name="token_aliases", to="polyscanner.market")),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("outcome_index__in", [0, 1])),
                                           name="tokenalias_outcome_valid"),
                ],
            },
        ),
    ]

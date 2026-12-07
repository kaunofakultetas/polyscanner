############################################################
#  [*] 0008 — trigram search over market questions
#
#  pg_trgm + a GIN index on polyscanner_market.question, so
#  the API's `q=` substring search (ILIKE '%…%') is an index
#  lookup instead of a 4 s scan of 1M questions (API build
#  report). The extension ships with the TimescaleDB image's
#  contrib modules.
############################################################


from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0007_trades_condition_index"),
    ]

    operations = [
        TrigramExtension(),
        migrations.AddIndex(
            model_name="market",
            index=GinIndex(fields=["question"], opclasses=["gin_trgm_ops"], name="market_question_trgm"),
        ),
    ]

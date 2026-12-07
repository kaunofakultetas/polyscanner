############################################################
#  [*] 0005 — the production schema
#
#  Retires the prototype chain tables (RawTransfer,
#  RawOrderFill, TokenHolder, ScanState, BlockTimestamp —
#  all empty, superseded by trades + ScanSegment), adds the
#  on-chain provenance columns to Market, creates
#  MarketResolution and ScanSegment, and then, in SQL:
#
#    - adds the chain columns to the compressed trades
#      hypertable (nullable, no default: metadata-only, the
#      181 compressed chunks are not rewritten)
#    - fills Market.gamma_id from the stored Gamma payload
#      (the tape's trades.market_id joins on it)
#    - seeds MarketResolution from every exact 0/1
#      outcome_prices vector of the catalog
############################################################



import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('polyscanner', '0004_trades_hypertable'),
    ]

    operations = [
        migrations.CreateModel(
            name='MarketResolution',
            fields=[
                ('market', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True, related_name='resolution', serialize=False, to='polyscanner.market')),
                ('payout_numerators', models.JSONField(default=list)),
                ('winning_index', models.SmallIntegerField(blank=True, null=True)),
                ('resolved_block', models.BigIntegerField(blank=True, null=True)),
                ('resolved_at', models.DateTimeField(blank=True, db_index=True, null=True)),
                ('source', models.CharField(choices=[('chain', 'ConditionResolution event'), ('catalog', 'markets.parquet outcome_prices')], max_length=16)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name='ScanSegment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('stream', models.CharField(choices=[('fills', 'Exchange fills'), ('discovery', 'Market discovery & resolution')], max_length=16)),
                ('start_block', models.BigIntegerField()),
                ('end_block', models.BigIntegerField(blank=True, null=True)),
                ('next_block', models.BigIntegerField()),
                ('status', models.CharField(choices=[('pending', 'pending'), ('running', 'running'), ('done', 'done'), ('error', 'error')], db_index=True, default='pending', max_length=12)),
                ('rows_written', models.BigIntegerField(default=0)),
                ('worker', models.CharField(blank=True, default='', max_length=64)),
                ('last_error', models.TextField(blank=True, default='')),
                ('error_count', models.IntegerField(default=0)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'unique_together': {('stream', 'start_block')},
            },
        ),
        migrations.DeleteModel(
            name='BlockTimestamp',
        ),
        migrations.DeleteModel(
            name='RawOrderFill',
        ),
        migrations.DeleteModel(
            name='RawTransfer',
        ),
        migrations.DeleteModel(
            name='ScanState',
        ),
        migrations.DeleteModel(
            name='TokenHolder',
        ),
        migrations.AddField(
            model_name='market',
            name='created_block',
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='market',
            name='description',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='market',
            name='gamma_id',
            field=models.CharField(blank=True, db_index=True, default='', max_length=32),
        ),
        migrations.AddField(
            model_name='market',
            name='neg_risk_market_id',
            field=models.CharField(blank=True, db_index=True, default='', max_length=66),
        ),
        migrations.AddField(
            model_name='market',
            name='oracle',
            field=models.CharField(blank=True, default='', max_length=42),
        ),
        migrations.AddField(
            model_name='market',
            name='outcome_slot_count',
            field=models.SmallIntegerField(default=2),
        ),
        migrations.AddField(
            model_name='market',
            name='question_id',
            field=models.CharField(blank=True, db_index=True, default='', max_length=66),
        ),
        migrations.AddField(
            model_name='market',
            name='source',
            field=models.CharField(choices=[('gamma', 'Gamma API / markets.parquet'), ('chain', 'On-chain discovery')], default='gamma', max_length=16),
        ),
        migrations.AlterField(
            model_name='market',
            name='event',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='markets', to='polyscanner.event'),
        ),
        migrations.AlterField(
            model_name='market',
            name='question',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AlterField(
            model_name='market',
            name='slug',
            field=models.SlugField(blank=True, default='', max_length=255),
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE trades
                    ADD COLUMN token_id numeric(78, 0),
                    ADD COLUMN counterparty text,
                    ADD COLUMN fee double precision,
                    ADD COLUMN exchange smallint,
                    ADD COLUMN source smallint;
            """,
            reverse_sql="""
                ALTER TABLE trades
                    DROP COLUMN token_id, DROP COLUMN counterparty, DROP COLUMN fee,
                    DROP COLUMN exchange, DROP COLUMN source;
            """,
        ),
        migrations.RunSQL(
            sql="UPDATE polyscanner_market SET gamma_id = raw_data->>'id' WHERE raw_data ? 'id';",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RunSQL(
            sql="""
                INSERT INTO polyscanner_marketresolution
                    (market_id, payout_numerators, winning_index, resolved_block, resolved_at, source, updated_at)
                SELECT id,
                       CASE WHEN outcome_prices = '["1", "0"]'::jsonb THEN '[1, 0]'::jsonb ELSE '[0, 1]'::jsonb END,
                       CASE WHEN outcome_prices = '["1", "0"]'::jsonb THEN 0 ELSE 1 END,
                       NULL, NULL, 'catalog', now()
                FROM polyscanner_market
                WHERE outcome_prices IN ('["1", "0"]'::jsonb, '["0", "1"]'::jsonb)
                ON CONFLICT (market_id) DO NOTHING;
            """,
            reverse_sql="DELETE FROM polyscanner_marketresolution WHERE source = 'catalog';",
        ),
    ]

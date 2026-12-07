############################################################
#  [*] 0002 — seed the registry: the 56 research accounts
#
#  research/updown_identify/results/registry_full.csv as of
#  2026-09-28, embedded (nothing reads research/ at run
#  time): 21 April accounts labelled from catalog slugs
#  (truth; retired after 2026-08-15 12:00 UTC) and 35
#  accounts of the August generations labelled on chain by
#  outcome matching (13_census.py; margins 94-710 nats, the
#  resolved windows behind each in `windows`). Within every
#  generation × horizon there is exactly one account per
#  asset. Existing rows are left alone (a re-run, or a
#  label learned since, wins).
############################################################


from django.db import migrations

# (sender, asset, horizon, source, margin_nats, windows)
REGISTRY = [
    ("0x9e91ff43407648a73231d60dfc87dc61621ed11f", "BNB", "15m", "research_slugs", None, None),
    ("0xe01e9668062a225cb1ea7d6e52f890cacf5e3d7d", "BTC", "15m", "research_slugs", None, None),
    ("0xd695357c8e18123f82b2e61750939e6f725cd497", "DOGE", "15m", "research_slugs", None, None),
    ("0x12a410014270f03488e6a43cab6243f01ff222c0", "ETH", "15m", "research_slugs", None, None),
    ("0xdd6c2c038a12aa8e9e2c28ecb0db87887d7b5088", "HYPE", "15m", "research_slugs", None, None),
    ("0xf33a972e95121c505323ee10e038e8d0e33e4ea1", "SOL", "15m", "research_slugs", None, None),
    ("0x4b3a91beecf810763e2ba779544db9173990fa9f", "XRP", "15m", "research_slugs", None, None),
    ("0x9ad3c6ea268e4559e5b3ed5145f7c5002e5e60a3", "BNB", "4h", "research_slugs", None, None),
    ("0x5f998e9fd0cfa4ea906cf2e8ab42914ffb4d0057", "BTC", "4h", "research_slugs", None, None),
    ("0xa05c3136d05421f1f8660294314212a022ed940d", "DOGE", "4h", "research_slugs", None, None),
    ("0xe702a88c7fce518048882482b9ccb262dac25109", "ETH", "4h", "research_slugs", None, None),
    ("0xf74d0d47a247145d6133f315a2fc547a309e4bdb", "HYPE", "4h", "research_slugs", None, None),
    ("0xcf113902a88abc067e959e5a8631c73ecbae82f3", "SOL", "4h", "research_slugs", None, None),
    ("0xcd13d6a186b88a4251260c17c0589aad46dfa47e", "XRP", "4h", "research_slugs", None, None),
    ("0xa1a023963104d4815b7983bb3f3444cb90c50af9", "BNB", "5m", "research_slugs", None, None),
    ("0x31bba258097a957c9a432303ba71c7db5a39bb7a", "BTC", "5m", "research_slugs", None, None),
    ("0x9c672ad4e1808a269b7aa35f1dc78332a00a6a26", "DOGE", "5m", "research_slugs", None, None),
    ("0x3364ac329bc1b2406176ffe938116d4e89859a8d", "ETH", "5m", "research_slugs", None, None),
    ("0x92e0fba001ff206402e5ff376dc6719061fe2e2c", "HYPE", "5m", "research_slugs", None, None),
    ("0xca5ed0f52ec291d612e3dafbc26fa42c250d8e1c", "SOL", "5m", "research_slugs", None, None),
    ("0x0e0c45531d9a2edbe1aec687f48423772186a39c", "XRP", "5m", "research_slugs", None, None),
    ("0x04c8c7bf2888ab1bc236c9d339cb3018773f27bc", "SOL", "5m", "research_outcomes", 419.18, 833),
    ("0x0677f83d634eec052e4f1a20cce9829e199bac4c", "SOL", "15m", "research_outcomes", 407.57, 570),
    ("0x0bbb7fe5a86cc6e824c1457b6bb9d2b066a42559", "BNB", "5m", "research_outcomes", 486.04, 832),
    ("0x0f2914db8f24e8f85f5efb07626a9caae7275155", "SOL", "4h", "research_outcomes", 244.5, 300),
    ("0x128ac7568ca7c3a3de6fd97c5a36ea9a8eda7b1d", "ETH", "4h", "research_outcomes", 199.88, 300),
    ("0x16749e85f86fcb00a3a2bfcbdecdc7e7d699084e", "HYPE", "5m", "research_outcomes", 591.93, 833),
    ("0x199bca23f3235d7b600b78fe835007f3bd321704", "ETH", "5m", "research_outcomes", 274.32, 713),
    ("0x20578f75721f7c9c14202911af67852766d643ef", "DOGE", "5m", "research_outcomes", 329.84, 832),
    ("0x22ef5053513491a7f9029461168aa73100766485", "XRP", "4h", "research_outcomes", 276.2, 300),
    ("0x2a48577f3a3a507e9cc868d3343ecbec8c7e4f0d", "BTC", "4h", "research_outcomes", 237.19, 300),
    ("0x3512c1267699bc033236fb7869a9514c484e1405", "ZEC", "15m", "research_outcomes", 709.72, 570),
    ("0x3606827667bcea86d8d5629700157f331a73cc57", "BTC", "5m", "research_outcomes", 372.33, 713),
    ("0x371b7a1ee7bbcbf605074fad4dd3ed313a8d66e1", "HYPE", "15m", "research_outcomes", 662.25, 570),
    ("0x3763e7ecb716a7e5bf395fcda836a7eb91ed3f24", "DOGE", "15m", "research_outcomes", 460.59, 570),
    ("0x472c7b76e055cbdf1ee5f88324ab684aadecc5ca", "ETH", "5m", "research_outcomes", 290.82, 833),
    ("0x4922278838b3c5a8b8411252d4f2b5564c74514e", "XRP", "15m", "research_outcomes", 439.37, 570),
    ("0x4b131a4823aacd250b9d08c7dc37db80f8b6df92", "HYPE", "4h", "research_outcomes", 426.69, 300),
    ("0x4deee71c759f12649c38da5173976ba5b1404191", "ZEC", "5m", "research_outcomes", 607.29, 834),
    ("0x5ea5b035125649e52ef9b2b229ed4726e3124da2", "SOL", "5m", "research_outcomes", 394.85, 713),
    ("0x611a339677adbaca6dfd1b94a169ad54cf6fe34d", "ETH", "15m", "research_outcomes", 338.13, 570),
    ("0x7f9ace7e35c7002483ef632130768af5b4971338", "BNB", "5m", "research_outcomes", 467.1, 713),
    ("0x8c6660e17d382e7a8b6cbaacc0f6b24bed48d338", "DOGE", "5m", "research_outcomes", 353.68, 713),
    ("0x96b9af8c69b0095985697c88e07ef4f8d9642ce0", "ZEC", "5m", "research_outcomes", 328.85, 337),
    ("0xa39d613323fafbbc6b4441e44120c3823a518d6d", "ZEC", "5m", "research_outcomes", 683.98, 713),
    ("0xa6f62772910bcca49ed4c5808d2d30c75e8e33b6", "ZEC", "4h", "research_outcomes", 530.0, 300),
    ("0xa7c95ace857e109f512c0b90bb4aec268d37b3ea", "XRP", "5m", "research_outcomes", 437.69, 713),
    ("0xb1d0e84348303646df24efb13e8f40cc685ba1df", "BTC", "15m", "research_outcomes", 366.85, 570),
    ("0xba7d23e4f5c6b24cb270682b5693e4172bb3e264", "ZEC", "4h", "research_outcomes", 93.99, 56),
    ("0xcb6fe0dd3a32f5de8f9c65d90b3965e7fa8870b7", "BNB", "15m", "research_outcomes", 476.17, 570),
    ("0xd5cb79fb5ada0468734268fb62c1c92dabbacb88", "BTC", "5m", "research_outcomes", 317.47, 833),
    ("0xd81945761918e860c33468b8ff3dfe82d0cb6030", "HYPE", "5m", "research_outcomes", 550.58, 713),
    ("0xe14beb1b764ddeb5741c93e82927485d0fb644b6", "ZEC", "15m", "research_outcomes", 220.76, 143),
    ("0xed46c67cb6f8d9f5d0eb1ac7dae282393edc9c19", "XRP", "5m", "research_outcomes", 388.87, 833),
    ("0xeff9598247d190a2a26b208fa97dbb8b91bde9c3", "DOGE", "4h", "research_outcomes", 259.26, 300),
    ("0xf117149e2c15d611cd94de03749f0e01571b1d7c", "BNB", "4h", "research_outcomes", 367.96, 300),
]








############################################################
# seed / unseed
############################################################

def seed(apps, schema_editor):
    account = apps.get_model("updown", "UpdownAccount")
    for sender, asset, horizon, source, margin, windows in REGISTRY:
        account.objects.get_or_create(sender=sender, defaults={
            "asset": asset, "horizon": horizon, "source": source, "margin_nats": margin, "windows": windows,
        })


def unseed(apps, schema_editor):
    account = apps.get_model("updown", "UpdownAccount")
    account.objects.filter(sender__in=[row[0] for row in REGISTRY], source__startswith="research_").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]

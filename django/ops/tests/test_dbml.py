############################################################
#  [*] DBML check tests — the reader and the comparison
#
#  The reader over every construct database.dbml uses (the
#  Project block and its ''' note, quoted and sized types,
#  every column, index and check setting, an escaped quote
#  in a note, single and composite Refs, ends marked
#  optional (?), TableGroups, comments) and over the colour
#  settings it no longer uses, which it reads past; then
#  check() over three real tables of the migrated test
#  database, drawn exactly — no difference — and with one
#  mistake of each kind planted: a type, a NOT NULL, an
#  index, a CHECK, a table, a foreign key without its line
#  or drawn the wrong way round, a logical join to a column
#  that is no key or that does not exist, and a line whose
#  ends its columns contradict (an end that should or should
#  not be optional, a line that should or should not be
#  one-to-one). The deploy scripts check the whole repo file
#  against production (the file is outside the container).
############################################################


from django.db import connection
from django.test import TestCase

from ops.dbml import Reader, check

SAMPLE = """
Project demo {
  database_type: 'PostgreSQL'
  Note: '''
# A note
over { two } lines
  '''
}

// a comment
Table things [headercolor: #1D4ED8] {
  id     bigint             [pk, increment]
  name   varchar(42)        [not null, unique, note: 'the thing\\'s name, [bracketed]']
  amount numeric(78,0)
  price  "double precision" [default: 0.5]
  ok     boolean            [not null, default: false]

  indexes {
    (name, amount) [unique, name: 'things_name_amount']
    price [name: 'things_price', type: gin, note: 'price DESC']
  }

  checks {
    `price > 0` [name: 'things_price_positive']
  }

  Note: 'Things.'
}

Ref: things.amount ?>? others.id [color: #111827]
Ref: things.(name, amount) - others.(a, b) [color: #94A3B8]
Ref: others.id <? things.price

TableGroup g [color: #000000, note: 'g'] {
  things
}
"""

# polyscanner_wallet, ops_systemuser and ops_jobconfig, as
# the migrations create them, with their foreign key and a
# logical join (updated_by holds an account's e-mail)
EXACT = """
Table polyscanner_wallet {
  id      bigint      [pk, increment]
  address varchar(42) [not null, unique]

  checks {
    `address ~ '^0x[0-9a-f]{40}$'` [name: 'wallet_address_valid']
  }
}
Table ops_systemuser {
  id         bigint       [pk, increment]
  email      varchar(254) [not null, unique]
  password   varchar(256) [not null]
  is_active  boolean      [not null]
  created_at timestamptz  [not null]
  last_login timestamptz
}
Table ops_jobconfig {
  name                  varchar(64)  [pk]
  enabled               boolean      [not null]
  updated_at            timestamptz  [not null]
  updated_by            varchar(254) [not null]
  retired_at            timestamptz
  updated_by_account_id bigint

  indexes {
    updated_by_account_id [name: 'ops_jobconfig_updated_by_account_id_9581eb46']
  }
}
Ref: ops_systemuser.id ?<? ops_jobconfig.updated_by_account_id
Ref: ops_systemuser.email <? ops_jobconfig.updated_by
"""

TABLES = ["polyscanner_wallet", "ops_systemuser", "ops_jobconfig"]








############################################################
# ReaderTests
############################################################

class ReaderTests(TestCase):

    def test_every_construct_reads(self):
        drawn = Reader(SAMPLE).read()
        things = drawn["tables"]["things"]
        self.assertEqual([(c["name"], c["type"]) for c in things["columns"]], [
            ("id", "bigint"), ("name", "varchar(42)"), ("amount", "numeric(78,0)"), ("price", "double precision"),
            ("ok", "boolean"),
        ])
        self.assertEqual(things["columns"][0], {"name": "id", "type": "bigint", "pk": True, "increment": True})
        self.assertEqual(things["columns"][1]["note"], "the thing's name, [bracketed]")
        self.assertEqual((things["columns"][1]["not null"], things["columns"][1]["unique"]), (True, True))
        self.assertEqual((things["columns"][3]["default"], things["columns"][4]["default"]), ("0.5", "false"))
        self.assertEqual(things["indexes"], [
            {"columns": ["name", "amount"], "unique": True, "name": "things_name_amount"},
            {"columns": ["price"], "name": "things_price", "type": "gin", "note": "price DESC"},
        ])
        self.assertEqual(things["checks"], [{"expression": "price > 0", "name": "things_price_positive"}])
        self.assertEqual(things["note"], "Things.")
        self.assertEqual(drawn["refs"], [
            {"from": ("things", ("amount",)), "to": ("others", ("id",)), "relation": "?>?"},
            {"from": ("things", ("name", "amount")), "to": ("others", ("a", "b")), "relation": "-"},
            {"from": ("others", ("id",)), "to": ("things", ("price",)), "relation": "<?"},
        ])


    def test_a_stray_construct_fails_loudly(self):
        for text in ("Enum colours { red }", "Ref: a.b >< c.d"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                Reader(text).read()








############################################################
# CheckTests
############################################################

class CheckTests(TestCase):

    def problems(self, text):
        with connection.cursor() as cur:
            return check(text, cur, tables=TABLES)


    def test_the_exact_drawing_has_no_difference(self):
        self.assertEqual(self.problems(EXACT), [])


    def test_each_kind_of_mistake_is_named(self):
        planted = [
            ("address varchar(42) [not null, unique]", "address varchar(40) [not null, unique]",
             "polyscanner_wallet.address: type drawn 'varchar(40)', in the database 'varchar(42)'"),
            ("password   varchar(256) [not null]", "password   varchar(256)",
             "ops_systemuser.password: NOT NULL drawn False, in the database True"),
            ("    updated_by_account_id [name: 'ops_jobconfig_updated_by_account_id_9581eb46']\n", "",
             "ops_jobconfig: index ops_jobconfig_updated_by_account_id_9581eb46 not drawn"),
            ("    `address ~ '^0x[0-9a-f]{40}$'` [name: 'wallet_address_valid']\n", "",
             "polyscanner_wallet: CHECK wallet_address_valid not drawn"),
            ("Ref: ops_systemuser.id ?<? ops_jobconfig.updated_by_account_id\n", "",
             "foreign key {fk} (ops_jobconfig.updated_by_account_id → ops_systemuser.id) has no line"),
            ("Ref: ops_systemuser.id ?<? ops_jobconfig.updated_by_account_id",
             "Ref: ops_jobconfig.updated_by_account_id ?<? ops_systemuser.id",
             "foreign key {fk} (ops_jobconfig.updated_by_account_id → ops_systemuser.id) is drawn the wrong way round"),
            ("ops_systemuser.email <?", "ops_systemuser.password <?",
             "line ops_jobconfig.updated_by → ops_systemuser.password is no foreign key, and ops_systemuser.password "
             "is no key of ops_systemuser"),
            ("ops_systemuser.email <?", "ops_systemuser.mail <?",
             "line ops_jobconfig.updated_by → ops_systemuser.mail: the database has no ops_systemuser.mail"),
            ("ops_systemuser.id ?<?", "ops_systemuser.id <?",
             "line ops_jobconfig.updated_by_account_id → ops_systemuser.id: ops_jobconfig.updated_by_account_id is "
             "nullable — mark the ops_systemuser end optional (?)"),
            ("ops_systemuser.email <?", "ops_systemuser.email ?<?",
             "line ops_jobconfig.updated_by → ops_systemuser.email: ops_jobconfig.updated_by is NOT NULL — the "
             "ops_systemuser end is not optional (no ?)"),
            ("ops_systemuser.email <?", "ops_systemuser.email <",
             "line ops_jobconfig.updated_by → ops_systemuser.email: mark the ops_jobconfig end optional (?) — no "
             "constraint gives every ops_systemuser row one"),
            ("ops_systemuser.email <?", "ops_systemuser.email -?",
             "line ops_jobconfig.updated_by → ops_systemuser.email: drawn one-to-one, but ops_jobconfig.updated_by "
             "is not unique"),
            ("Ref: ops_systemuser.email", "Ref: polyscanner_wallet.address <? ops_systemuser.email\nRef: ops_systemuser.email",
             "line ops_systemuser.email → polyscanner_wallet.address: ops_systemuser.email is unique — draw it "
             "one-to-one (-)"),
        ]
        with connection.cursor() as cur:
            cur.execute("SELECT conname FROM pg_constraint WHERE conrelid = 'ops_jobconfig'::regclass AND contype = 'f'")
            fk = cur.fetchone()[0]
        for old, new, problem in planted:
            with self.subTest(problem=problem[:50]):
                self.assertIn(old, EXACT)
                self.assertIn(problem.format(fk=fk), self.problems(EXACT.replace(old, new, 1)))


    def test_a_table_missing_either_way_is_named(self):
        without = EXACT.split("Table ops_systemuser")[0] + "Table ops_jobconfig" + EXACT.split("Table ops_jobconfig")[1]
        self.assertIn("ops_systemuser: in the database, not drawn", self.problems(without))
        self.assertIn("ghost: drawn, not in the database",
                      self.problems(EXACT + "\nTable ghost {\n  id bigint [pk]\n}\n"))

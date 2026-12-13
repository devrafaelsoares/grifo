from dataclasses import replace
from datetime import date

from radar.adapters.postgres.acts import PostgresActs
from radar.adapters.postgres.db import migrate
from radar.domain.act import Act


def make_act(inlabs_id: str, body: str = "texto", content_hash: str = "h1") -> Act:
    return Act(
        inlabs_id=inlabs_id,
        materia_id="m" + inlabs_id,
        day=date(2026, 12, 11),
        section="DO1",
        organ="Ministério X/Secretaria Y",
        root_organ="Ministério X",
        act_type="Portaria",
        title=f"PORTARIA Nº {inlabs_id}",
        abstract="",
        body=body,
        body_html=f"<p>{body}</p>",
        page=1,
        url="http://example/1",
        content_hash=content_hash,
    )


def test_migrate_runs_each_migration_once(db):
    migrate(db)  # second run: nothing to apply, no error

    applied = db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]
    assert applied >= 1


def test_saves_new_acts(db):
    result = PostgresActs(db).save([make_act("1"), make_act("2")])

    assert (result.new, result.updated, result.unchanged) == (2, 0, 0)
    assert db.execute("SELECT title FROM acts ORDER BY inlabs_id").fetchall() == [
        ("PORTARIA Nº 1",),
        ("PORTARIA Nº 2",),
    ]


def test_saving_again_changes_nothing(db):
    acts = PostgresActs(db)
    acts.save([make_act("1")])

    result = acts.save([make_act("1")])

    assert (result.new, result.updated, result.unchanged) == (0, 0, 1)


def test_changed_content_updates_the_row(db):
    acts = PostgresActs(db)
    acts.save([make_act("1")])

    result = acts.save([replace(make_act("1"), body="retificado", content_hash="h2")])

    assert (result.new, result.updated, result.unchanged) == (0, 1, 0)
    assert db.execute("SELECT body FROM acts").fetchone() == ("retificado",)


def test_duplicate_ids_in_one_batch_do_not_fail(db):
    result = PostgresActs(db).save([make_act("1"), make_act("1")])

    assert (result.new, result.updated, result.unchanged) == (1, 0, 1)

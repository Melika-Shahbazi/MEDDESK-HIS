"""The demo data must be complete, repeatable and clearly invented."""
from contextlib import closing

from meddesk.database import connect
from meddesk.demo_data import load_demo_data


def read_table(name):
    with closing(connect()) as connection:
        return [tuple(row) for row in connection.execute(f"SELECT * FROM {name}")]


def read_all():
    return {name: read_table(name) for name in ("doctor", "patient", "appointment")}


def test_expected_amounts():
    assert load_demo_data() is True
    assert {name: len(rows) for name, rows in read_all().items()} == {
        "doctor": 5, "patient": 20, "appointment": 40}


def test_existing_data_is_kept_without_reset(database):
    database.execute("INSERT INTO doctor (first_name, last_name, department)"
                     " VALUES ('Mine', 'Demokeep', 'Cardiology')")
    database.commit()
    assert load_demo_data() is False
    assert len(read_table("doctor")) == 1
    assert read_table("patient") == []


def test_reset_gives_the_same_data_again():
    load_demo_data()
    before = read_all()
    with closing(connect()) as connection, connection:
        connection.execute("DELETE FROM appointment")
    assert load_demo_data(reset=True) is True
    assert read_all() == before


def test_all_three_allergy_states_are_present():
    load_demo_data()
    with closing(connect()) as connection:
        states = {row[0] for row in connection.execute("SELECT allergy_status FROM patient")}
    assert states == {"not_recorded", "none_known", "recorded"}


def test_everyone_is_clearly_invented():
    load_demo_data()
    with closing(connect()) as connection:
        people = connection.execute(
            "SELECT last_name, email FROM doctor UNION ALL SELECT last_name, email FROM patient"
        ).fetchall()
    assert len(people) == 25
    for person in people:
        assert person["last_name"].startswith("Demo")
        assert person["email"].endswith("@example.com")


def test_nobody_is_double_booked():
    load_demo_data()
    with closing(connect()) as connection:
        starts = [row[0] for row in connection.execute("SELECT start_at FROM appointment")]
    assert len(starts) == len(set(starts))

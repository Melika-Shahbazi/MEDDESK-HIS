"""Bug 1: patient numbers must be unique and reveal nothing."""
from datetime import date, timedelta

import pytest

from meddesk.clock import clinic_today
from meddesk.patients import add_patient, get_patient, list_patients

PERSON = {"first_name": "Alma", "last_name": "Demobirch",
          "birth_date": date(1990, 4, 5), "gender": "female"}


def test_same_birth_date_and_gender_get_different_numbers(database):
    # The first version crashed here, because 05 April starts with a zero.
    first = add_patient(PERSON)
    second = add_patient({**PERSON, "first_name": "Edda"})
    assert first != second
    assert get_patient(first)["first_name"] == "Alma"
    assert get_patient(second)["first_name"] == "Edda"


def test_number_is_a_counter_without_personal_data(database):
    assert [add_patient(PERSON) for _ in range(3)] == [1, 2, 3]


def test_empty_fields_are_saved_as_no_value(database):
    patient = get_patient(add_patient({**PERSON, "phone": "  "}))
    assert patient["phone"] is None
    assert patient["allergy_status"] == "not_recorded"


def test_allergies_are_saved(database):
    patient = get_patient(add_patient(
        {**PERSON, "allergy_status": "recorded", "allergies": ["Latex", " Aspirin "]}))
    assert patient["allergies"] == "Latex\nAspirin"


@pytest.mark.parametrize("change, message", [
    ({"first_name": " "}, "first name"),
    ({"birth_date": None}, "birth date"),
    ({"birth_date": clinic_today() + timedelta(days=2)}, "future"),
    ({"gender": "Prefer not to say"}, "gender"),
    ({"allergy_status": "recorded"}, "at least one allergy"),
    ({"allergy_status": "none_known", "allergies": ["Latex"]}, "Allergies are listed"),
    ({"allergies": ["Latex"]}, "Allergies are listed"),
    ({"doctor_id": 999}, "Doctor 999 does not exist"),
    ({"alergies": ["Latex"]}, "Unknown patient fields"),
])
def test_wrong_input_is_explained_and_not_saved(database, change, message):
    with pytest.raises(ValueError, match=message):
        add_patient({**PERSON, **change})
    assert list_patients() == []


def test_missing_patient_gives_none(database):
    assert get_patient(999) is None

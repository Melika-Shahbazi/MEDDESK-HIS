"""The rule behind "Similar name, check ID"."""
import pytest

from meddesk.patients import look_alikes, search_patients, sound


@pytest.mark.parametrize("name, code", [  # examples of the U.S. National Archives
    ("Washington", "W252"), ("Lee", "L000"), ("Gutierrez", "G362"), ("Pfister", "P236"),
    ("Jackson", "J250"), ("Tymczak", "T522"), ("Ashcraft", "A261")])
def test_soundex_codes(name, code):
    assert sound(name) == code


def test_accents_and_other_alphabets():
    assert sound("Müller") == sound("Muller")
    assert sound("Анна") != sound("Мария")


def test_only_two_demo_patients_are_alike(people):
    assert look_alikes(search_patients()) == {1, 2}


def test_many_patients_stay_fast():
    import time
    people = [{"patient_id": n, "first_name": f"{a}{b}na", "last_name": f"Demo{c}{a}el"}
              for n, (a, b, c) in enumerate((a, b, c) for a in "bcdfglmnrst"
                                            for b in "aeiou" for c in "bcdfglmnrstvwz")]
    start = time.perf_counter()
    look_alikes(people)
    assert time.perf_counter() - start < 3

"""Birthdays compared by day and month, ignoring the year of birth."""

from calendar import isleap
from datetime import date, timedelta

from django.db.models import Case, F, IntegerField, Value, When
from django.db.models.functions import ExtractDay, ExtractMonth

LEAP_DAY = 229


def _key(day):
    return day.month * 100 + day.day


def _birthday_in(birth_date, year):
    if _key(birth_date) == LEAP_DAY and not isleap(year):
        return date(year, 2, 28)
    return birth_date.replace(year=year)


def next_birthday(birth_date, today):
    birthday = _birthday_in(birth_date, today.year)
    return birthday if birthday >= today else _birthday_in(birth_date, today.year + 1)


def with_birthday_within(customers, *, today, days):
    """Customers whose birthday is today or in the next ``days`` days, soonest first."""
    keys = set()
    for offset in range(days + 1):
        day = today + timedelta(days=offset)
        keys.add(_key(day))
        # Born on February 29: celebrated on the 28th when the year has no 29th.
        if _key(day) == 228 and not isleap(day.year):
            keys.add(LEAP_DAY)
    return (
        customers.filter(birth_date__isnull=False)
        .annotate(birthday_key=ExtractMonth("birth_date") * 100 + ExtractDay("birth_date"))
        .filter(birthday_key__in=keys)
        .annotate(next_year=Case(
            When(birthday_key__lt=_key(today), then=Value(1)),
            default=Value(0), output_field=IntegerField(),
        ))
        .order_by("next_year", F("birthday_key"), "first_name", "last_name", "id")
    )

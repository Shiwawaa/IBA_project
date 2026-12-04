from datetime import date, datetime
from types import SimpleNamespace

from django.test import SimpleTestCase

from . import checks
from .checks import ERROR, INFO, OK, Trip

ROUND = Trip(arrival=date(2026, 3, 10), leave=date(2026, 3, 20), back=date(2026, 3, 21))
ONE_WAY = Trip(arrival=date(2026, 3, 10), leave=None, back=None)


def rule(regime="E_VISA", max_stay_days=None):
    return SimpleNamespace(regime=regime, max_stay_days=max_stay_days)


def country(**kw):
    base = dict(published=True, passport_validity_months=6, yellow_fever_required=False)
    base.update(kw)
    return SimpleNamespace(**base)


def docs(**kw):
    base = dict(nationality="CM", passport_expires_on=date(2030, 1, 1), visa_valid_from=date(2026, 3, 1),
                visa_valid_until=date(2026, 4, 30), yellow_fever_vaccinated=False, advice_read_at=datetime(2026, 1, 1))
    base.update(kw)
    return SimpleNamespace(**base)


class AddMonthsTests(SimpleTestCase):
    def test_end_of_month_and_year(self):
        self.assertEqual(checks.add_months(date(2026, 8, 31), 6), date(2027, 2, 28))
        self.assertEqual(checks.add_months(date(2027, 8, 31), 6), date(2028, 2, 29))
        self.assertEqual(checks.add_months(date(2026, 3, 21), 6), date(2026, 9, 21))


class PassportTests(SimpleTestCase):
    def test_table(self):
        cases = [
            (None, ERROR),                    # not given
            (date(2026, 9, 20), ERROR),       # one day short of 6 months after the return (21/09)
            (date(2026, 9, 21), OK),          # exactly 6 months
            (date(2031, 1, 1), OK),
        ]
        for expiry, level in cases:
            with self.subTest(expiry=expiry):
                self.assertEqual(checks.passport_check(ROUND, expiry, 6).level, level)

    def test_message_explains_the_dates(self):
        message = checks.passport_check(ROUND, date(2026, 6, 1), 6).message
        self.assertIn("01/06/2026", message)
        self.assertIn("21/09/2026", message)

    def test_one_way_counts_from_arrival(self):
        self.assertEqual(checks.passport_check(ONE_WAY, date(2026, 9, 10), 6).level, OK)


class VisaTests(SimpleTestCase):
    def level(self, trip, r, start, end):
        return [c.level for c in checks.visa_checks(trip, r, "CM", start, end)]

    def test_table(self):
        cases = [
            ("no rule", ROUND, None, date(2026, 3, 1), date(2026, 4, 1), [ERROR]),
            ("visa free", ROUND, rule("VISA_FREE"), None, None, [OK]),
            ("on arrival", ROUND, rule("ON_ARRIVAL"), None, None, [OK]),
            ("e-visa missing dates", ROUND, rule(), None, None, [ERROR]),
            ("starts after arrival", ROUND, rule(), date(2026, 3, 11), date(2026, 4, 30), [ERROR]),
            ("starts on arrival day", ROUND, rule(), date(2026, 3, 10), date(2026, 3, 20), [OK]),
            ("ends before leaving", ROUND, rule(), date(2026, 3, 1), date(2026, 3, 19), [ERROR]),
            ("embassy visa covers", ROUND, rule("EMBASSY"), date(2026, 3, 1), date(2026, 3, 31), [OK]),
            ("one-way covers arrival", ONE_WAY, rule(), date(2026, 3, 10), date(2026, 3, 10), [OK]),
            ("stay too long", ROUND, rule("VISA_FREE", max_stay_days=7), None, None, [OK, ERROR]),
            ("stay at the limit", ROUND, rule("VISA_FREE", max_stay_days=10), None, None, [OK]),
        ]
        for name, trip, r, start, end, expected in cases:
            with self.subTest(name):
                self.assertEqual(self.level(trip, r, start, end), expected)

    def test_late_visa_message_names_both_dates(self):
        message = checks.visa_checks(ROUND, rule(), "CM", date(2026, 3, 12), date(2026, 4, 1))[0].message
        self.assertIn("12/03/2026", message)
        self.assertIn("10/03/2026", message)


class EvaluateTests(SimpleTestCase):
    def test_everything_fine_is_complete(self):
        result = checks.evaluate(ROUND, country(), rule(), docs())
        self.assertTrue(checks.is_complete(result), result)

    def test_unverified_country_blocks(self):
        result = checks.evaluate(ROUND, country(published=False), rule(), docs())
        self.assertEqual([c.level for c in result], [ERROR])
        self.assertFalse(checks.is_complete(result))

    def test_yellow_fever_and_unread_advice(self):
        result = checks.evaluate(ROUND, country(yellow_fever_required=True), rule(),
                                 docs(advice_read_at=None))
        levels = {c.key: c.level for c in result}
        self.assertEqual((levels["vaccine"], levels["advice"]), (ERROR, INFO))
        self.assertFalse(checks.is_complete(result))
        fixed = checks.evaluate(ROUND, country(yellow_fever_required=True), rule(), docs(yellow_fever_vaccinated=True))
        self.assertTrue(checks.is_complete(fixed))

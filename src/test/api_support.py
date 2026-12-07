import argparse
import os
import re
import secrets
import sys
import unittest
from datetime import date, timedelta
from urllib.parse import urlsplit

import requests


TARGET_ENV = "VACCINE_TEST_BASE_URL"
TIMEOUT_ENV = "VACCINE_TEST_TIMEOUT"
PASSWORD = "Test@123!"
RESERVE = "/api/reservation/reserve"
CANCEL = "/api/reservation/cancel"
APPOINTMENTS = "/api/reservation/show_appointments"


def positive_timeout(value):
    try:
        timeout = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timeout must be a positive number") from exc
    if not 0 < timeout < float("inf"):
        raise argparse.ArgumentTypeError("timeout must be a positive finite number")
    return timeout


def run_tests():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default=os.getenv(TARGET_ENV) or "http://localhost",
                        help="base URL of a disposable API instance")
    parser.add_argument("--timeout", type=positive_timeout,
                        default=os.getenv(TIMEOUT_ENV, "15"), help="request timeout in seconds")
    args, remaining = parser.parse_known_args()
    os.environ[TARGET_ENV] = args.target
    os.environ[TIMEOUT_ENV] = str(args.timeout)
    unittest.main(argv=[sys.argv[0], *remaining], verbosity=2)


def bearer(token):
    return {"Authorization": f"Bearer {token}"} if token else {}


def fixture_name(prefix):
    return f"{prefix}_{secrets.token_hex(8)}"


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        target = os.getenv(TARGET_ENV)
        if not target:
            raise unittest.SkipTest(f"Set {TARGET_ENV} to use a disposable API instance")
        url = urlsplit(target)
        if (url.scheme not in {"http", "https"} or not url.hostname
                or url.username is not None or url.query or url.fragment):
            raise ValueError("target must be an HTTP(S) URL without credentials, query or fragment")
        cls.target = target.rstrip("/")
        cls.timeout = positive_timeout(os.getenv(TIMEOUT_ENV, "15"))

    def setUp(self):
        self.session = requests.Session()
        self.addCleanup(self.session.close)
        self.bookings = {}
        self.addCleanup(self.clean_bookings)

    def request(self, method, path, *, token=None, expected=200, **kwargs):
        response = self.session.request(
            method, self.target + path, headers=bearer(token), timeout=self.timeout, **kwargs
        )
        self.assertEqual(response.status_code, expected, f"{method} {path}")
        body = response.json()
        self.assertIsInstance(body, dict, path)
        self.assertEqual(body.get("status"), expected, path)
        return body

    def create_account(self, role):
        username = fixture_name(role)
        credentials = {"username": username, "password": PASSWORD}
        self.request("POST", f"/api/auth/create_{role}", json=credentials)
        body = self.request("POST", f"/api/auth/login_{role}", json=credentials)
        token = body.get("data")
        self.assertIsInstance(token, str, f"{role} login must return a token")
        self.assertTrue(token, f"{role} login returned an empty token")
        return username, token

    def rows(self, method, path, token, **kwargs):
        data = self.request(method, path, token=token, **kwargs).get("data")
        self.assertIsInstance(data, list, path)
        self.assertTrue(all(isinstance(row, str) for row in data), path)
        return data

    def schedule(self, token, day):
        rows = self.rows("POST", "/api/reservation/search_caregiver_schedule", token,
                         json={"date": day})
        self.assertEqual(rows[:1], ["Caregivers:"])
        self.assertIn("Vaccines:", rows)
        split = rows.index("Vaccines:")
        caregivers = [row for row in rows[1:split] if row != "No caregivers available"]
        doses = {}
        for row in rows[split + 1:]:
            if row != "No vaccines available":
                vaccine, count = row.rsplit(" ", 1)
                doses[vaccine] = int(count)
        return caregivers, doses

    def empty_day(self, token):
        for _ in range(30):
            day = (date.today() + timedelta(days=30 + secrets.randbelow(700))).isoformat()
            caregivers, _ = self.schedule(token, day)
            if not caregivers:
                return day
        self.fail("could not find an empty future date")

    def track_booking(self, data, token):
        self.assertIsInstance(data, str, "reservation data must be a string")
        match = re.fullmatch(r"Appointment ID ([1-9]\d*), Caregiver username (\S+)", data)
        self.assertIsNotNone(match, "reservation did not return an appointment ID and caregiver")
        appointment_id, caregiver = match.groups()
        self.bookings.setdefault(appointment_id, token)
        return appointment_id, caregiver

    def book(self, token, day, vaccine):
        body = self.request("POST", RESERVE, token=token, json={"date": day, "vaccine": vaccine})
        return self.track_booking(body.get("data"), token)

    def cancel_booking(self, appointment_id):
        self.request("POST", CANCEL, token=self.bookings[appointment_id],
                     params={"appointmentId": appointment_id})
        del self.bookings[appointment_id]

    def clean_bookings(self):
        problems = []
        for appointment_id in list(self.bookings):
            try:
                self.cancel_booking(appointment_id)
            except (AssertionError, ValueError, requests.RequestException) as exc:
                problems.append(f"{appointment_id}: {exc}")
        if problems:
            self.fail(f"{len(problems)} cleanup failures: {problems[:5]}")

import asyncio
import time

import aiohttp

from api_support import RESERVE, ApiTestCase, bearer, fixture_name, run_tests


PATIENTS = 1000
DOSES = 100
CAREGIVERS = 100
CAPACITY_ERRORS = ("Not enough available doses", "No caregiver available")


async def reserve_concurrently(target, timeout, tokens, day, vaccine):
    payload = {"date": day, "vaccine": vaccine}
    connector = aiohttp.TCPConnector(limit=len(tokens))
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=timeout), connector=connector
    ) as session:
        async def reserve(token):
            async with session.post(target + RESERVE, headers=bearer(token), json=payload) as response:
                return response.status, await response.json(content_type=None)

        return await asyncio.gather(*(reserve(token) for token in tokens), return_exceptions=True)


class ConcurrencyTests(ApiTestCase):
    def test_one_burst_books_exactly_the_available_capacity(self):
        tokens = [self.create_account("patient")[1] for _ in range(PATIENTS)]
        caregiver_accounts = [self.create_account("caregiver") for _ in range(CAREGIVERS)]
        caregiver_names = [name for name, _ in caregiver_accounts]
        day = self.empty_day(tokens[0])
        vaccine = fixture_name("concurrent")
        for _, token in caregiver_accounts:
            self.request("POST", "/api/caregiver/upload_availability", token=token,
                         json={"date": day})
        self.request("POST", "/api/caregiver/add_doses", token=caregiver_accounts[0][1],
                     json={"vaccine": vaccine, "number": DOSES})
        available, doses = self.schedule(tokens[0], day)
        self.assertCountEqual(available, caregiver_names)
        self.assertEqual(doses.get(vaccine), DOSES)

        started = time.monotonic()
        results = asyncio.run(reserve_concurrently(self.target, self.timeout, tokens, day, vaccine))
        elapsed = time.monotonic() - started
        successes = []
        problems = []
        for attempt, (token, result) in enumerate(zip(tokens, results), start=1):
            if isinstance(result, BaseException):
                problems.append(f"attempt {attempt}: {type(result).__name__}")
                continue
            status, body = result
            try:
                self.assertIsInstance(body, dict)
                if status == 200:
                    successes.append(self.track_booking(body.get("data"), token))
                    self.assertEqual(body.get("status"), 200)
                else:
                    self.assertEqual(status, 400)
                    self.assertEqual(body.get("status"), 400)
                    self.assertIn(body.get("message"), CAPACITY_ERRORS)
            except AssertionError as exc:
                problems.append(f"attempt {attempt} (HTTP {status}): {exc}")

        print(f"\n{len(successes)}/{len(results)} bookings in {elapsed:.2f}s", flush=True)
        self.assertEqual(len(results), PATIENTS)
        if problems:
            self.fail(f"{len(problems)} unexpected results: {problems[:5]}")
        self.assertEqual(len(successes), DOSES)
        self.assertEqual(len({appointment_id for appointment_id, _ in successes}), DOSES)
        self.assertCountEqual([name for _, name in successes], caregiver_names)
        available, doses = self.schedule(tokens[0], day)
        self.assertEqual(available, [])
        self.assertEqual(doses.get(vaccine, 0), 0)


if __name__ == "__main__":
    run_tests()

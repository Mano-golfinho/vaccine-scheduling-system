from api_support import APPOINTMENTS, CANCEL, ApiTestCase, fixture_name, run_tests


class ReservationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.patient, self.patient_token = self.create_account("patient")
        self.caregiver, self.caregiver_token = self.create_account("caregiver")
        self.day = self.empty_day(self.patient_token)
        self.vaccine = fixture_name("reservation")
        self.request("POST", "/api/caregiver/upload_availability", token=self.caregiver_token,
                     json={"date": self.day})
        self.request("POST", "/api/caregiver/add_doses", token=self.caregiver_token,
                     json={"vaccine": self.vaccine, "number": 1})

    def test_booking_and_cancellation_restore_capacity(self):
        appointment_id, caregiver = self.book(self.patient_token, self.day, self.vaccine)
        self.assertEqual(caregiver, self.caregiver)
        row = f"{appointment_id} {self.vaccine} {self.day}"
        self.assertIn(f"{row} {self.caregiver}", self.rows("GET", APPOINTMENTS, self.patient_token))
        self.assertIn(f"{row} {self.patient}", self.rows("GET", APPOINTMENTS, self.caregiver_token))
        caregivers, doses = self.schedule(self.patient_token, self.day)
        self.assertNotIn(self.caregiver, caregivers)
        self.assertEqual(doses.get(self.vaccine, 0), 0)

        self.cancel_booking(appointment_id)
        self.assertEqual(self.rows("GET", APPOINTMENTS, self.patient_token), [])
        caregivers, doses = self.schedule(self.patient_token, self.day)
        self.assertIn(self.caregiver, caregivers)
        self.assertEqual(doses.get(self.vaccine), 1)
        _, caregiver = self.book(self.patient_token, self.day, self.vaccine)
        self.assertEqual(caregiver, self.caregiver)

    def test_other_patient_cannot_view_or_cancel_booking(self):
        appointment_id, _ = self.book(self.patient_token, self.day, self.vaccine)
        _, other_token = self.create_account("patient")
        self.assertEqual(self.rows("GET", APPOINTMENTS, other_token), [])
        self.request("POST", CANCEL, token=other_token, expected=400,
                     params={"appointmentId": appointment_id})
        row = f"{appointment_id} {self.vaccine} {self.day} {self.caregiver}"
        self.assertIn(row, self.rows("GET", APPOINTMENTS, self.patient_token))


if __name__ == "__main__":
    run_tests()

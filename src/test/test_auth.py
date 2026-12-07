from api_support import APPOINTMENTS, ApiTestCase, run_tests


class AuthenticationTests(ApiTestCase):
    def test_login_rejects_wrong_password_and_logout_revokes_token(self):
        for role in ("patient", "caregiver"):
            with self.subTest(role=role):
                username, token = self.create_account(role)
                self.request("GET", APPOINTMENTS, token=token)
                self.request("POST", f"/api/auth/login_{role}", expected=400,
                             json={"username": username, "password": "Incorrect@456!"})
                self.request("POST", "/api/auth/logout", token=token)
                self.request("GET", APPOINTMENTS, token=token, expected=400)


if __name__ == "__main__":
    run_tests()

import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.app import activities, app


class SignupTests(unittest.TestCase):
    def setUp(self):
        self.activities = {
            "Test Club": {
                "description": "Test activity",
                "schedule": "Fridays",
                "max_participants": 2,
                "participants": ["existing@school.edu"],
            }
        }
        self.patch = patch.dict(activities, self.activities, clear=True)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def signup(self, email):
        return self.client.post("/activities/Test Club/signup", params={"email": email})

    def test_duplicate_email_is_rejected_without_changing_participants(self):
        response = self.signup(" Existing@school.edu ")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Student already signed up for this activity")
        self.assertEqual(activities["Test Club"]["participants"], ["existing@school.edu"])

    def test_final_spot_can_be_filled_but_no_more_signups_are_allowed(self):
        self.assertEqual(self.signup("new@school.edu").status_code, 200)
        response = self.signup("another@school.edu")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Activity is full")
        self.assertEqual(
            activities["Test Club"]["participants"],
            ["existing@school.edu", "new@school.edu"],
        )

    def test_concurrent_signups_cannot_overfill_activity(self):
        with ThreadPoolExecutor(max_workers=10) as executor:
            responses = list(executor.map(
                self.signup, [f"student{i}@school.edu" for i in range(10)]
            ))

        self.assertEqual(sum(response.status_code == 200 for response in responses), 1)
        self.assertEqual(len(activities["Test Club"]["participants"]), 2)

    def test_concurrent_duplicate_signups_register_once(self):
        activities["Test Club"]["max_participants"] = 20
        with ThreadPoolExecutor(max_workers=10) as executor:
            responses = list(executor.map(self.signup, ["new@school.edu"] * 10))

        self.assertEqual(sum(response.status_code == 200 for response in responses), 1)
        self.assertEqual(activities["Test Club"]["participants"].count("new@school.edu"), 1)

    def test_unknown_activity_returns_not_found(self):
        response = self.client.post("/activities/Missing/signup", params={"email": "new@school.edu"})

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()

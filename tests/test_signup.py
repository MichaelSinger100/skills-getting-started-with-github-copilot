from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.app import activities, app


@pytest.fixture
def activity_store():
    test_activities = {
        "Test Club": {
            "description": "Test activity",
            "schedule": "Fridays",
            "max_participants": 2,
            "participants": ["existing@school.edu"],
        }
    }
    with patch.dict(activities, test_activities, clear=True):
        yield activities


@pytest.fixture
def client(activity_store):
    with TestClient(app) as test_client:
        yield test_client


def test_root_redirects_to_the_web_interface(client):
    # Act
    response = client.get("/", follow_redirects=False)

    # Assert
    assert response.status_code == 307
    assert response.headers["location"] == "/static/index.html"


def test_get_activities_returns_activity_details(client, activity_store):
    # Act
    response = client.get("/activities")

    # Assert
    assert response.status_code == 200
    assert response.json() == activity_store


def test_successful_signup_appears_in_activities(client):
    # Arrange
    email = "new@school.edu"

    # Act
    response = client.post("/activities/Test Club/signup", params={"email": email})
    activities_response = client.get("/activities")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"message": f"Signed up {email} for Test Club"}
    assert activities_response.json()["Test Club"]["participants"] == [
        "existing@school.edu",
        email,
    ]


def test_duplicate_email_is_rejected_without_changing_participants(client, activity_store):
    # Arrange
    email = " Existing@school.edu "

    # Act
    response = client.post("/activities/Test Club/signup", params={"email": email})

    # Assert
    assert response.status_code == 400
    assert response.json()["detail"] == "Student already signed up for this activity"
    assert activity_store["Test Club"]["participants"] == ["existing@school.edu"]


def test_full_activity_rejects_signup(client, activity_store):
    # Arrange
    activity_store["Test Club"]["participants"].append("new@school.edu")

    # Act
    response = client.post(
        "/activities/Test Club/signup", params={"email": "another@school.edu"}
    )

    # Assert
    assert response.status_code == 400
    assert response.json()["detail"] == "Activity is full"
    assert activity_store["Test Club"]["participants"] == [
        "existing@school.edu",
        "new@school.edu",
    ]


def test_concurrent_signups_cannot_overfill_activity(client, activity_store):
    # Arrange
    emails = [f"student{i}@school.edu" for i in range(10)]

    # Act
    with ThreadPoolExecutor(max_workers=10) as executor:
        responses = list(executor.map(
            lambda email: client.post("/activities/Test Club/signup", params={"email": email}),
            emails,
        ))

    # Assert
    assert sum(response.status_code == 200 for response in responses) == 1
    assert sum(response.status_code == 400 for response in responses) == 9
    assert len(activity_store["Test Club"]["participants"]) == 2


def test_concurrent_duplicate_signups_register_once(client, activity_store):
    # Arrange
    activity_store["Test Club"]["max_participants"] = 20
    email = "new@school.edu"

    # Act
    with ThreadPoolExecutor(max_workers=10) as executor:
        responses = list(executor.map(
            lambda _: client.post("/activities/Test Club/signup", params={"email": email}),
            range(10),
        ))

    # Assert
    assert sum(response.status_code == 200 for response in responses) == 1
    assert sum(response.status_code == 400 for response in responses) == 9
    assert activity_store["Test Club"]["participants"].count(email) == 1


def test_unknown_activity_returns_not_found(client):
    # Act
    response = client.post("/activities/Missing/signup", params={"email": "new@school.edu"})

    # Assert
    assert response.status_code == 404


def test_signup_requires_email(client, activity_store):
    # Act
    response = client.post("/activities/Test Club/signup")

    # Assert
    assert response.status_code == 422
    assert activity_store["Test Club"]["participants"] == ["existing@school.edu"]

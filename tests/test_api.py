"""End to end tests of the API: authentication, validation, the model and the business rules."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.model_service import PriceModel
from app.security import LoginLimiter

MODELS = Path(__file__).resolve().parents[1] / "models"

LISTING = {
    "borough": "Wandsworth",
    "room_type": "Entire home/apt",
    "property_group": "Entire rental unit",
    "accommodates": 4,
    "bedrooms": 2,
    "beds": 2,
    "bathrooms": 1,
    "bath_shared": False,
    "amenities": ["wifi", "kitchen", "washer"],
    "amenities_count": 35,
    "minimum_nights": 2,
    "availability_365": 200,
    "number_of_reviews": 25,
    "review_scores_rating": 4.8,
    "review_scores_location": 4.8,
    "review_scores_value": 4.7,
    "host_is_superhost": False,
    "calculated_host_listings_count": 1,
    "latitude": None,
    "longitude": None,
    "current_price": 180,
}


@pytest.fixture(scope="module")
def model():
    return PriceModel(MODELS)


@pytest.fixture
def client(tmp_path, model):
    settings = Settings(secret_key="test-secret-key-for-unit-tests-only-0123", token_minutes=5,
                        database_path=tmp_path / "test.db", model_dir=MODELS)
    return TestClient(create_app(settings, model))


def login(client, username="manager1", password="correct horse"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_options_list_amenities_with_labels(client):
    amenities = client.get("/api/options").json()["amenities"]
    assert {"key": "tv", "label": "TV"} in amenities
    assert len(amenities) == 10


def test_health_and_pages(client):
    assert client.get("/api/health").json()["status"] == "ok"
    for page in ["/login", "/analyse", "/result"]:
        assert client.get(page).status_code == 200


def test_browsers_always_check_pages_and_files_for_updates(client):
    for path in ["/analyse", "/static/styles.css", "/static/map.js"]:
        assert client.get(path).headers["cache-control"] == "no-cache"


def test_analysis_requires_login(client):
    assert client.post("/api/analyses", json=LISTING).status_code == 401
    bad_token = {"Authorization": "Bearer not-a-real-token"}
    assert client.get("/api/analyses", headers=bad_token).status_code == 401


def test_old_token_after_the_database_is_wiped_asks_to_log_in_again(tmp_path, model):
    # Render's free plan wipes the disk on each deploy, so an account can vanish while its token is still valid
    def app_with_database(name):
        settings = Settings(secret_key="test-secret-key-for-unit-tests-only-0123", token_minutes=5,
                            database_path=tmp_path / name, model_dir=MODELS)
        return TestClient(create_app(settings, model))

    headers = login(app_with_database("before.db"))
    after_wipe = app_with_database("after.db")
    assert after_wipe.post("/api/analyses", json=LISTING, headers=headers).status_code == 401


def test_register_rejects_duplicates_and_weak_passwords(client):
    login(client)
    duplicate = client.post("/api/auth/register",
                            json={"username": "manager1", "password": "another pass"})
    assert duplicate.status_code == 409
    weak = client.post("/api/auth/register", json={"username": "manager2", "password": "short"})
    assert weak.status_code == 422


def test_wrong_password_is_rejected_then_locked_out(client):
    login(client)
    for _ in range(5):
        wrong = client.post("/api/auth/login", json={"username": "manager1", "password": "wrong pass"})
        assert wrong.status_code == 401
    locked = client.post("/api/auth/login", json={"username": "manager1", "password": "correct horse"})
    assert locked.status_code == 429


def test_lockout_from_one_device_does_not_block_another(client):
    login(client)
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "manager1", "password": "wrong pass"})
    owner = TestClient(client.app, client=("203.0.113.9", 50000))
    response = owner.post("/api/auth/login", json={"username": "manager1", "password": "correct horse"})
    assert response.status_code == 200


def test_username_with_hidden_newline_is_rejected(client):
    response = client.post("/api/auth/register",
                           json={"username": "alice\n", "password": "correct horse"})
    assert response.status_code == 422


def test_usernames_ignore_capital_letters(client):
    login(client, "Alice")
    duplicate = client.post("/api/auth/register", json={"username": "alice", "password": "another pass"})
    assert duplicate.status_code == 409
    response = client.post("/api/auth/login", json={"username": "ALICE", "password": "correct horse"})
    assert response.status_code == 200


def test_limiter_only_keeps_usernames_that_failed():
    limiter = LoginLimiter(max_failures=5, window_seconds=900)
    assert not limiter.is_blocked("someone")
    assert limiter.failures == {}


def test_pages_send_security_headers_but_api_docs_still_work(client):
    page = client.get("/analyse").headers
    assert "frame-ancestors 'none'" in page["content-security-policy"]
    assert page["x-content-type-options"] == "nosniff"
    assert "content-security-policy" not in client.get("/docs").headers


def test_full_analysis_flow(client):
    headers = login(client)
    created = client.post("/api/analyses", json=LISTING, headers=headers)
    assert created.status_code == 201
    result = created.json()
    assert result["verdict"] in {"Under priced", "Fairly priced", "Over priced"}
    assert result["fair_low"] < result["predicted_price"] < result["fair_high"]
    assert result["input"]["borough"] == "Wandsworth"

    fetched = client.get(f"/api/analyses/{result['id']}", headers=headers)
    assert fetched.json() == result
    assert len(client.get("/api/analyses", headers=headers).json()) == 1


def test_users_cannot_see_each_others_analyses(client):
    owner = login(client, "owner1")
    analysis_id = client.post("/api/analyses", json=LISTING, headers=owner).json()["id"]
    intruder = login(client, "intruder1")
    assert client.get(f"/api/analyses/{analysis_id}", headers=intruder).status_code == 404


@pytest.mark.parametrize("change", [
    {"borough": "Atlantis"},                         # not a London borough
    {"accommodates": 0},                             # below the allowed range
    {"current_price": -5},                           # prices must be positive
    {"amenities": ["hot tub"]},                      # not a tracked amenity
    {"latitude": 51.5},                              # longitude missing
    {"number_of_reviews": 0},                        # scores without reviews
    {"amenities_count": 1},                          # fewer than the ticked amenities
])
def test_invalid_listings_are_rejected(client, change):
    headers = login(client)
    response = client.post("/api/analyses", json={**LISTING, **change}, headers=headers)
    assert response.status_code == 422


def test_exact_locations_are_rounded_to_about_100_metres(client):
    headers = login(client)
    exact = {**LISTING, "latitude": 51.537491, "longitude": -0.14198}
    saved = client.post("/api/analyses", json=exact, headers=headers).json()["input"]
    assert (saved["latitude"], saved["longitude"]) == (51.537, -0.142)


def test_a_much_lower_price_is_under_priced(client, model):
    headers = login(client)
    predicted = model.predict_price(LISTING)
    cheap = client.post("/api/analyses", json={**LISTING, "current_price": round(predicted * 0.5)},
                        headers=headers).json()
    assert cheap["verdict"] == "Under priced"
    pricey = client.post("/api/analyses", json={**LISTING, "current_price": round(predicted * 1.6)},
                         headers=headers).json()
    assert pricey["verdict"] == "Over priced"


def test_market_endpoint(client):
    headers = login(client)
    market = client.get("/api/market/Westminster", headers=headers).json()
    assert market["median_price"] > 0 and market["snapshot_date"] == "2026-09-17"
    assert client.get("/api/market/Atlantis", headers=headers).status_code == 404


def test_short_secret_is_refused(monkeypatch):
    from app.config import load_settings
    monkeypatch.setenv("RENT_ANALYZER_SECRET", "too-short")
    with pytest.raises(ValueError):
        load_settings()


def test_model_matches_training_features(model):
    """The app must describe a listing with exactly the columns the model was trained on."""
    frame = model.build_features(LISTING)
    assert list(frame.columns) == model.card["features"]
    assert frame.isna().sum().sum() == 0

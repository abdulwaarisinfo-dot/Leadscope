"""LinkedIn profile reading through Apify. Apify is always mocked: no network, no credits."""

import json

import httpx
import pytest

from app.config import get_settings
from app.services import apify

from .conftest import PROFILE_TEXT, make_client

URL = "https://www.linkedin.com/in/sara-khan"
ITEM = {
    "firstName": "Sara", "lastName": "Khan", "headline": "Head of Operations at Brightline Dental",
    "jobTitle": "Head of Operations", "companyName": "Brightline Dental", "location": "Lahore", "country": "Pakistan",
    "publicIdentifier": "sara-khan", "about": "Running a four-clinic dental group. Missed calls hurt us.",
    "experience": [{"title": "Head of Operations", "companyName": "Brightline Dental", "startDate": "2021"}],
    "education": [{"schoolName": "LUMS", "degree": "MBA"}], "skills": ["Operations", {"name": "Hiring"}],
    "certifications": [], "languages": ["English", "Urdu"],
    "companyLinkedinUrl": "https://www.linkedin.com/company/brightline", "profilePicture": "https://img.example/sara.jpg",
}


class FakeApify:
    """Plays Apify's API. `items` is what the dataset returns; `status` is the run's final status."""

    def __init__(self, items=None, status="SUCCEEDED", polls_running=1, fail_at=None, fail_code=0, fail_json=None, sequence=None):
        self.items, self.status, self.polls_running = [ITEM] if items is None else items, status, polls_running
        self.sequence = sequence  # optional: the dataset of the 1st run, of the 2nd run, ...
        self.item_params = []
        self.fail_at, self.fail_code, self.fail_json = fail_at, fail_code, fail_json
        self.calls, self.inputs, self.headers, self.aborted, self._polls = [], [], [], False, 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append((request.method, path))
        self.headers.append(dict(request.headers))
        if self.fail_at and self.fail_at in path:
            if self.fail_code == 0:
                raise httpx.ConnectError("boom")
            return httpx.Response(self.fail_code, json=self.fail_json or {"error": {"message": "secret-detail"}})
        if request.method == "POST" and path.endswith("/runs"):
            self.inputs.append(json.loads(request.content))
            n = len(self.inputs)
            self._polls = 0
            return httpx.Response(201, json={"data": {"id": f"run{n}", "status": "READY", "defaultDatasetId": f"ds{n}"}})
        if request.method == "POST" and path.endswith("/abort"):
            self.aborted = True
            return httpx.Response(200, json={"data": {}})
        if "/actor-runs/run" in path:
            n = path.rsplit("run", 1)[1]
            self._polls += 1
            st = "RUNNING" if self._polls <= self.polls_running else self.status
            return httpx.Response(200, json={"data": {"id": f"run{n}", "status": st, "defaultDatasetId": f"ds{n}"}})
        if path.endswith("/items"):
            self.item_params.append(dict(request.url.params))
            n = int(path.split("/ds")[1].split("/")[0])
            rows = self.sequence[min(n, len(self.sequence)) - 1] if self.sequence else self.items
            if request.url.params.get("limit"):  # Apify applies limit first ...
                rows = rows[: int(request.url.params["limit"])]
            if request.url.params.get("clean") in ("true", "1"):  # ... then clean drops "#" fields and then empty items
                rows = [{k: v for k, v in r.items() if not str(k).startswith("#")} for r in rows if isinstance(r, dict)]
                rows = [r for r in rows if r]
            return httpx.Response(200, json=rows)
        return httpx.Response(404, json={})


@pytest.fixture()
def env(monkeypatch):
    s = get_settings()
    # API token only: no cookies, no user agent.
    for k, v in {"apify_api_token": "apify_api_SECRETTOKEN", "apify_timeout_seconds": 60, "apify_actor_id": "curious_coder/linkedin-profile-scraper"}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(apify, "_sleep", lambda s: None)
    return s


def serve(monkeypatch, fake):
    monkeypatch.setattr(apify, "_transport", httpx.MockTransport(fake))
    return fake


# ---------- URL validation ----------


@pytest.mark.parametrize("raw", ["https://www.linkedin.com/in/sara-khan", "http://linkedin.com/in/sara-khan/?x=1", "https://pk.linkedin.com/in/sara-khan#a"])
def test_valid_profile_urls(raw):
    assert apify.valid_profile_url(raw) == URL


@pytest.mark.parametrize("raw", ["", "sara", "https://example.com/in/sara", "https://www.linkedin.com/company/acme", "https://www.linkedin.com/in/", "javascript:alert(1)"])
def test_invalid_profile_urls(raw, env, monkeypatch):
    assert apify.valid_profile_url(raw) == ""
    fake = serve(monkeypatch, FakeApify())
    with pytest.raises(apify.ApifyError, match="does not look like a LinkedIn profile"):
        apify.fetch_profile(env, raw)
    assert fake.calls == []  # nothing was sent to Apify


# ---------- the service ----------


def test_success_sends_only_the_link_and_normalizes(env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    d = apify.fetch_profile(env, URL)
    assert fake.inputs == [{"profileUrls": [URL]}]
    assert "cookie" not in json.dumps(fake.inputs).lower() and "userAgent" not in fake.inputs[0]
    assert ("POST", "/v2/acts/curious_coder~linkedin-profile-scraper/runs") in fake.calls
    assert fake.headers[0]["authorization"] == "Bearer apify_api_SECRETTOKEN"
    assert (d.first_name, d.last_name, d.job_title, d.company_name, d.location, d.country) == ("Sara", "Khan", "Head of Operations", "Brightline Dental", "Lahore", "Pakistan")
    assert d.full_name == "Sara Khan" and d.public_identifier == "sara-khan" and d.profile_url == URL
    assert d.experience == ["Head of Operations, Brightline Dental (2021 to present)"] and d.education == ["LUMS, MBA"]
    assert d.skills == ["Operations", "Hiring"] and d.languages == ["English", "Urdu"] and d.certifications == []
    assert d.company_linkedin_url.endswith("/company/brightline") and d.profile_picture_url == "https://img.example/sara.jpg"
    assert d.raw["firstName"] == "Sara"
    text = d.to_text()
    assert "Sara Khan, Head of Operations at Brightline Dental" in text and "Skills: Operations; Hiring" in text and "sara.jpg" not in text


ATOMUS = {
    "status": "success", "input_url": URL + "/",
    "profile": {
        "identifier": "sara-khan", "first_name": "Sara", "last_name": "Khan", "full_name": "Sara Khan", "title": "Head of Operations",
        "headline": "Head of Operations at Brightline Dental", "summary": "Four clinics, too many missed calls.", "picture_url": "https://img.example/s.jpg",
        "location": {"short": "Lahore, Punjab", "country": "Pakistan", "city": "Lahore"}, "skills": ["Operations", "Hiring"],
        "educations": [{"school": {"name": "LUMS"}, "degree_name": "MBA", "field_of_study": "Management", "date": {"start": "2012", "end": "2014"}}],
        "position_groups": [{"company": {"name": "Brightline Dental"}, "date": {"start": "2021"}, "profile_positions": [{"title": "Head of Operations"}]}],
        "company": {"name": "Brightline Dental", "domain": "brightline.example", "website": "https://brightline.example", "staff": {"total": 120}},
        "certifications": [], "volunteer_experiences": [],
    },
}


def test_default_actor_shape_is_mapped(env, monkeypatch):
    fake = serve(monkeypatch, FakeApify(items=[ATOMUS]))
    d = apify.fetch_profile(env, URL)
    assert (d.full_name, d.job_title, d.company_name, d.location, d.country) == ("Sara Khan", "Head of Operations", "Brightline Dental", "Lahore, Punjab", "Pakistan")
    assert d.about.startswith("Four clinics") and d.public_identifier == "sara-khan" and d.profile_picture_url.endswith("s.jpg")
    assert d.experience == ["Head of Operations, Brightline Dental (2021 to present)"] and d.education == ["LUMS, MBA, Management"]
    assert d.company_website == "https://brightline.example" and d.skills == ["Operations", "Hiring"]
    assert fake.inputs == [{"profileUrls": [URL]}]


def test_the_shipped_default_actor_and_env_example_need_only_the_token():
    from app.config import Settings

    assert Settings.model_fields["apify_actor_id"].default == "atomus/linkedin-profile-scraper"
    text = open(__file__.replace("backend/tests/test_apify.py", ".env.example")).read()
    assert "APIFY_ACTOR_ID=atomus/linkedin-profile-scraper" in text and "APIFY_LINKEDIN_COOKIES" not in text and "APIFY_USER_AGENT" not in text


@pytest.mark.parametrize("row,text", [
    ({"status": "not_found", "url": URL, "reason": "x"}, "private, deleted"),
    ({"status": "error", "error_kind": "free_tier_limit"}, "free monthly limit"),
    ({"status": "error", "error_kind": "temporarily_unavailable"}, "temporarily unavailable"),
    ({"status": "error", "error_kind": "user_error"}, "could not read that profile"),
])
def test_row_statuses_become_clear_errors(env, monkeypatch, row, text):
    serve(monkeypatch, FakeApify(items=[row]))
    with pytest.raises(apify.ApifyError, match=text):
        apify.fetch_profile(env, URL)


def test_missing_optional_fields_stay_empty_and_nothing_is_invented(env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[{"fullName": "Omar Sheikh", "headline": "Founder"}]))
    d = apify.fetch_profile(env, URL)
    assert d.full_name == "Omar Sheikh" and d.headline == "Founder"
    assert d.job_title == "" and d.company_name == "" and d.location == "" and d.about == ""
    assert d.experience == d.education == d.skills == d.certifications == d.languages == []
    assert d.profile_url == URL and d.public_identifier == "sara-khan"
    assert "Skills" not in d.to_text() and "Location" not in d.to_text()


def test_current_job_comes_from_the_first_position_when_not_given_directly(env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[{"firstName": "A", "positions": [{"title": "CTO", "companyName": "Acme"}]}]))
    d = apify.fetch_profile(env, URL)
    assert (d.job_title, d.company_name) == ("CTO", "Acme")


def test_empty_dataset_and_error_items(env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[]))
    with pytest.raises(apify.ApifyError, match="returned no result for this profile") as e:
        apify.fetch_profile(env, URL)
    assert "run1" in str(e.value) and "SECRET" not in str(e.value)
    serve(monkeypatch, FakeApify(items=[{"error": "Profile not found"}]))
    with pytest.raises(apify.ApifyError, match="no readable details"):
        apify.fetch_profile(env, URL)


@pytest.mark.parametrize("code,text", [(401, "rejected the API token"), (402, "out of credit"), (403, "refused access"), (404, "could not find the Actor"), (429, "rate limit"), (400, "rejected the request"), (500, r"error \(500\)")])
def test_apify_http_errors_are_clear_and_never_leak_secrets(env, monkeypatch, code, text):
    serve(monkeypatch, FakeApify(fail_at="/runs", fail_code=code))
    with pytest.raises(apify.ApifyError, match=text) as e:
        apify.fetch_profile(env, URL)
    for secret in ("SECRETTOKEN", "secret-detail"):
        assert secret not in str(e.value)


def test_actor_that_requires_cookies_gets_a_clear_limitation_message(env, monkeypatch):
    body = {"error": {"type": "invalid-input", "message": "Input is not valid: Field input.cookie is required"}}
    serve(monkeypatch, FakeApify(fail_at="/runs", fail_code=400, fail_json=body))
    with pytest.raises(apify.ApifyError) as e:
        apify.fetch_profile(env, URL)
    msg = str(e.value)
    assert "needs a logged-in LinkedIn session" in msg and "APIFY_ACTOR_ID" in msg and "paste the profile text" in msg
    assert "Input is not valid" not in msg  # Apify's own text is not echoed


def test_the_actor_id_is_configurable(env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    monkeypatch.setattr(env, "apify_actor_id", "someone/cookieless-profile-scraper")
    apify.fetch_profile(env, URL)
    assert ("POST", "/v2/acts/someone~cookieless-profile-scraper/runs") in fake.calls


def test_network_failure(env, monkeypatch):
    serve(monkeypatch, FakeApify(fail_at="/runs", fail_code=0))
    with pytest.raises(apify.ApifyError, match="Could not reach Apify") as e:
        apify.fetch_profile(env, URL)
    assert "SECRET" not in str(e.value)


def test_actor_failure_and_actor_timeout(env, monkeypatch):
    serve(monkeypatch, FakeApify(status="FAILED"))
    with pytest.raises(apify.ApifyError, match="reading failed"):
        apify.fetch_profile(env, URL)
    serve(monkeypatch, FakeApify(status="TIMED-OUT"))
    with pytest.raises(apify.ApifyError, match="took too long"):
        apify.fetch_profile(env, URL)


def test_our_own_deadline_stops_the_run(env, monkeypatch):
    fake = serve(monkeypatch, FakeApify(polls_running=10_000))
    t = iter(range(0, 100_000, 50))
    monkeypatch.setattr(apify, "_clock", lambda: next(t))
    with pytest.raises(apify.ApifyError, match="took too long"):
        apify.fetch_profile(env, URL)
    assert fake.aborted


def test_only_the_token_is_required_and_a_missing_token_is_a_clear_error(env, monkeypatch):
    assert not hasattr(env, "apify_linkedin_cookies") and not hasattr(env, "apify_user_agent")
    fake = serve(monkeypatch, FakeApify())
    assert apify.fetch_profile(env, URL).full_name == "Sara Khan"  # works with the token alone
    fake.calls.clear()
    monkeypatch.setattr(env, "apify_api_token", "   ")
    with pytest.raises(apify.ApifyError, match="APIFY_API_TOKEN"):
        apify.fetch_profile(env, URL)
    assert fake.calls == []


# ---------- inside the app ----------


def add(client, **body):
    r = client.post("/api/leads", json=body)
    assert r.status_code == 201, r.text
    return client.get(f"/api/leads/{r.json()['id']}").json()


def test_url_only_lead_is_filled_from_apify_then_analyzed(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    lead = add(client, linkedin_url=URL)
    assert len(fake.inputs) == 1
    assert lead["full_name"] == "Sara Khan" and lead["job_title"] == "Head of Operations" and lead["company_name"] == "Brightline Dental"
    assert lead["location"] == "Lahore, Pakistan" and lead["analysis_status"] == "done"
    assert "Details from LinkedIn" in lead["profile_text"] and "four-clinic dental group" in lead["profile_text"]
    assert any(a["kind"] == "profile_fetched" for a in lead["activities"])
    assert "SECRETTOKEN" not in json.dumps(lead)


def test_pasted_text_never_calls_apify(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    lead = add(client, profile_text=PROFILE_TEXT, linkedin_url=URL)
    assert fake.calls == [] and lead["analysis_status"] == "done" and lead["full_name"]


def test_apify_failure_gives_a_clear_message_on_the_lead(client, env, monkeypatch):
    serve(monkeypatch, FakeApify(status="FAILED"))
    lead = add(client, linkedin_url=URL)
    assert lead["analysis_status"] == "done"  # the link alone still analyzes
    assert any("reading failed" in g for g in lead["analysis"]["data_gaps"])
    assert any(a["kind"] == "profile_fetch_failed" for a in lead["activities"])
    assert "SECRET" not in json.dumps(lead)


def test_a_failed_read_does_not_block_the_existing_name_and_company_path(client, env, monkeypatch):
    serve(monkeypatch, FakeApify(status="FAILED"))
    lead = add(client, linkedin_url=URL, full_name="Sara Khan", company_name="Brightline Dental")
    assert lead["analysis_status"] == "done"


def test_skips_say_why_on_the_lead(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    monkeypatch.setattr(env, "apify_api_token", "")
    other = make_client("someone@example.com")  # any account, not only the owner
    lead = add(other, linkedin_url=URL)
    assert fake.calls == [] and lead["analysis_status"] == "done"
    assert any(a["kind"] == "profile_fetch_skipped" and "APIFY_API_TOKEN is not set" in a["note"] for a in lead["activities"])
    assert any("APIFY_API_TOKEN is not set" in g for g in lead["analysis"]["data_gaps"])
    assert not any("owner" in a["note"] for a in lead["activities"])


def test_flat_dashboard_shape_from_the_no_cookie_actor_is_mapped(env, monkeypatch):
    item = {"firstName": "WARIS", "lastName": "ALI", "headline": "Co-Founder at Flintel | AI Systems Developer", "jobTitle": "Co-Founder", "companyName": "Flintel",
            "geoLocationName": "Faisalabad, Punjab, Pakistan", "geoCountryName": "Pakistan", "countryCode": "PK", "followerCount": 1359, "inputUrl": URL,
            "publicIdentifier": "sara-khan", "summary": "I build AI systems.", "companyLinkedinUrl": "https://www.linkedin.com/company/flintel", "pictureUrl": "https://img.example/w.jpg",
            "positions": [{"title": "Co-Founder", "companyName": "Flintel"}], "educations": [], "skills": []}
    fake = serve(monkeypatch, FakeApify(items=[item]))
    d = apify.fetch_profile(env, URL)
    assert (d.full_name, d.job_title, d.company_name, d.location, d.country) == ("WARIS ALI", "Co-Founder", "Flintel", "Faisalabad, Punjab, Pakistan", "Pakistan")
    assert d.about == "I build AI systems." and d.company_linkedin_url.endswith("/company/flintel") and fake.inputs == [{"profileUrls": [URL]}]


def test_csv_import_is_unchanged(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    csv = "full_name,job_title,company_name,linkedin_url\nSara Khan,Head of Operations,Brightline,https://www.linkedin.com/in/sara-khan\nOmar,,,https://www.linkedin.com/in/omar\n"
    r = client.post("/api/leads/import", files={"file": ("l.csv", csv, "text/csv")}, data={"analyze": "true"})
    assert r.status_code == 200 and r.json()["created"] == 2
    assert fake.calls == []


def test_the_token_and_cookies_are_never_in_any_api_response(client, env, monkeypatch):
    serve(monkeypatch, FakeApify())
    add(client, linkedin_url=URL)
    for path in ("/api/settings", "/api/profile", "/api/auth/status", "/api/leads"):
        assert "SECRET" not in client.get(path).text


# ---------- the "No cookies" Actor from the Apify console (supreme_coder), flat output, input field "urls" ----------


SUPREME = {
    "firstName": "WARIS", "lastName": "ALI", "headline": "Co-Founder at Flintel | AI Systems Developer", "jobTitle": "Co-Founder", "companyName": "Flintel",
    "geoLocationName": "Faisalabad, Punjab, Pakistan", "geoCountryName": "Pakistan", "countryCode": "PK", "followerCount": 1359, "connectionsCount": 500,
    "inputUrl": URL, "publicIdentifier": "sara-khan", "summary": "I build AI systems.",
    "positions": [{"title": "Co-Founder", "companyName": "Flintel", "timePeriod": {"startDate": {"year": 2024, "month": 3}}}, {"title": "Developer", "companyName": "FlyRank AI"}],
    "educations": [{"schoolName": "GCUF", "degreeName": "BS", "fieldOfStudy": "Computer Science"}],
    "skills": ["Python", {"name": "FastAPI"}],
}


def test_input_field_is_configurable_for_actors_that_use_urls(env, monkeypatch):
    monkeypatch.setattr(env, "apify_actor_id", "supreme_coder/linkedin-profile-scraper")
    monkeypatch.setattr(env, "apify_input_key", "urls")
    fake = serve(monkeypatch, FakeApify(items=[SUPREME]))
    d = apify.fetch_profile(env, URL)
    assert fake.inputs == [{"urls": [{"url": URL}]}]  # request objects: plain strings are rejected by this Actor as invalid URLs
    assert ("POST", "/v2/acts/supreme_coder~linkedin-profile-scraper/runs") in fake.calls
    assert (d.full_name, d.job_title, d.company_name, d.location, d.country) == ("WARIS ALI", "Co-Founder", "Flintel", "Faisalabad, Punjab, Pakistan", "Pakistan")
    assert d.experience == ["Co-Founder, Flintel (2024 to present)", "Developer, FlyRank AI"]
    assert d.education == ["GCUF, BS, Computer Science"] and d.skills == ["Python", "FastAPI"]


def test_raw_actor_id_builds_a_valid_path(env, monkeypatch):
    monkeypatch.setattr(env, "apify_actor_id", "yZnhB5JewWf9xSmoM")
    fake = serve(monkeypatch, FakeApify())
    apify.fetch_profile(env, URL)
    assert ("POST", "/v2/acts/yZnhB5JewWf9xSmoM/runs") in fake.calls


def test_wrong_input_field_gives_a_message_that_names_the_setting(env, monkeypatch):
    serve(monkeypatch, FakeApify(fail_at="/runs", fail_code=400, fail_json={"error": {"message": "Field input.urls is required"}}))
    with pytest.raises(apify.ApifyError, match="APIFY_INPUT_KEY"):
        apify.fetch_profile(env, URL)


def test_a_successful_run_with_an_unexpected_shape_is_an_error_not_a_blank_lead(env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[{"foo": "bar", "count": 3}]))
    with pytest.raises(apify.ApifyError, match="no readable details"):
        apify.fetch_profile(env, URL)


def test_status_line_names_the_actor_when_the_read_worked(client, env, monkeypatch):
    serve(monkeypatch, FakeApify())
    lead = add(client, linkedin_url=URL)
    assert any(a["kind"] == "profile_fetched" and a["note"] == "Profile read from LinkedIn via Apify (curious_coder/linkedin-profile-scraper)" for a in lead["activities"])


def test_a_400_includes_apifys_own_reason_without_any_key(client, env, monkeypatch):
    body = {"error": {"type": "invalid-input", "message": "Input is not valid: Field input.urls must be array of objects with a url"}}
    serve(monkeypatch, FakeApify(fail_at="/runs", fail_code=400, fail_json=body))
    with pytest.raises(apify.ApifyError) as e:
        apify.fetch_profile(env, URL)
    assert "Apify said: Input is not valid" in str(e.value) and "SECRET" not in str(e.value)


def test_real_shaped_output_with_awkward_keys_and_numbers_is_stored_and_read(client, env, monkeypatch):
    item = {"firstName": "WARIS", "lastName": "ALI", "headline": "Co-Founder at Flintel", "jobTitle": "Co-Founder", "companyName": "FlyRank AI",
            "geoLocationName": "Faisalabad, Punjab, Pakistan", "geoCountryName": "Pakistan", "countryCode": "PK", "followerCount": 1359, "connectionsCount": 500,
            "inputUrl": URL, "publicIdentifier": "sara-khan", "summary": "I build AI systems.", "currentCompany": {"name": "FlyRank AI", "a.b": 1},
            "positions": [{"title": "Co-Founder", "companyName": "Flintel", "timePeriod": {"startDate": {"year": 2024}}, "$odd": 1}],
            "educations": [{"schoolName": "GCUF", "timePeriod": {"startDate": {"year": 2018}}}], "skills": [{"name": "Python"}, "FastAPI"],
            "created": 1234567890123, "id": 2**70, "birthDate": None, "premium": False, "mutualConnections": {"count": 0, "$ref": "x"}, 5: "int key"}
    serve(monkeypatch, FakeApify(items=[item]))
    other = make_client("someone@example.com")
    lead = add(other, linkedin_url=URL)
    # the headline names Flintel, a role still held, so it beats the Actor's FlyRank AI
    assert lead["full_name"] == "WARIS ALI" and lead["company_name"] == "Flintel" and lead["analysis_status"] == "done"
    assert any(a["kind"] == "profile_fetched" for a in lead["activities"])


def test_an_unexpected_crash_in_a_read_becomes_a_message_not_a_500(client, env, monkeypatch):
    serve(monkeypatch, FakeApify())
    monkeypatch.setattr("app.store.Db.profile_cache_put", lambda self, url, data: (_ for _ in ()).throw(RuntimeError("boom")))
    other = make_client("someone@example.com")
    lead = add(other, linkedin_url=URL)
    assert lead["analysis_status"] == "done" and any("Something unexpected" in a["note"] for a in lead["activities"])
    assert other.get("/api/settings").json()["linkedin_reads_used"] == 0
    r = other.post("/api/profile/analyze", json={"linkedin_url": URL, "description": "I run a small studio."})
    assert r.status_code == 200 and any("not read" in n for n in r.json()["notes"])


# ---------- empty results: no clean=true, retries, diagnostics, never cached ----------

ROW = {"firstName": "Talha", "lastName": "Bhatti", "headline": "Founder", "summary": "About me", "followerCount": 900}


def test_the_dataset_is_read_without_clean_so_an_error_row_is_not_dropped(env, monkeypatch):
    fake = serve(monkeypatch, FakeApify(items=[ROW]))
    apify.fetch_profile(env, URL)
    assert all("clean" not in p for p in fake.item_params)


def test_a_hidden_field_only_row_is_seen_not_dropped_and_then_retried(env, monkeypatch):
    monkeypatch.setattr(env, "apify_input_key", "urls")
    err = {"#error": True, "#debug": {"url": "x"}}
    fake = serve(monkeypatch, FakeApify(sequence=[[err], [err], [err]]))
    diag = []
    with pytest.raises(apify.ApifyError, match=r"no result for this profile \(Apify run run1, run2, run3\)"):
        apify.fetch_profile(env, URL + "/?utm=1", diag)
    assert len(fake.inputs) == 3
    assert [i["urls"][0]["url"] for i in fake.inputs] == [URL, URL + "/?utm=1", URL + "/"]  # canonical, as typed, trailing slash
    assert diag[0].startswith("Apify run run1: status SUCCEEDED, 1 item(s)") and "#debug, #error" in diag[0]
    assert "x" not in diag[0].split("fields:")[1]  # names only, no values


def test_the_old_clean_read_would_have_hidden_that_item(env, monkeypatch):
    err = {"#error": True}
    fake = serve(monkeypatch, FakeApify(items=[err]))
    c = httpx.Client(transport=httpx.MockTransport(fake), base_url="https://api.apify.com")
    c.post("/v2/acts/x~y/runs", json={})
    assert c.get("/v2/datasets/ds1/items", params={"clean": "true", "limit": 1}).json() == []  # what we used to see
    assert c.get("/v2/datasets/ds1/items", params={"limit": 1}).json() == [err]  # what the dataset really holds


def test_empty_first_run_then_trailing_slash_or_typed_link_works(env, monkeypatch):
    monkeypatch.setattr(env, "apify_input_key", "urls")
    fake = serve(monkeypatch, FakeApify(sequence=[[], [ROW]]))
    d = apify.fetch_profile(env, "http://linkedin.com/in/talhabhatti?x=1")
    assert d.full_name == "Talha Bhatti" and len(fake.inputs) == 2
    assert fake.inputs[1]["urls"][0]["url"] == "http://linkedin.com/in/talhabhatti?x=1"  # the link as typed
    fake = serve(monkeypatch, FakeApify(sequence=[[], [], [ROW]]))
    assert apify.fetch_profile(env, "https://linkedin.com/in/talhabhatti").full_name == "Talha Bhatti"
    assert [i["urls"][0]["url"] for i in fake.inputs] == ["https://www.linkedin.com/in/talhabhatti", "https://linkedin.com/in/talhabhatti", "https://www.linkedin.com/in/talhabhatti/"]


def test_first_dict_item_is_used_even_if_not_first_in_the_list(env, monkeypatch):
    serve(monkeypatch, FakeApify(items=["junk", ROW]))
    assert apify.fetch_profile(env, URL).full_name == "Talha Bhatti"


def test_empty_result_is_not_cached_not_charged_and_owner_gets_a_diagnostic_line(client, env, monkeypatch):
    from .conftest import make_client
    serve(monkeypatch, FakeApify(items=[]))
    other = make_client("someone@example.com")
    lead = add(other, linkedin_url=URL)
    assert other.get("/api/settings").json()["linkedin_reads_used"] == 0
    assert any("no result for this profile (Apify run run1, run2" in a["note"] for a in lead["activities"])
    assert not any(a["kind"] == "profile_fetch_diag" for a in lead["activities"])  # not for ordinary accounts
    # nothing was cached: the next try calls Apify again, and a good answer is then read and charged
    fake = serve(monkeypatch, FakeApify(items=[ROW]))
    again = add(other, linkedin_url="https://www.linkedin.com/in/another-one")
    assert len(fake.inputs) == 1 and other.get("/api/settings").json()["linkedin_reads_used"] == 1
    # the owner sees run id, status, item count and field names
    serve(monkeypatch, FakeApify(items=[]))
    owner_lead = add(client, linkedin_url="https://www.linkedin.com/in/owner-try")
    diag = [a["note"] for a in owner_lead["activities"] if a["kind"] == "profile_fetch_diag"]
    assert len(diag) == 2 and diag[0] == "Apify run run1: status SUCCEEDED, 0 item(s), first item fields: none"

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[3]
API_EXAMPLES = ROOT / "docs" / "contracts" / "api_examples.json"

# docs/SPEC.md §7, GET/POST로 묶인 행은 메서드별로 나눴다
EXPECTED_ENDPOINTS = [
    "POST /api/auth/google/",
    "POST /api/sources/notion/",
    "POST /api/sources/upload/",
    "GET /api/sources/",
    "GET /api/chunks/{chunk_id}/",
    "GET /api/topics/",
    "POST /api/topics/",
    "DELETE /api/topics/{topic_id}/",
    "POST /api/internal/topics/collect/",
    "GET /api/schemas/",
    "POST /api/schemas/",
    "POST /api/schemas/chat/",
    "POST /api/wiki/compile/",
    "GET /api/jobs/{job_id}/",
    "GET /api/wiki/pages/",
    "GET /api/wiki/pages/{page_id}/",
    "PUT /api/wiki/pages/{page_id}/",
    "GET /api/wiki/pages/{page_id}/versions/",
    "POST /api/wiki/pages/{page_id}/rollback/",
    "GET /api/proposals/",
    "POST /api/proposals/{proposal_id}/decision/",
    "GET /api/briefing/latest/",
    "POST /api/internal/dreaming/run/",
    "POST /api/chat/",
    "GET /api/chat/logs/",
]

SNAKE_CASE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
# 앞에 영숫자·하이픈·밑줄이 없는 ntn_/sk- 토큰만 본다 ("task-..." 같은 단어를 빼기 위함)
SECRET_LIKE = re.compile(r"(?<![A-Za-z0-9_-])(?:ntn_|sk-)[A-Za-z0-9_-]*")


def _load():
    return json.loads(API_EXAMPLES.read_text(encoding="utf-8"))


def _examples(data):
    for endpoint, spec in data.items():
        for example in spec["examples"]:
            yield endpoint, example


def _object_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _object_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _object_keys(child)


def test_api_examples_has_exactly_spec_endpoints():
    assert len(EXPECTED_ENDPOINTS) == 25
    assert sorted(_load()) == sorted(EXPECTED_ENDPOINTS)


def test_api_examples_nested_object_keys_are_snake_case():
    data = _load()
    bad = {
        f"{endpoint}: {key}"
        for endpoint, spec in data.items()
        for key in _object_keys(spec)
        if not SNAKE_CASE.match(key)
    }
    assert not bad


def test_api_examples_every_example_has_name_request_status_body():
    data = _load()
    for endpoint, spec in data.items():
        assert spec["examples"], endpoint
    for endpoint, example in _examples(data):
        assert {"name", "request", "status", "body"} <= set(example), endpoint
        assert isinstance(example["status"], int), endpoint


def test_api_examples_error_status_uses_error_body():
    for endpoint, example in _examples(_load()):
        if example["status"] >= 400:
            assert set(example["body"]) == {"error_code", "message", "detail"}, (
                endpoint,
                example["name"],
            )


def test_api_examples_accepted_status_uses_job_body():
    for endpoint, example in _examples(_load()):
        if example["status"] == 202:
            assert set(example["body"]) == {"job_id", "job_type", "status"}, (
                endpoint,
                example["name"],
            )


def test_api_examples_upload_has_multipart_pdf_example():
    examples = _load()["POST /api/sources/upload/"]["examples"]
    multipart = [e for e in examples if e.get("content_type") == "multipart/form-data"]
    assert multipart
    for example in multipart:
        assert set(example["request"]) == {"source_type", "title", "file"}, example["name"]
    assert any(e["request"]["source_type"] == "pdf" for e in multipart)


def test_api_examples_contain_no_secret_like_strings():
    text = API_EXAMPLES.read_text(encoding="utf-8")
    assert [token for token in SECRET_LIKE.findall(text) if len(token) >= 20] == []

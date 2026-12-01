"""Tests for secure GitHub URL and branch validation."""

import pytest

from app.services.git_ingestion import (
    GitIngestionError,
    stage_sample_repository,
    validate_branch_name,
    validate_github_url,
)


def test_valid_github_urls():
    norm, owner, repo = validate_github_url("https://github.com/pallets/flask")
    assert norm == "https://github.com/pallets/flask.git"
    assert owner == "pallets"
    assert repo == "flask"

    norm2, owner2, repo2 = validate_github_url("https://github.com/encode/httpx.git/")
    assert norm2 == "https://github.com/encode/httpx.git"
    assert owner2 == "encode"
    assert repo2 == "httpx"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://github.com/pallets/flask",
        "file:///etc/passwd",
        "ssh://git@github.com/pallets/flask.git",
        "https://gitlab.com/org/repo",
        "https://github.com/pallets/flask;rm -rf /",
        "https://user@github.com/pallets/flask",
        "https://github.com/pallets/flask?foo=bar",
        "https://github.com/../etc/passwd",
    ],
)
def test_rejects_unsafe_or_invalid_urls(bad_url: str):
    with pytest.raises(GitIngestionError):
        validate_github_url(bad_url)


@pytest.mark.parametrize("bad_branch", ["--upload-pack=evil", "-b", "main..dev", "feat;id"])
def test_rejects_unsafe_branch_names(bad_branch: str):
    with pytest.raises(GitIngestionError):
        validate_branch_name(bad_branch)


def test_stage_sample_repository():
    meta = stage_sample_repository("pulse_commerce")
    assert meta["owner"] == "traceforge-sample"
    assert meta["name"] == "pulse_commerce"
    assert meta["repo_id"].startswith("sample_pulse_commerce_")

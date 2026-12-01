"""Secure GitHub repository cloning and sample repository staging."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import Settings, get_settings
from app.core.logging import logger


GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
BRANCH_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./-]{0,119}$")


class GitIngestionError(ValueError):
    """Raised when repository URL validation or cloning fails."""


def validate_github_url(url: str) -> tuple[str, str, str]:
    """Validate and normalize a public GitHub HTTPS repository URL.

    Returns (normalized_https_url, owner, repo_name).
    """
    if not url or len(url) > 300:
        raise GitIngestionError("Repository URL must be between 10 and 300 characters.")

    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise GitIngestionError(
            "Only public https://github.com/<owner>/<repo> URLs are permitted."
        )
    if parsed.query or parsed.fragment or "@" in parsed.netloc:
        raise GitIngestionError("URL must not contain credentials, query parameters, or fragments.")

    match = GITHUB_URL_PATTERN.match(url.strip())
    if not match:
        raise GitIngestionError(
            "Invalid GitHub repository format. Expected https://github.com/<owner>/<repo>."
        )

    owner, repo = match.group(1), match.group(2)
    if ".." in owner or ".." in repo or owner.startswith("-") or repo.startswith("-"):
        raise GitIngestionError("Invalid owner or repository name.")

    normalized = f"https://github.com/{owner}/{repo}.git"
    return normalized, owner, repo


def validate_branch_name(branch: str | None) -> str | None:
    """Validate git branch/tag ref against strict allowlist to prevent argument injection."""
    if branch is None:
        return None
    cleaned = branch.strip()
    if not cleaned:
        return None
    if ".." in cleaned or cleaned.startswith("-") or not BRANCH_PATTERN.match(cleaned):
        raise GitIngestionError("Invalid branch name format.")
    return cleaned


def compute_repo_id(owner: str, repo_name: str, is_sample: bool = False) -> str:
    """Generate a deterministic, URL-safe repository identifier."""
    slug = f"{owner}/{repo_name}".lower()
    short_hash = hashlib.sha1(slug.encode("utf-8")).hexdigest()[:8]
    prefix = "sample" if is_sample else "gh"
    safe_name = re.sub(r"[^a-z0-9_-]", "-", repo_name.lower())[:32]
    return f"{prefix}_{safe_name}_{short_hash}"


def _directory_size_mb(path: Path) -> float:
    total_bytes = 0
    for root, _, files in os.walk(path, followlinks=False):
        for fname in files:
            fpath = Path(root) / fname
            if not fpath.is_symlink():
                try:
                    total_bytes += fpath.stat().st_size
                except OSError:
                    pass
    return total_bytes / (1024 * 1024)


def _remove_dir_readonly(path: Path) -> None:
    def _onerror(func, target, _exc_info):
        os.chmod(target, 0o700)
        func(target)

    if path.exists():
        shutil.rmtree(path, onerror=_onerror)


def clone_github_repository(
    github_url: str,
    branch: str | None = None,
    settings: Settings | None = None,
) -> dict[str, str]:
    """Safely shallow-clone a public GitHub repository into managed storage."""
    cfg = settings or get_settings()
    normalized_url, owner, repo_name = validate_github_url(github_url)
    validated_branch = validate_branch_name(branch)
    repo_id = compute_repo_id(owner, repo_name, is_sample=False)

    cfg.repos_path.mkdir(parents=True, exist_ok=True)
    target_dir = (cfg.repos_path / repo_id).resolve()
    if target_dir.parent != cfg.repos_path:
        raise GitIngestionError("Resolved repository storage path escaped base directory.")

    if target_dir.exists():
        _remove_dir_readonly(target_dir)

    cmd = [
        "git",
        "-c",
        "core.symlinks=false",
        "-c",
        "protocol.version=2",
        "clone",
        "--depth",
        "1",
        "--single-branch",
    ]
    if validated_branch:
        cmd.extend(["--branch", validated_branch])
    cmd.extend(["--", normalized_url, str(target_dir)])

    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "echo",
    }

    logger.info("Cloning %s into %s", normalized_url, target_dir)
    try:
        proc = subprocess.run(
            cmd,
            shell=False,
            capture_output=True,
            text=True,
            timeout=cfg.git_clone_timeout_seconds,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        _remove_dir_readonly(target_dir)
        raise GitIngestionError(
            f"Git clone timed out after {cfg.git_clone_timeout_seconds}s."
        ) from exc
    except OSError as exc:
        raise GitIngestionError(f"Failed to execute git binary: {exc}") from exc

    if proc.returncode != 0:
        _remove_dir_readonly(target_dir)
        stderr = (proc.stderr or "").strip()
        if "Repository not found" in stderr or "could not read Username" in stderr:
            raise GitIngestionError(
                "Repository not found or is private. Only public GitHub repositories are supported."
            )
        if "Remote branch" in stderr and "not found" in stderr:
            raise GitIngestionError(f"Branch '{validated_branch}' not found in repository.")
        raise GitIngestionError(f"Git clone failed: {stderr[:300] or 'Unknown error'}")

    detected_branch = validated_branch or "HEAD"
    try:
        branch_proc = subprocess.run(
            ["git", "-C", str(target_dir), "rev-parse", "--abbrev-ref", "HEAD"],
            shell=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if branch_proc.returncode == 0 and branch_proc.stdout.strip():
            detected_branch = branch_proc.stdout.strip()
    except OSError:
        pass

    # Strip .git directory to reclaim space and avoid scanning git objects
    git_dir = target_dir / ".git"
    if git_dir.exists():
        _remove_dir_readonly(git_dir)

    size_mb = _directory_size_mb(target_dir)
    if size_mb > cfg.max_repo_size_mb:
        _remove_dir_readonly(target_dir)
        raise GitIngestionError(
            f"Cloned repository size ({size_mb:.1f} MB) exceeds limit ({cfg.max_repo_size_mb} MB)."
        )

    return {
        "repo_id": repo_id,
        "name": repo_name,
        "owner": owner,
        "url": f"https://github.com/{owner}/{repo_name}",
        "branch": detected_branch,
        "local_path": str(target_dir),
    }


def stage_sample_repository(
    sample_name: str = "pulse_commerce",
    settings: Settings | None = None,
) -> dict[str, str]:
    """Copy the bundled sample repository into managed storage for immediate demoing."""
    cfg = settings or get_settings()
    source_dir = (cfg.sample_repos_path / sample_name).resolve()
    if not source_dir.exists() or not source_dir.is_dir():
        raise GitIngestionError(f"Sample repository '{sample_name}' not found at {source_dir}.")

    repo_id = compute_repo_id("traceforge-sample", sample_name, is_sample=True)
    cfg.repos_path.mkdir(parents=True, exist_ok=True)
    target_dir = (cfg.repos_path / repo_id).resolve()

    if target_dir.exists():
        _remove_dir_readonly(target_dir)
    shutil.copytree(source_dir, target_dir, symlinks=False)

    return {
        "repo_id": repo_id,
        "name": sample_name,
        "owner": "traceforge-sample",
        "url": f"sample://traceforge/{sample_name}",
        "branch": "sample-v1",
        "local_path": str(target_dir),
    }


def cleanup_repository_storage(
    repo_id: str,
    local_path: str | None = None,
    settings: Settings | None = None,
) -> dict[str, object]:
    """Safely remove a repository's cloned directory and matching temp files inside REPOS_STORAGE_DIR."""
    cfg = settings or get_settings()
    base_dir = cfg.repos_path
    removed_paths: list[str] = []
    warnings: list[str] = []

    candidates: list[Path] = []
    if repo_id:
        candidates.append((base_dir / repo_id).resolve())
        if base_dir.exists():
            for item in base_dir.glob(f"{repo_id}.*"):
                candidates.append(item.resolve())
    if local_path:
        candidates.append(Path(local_path).resolve())

    seen: set[Path] = set()
    for cand in candidates:
        if cand in seen:
            continue
        seen.add(cand)
        try:
            cand.relative_to(base_dir)
        except ValueError:
            warnings.append(f"Skipped cleanup outside managed storage: {cand}")
            continue
        if cand == base_dir:
            continue
        if not cand.exists():
            continue
        try:
            if cand.is_dir():
                _remove_dir_readonly(cand)
            else:
                cand.unlink(missing_ok=True)
            removed_paths.append(str(cand))
        except OSError as exc:
            warnings.append(f"Failed to remove {cand}: {exc}")

    return {
        "disk_deleted": len(warnings) == 0,
        "removed_paths": removed_paths,
        "warnings": warnings,
    }

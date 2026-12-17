"""
git_repo.py
Secure extraction of supported coding files from public Git repository URLs.

Supports:
  - GitHub   (https://github.com/owner/repo[.git][/tree/branch[/subpath]])
  - GitLab   (https://gitlab.com/group/[subgroup/]repo[.git][/-/tree/branch[/subpath]])
  - Bitbucket (https://bitbucket.org/workspace/repo[.git][/src/branch[/subpath]])
  - Any public HTTP(S) Git repository via shallow `git clone --depth 1` fallback

Security guards:
  - Allows only public http:// and https:// URLs (rejects file://, ssh://, git@, flags).
  - Resolves hostnames and blocks loopback, private, link-local, and metadata IPs (SSRF protection).
  - Enforces archive size, file size, and maximum extracted file count limits.
  - Rejects zip path traversal, absolute paths, and symlinks.
"""

from __future__ import annotations

import io
import ipaddress
import logging
import os
import posixpath
import shutil
import socket
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse

import requests

logger = logging.getLogger(__name__)

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".idea",
    ".vscode",
}

LANG_BY_EXT = {
    ".py":   "python",
    ".java": "java",
    ".c":    "c",
    ".h":    "c",
}


class GitRepoError(ValueError):
    """User-facing error raised when a public Git repository cannot be extracted."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ParsedGitUrl:
    original_url: str
    clone_url: str
    provider: str          # "github" | "gitlab" | "bitbucket" | "generic"
    repo_name: str
    owner: Optional[str] = None
    repo_path: Optional[str] = None
    branch: Optional[str] = None
    subpath: str = ""


@dataclass
class ExtractedRepoFile:
    path: str
    content: str
    language: str
    size_bytes: int


@dataclass
class RepoExtractionResult:
    repo_name: str
    clone_url: str
    provider: str
    branch: Optional[str]
    subpath: str
    files: list[ExtractedRepoFile]
    skipped_count: int
    truncated: bool = False


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _validate_public_host(hostname: str) -> None:
    if not hostname:
        raise GitRepoError("Repository URL must include a valid hostname.")
    lower = hostname.lower().rstrip(".")
    if lower in {"localhost", "localhost.localdomain"} or lower.endswith((".local", ".internal", ".localhost")):
        raise GitRepoError("Local or private hostnames are not allowed.")

    # Direct IP literal check first
    try:
        ipaddress.ip_address(lower)
        if _is_blocked_ip(lower):
            raise GitRepoError("Private or local IP addresses are not allowed.")
        return
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(hostname, None)
    except OSError as exc:
        raise GitRepoError(f"Could not resolve host '{hostname}': {exc}")

    if not infos:
        raise GitRepoError(f"Could not resolve host '{hostname}'.")

    for info in infos:
        sockaddr = info[4]
        if sockaddr and _is_blocked_ip(sockaddr[0]):
            raise GitRepoError("Repository host resolves to a restricted private or local network address.")


def _normalize_subpath(subpath: str | None) -> str:
    if not subpath:
        return ""
    cleaned = subpath.strip().replace("\\", "/").strip("/")
    parts = [p for p in cleaned.split("/") if p]
    if any(p in {".", ".."} for p in parts):
        raise GitRepoError("Subfolder path cannot contain '.' or '..'.")
    return "/".join(parts)


def parse_public_git_url(
    raw_url: str,
    branch_override: Optional[str] = None,
    subpath_override: Optional[str] = None,
) -> ParsedGitUrl:
    url_str = (raw_url or "").strip()
    if not url_str:
        raise GitRepoError("Please enter a public Git repository URL.")
    if url_str.startswith("-"):
        raise GitRepoError("Invalid repository URL.")

    parsed = urlparse(url_str)
    if parsed.scheme not in {"https", "http"}:
        raise GitRepoError("Only public http:// or https:// Git repository URLs are supported.")
    if parsed.username or parsed.password:
        raise GitRepoError("Credentials in repository URLs are not allowed. Use a public repository URL.")
    if not parsed.hostname:
        raise GitRepoError("Repository URL must include a valid host.")

    host = parsed.hostname.lower()
    raw_parts = [p for p in parsed.path.split("/") if p]
    if len(raw_parts) < 2:
        raise GitRepoError("Repository URL must include both owner and repository name (e.g. https://github.com/owner/repo).")

    branch: Optional[str] = None
    subpath = ""

    if host in {"github.com", "www.github.com"}:
        owner = raw_parts[0]
        repo = raw_parts[1]
        if repo.endswith(".git"):
            repo = repo[:-4]
        if not owner or not repo:
            raise GitRepoError("Invalid GitHub repository URL.")
        if len(raw_parts) >= 4 and raw_parts[2] in {"tree", "blob"}:
            branch = raw_parts[3]
            if len(raw_parts) > 4:
                subpath = "/".join(raw_parts[4:])
                if raw_parts[2] == "blob":
                    # User pasted a link to a file inside the repo; keep parent dir or file
                    pass
        clone_url = f"https://github.com/{owner}/{repo}.git"
        provider = "github"
        repo_name = f"{owner}/{repo}"
        repo_path = f"{owner}/{repo}"

    elif host in {"gitlab.com", "www.gitlab.com"}:
        # GitLab supports nested groups: /group/subgroup/repo/-/tree/branch/subpath
        if "-" in raw_parts:
            dash_idx = raw_parts.index("-")
            project_parts = raw_parts[:dash_idx]
            rest = raw_parts[dash_idx + 1:]
            if len(rest) >= 2 and rest[0] in {"tree", "blob"}:
                branch = rest[1]
                if len(rest) > 2:
                    subpath = "/".join(rest[2:])
        else:
            project_parts = raw_parts
        if len(project_parts) < 2:
            raise GitRepoError("Invalid GitLab repository URL.")
        project_parts = list(project_parts)
        if project_parts[-1].endswith(".git"):
            project_parts[-1] = project_parts[-1][:-4]
        repo_path = "/".join(project_parts)
        owner = project_parts[0]
        repo_name = repo_path
        clone_url = f"https://gitlab.com/{repo_path}.git"
        provider = "gitlab"

    elif host in {"bitbucket.org", "www.bitbucket.org"}:
        owner = raw_parts[0]
        repo = raw_parts[1]
        if repo.endswith(".git"):
            repo = repo[:-4]
        if not owner or not repo:
            raise GitRepoError("Invalid Bitbucket repository URL.")
        if len(raw_parts) >= 4 and raw_parts[2] == "src":
            branch = raw_parts[3]
            if len(raw_parts) > 4:
                subpath = "/".join(raw_parts[4:])
        clone_url = f"https://bitbucket.org/{owner}/{repo}.git"
        provider = "bitbucket"
        repo_name = f"{owner}/{repo}"
        repo_path = f"{owner}/{repo}"

    else:
        repo_seg = raw_parts[-1]
        if repo_seg.endswith(".git"):
            repo_seg = repo_seg[:-4]
        repo_name = f"{raw_parts[-2]}/{repo_seg}"
        clone_url = url_str
        provider = "generic"
        owner = raw_parts[-2]
        repo_path = "/".join(raw_parts)

    final_branch = (branch_override or "").strip() or branch
    if final_branch and (final_branch.startswith("-") or ".." in final_branch or any(c in final_branch for c in "\r\n\0")):
        raise GitRepoError("Invalid branch or tag name.")

    final_subpath = _normalize_subpath(subpath_override) if subpath_override else _normalize_subpath(subpath)

    return ParsedGitUrl(
        original_url=url_str,
        clone_url=clone_url,
        provider=provider,
        repo_name=repo_name,
        owner=owner,
        repo_path=repo_path,
        branch=final_branch,
        subpath=final_subpath,
    )


def _download_bytes_bounded(url: str, max_bytes: int, timeout: float = 45.0) -> bytes:
    headers = {
        "User-Agent": "CloneScope-RepoExtractor/1.0",
        "Accept": "application/zip, application/octet-stream, */*",
    }
    try:
        with requests.get(url, headers=headers, stream=True, timeout=timeout, allow_redirects=True) as resp:
            # Re-validate final redirect destination host against SSRF
            final_host = urlparse(resp.url).hostname or ""
            _validate_public_host(final_host)

            if resp.status_code == 404:
                raise GitRepoError(
                    "Repository or branch was not found. Make sure the repository is public and the URL/branch is correct.",
                    status_code=404,
                )
            if resp.status_code in {401, 403}:
                raise GitRepoError(
                    "Access denied. Only public repositories can be extracted without authentication.",
                    status_code=403,
                )
            if resp.status_code >= 400:
                raise GitRepoError(f"Repository host returned HTTP {resp.status_code}.", status_code=400)

            content_len = resp.headers.get("content-length")
            if content_len and content_len.isdigit() and int(content_len) > max_bytes:
                raise GitRepoError(
                    f"Repository archive exceeds the {max_bytes // (1024 * 1024)} MB limit. Try specifying a smaller subfolder.",
                    status_code=413,
                )

            buf = io.BytesIO()
            total = 0
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise GitRepoError(
                        f"Repository archive exceeds the {max_bytes // (1024 * 1024)} MB limit.",
                        status_code=413,
                    )
                buf.write(chunk)
            return buf.getvalue()
    except GitRepoError:
        raise
    except requests.Timeout:
        raise GitRepoError("Timed out while downloading the repository archive.", status_code=504)
    except requests.RequestException as exc:
        raise GitRepoError(f"Could not download repository archive: {exc}", status_code=502)


def _extract_from_zip_bytes(
    archive_bytes: bytes,
    supported_extensions: list[str],
    max_file_bytes: int,
    max_files: int,
    subpath: str = "",
    include_paths: Optional[set[str]] = None,
) -> tuple[list[ExtractedRepoFile], int, bool]:
    ext_set = {e.lower() for e in supported_extensions}
    extracted: list[ExtractedRepoFile] = []
    skipped = 0
    truncated = False

    try:
        zf = zipfile.ZipFile(io.BytesIO(archive_bytes))
    except zipfile.BadZipFile:
        raise GitRepoError("Downloaded repository archive is invalid or corrupted.")

    with zf:
        infos = sorted(zf.infolist(), key=lambda i: i.filename)
        # Detect common single top-level wrapper directory (e.g. "repo-main/")
        top_dirs = {
            info.filename.split("/", 1)[0]
            for info in infos
            if info.filename and "/" in info.filename
        }
        strip_prefix = f"{next(iter(top_dirs))}/" if len(top_dirs) == 1 else ""

        for info in infos:
            if info.is_dir():
                continue
            # Skip symlinks inside zip archives (Unix mode 0120000)
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                skipped += 1
                continue

            raw_name = info.filename.replace("\\", "/")
            if strip_prefix and raw_name.startswith(strip_prefix):
                rel = raw_name[len(strip_prefix):]
            else:
                rel = raw_name

            rel = posixpath.normpath(rel).lstrip("/")
            if not rel or rel == "." or rel.startswith("../") or "/../" in rel:
                skipped += 1
                continue

            parts = rel.split("/")
            if any(part in SKIP_DIRS for part in parts[:-1]):
                skipped += 1
                continue

            if subpath:
                if rel != subpath and not rel.startswith(f"{subpath}/"):
                    continue

            ext = "." + rel.rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
            if ext not in ext_set:
                skipped += 1
                continue

            if include_paths is not None and rel not in include_paths:
                skipped += 1
                continue

            if info.file_size > max_file_bytes:
                skipped += 1
                continue

            if len(extracted) >= max_files:
                truncated = True
                break

            with zf.open(info, "r") as handle:
                raw_data = handle.read(max_file_bytes + 1)
            if len(raw_data) > max_file_bytes:
                skipped += 1
                continue

            content = raw_data.decode("utf-8", errors="replace")
            extracted.append(
                ExtractedRepoFile(
                    path=rel,
                    content=content,
                    language=LANG_BY_EXT.get(ext, "unknown"),
                    size_bytes=len(raw_data),
                )
            )

    return extracted, skipped, truncated


def _resolve_gitlab_default_branch(repo_path: str, timeout: float = 15.0) -> Optional[str]:
    encoded = quote(repo_path, safe="")
    url = f"https://gitlab.com/api/v4/projects/{encoded}"
    try:
        resp = requests.get(url, headers={"User-Agent": "CloneScope-RepoExtractor/1.0"}, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            return data.get("default_branch") or None
    except requests.RequestException:
        pass
    return None


def _extract_via_archive(
    parsed: ParsedGitUrl,
    supported_extensions: list[str],
    max_archive_bytes: int,
    max_file_bytes: int,
    max_files: int,
    include_paths: Optional[set[str]] = None,
) -> RepoExtractionResult:
    resolved_branch = parsed.branch

    if parsed.provider == "github":
        if resolved_branch:
            archive_url = f"https://api.github.com/repos/{parsed.repo_path}/zipball/{quote(resolved_branch, safe='/')}"
        else:
            archive_url = f"https://api.github.com/repos/{parsed.repo_path}/zipball"
    elif parsed.provider == "gitlab":
        repo_slug = parsed.repo_path.rsplit("/", 1)[-1]
        if not resolved_branch:
            resolved_branch = _resolve_gitlab_default_branch(parsed.repo_path) or "main"
        ref_q = quote(resolved_branch, safe="/")
        archive_url = f"https://gitlab.com/{parsed.repo_path}/-/archive/{ref_q}/{repo_slug}-{ref_q}.zip"
    elif parsed.provider == "bitbucket":
        ref_q = quote(resolved_branch, safe="/") if resolved_branch else "HEAD"
        archive_url = f"https://bitbucket.org/{parsed.repo_path}/get/{ref_q}.zip"
    else:
        raise GitRepoError("Archive download is not available for this provider.")

    archive_bytes = _download_bytes_bounded(archive_url, max_bytes=max_archive_bytes)
    files, skipped, truncated = _extract_from_zip_bytes(
        archive_bytes=archive_bytes,
        supported_extensions=supported_extensions,
        max_file_bytes=max_file_bytes,
        max_files=max_files,
        subpath=parsed.subpath,
        include_paths=include_paths,
    )
    return RepoExtractionResult(
        repo_name=parsed.repo_name,
        clone_url=parsed.clone_url,
        provider=parsed.provider,
        branch=resolved_branch,
        subpath=parsed.subpath,
        files=files,
        skipped_count=skipped,
        truncated=truncated,
    )


def _extract_via_git_clone(
    parsed: ParsedGitUrl,
    supported_extensions: list[str],
    max_file_bytes: int,
    max_files: int,
    include_paths: Optional[set[str]] = None,
    timeout: int = 60,
) -> RepoExtractionResult:
    git_bin = shutil.which("git")
    if not git_bin:
        raise GitRepoError(
            "Direct Git cloning is unavailable on this server. Please use a public GitHub, GitLab, or Bitbucket repository URL."
        )

    ext_set = {e.lower() for e in supported_extensions}
    with tempfile.TemporaryDirectory(prefix="clonescope_git_") as tmpdir:
        repo_dir = Path(tmpdir) / "repo"
        cmd = [git_bin, "clone", "--depth", "1", "--single-branch"]
        if parsed.branch:
            cmd.extend(["--branch", parsed.branch])
        cmd.extend(["--", parsed.clone_url, str(repo_dir)])

        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            raise GitRepoError("Timed out while cloning the repository.", status_code=504)
        except OSError as exc:
            raise GitRepoError(f"Failed to invoke git: {exc}")

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            if "not found" in stderr.lower() or "does not exist" in stderr.lower():
                raise GitRepoError(
                    "Repository or branch not found. Verify the URL is public and spelled correctly.",
                    status_code=404,
                )
            if "authentication failed" in stderr.lower() or "could not read username" in stderr.lower():
                raise GitRepoError(
                    "This repository appears to be private. Only public Git repositories are supported.",
                    status_code=403,
                )
            raise GitRepoError(f"Could not clone repository: {stderr[:240] or 'unknown error'}")

        scan_root = repo_dir / parsed.subpath if parsed.subpath else repo_dir
        if not scan_root.exists():
            raise GitRepoError(f"Subfolder '{parsed.subpath}' was not found in the repository.", status_code=404)

        extracted: list[ExtractedRepoFile] = []
        skipped = 0
        truncated = False

        if scan_root.is_file():
            targets = [scan_root]
        else:
            targets = []
            for root, dirs, filenames in os.walk(scan_root):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for fn in sorted(filenames):
                    targets.append(Path(root) / fn)

        for full_p in targets:
            if full_p.is_symlink():
                skipped += 1
                continue
            rel = full_p.relative_to(repo_dir).as_posix()
            ext = "." + full_p.name.rsplit(".", 1)[-1].lower() if "." in full_p.name else ""
            if ext not in ext_set:
                skipped += 1
                continue
            if include_paths is not None and rel not in include_paths:
                skipped += 1
                continue
            try:
                size = full_p.stat().st_size
                if size > max_file_bytes:
                    skipped += 1
                    continue
                if len(extracted) >= max_files:
                    truncated = True
                    break
                content = full_p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                skipped += 1
                continue
            extracted.append(
                ExtractedRepoFile(
                    path=rel,
                    content=content,
                    language=LANG_BY_EXT.get(ext, "unknown"),
                    size_bytes=size,
                )
            )

        return RepoExtractionResult(
            repo_name=parsed.repo_name,
            clone_url=parsed.clone_url,
            provider=parsed.provider,
            branch=parsed.branch,
            subpath=parsed.subpath,
            files=extracted,
            skipped_count=skipped,
            truncated=truncated,
        )


def extract_public_git_repo(
    repo_url: str,
    supported_extensions: list[str],
    branch: Optional[str] = None,
    subpath: Optional[str] = None,
    include_paths: Optional[list[str]] = None,
    max_archive_mb: int = 50,
    max_file_mb: int = 10,
    max_files: int = 300,
) -> RepoExtractionResult:
    """
    Validate and extract supported source files from a public Git repository URL.
    """
    parsed = parse_public_git_url(repo_url, branch_override=branch, subpath_override=subpath)
    host = urlparse(parsed.clone_url).hostname or ""
    _validate_public_host(host)

    include_set = {p.replace("\\", "/").lstrip("/") for p in include_paths} if include_paths else None
    max_archive_bytes = max_archive_mb * 1024 * 1024
    max_file_bytes = max_file_mb * 1024 * 1024

    if parsed.provider in {"github", "gitlab", "bitbucket"}:
        try:
            result = _extract_via_archive(
                parsed=parsed,
                supported_extensions=supported_extensions,
                max_archive_bytes=max_archive_bytes,
                max_file_bytes=max_file_bytes,
                max_files=max_files,
                include_paths=include_set,
            )
        except GitRepoError as exc:
            # If archive failed for a non-auth/non-size reason and git is installed, try shallow clone fallback
            if exc.status_code not in {403, 404, 413} and shutil.which("git"):
                logger.info("Archive download failed (%s); falling back to shallow git clone", exc)
                result = _extract_via_git_clone(
                    parsed=parsed,
                    supported_extensions=supported_extensions,
                    max_file_bytes=max_file_bytes,
                    max_files=max_files,
                    include_paths=include_set,
                )
            else:
                raise
    else:
        result = _extract_via_git_clone(
            parsed=parsed,
            supported_extensions=supported_extensions,
            max_file_bytes=max_file_bytes,
            max_files=max_files,
            include_paths=include_set,
        )

    if not result.files:
        exts = ", ".join(supported_extensions)
        location = f" in subfolder '{parsed.subpath}'" if parsed.subpath else ""
        raise GitRepoError(
            f"No supported coding files ({exts}) were found{location} in '{parsed.repo_name}'.",
            status_code=400,
        )

    return result

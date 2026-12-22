"""
main.py
FastAPI application — all routes, middleware, and startup events.

Routes:
  POST   /api/auth/register        Register a new user
  POST   /api/auth/login           Login and receive JWT
  GET    /api/me                   Current user profile

  POST   /api/detect               Upload files and start detection
  GET    /api/jobs                 List this user's jobs
  GET    /api/jobs/{job_id}        Full job detail + clone pairs
  POST   /api/jobs/{job_id}/refactor-package  Download conservative improved-code ZIP
  DELETE /api/jobs/{job_id}        Delete a job (NFR-03-02)
  GET    /api/stats                Dashboard stats

  GET    /health                   Health check (for Docker / load balancer)
"""

from __future__ import annotations
import uuid
import os
import json
import logging
import io
from pathlib import Path
from threading import Lock
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import (
    FastAPI, Depends, HTTPException, UploadFile, File,
    Form, status, BackgroundTasks, Body
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import inspect, text

from config import get_settings
from database import engine, get_db, Base
import models
import schemas
from auth import (
    hash_password, verify_password,
    create_access_token, get_current_user
)
from detector import run_detection, UploadedFile
from git_repo import extract_public_git_repo, GitRepoError
from refactor_export import create_refactor_package, build_refactor_result
from google_login import router as google_auth_router
from benchmark_reporting import load_benchmarks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger   = logging.getLogger(__name__)
settings = get_settings()
_detection_lock = Lock()

# ── App init ──────────────────────────────────────────────────────────
app = FastAPI(
    title       = settings.APP_NAME,
    version     = settings.APP_VERSION,
    description = "LLM-powered code clone detection using CodeBERT",
    docs_url    = "/docs",
    redoc_url   = "/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = settings.allowed_origins_list,
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)
app.include_router(google_auth_router)


# ── Create DB tables on startup ───────────────────────────────────────
@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)
    # Additive migration for installations created before analysis metadata.
    if "analysis_info" not in {c["name"] for c in inspect(engine).get_columns("jobs")}:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE jobs ADD COLUMN analysis_info JSON"))
    logger.info("Database tables ready")


# ── Health & Root checks ──────────────────────────────────────────────
@app.api_route("/", methods=["GET", "HEAD"], tags=["System"])
def root():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
    }


@app.api_route("/health", methods=["GET", "HEAD"], tags=["System"])
def health():
    return {"status": "ok", "version": settings.APP_VERSION}


# ═══════════════════════════════════════════════════════════════════════
# AUTH ROUTES
# ═══════════════════════════════════════════════════════════════════════

@app.post("/api/auth/register",
          response_model=schemas.TokenResponse,
          status_code=status.HTTP_201_CREATED,
          tags=["Auth"])
def register(payload: schemas.RegisterRequest, db: Session = Depends(get_db)):
    """FR-08-01: Register with email + password."""
    if db.query(models.User).filter(models.User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )
    user = models.User(
        id              = uuid.uuid4(),
        email           = payload.email,
        name            = payload.name,
        hashed_password = hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email)
    return schemas.TokenResponse(
        access_token = token,
        user_id      = user.id,
        name         = user.name,
        email        = user.email,
    )


@app.post("/api/auth/login",
          response_model=schemas.TokenResponse,
          tags=["Auth"])
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    """FR-08-01: Login and receive JWT."""
    user = db.query(models.User).filter(
        models.User.email == payload.email
    ).first()
    if not user or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    token = create_access_token(user.id, user.email)
    return schemas.TokenResponse(
        access_token = token,
        user_id      = user.id,
        name         = user.name,
        email        = user.email,
    )


@app.get("/api/me", tags=["Auth"])
def me(current_user: models.User = Depends(get_current_user)):
    return {
        "id":    str(current_user.id),
        "email": current_user.email,
        "name":  current_user.name,
    }


# ═══════════════════════════════════════════════════════════════════════
# DETECTION ROUTES
# ═══════════════════════════════════════════════════════════════════════

def _validate_file(f: UploadFile) -> None:
    """FR-01-02: Validate language and file size."""
    ext = "." + f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in settings.supported_extensions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported file type '{ext}'. "
                   f"Allowed: {settings.SUPPORTED_EXTS}"
        )


def _code_lines(code: str, start: int) -> list[schemas.CodeLine]:
    """Convert raw code string to CodeLine list for CodeViewer."""
    return [
        schemas.CodeLine(n=start + i, text=line)
        for i, line in enumerate(code.splitlines())
    ]


def _pair_to_schema(pair: models.ClonePair) -> schemas.ClonePairSchema:
    code_lines_a = _code_lines(pair.code_a, pair.lines_a_start)
    code_lines_b = _code_lines(pair.code_b, pair.lines_b_start)
    return schemas.ClonePairSchema(
        id             = pair.id,
        file_a         = pair.file_a,
        file_b         = pair.file_b,
        lines_a        = [pair.lines_a_start, pair.lines_a_end],
        lines_b        = [pair.lines_b_start, pair.lines_b_end],
        clone_lines_a  = pair.clone_lines_a,
        clone_lines_b  = pair.clone_lines_b,
        clone_type     = pair.clone_type,
        similarity     = pair.similarity,
        token_sim      = pair.token_sim,
        cross_language = pair.cross_language,
        description    = pair.description,
        code_a         = pair.code_a,
        code_b         = pair.code_b,
        code_lines_a   = code_lines_a,
        code_lines_b   = code_lines_b,
    )


@app.post("/api/detect",
          response_model=schemas.SubmitResponse,
          status_code=status.HTTP_202_ACCEPTED,
          tags=["Detection"])
async def detect(
    background_tasks: BackgroundTasks,
    files:      list[UploadFile]        = File(...),
    threshold:  float                   = Form(default=settings.DEFAULT_THRESHOLD),
    file_paths: Optional[list[str]]     = Form(default=None),
    paths_json: Optional[str]           = Form(default=None),
    db:         Session                 = Depends(get_db),
    current_user: models.User           = Depends(get_current_user),
):
    """
    FR-01-01 + FR-05-02: Upload files or folder of files and start async detection.
    Extracts supported source files, preserving directory paths.
    """
    parsed_paths: list[str] = []
    if paths_json:
        try:
            parsed_paths = json.loads(paths_json)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="paths_json must be a JSON array of paths")
    elif file_paths:
        parsed_paths = file_paths
    if not isinstance(parsed_paths, list) or any(not isinstance(p, str) for p in parsed_paths):
        raise HTTPException(status_code=422, detail="File paths must be a list of strings")
    if parsed_paths and len(parsed_paths) != len(files):
        raise HTTPException(status_code=422, detail="Provide one path for each uploaded file")

    valid_files_data: list[tuple[str, str, str]] = []
    seen_paths = set()
    for idx, f in enumerate(files):
        # Extract relative path if available
        raw_name = (parsed_paths[idx] if idx < len(parsed_paths) and parsed_paths[idx] else f.filename) or f.filename
        norm_path = raw_name.replace("\\", "/").lstrip("/")
        ext = "." + norm_path.rsplit(".", 1)[-1].lower() if "." in norm_path else ""
        if ext in settings.supported_extensions:
            if norm_path in seen_paths:
                raise HTTPException(status_code=422, detail=f"Duplicate file path: {norm_path}")
            seen_paths.add(norm_path)
            if f.size and f.size > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
                raise HTTPException(
                    status_code=413,
                    detail=f"{norm_path} exceeds {settings.MAX_FILE_SIZE_MB} MB limit"
                )
            raw = await f.read(settings.MAX_FILE_SIZE_MB * 1024 * 1024 + 1)
            if len(raw) > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
                raise HTTPException(status_code=413, detail=f"{norm_path} exceeds the file size limit")
            content = raw.decode("utf-8", errors="replace")
            lang = {"py": "python", "java": "java", "c": "c", "h": "c"}.get(ext.lstrip("."), "unknown")
            valid_files_data.append((norm_path, content, lang))

    if not valid_files_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No coding files ({', '.join(settings.supported_extensions)}) found. Please upload or select a folder containing code files."
        )

    # ── Create Job record ─────────────────────────────────────────────
    job = models.Job(
        id        = uuid.uuid4(),
        user_id   = current_user.id,
        status    = models.JobStatus.QUEUED,
        threshold = max(0.3, min(0.99, threshold)),
    )
    db.add(job)

    # ── Store source files ────────────────────────────────────────────
    uploaded: list[UploadedFile] = []
    for norm_path, content, lang in valid_files_data:
        db.add(models.SourceFile(
            id       = uuid.uuid4(),
            job_id   = job.id,
            filename = norm_path,
            language = lang,
            content  = content,
            size_kb  = round(len(content.encode()) / 1024, 2),
        ))
        uploaded.append(UploadedFile(filename=norm_path, content=content))

    db.commit()

    background_tasks.add_task(_run_job_inline, str(job.id), uploaded, job.threshold)

    return schemas.SubmitResponse(
        job_id  = job.id,
        status  = "queued",
        message = f"Extracted and queued {len(uploaded)} coding file(s). Poll /api/jobs/{job.id} for results.",
    )


@app.post("/api/detect/folder",
          response_model=schemas.SubmitResponse,
          status_code=status.HTTP_202_ACCEPTED,
          tags=["Detection"])
def detect_folder(
    background_tasks: BackgroundTasks,
    payload: schemas.FolderDetectRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Extract coding files from a local directory path and run clone detection.
    """
    target_dir = Path(payload.folder_path.strip().strip('"').strip("'"))
    if not target_dir.exists() or not target_dir.is_dir():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Folder not found or is not a directory: '{payload.folder_path}'"
        )

    extracted: list[tuple[str, str, str]] = []

    def scan_error(exc):
        raise HTTPException(status_code=400, detail=f"Could not scan folder: {exc}")

    for root, dirs, filenames in os.walk(target_dir, onerror=scan_error):
        dirs.sort()
        for fn in sorted(filenames):
            ext = "." + fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if ext in settings.supported_extensions:
                full_p = Path(root) / fn
                try:
                    rel_p = str(full_p.relative_to(target_dir)).replace("\\", "/")
                    if full_p.stat().st_size > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
                        raise HTTPException(status_code=413, detail=f"{rel_p} exceeds the file size limit")
                    content = full_p.read_text(encoding="utf-8", errors="replace")
                    lang = {"py": "python", "java": "java", "c": "c", "h": "c"}.get(ext.lstrip("."), "unknown")
                    extracted.append((rel_p, content, lang))
                except OSError as exc:
                    raise HTTPException(status_code=400, detail=f"Could not read {full_p}: {exc}")

    if not extracted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No coding files ({', '.join(settings.supported_extensions)}) found in '{payload.folder_path}'."
        )

    job = models.Job(
        id        = uuid.uuid4(),
        user_id   = current_user.id,
        status    = models.JobStatus.QUEUED,
        threshold = max(0.3, min(0.99, payload.threshold)),
    )
    db.add(job)

    uploaded: list[UploadedFile] = []
    for rel_p, content, lang in extracted:
        db.add(models.SourceFile(
            id       = uuid.uuid4(),
            job_id   = job.id,
            filename = rel_p,
            language = lang,
            content  = content,
            size_kb  = round(len(content.encode()) / 1024, 2),
        ))
        uploaded.append(UploadedFile(filename=rel_p, content=content))

    db.commit()
    background_tasks.add_task(_run_job_inline, str(job.id), uploaded, job.threshold)

    return schemas.SubmitResponse(
        job_id  = job.id,
        status  = "queued",
        message = f"Extracted {len(extracted)} coding file(s) from folder. Poll /api/jobs/{job.id} for results.",
    )


@app.post("/api/git/extract",
          response_model=schemas.GitExtractResponse,
          tags=["Detection"])
def extract_git_repo_files(
    payload: schemas.GitRepoRequest,
    current_user: models.User = Depends(get_current_user),
):
    """Extract and list supported coding files from a public Git repository URL."""
    try:
        result = extract_public_git_repo(
            repo_url=payload.repo_url,
            supported_extensions=settings.supported_extensions,
            branch=payload.branch,
            subpath=payload.subpath,
            max_archive_mb=settings.MAX_REPO_ARCHIVE_MB,
            max_file_mb=settings.MAX_FILE_SIZE_MB,
            max_files=settings.MAX_REPO_FILES,
        )
    except GitRepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    file_items: list[schemas.GitExtractedFileItem] = []
    for f in result.files:
        parts = f.path.split("/")
        name = parts[-1]
        directory = "/".join(parts[:-1]) + "/" if len(parts) > 1 else ""
        ext = name.rsplit(".", 1)[-1].upper() if "." in name else ""
        file_items.append(
            schemas.GitExtractedFileItem(
                path=f.path,
                name=name,
                dir=directory,
                ext=ext,
                language=f.language,
                size_bytes=f.size_bytes,
            )
        )

    return schemas.GitExtractResponse(
        repo_name=result.repo_name,
        provider=result.provider,
        branch=result.branch,
        subpath=result.subpath,
        file_count=len(file_items),
        skipped_count=result.skipped_count,
        truncated=result.truncated,
        files=file_items,
    )


@app.post("/api/detect/git",
          response_model=schemas.SubmitResponse,
          status_code=status.HTTP_202_ACCEPTED,
          tags=["Detection"])
def detect_git_repo(
    background_tasks: BackgroundTasks,
    payload: schemas.GitDetectRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Extract supported coding files from a public Git repository URL and start detection."""
    try:
        result = extract_public_git_repo(
            repo_url=payload.repo_url,
            supported_extensions=settings.supported_extensions,
            branch=payload.branch,
            subpath=payload.subpath,
            include_paths=payload.include_paths,
            max_archive_mb=settings.MAX_REPO_ARCHIVE_MB,
            max_file_mb=settings.MAX_FILE_SIZE_MB,
            max_files=settings.MAX_REPO_FILES,
        )
    except GitRepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    job = models.Job(
        id        = uuid.uuid4(),
        user_id   = current_user.id,
        status    = models.JobStatus.QUEUED,
        threshold = max(0.3, min(0.99, payload.threshold)),
    )
    db.add(job)

    uploaded: list[UploadedFile] = []
    for f in result.files:
        db.add(models.SourceFile(
            id       = uuid.uuid4(),
            job_id   = job.id,
            filename = f.path,
            language = f.language,
            content  = f.content,
            size_kb  = round(f.size_bytes / 1024, 2),
        ))
        uploaded.append(UploadedFile(filename=f.path, content=f.content))

    db.commit()
    background_tasks.add_task(_run_job_inline, str(job.id), uploaded, job.threshold)

    return schemas.SubmitResponse(
        job_id  = job.id,
        status  = "queued",
        message = f"Extracted {len(uploaded)} coding file(s) from {result.repo_name}. Poll /api/jobs/{job.id} for results.",
    )


def _run_job_inline(job_id: str, uploaded: list[UploadedFile], threshold: float):
    """Run one memory-intensive analysis at a time in this web process."""
    logger.info("Job %s waiting for the analysis worker", job_id)
    with _detection_lock:
        _run_job(job_id, uploaded, threshold)


def _run_job(job_id: str, uploaded: list[UploadedFile], threshold: float):
    """
    Inline background runner (no Celery). Mirrors the Celery task logic.
    Swap for tasks.run_detection_job.delay(job_id) in production.
    """
    job_id = uuid.UUID(str(job_id))
    db = SessionLocal()  # new session for background thread
    try:
        _update_job_status(db, job_id, models.JobStatus.RUNNING)
        def report_progress(progress):
            db.query(models.Job).filter(models.Job.id == job_id).update({
                "analysis_info": {"progress": progress},
                "total_fragments": progress["total_fragments"],
            })
            db.commit()

        result = run_detection(uploaded, threshold=threshold, on_progress=report_progress)

        for pair in result.clone_pairs:
            db.add(models.ClonePair(
                id             = uuid.uuid4(),
                job_id         = job_id,
                file_a         = pair.file_a,
                file_b         = pair.file_b,
                lines_a_start  = pair.lines_a[0],
                lines_a_end    = pair.lines_a[1],
                lines_b_start  = pair.lines_b[0],
                lines_b_end    = pair.lines_b[1],
                clone_lines_a  = pair.clone_lines_a,
                clone_lines_b  = pair.clone_lines_b,
                clone_type     = pair.clone_type,
                similarity     = pair.similarity,
                token_sim      = pair.token_sim,
                cross_language = pair.cross_language,
                description    = pair.description,
                code_a         = pair.code_a,
                code_b         = pair.code_b,
            ))

        counts = {t: 0 for t in ["Type-1","Type-2","Type-3","Type-4"]}
        for p in result.clone_pairs:
            counts[p.clone_type] = counts.get(p.clone_type, 0) + 1

        db.query(models.Job).filter(models.Job.id == job_id).update({
            "status":          models.JobStatus.DONE,
            "completed_at":    datetime.now(timezone.utc),
            "total_fragments": result.total_fragments,
            "total_pairs":     len(result.clone_pairs),
            "type1_count":     counts["Type-1"],
            "type2_count":     counts["Type-2"],
            "type3_count":     counts["Type-3"],
            "type4_count":     counts["Type-4"],
            "runtime_seconds": result.runtime_seconds,
            "analysis_info":   result.analysis_info,
        })
        db.commit()

    except Exception as exc:
        logger.exception(f"Inline job {job_id} failed: {exc}")
        db.rollback()
        db.query(models.Job).filter(models.Job.id == job_id).update({
            "status":       models.JobStatus.FAILED,
            "completed_at": datetime.now(timezone.utc),
            "error":        str(exc)[:2000],
        })
        db.commit()
    finally:
        db.close()
        import gc
        gc.collect()


def _update_job_status(db: Session, job_id: str, status: models.JobStatus):
    db.query(models.Job).filter(models.Job.id == job_id).update(
        {"status": status}
    )
    db.commit()


# Import SessionLocal here to avoid circular import at module level
from database import SessionLocal


# ═══════════════════════════════════════════════════════════════════════
# JOB QUERY ROUTES
# ═══════════════════════════════════════════════════════════════════════

@app.get("/api/jobs",
         response_model=list[schemas.JobListItem],
         tags=["Jobs"])
def list_jobs(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """FR-08-02: List all analysis jobs for the current user."""
    jobs = (
        db.query(models.Job)
        .filter(models.Job.user_id == current_user.id)
        .order_by(models.Job.created_at.desc())
        .all()
    )
    result = []
    for job in jobs:
        result.append(schemas.JobListItem(
            id              = job.id,
            status          = job.status.value,
            created_at      = job.created_at,
            completed_at    = job.completed_at,
            total_fragments = job.total_fragments or 0,
            total_pairs     = job.total_pairs or 0,
            type1_count     = job.type1_count or 0,
            type2_count     = job.type2_count or 0,
            type3_count     = job.type3_count or 0,
            type4_count     = job.type4_count or 0,
            runtime_seconds = job.runtime_seconds,
            files           = [f.filename for f in job.files],
        ))
    return result


@app.get("/api/jobs/{job_id}",
         response_model=schemas.JobDetail,
         tags=["Jobs"])
def get_job(
    job_id: uuid.UUID,
    db:     Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """FR-09: Get full job results including all clone pairs."""
    job = (
        db.query(models.Job)
        .filter(
            models.Job.id      == job_id,
            models.Job.user_id == current_user.id,   # FR-08-03: isolation
        )
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return schemas.JobDetail(
        id              = job.id,
        status          = job.status.value,
        created_at      = job.created_at,
        completed_at    = job.completed_at,
        total_fragments = job.total_fragments,
        total_pairs     = job.total_pairs,
        type1_count     = job.type1_count,
        type2_count     = job.type2_count,
        type3_count     = job.type3_count,
        type4_count     = job.type4_count,
        runtime_seconds = job.runtime_seconds,
        threshold       = job.threshold,
        error           = job.error,
        files           = [f.filename for f in job.files],
        analysis_info   = job.analysis_info,
        clone_pairs     = [_pair_to_schema(p) for p in job.clone_pairs],
    )


@app.get("/api/jobs/{job_id}/source", response_model=schemas.SourceFileDetail, tags=["Jobs"])
def get_source_file(
    job_id: uuid.UUID,
    path: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return the saved upload, scoped to its job and owner (never read disk paths)."""
    source = (db.query(models.SourceFile).join(models.Job)
              .filter(models.Job.id == job_id, models.Job.user_id == current_user.id,
                      models.SourceFile.filename == path).first())
    if source is None:
        raise HTTPException(status_code=404, detail="Source file not found")
    return schemas.SourceFileDetail(filename=source.filename, language=source.language,
                                    content=source.content)


def _owned_completed_job(job_id: uuid.UUID, db: Session, current_user: models.User) -> models.Job:
    job = (db.query(models.Job)
           .filter(models.Job.id == job_id, models.Job.user_id == current_user.id)
           .first())
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != models.JobStatus.DONE:
        raise HTTPException(status_code=409, detail="The analysis must finish before refactoring code")
    return job


def _validated_type4_approvals(job: models.Job, payload: schemas.RefactorRequest | None) -> list[str]:
    requested = payload.approved_type4_ids if payload else []
    known = {str(pair.id) for pair in job.clone_pairs if pair.clone_type == "Type-4"}
    unknown = set(requested) - known
    if unknown:
        raise HTTPException(status_code=422, detail="One or more approved Type-4 candidates do not belong to this analysis")
    return requested


@app.post("/api/jobs/{job_id}/refactor-preview", tags=["Refactoring"])
def preview_refactor(
    job_id: uuid.UUID,
    payload: schemas.RefactorRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return changed source previews; never persist or execute generated code."""
    job = _owned_completed_job(job_id, db, current_user)
    approvals = _validated_type4_approvals(job, payload)
    rewritten, report = build_refactor_result(job.files, job.clone_pairs, approvals)
    original = {source.filename: source.content for source in job.files}
    return {
        "files": [
            {"filename": filename, "content": content}
            for filename, content in rewritten.items() if original.get(filename) != content
        ],
        "report": report,
    }


@app.post("/api/jobs/{job_id}/refactor-package", tags=["Refactoring"])
def download_refactor_package(
    job_id: uuid.UUID,
    payload: schemas.RefactorRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return a conservative improved-code ZIP scoped to the owning user.

    This endpoint does not execute source code and never changes stored uploads.
    The archive itself explains every automatic change and every skipped pair.
    """
    job = _owned_completed_job(job_id, db, current_user)
    approvals = _validated_type4_approvals(job, payload)
    package, report = create_refactor_package(job.files, job.clone_pairs, approvals)
    filename = f"clonescope-improved-{str(job.id)[:8]}.zip"
    return StreamingResponse(
        io.BytesIO(package),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-CloneScope-Automatic-Changes": str(report["automatic_change_count"]),
            "Cache-Control": "no-store",
        },
    )


@app.delete("/api/jobs/{job_id}",
            status_code=status.HTTP_204_NO_CONTENT,
            tags=["Jobs"])
def delete_job(
    job_id: uuid.UUID,
    db:     Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """NFR-03-02: Delete job, source files, and all generated data."""
    job = db.query(models.Job).filter(
        models.Job.id      == job_id,
        models.Job.user_id == current_user.id,
    ).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.delete(job)
    db.commit()


# ═══════════════════════════════════════════════════════════════════════
# STATS ROUTE
# ═══════════════════════════════════════════════════════════════════════

@app.get("/api/benchmarks", tags=["Benchmarks"])
def benchmark_results(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Measured offline and live evaluation results plus real-time workspace telemetry."""
    return load_benchmarks(db=db, user_id=current_user.id)


@app.post("/api/benchmarks/run", tags=["Benchmarks"])
def run_live_benchmark(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Run a live labelled Python evaluation against the active detector and record it."""
    import time as _time
    from evaluate_python_controlled import VALIDATION, TEST, run_split
    from graphcodebert.engine import get_engine

    started = _time.perf_counter()
    engine = get_engine()
    try:
        valid_metrics = run_split(VALIDATION, engine)
        test_metrics = run_split(TEST, engine)
    finally:
        if hasattr(engine, "close"):
            engine.close()
    elapsed = round(_time.perf_counter() - started, 3)

    valid_metrics["split"] = "validation"
    test_metrics["split"] = "test"
    mode_label = (
        "trained_classifier_live"
        if getattr(engine, "is_fine_tuned", False)
        else "base_embedding_live"
        if getattr(engine, "supports_semantics", False)
        else "structural_live"
    )

    record = models.EvaluationRun(
        id=uuid.uuid4(),
        user_id=current_user.id,
        name=f"live-python-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
        encoder="microsoft/graphcodebert-base" if getattr(engine, "supports_semantics", False) else "structural-only",
        training_mode=mode_label,
        language_pairs=["python:python"],
        eligible_for_serving=bool(getattr(engine, "is_fine_tuned", False)),
        scope="Live evaluation executed against the active production detector on labelled held-out Python pairs.",
        experiment_seconds=elapsed,
        evaluations=[valid_metrics, test_metrics],
    )
    db.add(record)
    db.commit()
    return load_benchmarks(db=db, user_id=current_user.id)

@app.get("/api/stats",
         response_model=schemas.DashboardStats,
         tags=["Stats"])
def dashboard_stats(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """FR-07-01: Aggregated stats for the dashboard."""
    jobs = (
        db.query(models.Job)
        .filter(
            models.Job.user_id == current_user.id,
            models.Job.status  == models.JobStatus.DONE,
        )
        .all()
    )

    total_jobs      = len(jobs)
    total_pairs     = sum(j.total_pairs     for j in jobs)
    total_fragments = sum(j.total_fragments for j in jobs)

    distribution = {
        "Type-1": sum(j.type1_count for j in jobs),
        "Type-2": sum(j.type2_count for j in jobs),
        "Type-3": sum(j.type3_count for j in jobs),
        "Type-4": sum(j.type4_count for j in jobs),
    }
    # A stable UTC seven-day series gives the chart real zeroes for quiet days
    # rather than fabricated activity. Count completed jobs at completion time.
    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    activity = {day: 0 for day in days}
    for job in jobs:
        timestamp = job.completed_at or job.created_at
        if timestamp is None:
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        day = timestamp.astimezone(timezone.utc).date()
        if day in activity:
            activity[day] += 1
    weekly_activity = [
        {"date": day.isoformat(), "day": day.strftime("%a"), "analyses": activity[day]}
        for day in days
    ]

    return schemas.DashboardStats(
        total_jobs        = total_jobs,
        total_pairs       = total_pairs,
        total_fragments   = total_fragments,
        avg_f1            = None,   # computed offline in evaluation module
        type_distribution = distribution,
        weekly_activity   = weekly_activity,
    )

"""Build static output; crawl and upload images only when explicitly requested."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from jinja2 import (
    Environment,
    FileSystemLoader,
    StrictUndefined,
    select_autoescape,
)

from config import Config
from models import TAIPEI_TZ
from services.atomic_io import atomic_write_text
from services.bangumi_story_reviews import public_bangumi_story_reviews
from services.broadcast_source_reviews import public_broadcast_sources
from services.data_repository import DataQualityPolicy, DataRepository
from services.diagnostics import RedactingFormatter, operation, run_command
from services.errors import ConfigurationError
from services.settings import CrawlerSettings, ProjectPaths
from services.story_source_reviews import public_story_sources
from services.wikipedia_story_reviews import public_wikipedia_stories

logger = logging.getLogger(__name__)
START_YEAR_ON_EMPTY = 2018
SEASONS = ("冬", "春", "夏", "秋")
DIRECTORY_SWAP_ATTEMPTS = 5
DIRECTORY_SWAP_INITIAL_DELAY_SECONDS = 0.1


@dataclass(frozen=True)
class CrawlSummary:
    processed_quarters: int
    changed_quarters: int
    total_records: int
    parse_failures: int
    partial_failures: int = 0
    metadata_failures: int = 0
    metadata_deferred: int = 0
    metadata_retained: int = 0


def configure_runtime() -> None:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigurationError(
            "LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL"
        )
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    for handler in logging.getLogger().handlers:
        handler.setFormatter(
            RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )


def get_current_season(month: int) -> str:
    if 1 <= month <= 3:
        return "冬"
    if 4 <= month <= 6:
        return "春"
    if 7 <= month <= 9:
        return "夏"
    return "秋"


def is_future_quarter(year: int, season: str, now: datetime) -> bool:
    return year > now.year or (
        year == now.year and now.month < Config.SEASON_TO_MONTH[season]
    )


def target_quarters(now: datetime, *, full_crawl: bool) -> list[tuple[str, str]]:
    current_index = (now.month - 1) // 3
    absolute_current = now.year * 4 + current_index
    start = START_YEAR_ON_EMPTY * 4 if full_crawl else absolute_current - 4
    end = absolute_current + 1
    return [
        (str(quarter // 4), SEASONS[quarter % 4]) for quarter in range(start, end + 1)
    ]


def _rename_directory_with_retry(source: Path, destination: Path) -> Path:
    """Retry transient Windows access-denied errors with bounded backoff."""

    for attempt in range(DIRECTORY_SWAP_ATTEMPTS):
        try:
            return source.rename(destination)
        except PermissionError as exc:
            if attempt == DIRECTORY_SWAP_ATTEMPTS - 1:
                exc.add_note(
                    f"Directory rename failed after {DIRECTORY_SWAP_ATTEMPTS} attempts: {source} -> {destination}"
                )
                raise
            delay = DIRECTORY_SWAP_INITIAL_DELAY_SECONDS * (2**attempt)
            logger.warning(
                "Directory swap was temporarily denied; retrying in %.1f seconds "
                "(%s/%s)",
                delay,
                attempt + 1,
                DIRECTORY_SWAP_ATTEMPTS,
            )
            time.sleep(delay)
    raise AssertionError("unreachable directory rename retry state")


def _safe_replace_directory(source: Path, destination: Path, output_dir: Path) -> None:
    resolved_destination = destination.resolve()
    resolved_output = output_dir.resolve()
    if (
        resolved_destination == resolved_output
        or not resolved_destination.is_relative_to(resolved_output)
    ):
        raise RuntimeError(
            f"Refusing to replace directory outside output root: {destination}"
        )
    backup = destination.with_name(f".{destination.name}.backup-{uuid.uuid4().hex}")
    if not backup.resolve().is_relative_to(resolved_output):
        raise RuntimeError(f"Unsafe static backup path: {backup}")

    had_destination = destination.exists()
    if had_destination:
        _rename_directory_with_retry(destination, backup)
    try:
        _rename_directory_with_retry(source, destination)
    except Exception as primary_error:
        if had_destination and backup.exists() and not destination.exists():
            try:
                _rename_directory_with_retry(backup, destination)
            except OSError as rollback_error:
                primary_error.add_note(
                    f"Rollback also failed; retain backup for recovery: {backup}; {rollback_error}"
                )
                logger.error(
                    "Static rollback failed; original output remains in backup: %s",
                    backup,
                )
        raise
    else:
        if backup.exists():
            shutil.rmtree(backup)


def _create_static_staging_root(output_dir: Path) -> Path:
    if os.name != "nt":
        return Path(tempfile.mkdtemp(prefix=".static-build-", dir=output_dir))

    # Recent Python versions give Windows mkdtemp directories owner-only ACLs.
    # Rename preserves those ACLs and can block builds under another account.
    # Public static assets should inherit the output root's existing permissions.
    for _ in range(10):
        staging = output_dir / f".static-build-{uuid.uuid4().hex}"
        try:
            staging.mkdir(mode=0o777)
        except FileExistsError:
            continue
        return staging
    raise FileExistsError("Unable to reserve a unique static staging directory")


def sync_static_assets(paths: ProjectPaths) -> None:
    if not paths.static_source_dir.is_dir():
        raise FileNotFoundError(
            f"Static source directory does not exist: {paths.static_source_dir}"
        )
    paths.output_dir.mkdir(parents=True, exist_ok=True)
    temporary_root = _create_static_staging_root(paths.output_dir)
    primary_error: BaseException | None = None
    try:
        temporary_static = temporary_root / "static"
        shutil.copytree(paths.static_source_dir, temporary_static)
        _safe_replace_directory(
            temporary_static,
            paths.static_output_dir,
            paths.output_dir,
        )
    except BaseException as exc:
        primary_error = exc
        raise
    finally:
        try:
            if temporary_root.exists():
                shutil.rmtree(temporary_root)
        except OSError as cleanup_error:
            if primary_error is None:
                raise
            primary_error.add_note(
                f"Temporary build cleanup also failed: {temporary_root}; {cleanup_error}"
            )
            logger.warning("Temporary build cleanup also failed: %s", temporary_root)

    if paths.cloudflare_headers_file.exists():
        atomic_write_text(
            paths.output_dir / "_headers",
            paths.cloudflare_headers_file.read_text(encoding="utf-8"),
        )


def compute_build_version(paths: ProjectPaths) -> str:
    from services.frontend_bundle import verify_frontend_bundle

    verify_frontend_bundle(paths.root)
    explicit = os.getenv("BUILD_VERSION", "").strip()
    if explicit:
        return explicit
    digest = hashlib.sha256()
    source_files = sorted(paths.static_source_dir.rglob("*")) + sorted(
        paths.templates_dir.rglob("*.html")
    )
    for path in source_files:
        if path.is_file():
            digest.update(path.relative_to(paths.root).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
    digest.update(json.dumps(public_story_sources(), sort_keys=True).encode())
    digest.update(json.dumps(public_bangumi_story_reviews(), sort_keys=True).encode())
    digest.update(json.dumps(public_wikipedia_stories(), sort_keys=True).encode())
    digest.update(json.dumps(public_broadcast_sources(), sort_keys=True).encode())
    return digest.hexdigest()[:12]


def render_index(
    paths: ProjectPaths,
    repository: DataRepository,
    now: datetime,
) -> Path:
    available_data = repository.discover_available_data()
    if not available_data:
        raise RuntimeError("No valid quarterly data is available for the site build")

    sorted_years = sorted(available_data, key=int, reverse=True)
    default_year = str(now.year)
    default_season = get_current_season(now.month)
    if default_year not in available_data:
        default_year = sorted_years[0]
    if default_season not in available_data[default_year]:
        default_season = available_data[default_year][0]

    environment = Environment(
        loader=FileSystemLoader(paths.templates_dir),
        autoescape=select_autoescape(("html", "xml")),
        undefined=StrictUndefined,
    )
    template = environment.get_template("index.html")
    inventory = repository.data_inventory()
    content = template.render(
        selected_year=default_year,
        selected_season=default_season,
        years=sorted_years,
        available_data=available_data,
        available_data_json=json.dumps(available_data, ensure_ascii=False),
        build_version=compute_build_version(paths),
        data_version=inventory["data_version"],
        quarter_versions_json=json.dumps(inventory["quarter_versions"]),
        reviewed_broadcast_sources_json=json.dumps(
            public_broadcast_sources(), ensure_ascii=False
        ),
        official_story_sources_json=json.dumps(
            public_story_sources(), ensure_ascii=False
        ),
        bangumi_story_excerpts_json=json.dumps(
            public_bangumi_story_reviews(), ensure_ascii=False
        ),
        wikipedia_stories_json=json.dumps(
            public_wikipedia_stories(), ensure_ascii=False
        ),
    )
    output_path = paths.output_dir / "index.html"
    atomic_write_text(output_path, content)
    return output_path


def crawl_quarters(
    paths: ProjectPaths,
    repository: DataRepository,
    now: datetime,
) -> CrawlSummary:
    from services.update_pipeline import run_update_pipeline

    return CrawlSummary(
        **run_update_pipeline(
            paths,
            repository,
            now,
            target_quarters(now, full_crawl=not any(paths.data_dir.glob("*.json"))),
            future=is_future_quarter,
        )
    )


def write_crawl_summary_outputs(summary: CrawlSummary) -> None:
    output_path = os.getenv("GITHUB_OUTPUT", "").strip()
    if not output_path:
        return
    values = {
        "processed_quarters": summary.processed_quarters,
        "changed_quarters": summary.changed_quarters,
        "record_count": summary.total_records,
        "parse_failures": summary.parse_failures,
        "partial_failures": summary.partial_failures,
        "metadata_failures": summary.metadata_failures,
        "metadata_deferred": summary.metadata_deferred,
        "metadata_retained": summary.metadata_retained,
    }
    with Path(output_path).open("a", encoding="utf-8", newline="\n") as output:
        for name, value in values.items():
            output.write(f"{name}={value}\n")


def generate_static_files(*, crawl: bool = False) -> None:
    with operation("configuration"):
        load_dotenv()
        configure_runtime()
        if not isinstance(crawl, bool):
            raise ConfigurationError("crawl must be a boolean")
        build_only = os.getenv("BUILD_ONLY", "false").strip().lower()
        if build_only not in {"true", "false"}:
            raise ConfigurationError("BUILD_ONLY must be true or false")
        if crawl and build_only == "true":
            raise ConfigurationError("BUILD_ONLY=true prohibits --crawl")
        paths = ProjectPaths.from_environment()
        from services.frontend_bundle import verify_frontend_bundle

        verify_frontend_bundle(paths.root)
        settings = CrawlerSettings.from_environment() if crawl else None
    policy = (
        DataQualityPolicy(
            minimum_count_ratio=settings.minimum_count_ratio,
            maximum_parse_failure_ratio=settings.maximum_parse_failure_ratio,
            maximum_fallback_id_ratio=settings.maximum_fallback_id_ratio,
        )
        if settings
        else DataQualityPolicy()
    )
    repository = DataRepository(paths.data_dir, policy)
    with operation("data-write", path=paths.data_dir):
        paths.data_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TAIPEI_TZ)
    crawl_summary: CrawlSummary | None = None

    if crawl:
        crawl_summary = crawl_quarters(paths, repository, now)
    else:
        logger.info("Validating existing data and building static output")

    with operation("data-validation", path=paths.data_dir):
        repository = repository.validated_snapshot()
        validated_paths = repository.validate_all()
    logger.info("Validated %s quarterly JSON files", len(validated_paths))
    from services.search_index import write_search_index

    write_search_index(paths, repository)
    with operation("static-assets", path=paths.static_output_dir):
        sync_static_assets(paths)
    with operation("render", path=paths.output_dir / "index.html"):
        output_path = render_index(paths, repository, now)
    from services.release_manifest import write_release

    write_release(
        paths, os.environ, compute_build_version(paths), data_snapshot=repository
    )
    logger.info("Static site generated: %s", output_path)
    if crawl_summary is not None:
        with operation("summary"):
            write_crawl_summary_outputs(crawl_summary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the static site from existing data by default.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--crawl",
        action="store_true",
        help="Fetch quarterly data and upload images before building the site.",
    )
    arguments = parser.parse_args(argv)
    return run_command(lambda: generate_static_files(crawl=arguments.crawl), "build")


if __name__ == "__main__":
    raise SystemExit(main())

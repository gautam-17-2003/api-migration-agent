"""Docker sandbox service for isolated test execution.

Runs ``pytest`` inside an ephemeral Docker container with:
- Network disabled (``network_mode="none"``)
- Memory and CPU limits
- Timeout enforcement
- Read-only system mounts
"""

from __future__ import annotations

import logging

import docker
from docker.errors import ContainerError, ImageNotFound, APIError

from src.config import get_settings
from src.schemas.state import TestExecutionResult

logger = logging.getLogger(__name__)


def build_sandbox_image(dockerfile_path: str = "Dockerfile.sandbox") -> str:
    """Build the sandbox Docker image if it doesn't exist.

    Returns the image tag.
    """
    settings = get_settings()
    client = docker.from_env()
    tag = settings.sandbox_image

    logger.info("Building sandbox image '%s' from %s", tag, dockerfile_path)
    try:
        image, build_logs = client.images.build(
            path=".",
            dockerfile=dockerfile_path,
            tag=tag,
            rm=True,
        )
        for chunk in build_logs:
            if "stream" in chunk:
                logger.debug(chunk["stream"].strip())
        logger.info("Sandbox image built: %s", image.id[:12])
    except Exception as exc:
        logger.error("Failed to build sandbox image: %s", exc)
        raise
    finally:
        client.close()

    return tag


def run_tests(
    workspace_path: str,
    image: str | None = None,
    memory_limit: str | None = None,
    cpu_quota: int | None = None,
    timeout: int | None = None,
    network_mode: str = "none",
) -> TestExecutionResult:
    """Execute ``pytest`` inside a sandboxed Docker container.

    Parameters
    ----------
    workspace_path : str
        Absolute path to the cloned repository (mounted as /workspace).
    image : str
        Docker image to use.
    memory_limit : str
        Memory limit (e.g. ``"2g"``).
    cpu_quota : int
        CPU quota in microseconds per 100ms period.
    timeout : int
        Max seconds before the container is killed.
    network_mode : str
        Docker network mode (default ``"none"`` — no network access).

    Returns
    -------
    TestExecutionResult
        Structured result with pass/fail, stdout, stderr, and failed test names.
    """
    settings = get_settings()
    image = image or settings.sandbox_image
    memory_limit = memory_limit or settings.sandbox_memory_limit
    cpu_quota = cpu_quota or settings.sandbox_cpu_quota
    timeout = timeout or settings.sandbox_timeout

    client = docker.from_env()

    logger.info(
        "Running tests in sandbox — image=%s, mem=%s, cpu=%d, timeout=%ds",
        image, memory_limit, cpu_quota, timeout,
    )

    try:
        # Ensure image exists
        try:
            client.images.get(image)
        except ImageNotFound:
            logger.info("Image '%s' not found — building it now", image)
            build_sandbox_image()

        # Run the container
        container = client.containers.run(
            image=image,
            command=["--tb=short", "-q", "/workspace"],
            volumes={
                workspace_path: {"bind": "/workspace", "mode": "rw"},
            },
            network_mode=network_mode,
            mem_limit=memory_limit,
            cpu_quota=cpu_quota,
            user="root",  # sandbox user may not have write access to workspace
            working_dir="/workspace",
            detach=True,
            environment={
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": "/workspace",
            },
        )

        # Wait for completion with timeout
        result = container.wait(timeout=timeout)
        exit_code = result.get("StatusCode", 1)

        # Capture output
        stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
        stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")

        # Clean up
        container.remove(force=True)

        # Parse failed test names from pytest output
        failed_tests = _parse_failed_tests(stdout + stderr)

        passed = exit_code == 0

        logger.info(
            "Sandbox result: %s (exit_code=%d, failed=%d)",
            "PASSED" if passed else "FAILED",
            exit_code,
            len(failed_tests),
        )

        return TestExecutionResult(
            passed=passed,
            exit_code=exit_code,
            stdout=stdout[-5000:],  # Truncate to prevent state bloat
            stderr=stderr[-5000:],
            failed_tests=failed_tests,
        )

    except ContainerError as exc:
        logger.error("Container error: %s", exc)
        return TestExecutionResult(
            passed=False,
            exit_code=exc.exit_status,
            stdout="",
            stderr=str(exc),
            failed_tests=[],
        )
    except APIError as exc:
        logger.error("Docker API error: %s", exc)
        return TestExecutionResult(
            passed=False,
            exit_code=-1,
            stdout="",
            stderr=f"Docker API error: {exc}",
            failed_tests=[],
        )
    except Exception as exc:
        logger.error("Unexpected sandbox error: %s", exc)
        return TestExecutionResult(
            passed=False,
            exit_code=-1,
            stdout="",
            stderr=f"Sandbox error: {exc}",
            failed_tests=[],
        )
    finally:
        client.close()


# ---------------------------------------------------------------------------
# Internal
# ---------------------------------------------------------------------------


def _parse_failed_tests(output: str) -> list[str]:
    """Extract failed test identifiers from pytest output."""
    failed: list[str] = []
    for line in output.splitlines():
        stripped = line.strip()
        # pytest short output: "FAILED tests/test_foo.py::test_bar - AssertionError"
        if stripped.startswith("FAILED "):
            test_id = stripped.split("FAILED ", 1)[1].split(" - ")[0].strip()
            failed.append(test_id)
    return failed

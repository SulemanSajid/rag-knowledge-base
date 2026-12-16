"""Helpers for structured pipeline logging."""

from collections.abc import Callable
from functools import wraps
import logging
from time import perf_counter
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")
logger = logging.getLogger("rag.pipeline")


def log_stage_latency(function: Callable[P, R]) -> Callable[P, R]:
    """Log the duration of a pipeline stage on success or failure."""

    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        started_at = perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            logger.info(
                "Pipeline stage completed",
                extra={
                    "stage": function.__name__,
                    "latency_ms": round((perf_counter() - started_at) * 1000, 3),
                },
            )

    return wrapped

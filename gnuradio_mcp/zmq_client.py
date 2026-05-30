"""Async-safe ZMQ SUB wrapper for receiving IQ samples from GNU Radio."""

from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import zmq

from .config import Settings
from .exceptions import GRHardwareError, GRTimeoutError

logger = logging.getLogger(__name__)

_zmq_ctx: zmq.Context | None = None
_zmq_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="zmq_recv")


def get_context() -> zmq.Context:
    global _zmq_ctx
    with _zmq_lock:
        if _zmq_ctx is None or _zmq_ctx.closed:
            _zmq_ctx = zmq.Context()
        return _zmq_ctx


def shutdown_executor() -> None:
    _executor.shutdown(wait=False)


def _recv_blocking(n: int, settings: Settings) -> np.ndarray:
    ctx = get_context()
    sock = ctx.socket(zmq.SUB)
    try:
        sock.setsockopt(zmq.RCVTIMEO, settings.gr_zmq_timeout_ms)
        sock.setsockopt(zmq.SUBSCRIBE, b"")
        sock.setsockopt(zmq.LINGER, 0)
        endpoint = f"tcp://{settings.gr_host}:{settings.gr_zmq_port}"
        sock.connect(endpoint)

        needed_bytes = n * 8
        chunks: list[bytes] = []
        total = 0

        while total < needed_bytes:
            try:
                raw = sock.recv()
            except zmq.error.Again as exc:
                raise GRTimeoutError(
                    message=(
                        f"ZMQ receive timed out after {settings.gr_zmq_timeout_ms}ms — "
                        f"no IQ data from tcp://{settings.gr_host}:{settings.gr_zmq_port}"
                    ),
                    suggestion=(
                        "Ensure the GNU Radio flowgraph is running with a ZMQ PUB Sink "
                        f"on port {settings.gr_zmq_port}. Call gnuradio_flowgraph_start first."
                    ),
                ) from exc

            if len(raw) % 8 != 0:
                raise GRHardwareError(
                    message=f"Misaligned IQ data — received {len(raw)} bytes (not a multiple of 8). Check ZMQ sink dtype.",
                    suggestion="Ensure the ZMQ PUB Sink is outputting complex64 (8 bytes per sample).",
                )

            chunks.append(raw)
            total += len(raw)

        all_bytes = b"".join(chunks)
        samples = np.frombuffer(all_bytes, dtype=np.complex64)

        if len(samples) >= n:
            return samples[:n]

        logger.warning(
            "Received %d samples but requested %d — padding with zeros",
            len(samples), n,
        )
        padded = np.zeros(n, dtype=np.complex64)
        padded[:len(samples)] = samples
        return padded
    finally:
        sock.close()


async def recv_samples(n: int, settings: Settings) -> np.ndarray:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(_executor, _recv_blocking, n, settings)

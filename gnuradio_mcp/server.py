"""FastMCP server with all 13 GNU Radio tools.

Entry point: ``main()`` (called via ``gnuradio-mcp`` console script).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np

from mcp.server.fastmcp import Context, FastMCP

from .config import Settings
from .dsp import compute_psd, estimate_noise_floor, find_peaks
from .exceptions import GNURadioError, GRHardwareError, GROfflineError, GRVariableError
from .models import (
    CaptureInput,
    GetVariableInput,
    ResponseFormat,
    SetFrequencyInput,
    SetGainInput,
    SetSampleRateInput,
    SetVariableInput,
    SpectrumInput,
    SweepInput,
)
from .utils import db_to_str, hz_to_readable, sps_to_readable
from .xmlrpc_client import call_rpc, list_methods, _clear_methods_cache
from .zmq_client import get_context as get_zmq_ctx, recv_samples, shutdown_executor

settings = Settings()


@dataclass
class _RuntimeState:
    sample_rate: float = settings.default_samp_rate


_runtime = _RuntimeState()


@asynccontextmanager
async def lifespan(server: FastMCP) -> AsyncIterator[dict]:
    zmq_ctx = get_zmq_ctx()
    try:
        yield {"zmq_ctx": zmq_ctx}
    finally:
        zmq_ctx.term()
        shutdown_executor()


mcp = FastMCP("gnuradio_mcp", lifespan=lifespan, port=settings.http_port)


def _error_response(exc: GNURadioError) -> str:
    return json.dumps(exc.to_dict(), indent=2)


def _json_response(data: dict) -> str:
    return json.dumps(data, indent=2)


@mcp.tool(
    name="gnuradio_flowgraph_start",
    description="Start the GNU Radio flowgraph via XML-RPC.",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_flowgraph_start() -> str:
    try:
        try:
            await list_methods(settings)
            try:
                await call_rpc("run", settings=settings)
            except GNURadioError:
                pass
            return _json_response({
                "status": "already_running",
                "host": settings.gr_host,
                "xmlrpc_port": settings.gr_xmlrpc_port,
            })
        except GROfflineError:
            pass

        await call_rpc("run", settings=settings)
        _clear_methods_cache()
        return _json_response({
            "status": "running",
            "host": settings.gr_host,
            "xmlrpc_port": settings.gr_xmlrpc_port,
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_flowgraph_stop",
    description="Stop the GNU Radio flowgraph via XML-RPC.",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_flowgraph_stop() -> str:
    try:
        await call_rpc("stop", settings=settings)
        _clear_methods_cache()
        return _json_response({"status": "stopped"})
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_flowgraph_status",
    description="Get the current status of the GNU Radio flowgraph.",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_flowgraph_status() -> str:
    result: dict[str, Any] = {
        "running": False,
        "host": settings.gr_host,
        "xmlrpc_port": settings.gr_xmlrpc_port,
    }

    try:
        await list_methods(settings)
        result["running"] = True
    except GNURadioError:
        return _json_response(result)

    for var_name, key in [("freq", "freq_hz"), ("samp_rate", "samp_rate"), ("gain", "gain_db")]:
        try:
            result[key] = await call_rpc(f"get_{var_name}", settings=settings)
        except GNURadioError:
            pass

    if "freq_hz" in result:
        result["freq_readable"] = hz_to_readable(result["freq_hz"])

    return _json_response(result)


@mcp.tool(
    name="gnuradio_set_center_frequency",
    description="Set the center frequency of the SDR.",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_set_center_frequency(input: SetFrequencyInput) -> str:
    try:
        freq = input.frequency_hz
        if not (settings.freq_min_hz <= freq <= settings.freq_max_hz):
            raise GRHardwareError(
                message=f"Frequency {freq / 1e6:.3f} MHz out of range [{settings.freq_min_hz / 1e6:.0f}–{settings.freq_max_hz / 1e6:.0f} MHz]",
                suggestion="Check GNURADIO_FREQ_MIN_HZ / GNURADIO_FREQ_MAX_HZ settings.",
            )

        await call_rpc("set_freq", freq, settings=settings)
        await asyncio.sleep(0.05)

        try:
            actual = await call_rpc("get_freq", settings=settings)
        except GNURadioError:
            actual = freq

        return _json_response({
            "ok": True,
            "requested_hz": freq,
            "actual_hz": actual,
            "requested_readable": hz_to_readable(freq),
            "actual_readable": hz_to_readable(actual),
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_set_sample_rate",
    description="Set the sample rate of the SDR.",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    },
)
async def gnuradio_set_sample_rate(input: SetSampleRateInput) -> str:
    try:
        sr = input.samp_rate
        if not (settings.samp_rate_min <= sr <= settings.samp_rate_max):
            raise GRHardwareError(
                message=f"Sample rate {sr / 1e6:.3f} Msps out of range [{settings.samp_rate_min / 1e6:.1f}–{settings.samp_rate_max / 1e6:.1f} Msps]",
                suggestion="Check GNURADIO_SAMP_RATE_MIN / GNURADIO_SAMP_RATE_MAX settings.",
            )

        await call_rpc("set_samp_rate", sr, settings=settings)
        _runtime.sample_rate = sr

        try:
            actual = await call_rpc("get_samp_rate", settings=settings)
        except GNURadioError:
            actual = sr

        return _json_response({
            "ok": True,
            "requested_sps": sr,
            "actual_sps": actual,
            "note": "Some hardware requires flowgraph restart for sample rate changes.",
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_set_gain",
    description="Set the gain of the SDR.",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_set_gain(input: SetGainInput) -> str:
    try:
        if not (settings.gain_min_db <= input.gain_db <= settings.gain_max_db):
            raise GRHardwareError(
                message=f"Gain {input.gain_db:.1f} dB out of range [{settings.gain_min_db:.0f}–{settings.gain_max_db:.0f} dB]",
                suggestion="Check GNURADIO_GAIN_MIN_DB / GNURADIO_GAIN_MAX_DB settings.",
            )

        stage_map = {"if": "set_if_gain", "rf": "set_rf_gain", "bb": "set_bb_gain"}
        stage_get_map = {"if": "get_if_gain", "rf": "get_rf_gain", "bb": "get_bb_gain"}

        rpc_method = stage_map[input.stage.value]
        rpc_get = stage_get_map[input.stage.value]

        try:
            await call_rpc(rpc_method, input.gain_db, settings=settings)
        except GRVariableError:
            await call_rpc("set_gain", input.gain_db, settings=settings)
            rpc_get = "get_gain"

        try:
            actual = await call_rpc(rpc_get, settings=settings)
        except GNURadioError:
            actual = input.gain_db

        return _json_response({
            "ok": True,
            "stage": input.stage.value,
            "requested_db": input.gain_db,
            "actual_db": actual,
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_set_variable",
    description="Set an arbitrary flowgraph variable via XML-RPC.",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_set_variable(input: SetVariableInput) -> str:
    try:
        methods = await list_methods(settings)
        setter = f"set_{input.name}"
        if setter not in methods:
            raise GRVariableError(
                message=f"Variable '{input.name}' is not settable — '{setter}' not found.",
                suggestion="Call gnuradio_list_variables to see available variable names.",
            )

        previous_value = None
        getter = f"get_{input.name}"
        if getter in methods:
            try:
                previous_value = await call_rpc(getter, settings=settings)
            except GNURadioError:
                pass

        await call_rpc(setter, input.value, settings=settings)

        return _json_response({
            "ok": True,
            "name": input.name,
            "previous_value": previous_value,
            "new_value": input.value,
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_get_variable",
    description="Read an arbitrary flowgraph variable via XML-RPC.",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_get_variable(input: GetVariableInput) -> str:
    try:
        methods = await list_methods(settings)
        getter = f"get_{input.name}"
        if getter not in methods:
            raise GRVariableError(
                message=f"Variable '{input.name}' is not readable — '{getter}' not found.",
                suggestion="Call gnuradio_list_variables to see available variable names.",
            )

        value = await call_rpc(getter, settings=settings)
        return _json_response({
            "name": input.name,
            "value": value,
            "type": type(value).__name__,
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_list_variables",
    description="List all flowgraph variables accessible via XML-RPC.",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_list_variables() -> str:
    try:
        methods = await list_methods(settings)
        getters = [m for m in methods if m.startswith("get_")]
        variables: list[dict] = []

        for getter in getters:
            var_name = getter[4:]
            setter_name = f"set_{var_name}"
            value = None
            try:
                value = await call_rpc(getter, settings=settings)
            except GNURadioError:
                pass
            variables.append({
                "name": var_name,
                "value": value,
                "setter_available": setter_name in methods,
            })

        return _json_response({
            "count": len(variables),
            "variables": variables,
        })
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_capture_samples",
    description="Capture IQ samples and return a summary (never raw floats).",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    },
)
async def gnuradio_capture_samples(input: CaptureInput) -> str:
    try:
        result: dict[str, Any] = {}

        if input.n_samples > 65536:
            result["warning"] = "Large capture — response may be truncated in LLM context. Consider gnuradio_get_spectrum_snapshot instead."

        iq = await recv_samples(input.n_samples, settings)

        center_freq = 0.0
        try:
            center_freq = float(await call_rpc("get_freq", settings=settings))
        except GNURadioError:
            pass

        samp_rate = _runtime.sample_rate
        try:
            samp_rate = float(await call_rpc("get_samp_rate", settings=settings))
        except GNURadioError:
            pass

        power = np.abs(iq) ** 2
        mean_power_w = float(np.mean(power))
        peak_power_w = float(np.max(power))
        rms_amp = float(np.sqrt(mean_power_w))

        mean_power_dbm = 10.0 * np.log10(max(mean_power_w, 1e-30)) + 30.0
        peak_power_dbm = 10.0 * np.log10(max(peak_power_w, 1e-30)) + 30.0

        result.update({
            "n_samples": input.n_samples,
            "center_freq_hz": center_freq,
            "samp_rate": samp_rate,
            "mean_power_dbm": round(float(mean_power_dbm), 1),
            "peak_power_dbm": round(float(peak_power_dbm), 1),
            "rms_amplitude": round(rms_amp, 6),
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })

        return _json_response(result)
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_get_spectrum_snapshot",
    description="Capture IQ samples, compute PSD, and return peak analysis.",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    },
)
async def gnuradio_get_spectrum_snapshot(input: SpectrumInput) -> str:
    try:
        iq = await recv_samples(input.n_samples, settings)

        center_freq = 0.0
        freq_note = ""
        try:
            center_freq = float(await call_rpc("get_freq", settings=settings))
        except GNURadioError:
            freq_note = " (center freq unknown — using 0 Hz)"

        samp_rate = _runtime.sample_rate
        try:
            samp_rate = float(await call_rpc("get_samp_rate", settings=settings))
        except GNURadioError:
            pass

        freqs_hz, psd_dbm = compute_psd(iq, input.fft_size, samp_rate, center_freq)
        peaks = find_peaks(freqs_hz, psd_dbm, input.top_n)
        noise_floor = estimate_noise_floor(psd_dbm)

        if input.response_format == ResponseFormat.JSON:
            return _json_response({
                "center_freq_hz": center_freq,
                "center_freq_readable": hz_to_readable(center_freq),
                "samp_rate": samp_rate,
                "fft_size": input.fft_size,
                "noise_floor_dbm": round(noise_floor, 1),
                "peaks": peaks,
            })

        lines = [
            f"## Spectrum Snapshot @ {hz_to_readable(center_freq)}{freq_note}",
            f"Sample rate : {sps_to_readable(samp_rate)}",
            f"FFT size    : {input.fft_size}",
            f"Noise floor : {db_to_str(noise_floor)}",
            "",
        ]

        if peaks:
            lines.append(f"### Top {len(peaks)} Peaks")
            lines.append("| # | Frequency | Power | Bandwidth |")
            lines.append("|---|-----------|-------|-----------|")
            for i, p in enumerate(peaks, 1):
                lines.append(
                    f"| {i} | {hz_to_readable(p['freq_hz'])} "
                    f"| {db_to_str(p['power_dbm'])} "
                    f"| {hz_to_readable(p['bandwidth_hz'])} |"
                )
        else:
            lines.append("_No peaks detected above noise floor._")

        return "\n".join(lines)
    except GNURadioError as exc:
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_detect_signals",
    description="Sweep a frequency range and detect active signals.",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    },
)
async def gnuradio_detect_signals(
    input: SweepInput,
    ctx: Context | None = None,
) -> str:
    try:
        if input.freq_end_hz <= input.freq_start_hz:
            raise GRHardwareError(
                message="freq_end_hz must be greater than freq_start_hz",
                suggestion="Swap start and end frequencies.",
            )

        step = float(input.step_hz)
        frequencies = np.arange(input.freq_start_hz, input.freq_end_hz + step, step)

        if len(frequencies) > 100:
            raise GRHardwareError(
                message=f"Sweep has {len(frequencies)} steps (max 100). Increase step_hz.",
                suggestion=f"Try step_hz={((input.freq_end_hz - input.freq_start_hz) / 50):.0f} Hz.",
            )

        original_freq = None
        try:
            original_freq = await call_rpc("get_freq", settings=settings)
        except GNURadioError:
            pass

        samp_rate = _runtime.sample_rate
        try:
            samp_rate = float(await call_rpc("get_samp_rate", settings=settings))
        except GNURadioError:
            pass

        active_signals: list[dict] = []
        t_start = time.monotonic()

        for i, freq in enumerate(frequencies):
            freq = float(freq)

            if ctx is not None:
                try:
                    await ctx.report_progress(
                        progress=i / len(frequencies),
                        total=1.0,
                        message=f"Scanning {hz_to_readable(freq)}",
                    )
                except Exception:
                    pass

            try:
                await call_rpc("set_freq", freq, settings=settings)
            except GNURadioError:
                continue

            await asyncio.sleep(input.dwell_ms / 1000.0)

            try:
                iq = await recv_samples(2048, settings)
                freqs_hz, psd_dbm = compute_psd(iq, 1024, samp_rate, freq)
                peaks = find_peaks(freqs_hz, psd_dbm, top_n=1)

                if peaks and peaks[0]["power_dbm"] > input.threshold_dbm:
                    active_signals.append({
                        "freq_hz": freq,
                        "freq_readable": hz_to_readable(freq),
                        "peak_power_dbm": peaks[0]["power_dbm"],
                    })
            except GNURadioError:
                continue

        scan_duration = time.monotonic() - t_start

        if original_freq is not None:
            try:
                await call_rpc("set_freq", original_freq, settings=settings)
            except GNURadioError:
                pass

        return _json_response({
            "sweep_range": f"{hz_to_readable(input.freq_start_hz)}–{hz_to_readable(input.freq_end_hz)}",
            "step_mhz": input.step_hz / 1e6,
            "dwell_ms": input.dwell_ms,
            "threshold_dbm": input.threshold_dbm,
            "active_signals": active_signals,
            "total_steps": len(frequencies),
            "scan_duration_s": round(scan_duration, 2),
        })
    except GNURadioError as exc:
        if original_freq is not None:
            try:
                await call_rpc("set_freq", original_freq, settings=settings)
            except GNURadioError:
                pass
        return _error_response(exc)


@mcp.tool(
    name="gnuradio_ping",
    description="Lightweight health check — does NOT require flowgraph to be running.",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def gnuradio_ping() -> str:
    xmlrpc_reachable = False
    zmq_context_ok = False

    try:
        await list_methods(settings)
        xmlrpc_reachable = True
    except Exception:
        pass

    try:
        zmq_ctx = get_zmq_ctx()
        zmq_context_ok = zmq_ctx is not None and not zmq_ctx.closed
    except Exception:
        pass

    return _json_response({
        "xmlrpc_reachable": xmlrpc_reachable,
        "zmq_context_ok": zmq_context_ok,
        "config": {
            "host": settings.gr_host,
            "xmlrpc_port": settings.gr_xmlrpc_port,
            "zmq_port": settings.gr_zmq_port,
            "hardware": settings.hardware,
            "transport": settings.transport,
        },
    })


def main() -> None:
    if settings.transport == "streamable_http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()

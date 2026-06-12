"""End-to-end tool tests via mock servers.

Tests the MCP tool functions directly (not via MCP protocol transport).
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from gnuradio_mcp.models import (
    CaptureInput,
    GetVariableInput,
    SetFrequencyInput,
    SetGainInput,
    SetSampleRateInput,
    SetVariableInput,
    SpectrumInput,
    SweepInput,
)
from gnuradio_mcp.xmlrpc_client import _clear_methods_cache


def _patch_settings(mock_settings):
    return patch("gnuradio_mcp.server.settings", mock_settings)


@pytest.mark.asyncio
class TestPing:
    async def test_ping_reachable(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_ping

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(await gnuradio_ping())
        assert result["xmlrpc_reachable"] is True
        assert result["zmq_context_ok"] is True

    async def test_ping_unreachable(self):
        from gnuradio_mcp.config import Settings
        from gnuradio_mcp.server import gnuradio_ping

        _clear_methods_cache()
        dead_settings = Settings(
            gr_host="127.0.0.1",
            gr_xmlrpc_port=19999,
            gr_xmlrpc_timeout=1,
            gr_zmq_port=19998,
        )
        with _patch_settings(dead_settings):
            result = json.loads(await gnuradio_ping())
        assert result["xmlrpc_reachable"] is False

    async def test_ping_never_raises(self):
        from gnuradio_mcp.config import Settings
        from gnuradio_mcp.server import gnuradio_ping

        _clear_methods_cache()
        dead_settings = Settings(
            gr_host="127.0.0.1",
            gr_xmlrpc_port=19999,
            gr_xmlrpc_timeout=1,
        )
        with _patch_settings(dead_settings):
            result_str = await gnuradio_ping()
        result = json.loads(result_str)
        assert isinstance(result, dict)


@pytest.mark.asyncio
class TestFlowgraphStatus:
    async def test_status_running(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_flowgraph_status

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(await gnuradio_flowgraph_status())
        assert result["running"] is True


@pytest.mark.asyncio
class TestSetCenterFrequency:
    async def test_set_in_range(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_set_center_frequency

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(
                await gnuradio_set_center_frequency(
                    SetFrequencyInput(frequency_hz=433.92e6)
                )
            )
        assert result["ok"] is True
        assert result["requested_hz"] == 433.92e6

    async def test_set_out_of_range(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_set_center_frequency

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(
                await gnuradio_set_center_frequency(
                    SetFrequencyInput(frequency_hz=100e12)
                )
            )
        assert result.get("error") is True


@pytest.mark.asyncio
class TestListVariables:
    async def test_list_variables(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_list_variables

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(await gnuradio_list_variables())
        var_names = [v["name"] for v in result["variables"]]
        assert "freq" in var_names
        assert "samp_rate" in var_names
        assert "gain" in var_names


@pytest.mark.asyncio
class TestSetVariable:
    async def test_set_existing(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_set_variable

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(
                await gnuradio_set_variable(
                    SetVariableInput(name="freq", value=100e6)
                )
            )
        assert result["ok"] is True

    async def test_set_nonexistent(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_set_variable

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(
                await gnuradio_set_variable(
                    SetVariableInput(name="nonexistent", value=1.0)
                )
            )
        assert result.get("error") is True


@pytest.mark.asyncio
class TestGetSpectrumSnapshot:
    async def test_snapshot_has_peaks(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_get_spectrum_snapshot

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(
                await gnuradio_get_spectrum_snapshot(
                    SpectrumInput(
                        fft_size=1024,
                        top_n=5,
                        n_samples=4096,
                        response_format="json",
                    )
                )
            )
        assert len(result["peaks"]) >= 1


@pytest.mark.asyncio
class TestCaptureSamples:
    async def test_capture_returns_summary(self, mock_settings):
        from gnuradio_mcp.server import gnuradio_capture_samples

        _clear_methods_cache()
        with _patch_settings(mock_settings):
            result = json.loads(
                await gnuradio_capture_samples(CaptureInput(n_samples=1024))
            )
        assert "n_samples" in result
        assert "mean_power_dbm" in result
        assert "peak_power_dbm" in result
        assert "rms_amplitude" in result
        assert "iq" not in result
        assert "samples" not in result

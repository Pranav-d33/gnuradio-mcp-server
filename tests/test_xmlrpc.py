"""Tests for xmlrpc_client.py — proxy factory, retry, offline behaviour."""

import pytest

from gnuradio_mcp.config import Settings
from gnuradio_mcp.exceptions import GROfflineError
from gnuradio_mcp.xmlrpc_client import call_rpc, list_methods, _clear_methods_cache


@pytest.mark.asyncio
class TestCallRpc:
    async def test_get_freq(self, mock_settings):
        _clear_methods_cache()
        result = await call_rpc("get_freq", settings=mock_settings)
        assert result == 100e6

    async def test_set_freq(self, mock_settings):
        _clear_methods_cache()
        await call_rpc("set_freq", 433.92e6, settings=mock_settings)
        result = await call_rpc("get_freq", settings=mock_settings)
        assert result == 433.92e6

    async def test_get_samp_rate(self, mock_settings):
        _clear_methods_cache()
        result = await call_rpc("get_samp_rate", settings=mock_settings)
        assert result == 2e6

    async def test_offline_raises(self):
        _clear_methods_cache()
        offline_settings = Settings(
            gr_host="127.0.0.1",
            gr_xmlrpc_port=19999,
            gr_xmlrpc_timeout=1,
        )
        with pytest.raises(GROfflineError):
            await call_rpc("get_freq", settings=offline_settings)


@pytest.mark.asyncio
class TestListMethods:
    async def test_list_methods(self, mock_settings):
        _clear_methods_cache()
        methods = await list_methods(mock_settings)
        assert isinstance(methods, list)
        assert "get_freq" in methods
        assert "set_freq" in methods
        assert "get_samp_rate" in methods

    async def test_list_methods_cached(self, mock_settings):
        _clear_methods_cache()
        methods1 = await list_methods(mock_settings)
        methods2 = await list_methods(mock_settings)
        assert methods1 == methods2

    async def test_list_methods_offline(self):
        _clear_methods_cache()
        offline_settings = Settings(
            gr_host="127.0.0.1",
            gr_xmlrpc_port=19999,
            gr_xmlrpc_timeout=1,
        )
        with pytest.raises(GROfflineError):
            await list_methods(offline_settings)

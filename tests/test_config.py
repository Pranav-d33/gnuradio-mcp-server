"""Tests for config.py — env-var overrides and bounds validation."""

import os

import pytest


class TestSettings:
    """Test Settings class."""

    def test_defaults(self):
        """Default settings should work for simulation on localhost."""
        from gnuradio_mcp.config import Settings

        s = Settings()
        assert s.gr_host == "127.0.0.1"
        assert s.gr_xmlrpc_port == 8080
        assert s.gr_zmq_port == 5555
        assert s.hardware == "hackrf"
        assert s.transport == "stdio"
        assert s.default_samp_rate == 2e6
        assert s.freq_min_hz == 1e6
        assert s.freq_max_hz == 6e9

    def test_env_override(self, monkeypatch):
        """Environment variables with GNURADIO_ prefix should override defaults."""
        monkeypatch.setenv("GNURADIO_GR_HOST", "192.168.1.100")
        monkeypatch.setenv("GNURADIO_GR_XMLRPC_PORT", "9090")
        monkeypatch.setenv("GNURADIO_HARDWARE", "rtlsdr")
        monkeypatch.setenv("GNURADIO_TRANSPORT", "streamable_http")

        from gnuradio_mcp.config import Settings

        s = Settings()
        assert s.gr_host == "192.168.1.100"
        assert s.gr_xmlrpc_port == 9090
        assert s.hardware == "rtlsdr"
        assert s.transport == "streamable_http"

    def test_freq_bounds(self):
        """Frequency bounds should be configurable."""
        from gnuradio_mcp.config import Settings

        s = Settings(freq_min_hz=24e6, freq_max_hz=1766e6)
        assert s.freq_min_hz == 24e6
        assert s.freq_max_hz == 1766e6

    def test_gain_bounds(self):
        """Gain bounds should be configurable."""
        from gnuradio_mcp.config import Settings

        s = Settings(gain_min_db=0.0, gain_max_db=49.6)
        assert s.gain_min_db == 0.0
        assert s.gain_max_db == 49.6

    def test_sample_rate_bounds(self):
        """Sample rate bounds should be configurable."""
        from gnuradio_mcp.config import Settings

        s = Settings(samp_rate_min=2e5, samp_rate_max=3.2e6)
        assert s.samp_rate_min == 2e5
        assert s.samp_rate_max == 3.2e6


class TestTomlConfig:
    """Test _load_toml_data helper and TomlConfigSource integration."""

    def test_load_success(self, tmp_path):
        from gnuradio_mcp.config import _load_toml_data

        toml_file = tmp_path / "config.toml"
        toml_file.write_text("""[network]\ngr_host = "10.0.0.1"\ngr_xmlrpc_port = 9090\n""")
        data = _load_toml_data(str(toml_file))
        assert data["gr_host"] == "10.0.0.1"
        assert data["gr_xmlrpc_port"] == 9090

    def test_load_file_not_found(self):
        from gnuradio_mcp.config import _load_toml_data

        data = _load_toml_data("/nonexistent/path/config.toml")
        assert data == {}

    def test_load_bad_toml(self, tmp_path):
        from gnuradio_mcp.config import _load_toml_data

        bad = tmp_path / "bad.toml"
        bad.write_text("not toml {{{")
        data = _load_toml_data(str(bad))
        assert data == {}

    def test_section_flattening(self, tmp_path):
        from gnuradio_mcp.config import _load_toml_data

        toml_file = tmp_path / "config.toml"
        toml_file.write_text("""[network]\nhost = "10.0.0.1"\n[hardware]\ntype = "rtlsdr"\n""")
        data = _load_toml_data(str(toml_file))
        assert data["host"] == "10.0.0.1"
        assert data["type"] == "rtlsdr"

    def test_toml_source_empty_when_no_file(self):
        from gnuradio_mcp.config import _load_toml_data

        data = _load_toml_data("/nonexistent_file_xyz.toml")
        assert data == {}

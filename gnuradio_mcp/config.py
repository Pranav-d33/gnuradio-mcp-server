"""Configuration for the GNU Radio MCP Server.

All values overridable via GNURADIO_* environment variables.
May also be set via config.toml (lowest priority after defaults).
"""

from typing import Any

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


def _load_toml_data(path: str | None = "config.toml") -> dict[str, Any]:
    """Load TOML config, flattened to top-level keys."""
    if path is None:
        return {}
    try:
        import tomllib
    except ImportError:
        return {}
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        return {}
    flat: dict[str, Any] = {}
    for section in data.values():
        if isinstance(section, dict):
            flat.update(section)
    return flat


class TomlConfigSource(PydanticBaseSettingsSource):
    """Loads settings from config.toml with lowest priority."""

    def __init__(self, settings_cls: type[BaseSettings]) -> None:
        super().__init__(settings_cls)
        self._data = _load_toml_data()

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        return self._data.get(field_name), field_name, False

    def __call__(self) -> dict[str, Any]:
        return self._data


class Settings(BaseSettings):
    """GNU Radio MCP Server settings.

    Every field can be overridden by setting the corresponding environment
    variable with the ``GNURADIO_`` prefix, e.g. ``GNURADIO_GR_HOST=192.168.1.10``.
    """

    model_config = SettingsConfigDict(
        env_prefix="GNURADIO_",
        env_file=".env",
        extra="ignore",
    )

    gr_host: str = Field("127.0.0.1", description="GNU Radio host")
    gr_xmlrpc_port: int = Field(8080, description="XML-RPC port")
    gr_zmq_port: int = Field(5555, description="ZMQ PUB port")
    gr_xmlrpc_timeout: int = Field(5, description="XML-RPC timeout (s)")
    gr_zmq_timeout_ms: int = Field(3000, description="ZMQ RCVTIMEO (ms)")

    hardware: str = Field(
        "hackrf",
        description="Hardware type: hackrf | rtlsdr | usrp | simulation",
    )
    freq_min_hz: float = Field(1e6, description="Min tunable frequency (Hz)")
    freq_max_hz: float = Field(6e9, description="Max tunable frequency (Hz)")
    gain_min_db: float = Field(0.0, description="Min gain (dB)")
    gain_max_db: float = Field(62.0, description="Max gain (dB)")
    samp_rate_min: float = Field(1e5, description="Min sample rate (sps)")
    samp_rate_max: float = Field(20e6, description="Max sample rate (sps)")
    default_samp_rate: float = Field(2e6, description="Assumed samp_rate for DSP")

    transport: str = Field(
        "stdio",
        description="MCP transport: stdio | streamable_http",
    )
    http_port: int = Field(8000, description="Port for HTTP transport")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            TomlConfigSource(settings_cls),
        )

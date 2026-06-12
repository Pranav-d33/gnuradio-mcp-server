"""Tests for Pydantic input models — validation, constraints, and extra-field rejection."""

from pydantic import ValidationError
import pytest

from gnuradio_mcp.models import (
    CaptureInput,
    GainStage,
    GetVariableInput,
    ResponseFormat,
    SetFrequencyInput,
    SetGainInput,
    SetSampleRateInput,
    SetVariableInput,
    SpectrumInput,
    SweepInput,
)


class TestSetFrequencyInput:
    def test_valid(self):
        m = SetFrequencyInput(frequency_hz=433.92e6)
        assert m.frequency_hz == 433.92e6

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            SetFrequencyInput(frequency_hz=100e6, extra="xyz")


class TestSetSampleRateInput:
    def test_valid(self):
        m = SetSampleRateInput(samp_rate=2e6)
        assert m.samp_rate == 2e6

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            SetSampleRateInput(samp_rate=2e6, bogus=True)


class TestSetGainInput:
    def test_valid_default_stage(self):
        m = SetGainInput(gain_db=30.0)
        assert m.gain_db == 30.0
        assert m.stage == GainStage.IF

    def test_valid_rf_stage(self):
        m = SetGainInput(gain_db=20.0, stage="rf")
        assert m.stage == GainStage.RF

    def test_invalid_stage_rejected(self):
        with pytest.raises(ValidationError):
            SetGainInput(gain_db=20.0, stage="invalid")

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            SetGainInput(gain_db=30.0, stage="if", unused=1)


class TestSetVariableInput:
    def test_valid(self):
        m = SetVariableInput(name="freq", value=100e6)
        assert m.name == "freq"
        assert m.value == 100e6

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            SetVariableInput(name="freq", value=100e6, unused=True)


class TestGetVariableInput:
    def test_valid(self):
        m = GetVariableInput(name="freq")
        assert m.name == "freq"

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            GetVariableInput(name="freq", unused=True)


class TestCaptureInput:
    def test_default_n_samples(self):
        m = CaptureInput()
        assert m.n_samples == 4096

    def test_valid_pow2(self):
        m = CaptureInput(n_samples=1024)
        assert m.n_samples == 1024

    def test_rejects_non_pow2(self):
        with pytest.raises(ValidationError, match="is not a power of 2"):
            CaptureInput(n_samples=1000)

    def test_rejects_below_min(self):
        with pytest.raises(ValidationError):
            CaptureInput(n_samples=128)

    def test_rejects_above_max(self):
        with pytest.raises(ValidationError):
            CaptureInput(n_samples=2_000_000)

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            CaptureInput(n_samples=4096, unused=True)


class TestSpectrumInput:
    def test_defaults(self):
        m = SpectrumInput()
        assert m.fft_size == 1024
        assert m.top_n == 5
        assert m.n_samples == 8192
        assert m.response_format == ResponseFormat.MARKDOWN

    def test_valid_json_format(self):
        m = SpectrumInput(response_format="json")
        assert m.response_format == ResponseFormat.JSON

    def test_rejects_non_pow2_fft(self):
        with pytest.raises(ValidationError, match="is not a power of 2"):
            SpectrumInput(fft_size=500)

    def test_rejects_non_pow2_nsamples(self):
        with pytest.raises(ValidationError, match="is not a power of 2"):
            SpectrumInput(fft_size=1024, n_samples=5000)

    def test_rejects_invalid_format(self):
        with pytest.raises(ValidationError):
            SpectrumInput(response_format="xml")

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            SpectrumInput(fft_size=1024, unused=True)


class TestSweepInput:
    def test_valid_basic(self):
        m = SweepInput(freq_start_hz=430e6, freq_end_hz=440e6)
        assert m.freq_start_hz == 430e6
        assert m.freq_end_hz == 440e6
        assert m.step_hz == 1e6
        assert m.dwell_ms == 50

    def test_dwell_too_low(self):
        with pytest.raises(ValidationError):
            SweepInput(freq_start_hz=430e6, freq_end_hz=440e6, dwell_ms=5)

    def test_dwell_too_high(self):
        with pytest.raises(ValidationError):
            SweepInput(freq_start_hz=430e6, freq_end_hz=440e6, dwell_ms=5000)

    def test_extra_fields_rejected(self):
        with pytest.raises(ValidationError):
            SweepInput(freq_start_hz=430e6, freq_end_hz=440e6, bogus="x")


class TestEnums:
    def test_gain_stage_values(self):
        assert GainStage.IF.value == "if"
        assert GainStage.RF.value == "rf"
        assert GainStage.BB.value == "bb"

    def test_response_format_values(self):
        assert ResponseFormat.MARKDOWN.value == "markdown"
        assert ResponseFormat.JSON.value == "json"

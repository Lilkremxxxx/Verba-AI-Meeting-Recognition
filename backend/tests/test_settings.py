import runpy
from pathlib import Path

import app.core.settings as settings_module


def load_settings(monkeypatch, **env):
    """Run settings.py again with a clean environment, ignoring any local backend/.env."""
    for name in ('PHOWHISPER_DEVICE', 'PHOWHISPER_COMPUTE_TYPE', 'STT_FALLBACK_MODEL', 'PG_PORT'):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr('dotenv.load_dotenv', lambda *args, **kwargs: False)
    return runpy.run_path(str(Path(settings_module.__file__)))['settings']


def test_speech_model_defaults_to_cpu(monkeypatch):
    settings = load_settings(monkeypatch)
    assert settings.phowhisper_device == 'cpu'
    assert settings.phowhisper_compute_type == 'int8'
    assert settings.stt_fallback_model == ''
    assert settings.pg_port == 5432


def test_speech_model_can_still_use_a_gpu(monkeypatch):
    settings = load_settings(
        monkeypatch, PHOWHISPER_DEVICE='cuda', PHOWHISPER_COMPUTE_TYPE='float16'
    )
    assert settings.phowhisper_device == 'cuda'
    assert settings.phowhisper_compute_type == 'float16'

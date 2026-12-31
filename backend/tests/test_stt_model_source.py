from types import SimpleNamespace

import pytest

from app.services.stt import phowhisper


def use_settings(monkeypatch, model_dir, fallback):
    monkeypatch.setattr(
        phowhisper,
        'settings',
        SimpleNamespace(phowhisper_ct2_dir=str(model_dir), stt_fallback_model=fallback),
    )


def test_local_phowhisper_wins_over_the_fallback(monkeypatch, tmp_path):
    use_settings(monkeypatch, tmp_path, 'medium')
    assert phowhisper.resolve_model_source() == str(tmp_path)


def test_fallback_model_is_used_when_phowhisper_is_missing(monkeypatch, tmp_path):
    use_settings(monkeypatch, tmp_path / 'missing', 'medium')
    assert phowhisper.resolve_model_source() == 'medium'


def test_missing_model_without_fallback_is_an_error(monkeypatch, tmp_path):
    use_settings(monkeypatch, tmp_path / 'missing', '')
    with pytest.raises(RuntimeError, match='not found'):
        phowhisper.resolve_model_source()

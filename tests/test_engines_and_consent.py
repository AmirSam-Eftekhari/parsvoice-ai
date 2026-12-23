import hashlib
from dataclasses import replace

import pytest

from parsvoice.consent import ConsentError, ConsentRecord, validate_consent
from parsvoice.engines import (
    EngineNotAvailableError, LicenseError, get_engine, list_engines, require_commercial_ok,
)
from parsvoice.safety import disclosure_text


def test_catalog_lists_all_candidates():
    assert {"audio8-persian", "chatterbox-persian", "vibevoice-persian"} <= set(list_engines())


def test_non_commercial_chatterbox_is_blocked():
    e = get_engine("chatterbox-persian")
    assert e.license.commercial_ok is False
    with pytest.raises(LicenseError):
        require_commercial_ok(e)
    with pytest.raises(EngineNotAvailableError):
        e.load()


def test_unresolved_vibevoice_is_blocked():
    e = get_engine("vibevoice-persian")
    assert e.license.commercial_ok is None
    with pytest.raises(LicenseError):
        require_commercial_ok(e)


def test_audio8_not_yet_cleared_until_open_items_resolved():
    # Deliberately None: open verification items remain (see docs/LICENSE_AUDIT.md).
    with pytest.raises(LicenseError):
        require_commercial_ok(get_engine("audio8-persian"))


def test_unknown_engine():
    with pytest.raises(KeyError):
        get_engine("nope")


@pytest.fixture
def ref(tmp_path):
    p = tmp_path / "ref.wav"
    p.write_bytes(b"RIFFfakewavdata")
    rec = ConsentRecord("Speaker A", True, "portfolio demo", hashlib.sha256(p.read_bytes()).hexdigest(),
                        "2026-12-16T10:00:00+00:00")
    return p, rec


def test_valid_consent(ref):
    validate_consent(ref[1], ref[0])


def test_consent_json_roundtrip(ref):
    assert ConsentRecord.from_json(ref[1].to_json()) == ref[1]


@pytest.mark.parametrize("change", [
    {"consent_given": False}, {"speaker_name": " "}, {"scope": ""},
    {"recorded_at": "yesterday"}, {"reference_sha256": "0" * 64},
])
def test_invalid_consent(ref, change):
    with pytest.raises(ConsentError):
        validate_consent(replace(ref[1], **change), ref[0])


def test_missing_reference(ref, tmp_path):
    with pytest.raises(ConsentError):
        validate_consent(ref[1], tmp_path / "missing.wav")


def test_disclosure():
    assert "مصنوعی" in disclosure_text("fa") and "synthetic" in disclosure_text("en")

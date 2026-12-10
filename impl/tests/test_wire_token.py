"""Every object either implementation emits carries the wire token of the
specification it implements.

The oracle is the specification text, not a constant of the code: Section 14
of `spec/GIDP-0.2.md` states the token every transmitted object MUST carry.
The test then checks every place an implementation takes the token from (the
object models, the generated schemas, the profile manifests and their schema,
the A2A extension URI) and every object two complete sessions put on the wire.
The TypeScript engine is checked by `interop/run.py`, which compares every
message either peer emits with the same sentence of the specification.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import typing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))

import executive_succession as succession  # noqa: E402
from test_scenario import _run as run_cross_border  # noqa: E402

from gidp import objects  # noqa: E402
from gidp.bindings import a2a  # noqa: E402

SPEC = REPO / "spec" / "GIDP-0.2.md"


def spec_token() -> str:
    """The token Section 14 requires, read from the sentence that states it."""
    text = SPEC.read_text(encoding="utf-8")
    found = re.findall(
        r"Every transmitted object MUST carry `type`, `version` \(`\"([^\"`]+)\"`",
        text,
    )
    assert len(found) == 1, "Section 14 must state the token exactly once"
    return found[0]


TOKEN = spec_token()


def test_the_token_is_the_one_the_version_announces():
    assert TOKEN == "gidp/0.2"
    examples = re.findall(r'version: "([^"]+)"', SPEC.read_text(encoding="utf-8"))
    assert examples and set(examples) == {TOKEN}


def _transmitted_models() -> list[type]:
    return [
        cls
        for cls in vars(objects).values()
        if isinstance(cls, type)
        and issubclass(cls, objects.TransmittedObject)
        and cls is not objects.TransmittedObject
    ]


@pytest.mark.parametrize("model", _transmitted_models(), ids=lambda c: c.__name__)
def test_every_model_admits_only_the_token(model):
    field = model.model_fields["version"]
    assert typing.get_args(field.annotation) == (TOKEN,)
    assert field.default == TOKEN


def test_the_models_refuse_the_previous_token():
    with pytest.raises(ValueError):
        objects.SessionClose.model_validate(
            {
                "type": "SessionClose",
                "version": "gidp/0.1",
                "session_id": "s",
                "expires_at": "2026-09-23T12:00:00Z",
                "reason": "unspecified",
            }
        )


@pytest.fixture(scope="module")
def generated_schemas(tmp_path_factory) -> Path:
    target = tmp_path_factory.mktemp("schema")
    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "emit_schema.py"), str(target)],
        check=True,
        capture_output=True,
    )
    return target


@pytest.mark.parametrize("where", ["generated", "published"])
def test_every_schema_fixes_the_token(where, generated_schemas):
    folder = generated_schemas if where == "generated" else ROOT / "schema"
    files = sorted(folder.glob("*.schema.json"))
    assert len(files) == 12
    for path in files:
        version = json.loads(path.read_text(encoding="utf-8"))["properties"]["version"]
        assert version["const"] == TOKEN, path.name
        assert version["default"] == TOKEN, path.name


def test_every_profile_binds_to_the_token():
    manifests = sorted((REPO / "profiles").glob("*.profile.json"))
    assert manifests
    for path in manifests:
        assert json.loads(path.read_text(encoding="utf-8"))["profile"]["wire"] == TOKEN
    schema = json.loads((REPO / "profiles" / "manifest.schema.json").read_text())
    assert schema["properties"]["profile"]["properties"]["wire"]["const"] == TOKEN


def test_the_a2a_extension_uri_names_the_token():
    assert a2a.EXTENSION_URI.endswith("/" + TOKEN)
    assert f"https://gidp.dev/extensions/{TOKEN}" in SPEC.read_text(encoding="utf-8")


def test_every_object_two_sessions_emit_carries_the_token():
    _, _, wire = succession.run(verbose=False)
    transcripts = [m for _, m in wire.transcript]
    transcripts += [m for _, m in run_cross_border()[2].transcript]
    assert len(transcripts) > 20
    for message in transcripts:
        wire = message.model_dump(mode="json", exclude_none=True)
        assert wire["version"] == TOKEN, type(message).__name__

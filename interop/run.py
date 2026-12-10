"""Run the conformance corpus across two implementations, on the wire.

Each scenario of `conformance/scenarios/` is played between two peer
processes: side A by one implementation, side B by the other. Every object
one side emits is validated against `impl/schema/` and delivered as JSON to
the other side, whose replies are delivered back, until both are quiet. The
scenario's expectations are then checked on what crossed the wire and on
each side's own report of its state, as `conformance/README.md` defines
them. The corpus is the arbiter: neither implementation is the oracle.

    python interop/run.py                  # every pairing: py-py, py-ts, ts-py, ts-ts
    python interop/run.py --pair py-ts     # A = reference, B = TypeScript
    python interop/run.py --verbose        # print each transcript

Exit status 0 when every scenario passes in every pairing run.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, ClassVar

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peers import ROOT, make

SCENARIOS = ROOT / "conformance" / "scenarios"


def hypothesis_model(
    manifest: dict[str, Any] | None, role: str | None = None
) -> dict[str, list[Any]] | None:
    """The hypothesis space the manifest declares for each budgeted
    attribute (profiles/FORMAT.md, E-18), handed to the TypeScript peer,
    whose engine takes the model as an argument (its D07). The reference
    reads the same manifest itself."""
    if not manifest or not manifest.get("budget", {}).get("bits_per_attribute"):
        return None
    from gidp.profile import budgeted_bits, hypothesis_space

    return {
        key: list(hypothesis_space(manifest, key, role))
        for key in budgeted_bits(manifest)
    }


PROFILE_SCENARIOS = Path(__file__).resolve().parent / "scenarios"
PROFILES = ROOT / "profiles"
SCHEMAS = ROOT / "impl" / "schema"


def _spec_token() -> str:
    """The wire token Section 14 of the 0.2 draft requires of every object,
    read from the specification rather than from either implementation."""
    text = (ROOT / "spec" / "GIDP-0.2.md").read_text(encoding="utf-8")
    found = re.findall(
        r"Every transmitted object MUST carry `type`, `version` \(`\"([^\"`]+)\"`",
        text,
    )
    if len(found) != 1:
        raise SystemExit("Section 14 must state the wire token exactly once")
    return found[0]


TOKEN = _spec_token()
PAIRS = ["py-py", "py-ts", "ts-py", "ts-ts"]
#: Corpus scenarios that test the 0.2 session-model draft, not 0.1
#: (conformance/README.md); the TypeScript implementation is written to 0.1.
DRAFT_02 = {"14-expired-question-blocks", "15-handoff-collision"}


def _validator(kind: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / f"{kind}.schema.json").read_text())
    return Draft202012Validator(schema)


VALIDATORS: dict[str, Draft202012Validator] = {}


def schema_errors(message: dict[str, Any]) -> list[str]:
    kind = message.get("type", "?")
    if kind not in VALIDATORS:
        path = SCHEMAS / f"{kind}.schema.json"
        if not path.exists():
            return [f"no schema for type {kind!r}"]
        VALIDATORS[kind] = _validator(kind)
    return [e.message for e in VALIDATORS[kind].iter_errors(message)]


class Run:
    def __init__(self, scenario: dict[str, Any], pair: str):
        self.scenario = scenario
        self.pair = pair
        a, b = pair.split("-")
        self.peers = {"A": make(a), "B": make(b)}
        self.transcript: list[tuple[str, dict[str, Any]]] = []
        self.checks: list[tuple[int, str, bool, Any, Any]] = []
        self.problems: list[str] = []
        self.withheld: dict[str, tuple[str, dict[str, Any]]] = {}
        self.configuration_errors: list[str] = []
        self.last_held_ask: tuple[str, str] | None = None
        self.last_disclosure: tuple[str, str, bool] | None = None
        self.profile_id = scenario.get("profile", "core")
        manifest = None
        if self.profile_id != "core":
            manifest = next(
                m
                for m in (
                    json.loads(p.read_text()) for p in PROFILES.glob("*.profile.json")
                )
                if m["profile"]["id"] == self.profile_id
            )
        for role in self.peers:
            self.call(
                role,
                {
                    "op": "init",
                    "role": role,
                    "profile": manifest,
                    "profile_role": scenario.get("roles", {}).get(role),
                    "hypothesis_model": hypothesis_model(
                        manifest, scenario.get("roles", {}).get(role)
                    ),
                    "setup": scenario["setup"].get(role, {}),
                },
            )

    # -- plumbing -----------------------------------------------------------

    def call(
        self, role: str, cmd: dict[str, Any], deliver: bool = True
    ) -> dict[str, Any]:
        reply = self.peers[role].call(cmd)
        if reply.get("configuration_error"):
            # Section 24.3: the peer raised a configuration error to its
            # operator; what it emitted, if anything, is still checked.
            self.configuration_errors.append(role)
        if reply.get("error"):
            raise RuntimeError(f"{self.peers[role].name} {cmd['op']}: {reply['error']}")
        for note in reply.get("notes", []):
            text = json.dumps(note) if not isinstance(note, str) else note
            if "rejected" in text or "opportunity_mismatch" in text:
                self.problems.append(f"{role} ({self.peers[role].name}) {text}")
        self.emit(role, reply.get("out", []), deliver)
        return reply

    def emit(
        self,
        sender: str,
        messages: list[dict[str, Any]],
        deliver: bool = True,
        hold: bool = False,
    ) -> None:
        receiver = "B" if sender == "A" else "A"
        for message in messages:
            self.transcript.append((sender, message))
            if message.get("version") != TOKEN:
                self.problems.append(
                    f"token: {sender} {message.get('type')}: "
                    f"{message.get('version')!r}, Section 14 requires {TOKEN!r}"
                )
            for error in schema_errors(message):
                self.problems.append(f"schema: {sender} {message.get('type')}: {error}")
            if not deliver:
                self.withheld[message.get("request_id", "")] = (sender, message)
                continue
            self.call(receiver, {"op": "receive", "message": message, "hold": hold})

    RESPONSE_TYPE: ClassVar[dict[str, str]] = {
        "CompatibilityRequest": "CompatibilityResponse",
        "DisclosureRequest": "DisclosureResponse",
        "ConsentRequest": "ConsentResponse",
        "SessionOpen": "SessionAccept",
    }

    def response_to(self, request_id: str | None) -> dict[str, Any] | None:
        """The latest response to a request, matched on sender, type and
        request_ref (a request_id is unique within the session, Section 14,
        but the harness does not rely on it)."""
        request = next(
            (
                (s, m)
                for s, m in self.transcript
                if m.get("request_id") == request_id and m["type"] in self.RESPONSE_TYPE
            ),
            None,
        )
        if request is None:
            return None
        asker, message = request
        wanted = self.RESPONSE_TYPE[message["type"]]
        found = None
        for sender, reply in self.transcript:
            if (
                sender != asker
                and reply.get("type") == wanted
                and reply.get("request_ref") == request_id
            ):
                found = reply
        return found

    def approve_if_held(self, receiver: str, request_id: str) -> None:
        # A request the scenario does not mark `hold` is approved at once by
        # the receiver's Principal (the corpus convention for approval_required).
        if self.call(receiver, {"op": "held", "request_id": request_id}).get("held"):
            self.call(
                receiver, {"op": "approve", "request_id": request_id, "granted": True}
            )

    def check(
        self, step: int, what: str, expected: Any, observed: Any, ok: bool | None = None
    ) -> None:
        if ok is None:
            ok = observed == expected
        self.checks.append((step, what, ok, expected, observed))

    def forbid(self, n: int, step: dict, payload: Any) -> None:
        text = json.dumps(payload)
        for needle in step.get("forbid_substrings", []):
            self.check(n, f"no trace of {needle!r}", False, needle in text)

    # -- steps --------------------------------------------------------------

    def run(self) -> None:
        for index, step in enumerate(self.scenario["steps"]):
            n = index + 1
            action = next(
                (k for k in step if not k.startswith(("expect", "forbid", "_"))), None
            )
            if action is None:
                continue
            spec = step[action] if isinstance(step[action], dict) else {}
            raised = len(self.configuration_errors)
            getattr(self, "step_" + action)(n, step, spec)
            if "expect_configuration_error" in step:
                self.check(
                    n,
                    "configuration errors raised",
                    step["expect_configuration_error"],
                    self.configuration_errors[raised:],
                )
            if "expect_transcript_types" in step:
                self.check(
                    n,
                    "message types on the wire",
                    step["expect_transcript_types"],
                    [m["type"] for _, m in self.transcript],
                )

    def _expect_error(self, step, spec) -> bool:
        return bool(step.get("expect_error") or spec.get("expect_error"))

    def step_open(self, n, step, spec):
        reply = self.call(
            "A",
            {
                "op": "open",
                "purpose": spec["purpose"],
                "max_depth": spec.get("max_depth", "session"),
                "profile_id": self.profile_id,
                "name": self.scenario["scenario"],
                **({"features": spec["features"]} if "features" in spec else {}),
            },
        )
        if not reply["ok"]:
            if not reply.get("configuration_error"):
                self.check(n, "open", "emitted", reply.get("refused"), False)
            return
        if "B" in self.configuration_errors:
            return  # the responder raised to its operator and holds nothing
        opened = next(m for s, m in self.transcript if m["type"] == "SessionOpen")
        self.approve_if_held("B", opened["request_id"])

    def step_ask(self, n, step, spec):
        asker = spec["from"]
        receiver = "B" if asker == "A" else "A"
        hold = bool(spec.get("hold"))
        reply = self.call(asker, {"op": "ask", "claims": spec["claims"]}, deliver=False)
        if self._expect_error(step, spec):
            self.check(n, "sender refuses to emit", True, not reply["ok"])
            return
        if not reply["ok"]:
            self.check(n, "ask emitted", "emitted", reply.get("refused"), False)
            return
        rid = reply["request_id"]
        _sender, message = self.withheld.pop(rid)
        self.call(receiver, {"op": "receive", "message": message, "hold": hold})
        if hold:
            self.last_held_ask = (asker, rid)
            self.check(n, "held: no response", None, self.response_to(rid))
            return
        self.approve_if_held(receiver, rid)
        response = self.response_to(rid)
        results = {
            r["claim_id"]: r["result"] for r in (response or {}).get("results", [])
        }
        for expected in step.get("expect_results", []):
            self.check(
                n,
                f"result of {expected['claim_id']}",
                expected["result"],
                results.get(expected["claim_id"]),
            )
        if "expect_status" in step:
            self.check(
                n,
                "session_status",
                step["expect_status"],
                (response or {}).get("session_status"),
            )
        self.forbid(n, step, response)

    def step_expire_ask(self, n, step, spec):
        asker, rid = self.last_held_ask
        receiver = "B" if asker == "A" else "A"
        self.call(asker, {"op": "expire", "request_id": rid})
        # The deadline passes for the responder too: the question it holds
        # for a PROBE approval expires there (Section 16.3).
        self.call(receiver, {"op": "expire_received", "request_id": rid})

    def step_request_disclosure(self, n, step, spec):
        asker = spec["from"]
        receiver = "B" if asker == "A" else "A"
        reply = self.call(
            asker,
            {
                "op": "request_disclosure",
                "attribute": spec["attribute"],
                "purpose": spec["purpose"],
            },
            deliver=False,
        )
        if not reply["ok"]:
            self.check(
                n, "disclosure request emitted", "emitted", reply.get("refused"), False
            )
            return
        rid = reply["request_id"]
        if spec.get("undelivered"):
            self.last_disclosure = (asker, rid, True)
            return
        _sender, message = self.withheld.pop(rid)
        self.call(
            receiver,
            {"op": "receive", "message": message, "hold": bool(spec.get("hold"))},
        )
        if spec.get("hold"):
            self.last_disclosure = (asker, rid, False)
            return
        response = self.response_to(rid)
        if "expect_disclosure" in step:
            self.check(
                n,
                "disclosure status",
                step["expect_disclosure"],
                (response or {}).get("status"),
            )
        self.forbid(n, step, response)

    def step_release_disclosure(self, n, step, spec):
        asker, rid, undelivered = self.last_disclosure
        receiver = "B" if asker == "A" else "A"
        if undelivered:
            _sender, message = self.withheld.pop(rid)
            self.call(receiver, {"op": "receive", "message": message})
        else:
            self.call(receiver, {"op": "release", "request_id": rid})
        if "expect_disclosure" in step:
            self.check(
                n,
                "disclosure status",
                step["expect_disclosure"],
                (self.response_to(rid) or {}).get("status"),
            )

    def step_request_consent(self, n, step, spec):
        reply = self.call(
            spec["from"],
            {
                "op": "request_consent",
                "action": spec["action"],
                "scope": spec.get("scope", []),
            },
        )
        if self._expect_error(step, spec):
            self.check(n, "sender refuses to emit", True, not reply["ok"])
            return
        if not reply["ok"]:
            self.check(
                n, "consent request emitted", "emitted", reply.get("refused"), False
            )
            return
        if "expect_consent" in step:
            self.check(
                n,
                "consent status",
                step["expect_consent"],
                (self.response_to(reply["request_id"]) or {}).get("status"),
            )

    def step_principal_answers(self, n, step, spec):
        self.call(spec["role"], {"op": "principal_answers", "granted": spec["granted"]})

    def step_set_authority(self, n, step, spec):
        self.call(
            spec["role"],
            {"op": "set_authority", "level": spec["level"], "value": spec["value"]},
        )

    def step_qualify(self, n, step, spec):
        reply = self.call(spec["role"], {"op": "qualify"})
        self.check(
            n, f"{spec['role']} QUALIFIED", spec["expect"], reply.get("qualified")
        )

    def step_opportunities(self, n, step, spec):
        emitted = sum(
            1
            for s, m in self.transcript
            if s == spec["role"] and m["type"] == "Opportunity"
        )
        self.check(
            n, f"{spec['role']} Opportunities on the wire", spec["expect"], emitted
        )

    def _observe(self, n, spec, field):
        observed = self.call(spec["role"], {"op": "observe"}).get(field)
        expected = spec["expect"]
        accepted = expected if isinstance(expected, list) else [expected]
        self.check(
            n, f"{spec['role']} {field}", expected, observed, observed in accepted
        )

    def step_state(self, n, step, spec):
        self._observe(n, spec, "state")

    def step_status(self, n, step, spec):
        self._observe(n, spec, "status")

    def step_opportunity(self, n, step, spec):
        reply = self.call(spec["role"], {"op": "opportunity"})
        if not reply["ok"]:
            self.check(n, "opportunity built", "built", reply.get("refused"), False)
            return
        opportunity = reply["opportunity"]
        if "expect_contingent_on" in spec:
            self.check(
                n,
                "contingent_on",
                sorted(spec["expect_contingent_on"]),
                sorted(opportunity.get("contingent_on", [])),
            )
        if "expect_desired" in spec:
            # 0.2 draft (E-25): the desired claims each role asked, and how
            # many were answered compatible or conditionally compatible.
            self.check(
                n, "desired", spec["expect_desired"], opportunity.get("desired") or {}
            )
        self.forbid(n, spec, opportunity)

    def step_handoff(self, n, step, spec):
        emitter = spec["from"]
        recipient = "B" if emitter == "A" else "A"
        before = len(self.transcript)
        reply = self.call(emitter, {"op": "handoff", "target": spec["target"]})
        if self._expect_error(step, spec):
            self.check(n, "sender refuses to emit", True, not reply["ok"])
            return
        if not reply["ok"]:
            self.check(n, "handoff emitted", "emitted", reply.get("refused"), False)
            return
        if spec.get("expect_recipient_error"):
            # The refusal is what the scenario asks for, not a problem.
            self.problems = [p for p in self.problems if "rejected Handoff" not in p]
        recipient_closed = any(
            s == recipient
            and m["type"] == "SessionClose"
            and m.get("reason") == "unsupported"
            for s, m in self.transcript[before:]
        )
        if spec.get("expect_recipient_error"):
            self.check(n, "recipient refuses the Handoff", True, recipient_closed)
            return
        self.check(n, "recipient accepts the Handoff", False, recipient_closed)
        # 0.2 draft (E-16): a carried level without evidence is treated as
        # absent and reported in the recipient's close.
        handoff = next(
            (m for s, m in self.transcript[before:] if s == emitter and m["type"] == "Handoff"),
            None,
        )
        if handoff is None:
            return
        unevidenced = sorted(
            set(handoff.get("authorized_scope", [])) - set(handoff.get("evidence", {}))
        )
        if unevidenced:
            reported = next(
                (
                    sorted(m.get("ignored_scope", []))
                    for s, m in self.transcript[before:]
                    if s == recipient and m["type"] == "SessionClose"
                ),
                None,
            )
            self.check(n, "unevidenced levels reported", unevidenced, reported)

    def close(self) -> None:
        for peer in self.peers.values():
            peer.close()


def run(pairs: list[str], verbose: bool, only: str | None) -> int:
    failures = 0
    paths = sorted(SCENARIOS.glob("*.json")) + sorted(PROFILE_SCENARIOS.glob("*.json"))
    if only:
        paths = [p for p in paths if only in p.name]
    table: dict[str, dict[str, str]] = {}
    for path in paths:
        scenario = json.loads(path.read_text())
        for pair in pairs:
            r = Run(scenario, pair)
            try:
                r.run()
                error = None
            except Exception as exc:  # noqa: BLE001 - reported, not hidden
                error = f"{type(exc).__name__}: {exc}"
            finally:
                r.close()
            bad = [c for c in r.checks if not c[2]]
            ok = not bad and not error and not r.problems
            failures += not ok
            table.setdefault(path.stem, {})[pair] = "pass" if ok else "FAIL"
            print(
                f"{'PASS' if ok else 'FAIL'} {pair} {path.stem} "
                f"({len(r.checks) - len(bad)}/{len(r.checks)} checks, {len(r.transcript)} messages)"
            )
            for step, what, _, expected, observed in bad:
                print(
                    f"     step {step} {what}: expected {expected!r}, observed {observed!r}"
                )
            for problem in r.problems:
                print(f"     {problem}")
            if error:
                print(f"     error: {error}")
            if verbose or not ok:
                for sender, message in r.transcript if verbose else []:
                    print(f"       {sender} -> {json.dumps(message)}")

    def tally(names: set[str]) -> str:
        runs = [v for k, row in table.items() if k in names for v in row.values()]
        return f"{runs.count('pass')}/{len(runs)}"

    corpus = {p.stem for p in paths if p.parent == SCENARIOS}
    by_profile: dict[str, set[str]] = {}
    for p in paths:
        if p.parent == PROFILE_SCENARIOS:
            profile_id = json.loads(p.read_text()).get("profile", "core")
            by_profile.setdefault(profile_id.rsplit(".", 1)[-1], set()).add(p.stem)
    summary = {
        "pairs": pairs,
        "scenarios": len(paths),
        "runs_passed": {
            "corpus_0.1": tally(corpus - DRAFT_02),
            "corpus_0.2_draft": tally(corpus & DRAFT_02),
            **{name: tally(stems) for name, stems in sorted(by_profile.items())},
        },
        "failed_runs": failures,
    }
    print(json.dumps(summary))
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", action="append", choices=PAIRS)
    parser.add_argument("--scenario")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    return run(args.pair or PAIRS, args.verbose, args.scenario)


if __name__ == "__main__":
    sys.exit(main())

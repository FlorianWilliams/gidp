"""Interpreter for the conformance corpus (`conformance/scenarios/*.json`).

The corpus is implementation-independent; this module is the *reference
implementation's* interpreter for it. An independent implementation writes
its own (the grammar is documented in `conformance/README.md`), and the
corpus is the contract between the two.

The interpreter maps each step onto the public Agent API and asserts the
scenario's expectations. It touches nothing private, by intent: if a
scenario cannot be expressed through the public API, that is a finding
about the API.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from gidp.agent import Agent
from gidp.objects import (
    NEVER,
    AuthoritySpec,
    Claim,
    ConditionalInterest,
    DisclosureClass,
    DisclosurePolicy,
    StandingInterest,
)
from gidp.session import Phase, ProtocolError
from gidp.vocab import (
    Authority,
    AuthorityValue,
    ConsentAction,
    Gate,
    SessionState,
    SessionStatus,
    Surface,
)

CORPUS = Path(__file__).resolve().parents[2] / "conformance" / "scenarios"


def _class_of(spec: str) -> DisclosureClass:
    if spec == "never":
        return NEVER
    if spec == "evaluation_only":
        return DisclosureClass(surface=Surface.LOCAL)
    surface, _, gate = spec.partition("/")
    return DisclosureClass(
        surface=Surface(surface),
        gate=Gate(gate) if gate else Gate.NONE,
    )


def _authority_value(value: Any) -> AuthorityValue:
    # The grammar writes `true` / `false` as JSON booleans (E-04);
    # `approval_required` is the only string.
    if isinstance(value, bool):
        return AuthorityValue.TRUE if value else AuthorityValue.FALSE
    return AuthorityValue(value)


def _target_ref(target: Any) -> str:
    # Section 14.7: a target is an object; the corpus uses protocol targets,
    # whose protocol_ref is what a handoff consent's scope names (E-03).
    assert isinstance(target, dict) and target["kind"] == "protocol", target
    return str(target["protocol_ref"])


def _build_agent(name: str, setup: dict[str, Any]) -> Agent:
    policy = {k: _class_of(v) for k, v in setup.get("policy", {}).items()}
    if "conditional_on_policy" in setup:
        policy["conditional_on"] = _class_of(setup["conditional_on_policy"])
    interest = ConditionalInterest(
        action="consider",
        conditions=dict(setup.get("conditions", {})),
        conditional_on=list(setup.get("conditional_on", [])),
        taxonomies=dict(setup.get("hierarchies", {})),
    )
    authority = AuthoritySpec(
        levels={
            Authority[level]: _authority_value(value)
            for level, value in setup.get("authority", {}).items()
        }
    )
    agent = Agent(
        ref=f"agent:{name}",
        standing_interest=StandingInterest(
            id=f"local:si-{name}",
            principal_ref=f"local:p-{name}",
            interest=interest,
            disclosure_policy=DisclosurePolicy(attributes=policy),
            authority=authority,
        ),
        pre_approved=set(setup.get("pre_approved", [])),
    )
    return agent


def _check(step: dict, payload, label: str) -> None:
    serialised = payload.model_dump_json()
    for needle in step.get("forbid_substrings", []):
        assert needle not in serialised, (
            f"{label}: forbidden substring {needle!r} appears on the wire"
        )


class Corpus:
    def __init__(self, scenario: dict[str, Any]):
        self.name = scenario["scenario"]
        setup = scenario["setup"]
        self.agents = {name: _build_agent(name, spec) for name, spec in setup.items()}
        self._required = {
            name: spec.get("required_dimensions", []) for name, spec in setup.items()
        }
        self.pending_disclosure: tuple | None = None
        self.pending_consent: tuple | None = None
        self.held_ask: tuple | None = None
        self.transitions = {name: 0 for name in self.agents}

    def run(self, steps: list[dict]) -> None:
        for i, step in enumerate(steps):
            self._step(step, f"step {i}: {next(iter(step))}")

    # -- steps -------------------------------------------------------------

    def _step(self, step: dict, label: str) -> None:
        a, b = self.agents["A"], self.agents["B"]

        if "open" in step:
            spec = step["open"]
            opened = a.open_session(
                f"corpus-{self.name}",
                purpose=spec["purpose"],
                max_depth=Surface(spec.get("max_depth", "session")),
            )
            a.confirm_accept(b.handle_session_open(opened))
            for name, dims in self._required.items():
                self.agents[name].session.required_dimensions = set(dims)
            return

        if "ask" in step:
            spec = step["ask"]
            asker = self.agents[spec["from"]]
            answerer = b if asker is a else a
            claims = [Claim(**c) for c in spec["claims"]]
            if step.get("expect_error") or spec.get("expect_error"):
                # The sender's own implementation refuses to emit (14.3).
                with pytest.raises(ProtocolError):
                    asker.ask(claims)
                return
            request = asker.ask(claims)
            if spec.get("hold"):
                # The responder receives the question and holds it for a
                # PROBE approval (Section 16.3): no response is produced,
                # and the holder records the unanswered propositions.
                assert answerer.handle_compatibility_request(request) is None, (
                    f"{label}: the responder answered a question it should hold"
                )
                self.held_ask = (asker, answerer, request)
                return
            response = answerer.handle_compatibility_request(request)
            if response is None:
                # Held for a PROBE approval the scenario does not exercise:
                # the Principal approves and the answer is terminal.
                response = answerer.principal_answers_probe(request, approved=True)
            asker.receive_compatibility_response(response, request)
            _check(step, response, label)
            by_id = {o.claim_id: o.result.value for o in response.results}
            for expected in step.get("expect_results", []):
                got = by_id.get(expected["claim_id"])
                assert got == expected["result"], (
                    f"{label}: claim {expected['claim_id']} -> {got}, "
                    f"expected {expected['result']}"
                )
            if "expect_status" in step:
                assert response.session_status.value == step["expect_status"], (
                    f"{label}: reported status {response.session_status.value}, "
                    f"expected {step['expect_status']}"
                )
            return

        if "expire_ask" in step:
            asker, answerer, request = self.held_ask
            self.held_ask = None
            asker.session.expire_request(
                request.request_id,
                claim_ids=[c.claim_id for c in request.claims],
            )
            return

        if "request_disclosure" in step:
            spec = step["request_disclosure"]
            asker = self.agents[spec["from"]]
            answerer = b if asker is a else a
            request = asker.request_disclosure(spec["attribute"], purpose=spec["purpose"])
            if spec.get("undelivered"):
                # The request leaves the sender and is still in transit:
                # the other side never sees it.
                return
            if spec.get("hold"):
                self.pending_disclosure = (asker, answerer, request)
                return
            response = answerer.handle_disclosure_request(request)
            asker.session.record_disclosure(response)
            _check(step, response, label)
            if "expect_disclosure" in step:
                assert response.status.value == step["expect_disclosure"], (
                    f"{label}: disclosure {response.status.value}, "
                    f"expected {step['expect_disclosure']}"
                )
            return

        if "release_disclosure" in step:
            asker, answerer, request = self.pending_disclosure
            self.pending_disclosure = None
            response = answerer.handle_disclosure_request(request)
            asker.session.record_disclosure(response)
            if "expect_disclosure" in step:
                assert response.status.value == step["expect_disclosure"]
            return

        if "request_consent" in step:
            spec = step["request_consent"]
            asker = self.agents[spec["from"]]
            answerer = b if asker is a else a
            if step.get("expect_error") or spec.get("expect_error"):
                with pytest.raises(ProtocolError):
                    asker.request_consent(ConsentAction(spec["action"]), spec["scope"])
                return
            request = asker.request_consent(ConsentAction(spec["action"]), spec["scope"])
            response = answerer.handle_consent_request(request)
            asker.record_consent(response)
            answerer.session.record_consent(response, discharge=False)
            self.pending_consent = (asker, answerer, request)
            if "expect_consent" in step:
                assert response.status.value == step["expect_consent"], (
                    f"{label}: consent {response.status.value}, "
                    f"expected {step['expect_consent']}"
                )
            return

        if "principal_answers" in step:
            spec = step["principal_answers"]
            asker, answerer, request = self.pending_consent
            terminal = answerer.principal_answers_consent(request, granted=spec["granted"])
            asker.record_consent(terminal)
            answerer.session.record_consent(terminal, discharge=False)
            return

        if "qualify" in step:
            # E-08: `expect` is whether the side is QUALIFIED after this
            # step. This implementation triggers the transition here; one
            # that re-evaluates on its own may treat the step as a no-op.
            spec = step["qualify"]
            session = self.agents[spec["role"]].session
            if session.qualify():
                self.transitions[spec["role"]] += 1
            got = session.phase is Phase.QUALIFIED
            assert got is spec["expect"], (
                f"{label}: QUALIFIED after qualify -> {got}, expected {spec['expect']}"
            )
            return

        if "opportunities" in step:
            # Qualification is reached at most once (17.2), and the
            # initiator's transition and its Opportunity are one event:
            # the count of transitions is the count of emissions.
            spec = step["opportunities"]
            got = self.transitions[spec["role"]]
            assert got == spec["expect"], (
                f"{label}: {got} Opportunities emitted, expected {spec['expect']}"
            )
            return

        if "set_authority" in step:
            # The Principal changes a delegation mid-session. Local: nothing
            # crosses the wire.
            spec = step["set_authority"]
            levels = self.agents[spec["role"]].standing_interest.authority.levels
            levels[Authority[spec["level"]]] = _authority_value(spec["value"])
            return

        if "state" in step:
            spec = step["state"]
            got = self.agents[spec["role"]].session.state
            accepted = spec["expect"] if isinstance(spec["expect"], list) else [spec["expect"]]
            assert got in {SessionState[name] for name in accepted}, (
                f"{label}: state {got}, expected {spec['expect']}"
            )
            return

        if "status" in step:
            spec = step["status"]
            got = self.agents[spec["role"]].session.status()
            assert got is SessionStatus(spec["expect"]), (
                f"{label}: status {got.value}, expected {spec['expect']}"
            )
            return

        if "opportunity" in step:
            spec = step["opportunity"]
            from datetime import UTC, datetime, timedelta

            opportunity = self.agents[spec["role"]].session.build_opportunity(
                structure="corpus",
                expires_at=datetime.now(UTC) + timedelta(minutes=15),
                identity_status={},
            )
            _check(step, opportunity, label)
            if "expect_contingent_on" in step:
                assert opportunity.contingent_on == spec["expect_contingent_on"], (
                    f"{label}: contingent_on {opportunity.contingent_on}, "
                    f"expected {spec['expect_contingent_on']}"
                )
            return

        if "handoff" in step:
            spec = step["handoff"]
            agent = self.agents[spec["from"]]
            if step.get("expect_error") or spec.get("expect_error"):
                with pytest.raises(ProtocolError):
                    agent.handoff(_target_ref(spec["target"]))
                return
            handoff = agent.handoff(_target_ref(spec["target"]))
            other = b if agent is a else a
            if spec.get("expect_recipient_error"):
                from gidp.vocab import CloseReason

                with pytest.raises(ProtocolError):
                    other.receive_handoff(handoff)
                # 0.1's recipient rule: close unsupported, ending the wait;
                # the emitter moves HANDED_OFF -> CLOSED on the close.
                other.session.close(CloseReason.UNSUPPORTED)
                agent.session.close(CloseReason.UNSUPPORTED)
                return
            signal = other.receive_handoff(handoff)
            if signal is not None:
                agent.session.record_close(signal)
            return

        raise AssertionError(f"{label}: unknown step {step!r}")


def scenarios():
    return sorted(CORPUS.glob("*.json"))


def run_scenario(path: Path) -> None:
    scenario = json.loads(path.read_text())
    Corpus(scenario).run(scenario["steps"])

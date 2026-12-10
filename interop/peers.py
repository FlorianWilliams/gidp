"""Two GIDP peers behind one line protocol, for the cross-implementation harness.

`TsPeer` runs the TypeScript implementation (`impl-ts/interop/peer.ts`) as a
child process and talks to it over standard input and output, one JSON
object per line. `PyPeer` wraps the reference implementation (`impl/gidp`)
in the same commands, in process. The harness (`run.py`) sees only JSON
wire objects: it never hands one implementation's objects to the other.

The reference implementation is a library whose caller routes each message
to the right method and records responses on both sides; `PyPeer` is that
caller, written after `impl/tests/corpus_runner.py`, which is the reference's
own documented use of its API. Where the reference leaves a duty to its
caller, `PyPeer` takes the choices below and nothing else:

- the initiator emits its Opportunity on the transition that qualifies it
  (Section 14.6), with `structure` set to the session's purpose;
- an incoming object the reference refuses closes the session with reason
  `unsupported`, the recipient rule of Section 17.2;
- identity_status in the Opportunity is the latest `reveal_identity`
  consent answer in each direction, `not_requested` before any;
- an object that arrives after this side has closed the session is
  discarded, as the TypeScript implementation does (closes may cross);
- a side whose session reaches `incompatible`, by answering or by being
  answered, closes it, and the requester sends the SessionClose (Section
  17.2, table row `session_status reaches incompatible`). The reference
  models the transition (`Session.fail_incompatible`) and leaves taking it
  to its caller; nothing in the repository took it (E-19).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "impl"))
sys.path.insert(0, str(ROOT / "impl" / "tests"))

from corpus_runner import _authority_value, _build_agent  # noqa: E402
from gidp.objects import (  # noqa: E402
    Claim,
    CompatibilityRequest,
    CompatibilityResponse,
    ConsentRequest,
    ConsentResponse,
    DisclosureRequest,
    DisclosureResponse,
    Handoff,
    Opportunity,
    SessionAccept,
    SessionClose,
    SessionOpen,
)
from gidp.session import Phase, ProtocolError  # noqa: E402
from gidp.vocab import (  # noqa: E402
    Authority,
    CloseReason,
    ConsentAction,
    Feature,
    SessionStatus,
    Surface,
)

MODELS = {
    cls.__name__: cls
    for cls in (
        SessionOpen,
        SessionAccept,
        CompatibilityRequest,
        CompatibilityResponse,
        DisclosureRequest,
        DisclosureResponse,
        ConsentRequest,
        ConsentResponse,
        Opportunity,
        Handoff,
        SessionClose,
    )
}


def _wire(message: Any) -> dict[str, Any]:
    return message.model_dump(mode="json", exclude_none=True)


class Refused(Exception):
    """The implementation refused a local command (it emitted nothing)."""


class TsPeer:
    name = "ts"

    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            [
                "node",
                "--no-warnings",
                "--experimental-strip-types",
                str(ROOT / "impl-ts" / "interop" / "peer.ts"),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def call(self, cmd: dict[str, Any]) -> dict[str, Any]:
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(json.dumps(cmd) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("TypeScript peer exited")
        return json.loads(line)

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=10)


class PyPeer:
    name = "py"

    def __init__(self) -> None:
        self.agent = None
        self.role = "A"
        self.setup: dict[str, Any] = {}
        self.purpose = ""
        self.sent: dict[str, Any] = {}
        self.held_probes: dict[str, CompatibilityRequest] = {}
        self.held_disclosures: dict[str, DisclosureRequest] = {}
        self.consents_in: list[ConsentRequest] = []
        self.opportunities = 0
        self.identity = {"initiator": "not_requested", "responder": "not_requested"}

    # -- line protocol ----------------------------------------------------

    def call(self, cmd: dict[str, Any]) -> dict[str, Any]:
        out: list[Any] = []
        notes: list[str] = []
        try:
            result = getattr(self, "op_" + cmd["op"])(cmd, out, notes) or {}
            reply = {"ok": True, **result}
        except (ProtocolError, Refused) as error:
            reply = {"ok": False, "refused": str(error)}
        reply["out"] = [_wire(m) for m in out if m is not None]
        reply["notes"] = notes
        return reply

    def close(self) -> None:
        pass

    # -- helpers ------------------------------------------------------------

    @property
    def session(self):
        assert self.agent is not None and self.agent.session is not None
        return self.agent.session

    def _mine(self) -> str:
        return "initiator" if self.role == "A" else "responder"

    def _peer(self) -> str:
        return "responder" if self.role == "A" else "initiator"

    def _send(self, out: list, message: Any) -> Any:
        if hasattr(message, "request_id"):
            self.sent[message.request_id] = message
        out.append(message)
        return message

    def _close_unsupported(self, out: list, request_ref: str | None = None) -> None:
        self.session.close(CloseReason.UNSUPPORTED)
        out.append(
            SessionClose(
                session_id=self.session.session_id,
                reason=CloseReason.UNSUPPORTED,
                request_ref=request_ref,
                expires_at=datetime.now(UTC) + timedelta(minutes=15),
            )
        )

    def _apply_required_dimensions(self) -> None:
        dims = self.setup.get("required_dimensions", [])
        if dims and self.agent is not None and self.agent.session is not None:
            self.session.required_dimensions = set(dims)

    # -- commands -----------------------------------------------------------

    def op_init(self, cmd, out, notes):
        self.role = cmd["role"]
        self.setup = cmd.get("setup", {})
        self.agent = _build_agent(self.role, self.setup)
        manifest = cmd.get("profile")
        if manifest:
            self.agent.profiles = {manifest["profile"]["id"]: manifest}
            if cmd.get("profile_role"):
                # E-20: the side this Agent takes under the profile.
                self.agent.profile_roles[manifest["profile"]["id"]] = cmd[
                    "profile_role"
                ]

    def op_open(self, cmd, out, notes):
        self.purpose = cmd["purpose"]
        message = self.agent.open_session(
            f"interop-{cmd.get('name', 'session')}",
            purpose=cmd["purpose"],
            max_depth=Surface(cmd.get("max_depth", "session")),
            profile=cmd.get("profile_id", "core"),
            features=[Feature(f) for f in cmd.get("features", [])],
        )
        self._send(out, message)
        self._apply_required_dimensions()

    def op_ask(self, cmd, out, notes):
        request = self.agent.ask([Claim(**c) for c in cmd["claims"]])
        self._send(out, request)
        return {"request_id": request.request_id}

    def op_request_disclosure(self, cmd, out, notes):
        request = self.agent.request_disclosure(
            cmd["attribute"], purpose=cmd["purpose"]
        )
        self._send(out, request)
        return {"request_id": request.request_id}

    def op_request_consent(self, cmd, out, notes):
        request = self.agent.request_consent(
            ConsentAction(cmd["action"]), cmd.get("scope", [])
        )
        self._send(out, request)
        return {"request_id": request.request_id}

    def op_receive(self, cmd, out, notes):
        data = cmd["message"]
        model = MODELS.get(data.get("type"))
        if model is None:
            raise Refused(f"unknown type {data.get('type')!r}")
        message = model.model_validate(data)
        if self.agent.session is not None and self.session.phase is Phase.CLOSED:
            notes.append(f"ignored {message.type}: session already closed")
            return
        try:
            self._receive(message, bool(cmd.get("hold")), out, notes)
        except ProtocolError as error:
            notes.append(f"rejected {message.type}: {error}")
            if (
                self.agent.session is not None
                and self.session.phase is not Phase.CLOSED
            ):
                self._close_unsupported(out, getattr(message, "request_id", None))

    def _receive(self, m, hold: bool, out, notes) -> None:
        agent = self.agent
        if isinstance(m, SessionOpen):
            self.purpose = m.purpose
            reply = agent.handle_session_open(m)
            out.append(reply)
            self._apply_required_dimensions()
        elif isinstance(m, SessionAccept):
            agent.confirm_accept(m)
        elif isinstance(m, CompatibilityRequest):
            response = agent.handle_compatibility_request(m)
            if response is None:
                self.held_probes[m.request_id] = m
            else:
                self._answered(out, response)
        elif isinstance(m, CompatibilityResponse):
            agent.receive_compatibility_response(m, self.sent.get(m.request_ref))
            if self._incompatible(m):
                self.session.fail_incompatible()
                out.append(
                    SessionClose(
                        session_id=self.session.session_id,
                        reason=CloseReason.INCOMPATIBLE,
                        expires_at=datetime.now(UTC) + timedelta(minutes=15),
                    )
                )
        elif isinstance(m, DisclosureRequest):
            if hold:
                self.held_disclosures[m.request_id] = m
                return
            out.append(agent.handle_disclosure_request(m))
        elif isinstance(m, DisclosureResponse):
            self.session.record_disclosure(m)
        elif isinstance(m, ConsentRequest):
            response = agent.handle_consent_request(m)
            self.session.record_consent(response, discharge=False)
            self.consents_in.append(m)
            if m.action is ConsentAction.REVEAL_IDENTITY:
                self.identity[self._mine()] = response.status.value
            out.append(response)
        elif isinstance(m, ConsentResponse):
            request = self.sent.get(m.request_ref)
            agent.record_consent(m)
            if request is not None and request.action is ConsentAction.REVEAL_IDENTITY:
                self.identity[self._peer()] = m.status.value
        elif isinstance(m, Opportunity):
            notes.append("Opportunity received (the reference keeps no state for it)")
        elif isinstance(m, Handoff):
            signal = agent.receive_handoff(m)
            if signal is not None:
                out.append(signal)
        elif isinstance(m, SessionClose):
            self.session.record_close(m)

    def _incompatible(self, response: Any) -> bool:
        return (
            getattr(response, "session_status", None) is SessionStatus.INCOMPATIBLE
            or self.session.status() is SessionStatus.INCOMPATIBLE
        )

    def _answered(self, out: list, response: Any) -> None:
        """Send a compatibility answer; an answer that reports `incompatible`
        closes this side's session (the requester sends the close)."""
        out.append(response)
        if isinstance(response, CompatibilityResponse) and self._incompatible(response):
            self.session.fail_incompatible()

    def op_held(self, cmd, out, notes):
        rid = cmd["request_id"]
        return {"held": rid in self.held_probes or rid in self.held_disclosures}

    def op_approve(self, cmd, out, notes):
        rid = cmd["request_id"]
        if rid in self.held_probes:
            response = self.agent.principal_answers_probe(
                self.held_probes.pop(rid), approved=cmd["granted"]
            )
            if response is not None:
                self._answered(out, response)
            return
        raise Refused(f"no held request {rid!r}")

    def op_release(self, cmd, out, notes):
        request = self.held_disclosures.pop(cmd["request_id"])
        out.append(self.agent.handle_disclosure_request(request))

    def op_principal_answers(self, cmd, out, notes):
        if not self.consents_in:
            raise Refused("no consent awaiting the Principal")
        request = self.consents_in[-1]
        terminal = self.agent.principal_answers_consent(request, granted=cmd["granted"])
        self.session.record_consent(terminal, discharge=False)
        if request.action is ConsentAction.REVEAL_IDENTITY:
            self.identity[self._mine()] = terminal.status.value
        out.append(terminal)

    def op_expire(self, cmd, out, notes):
        request = self.sent[cmd["request_id"]]
        self.session.expire_request(
            request.request_id,
            claim_ids=[c.claim_id for c in getattr(request, "claims", [])],
        )

    def op_expire_received(self, cmd, out, notes):
        # A held question whose deadline passed: no answer follows, and the
        # proposition stays unanswered on this side (Section 16.3).
        rid = cmd["request_id"]
        self.held_probes.pop(rid, None)
        self.agent._held_probes.pop(rid, None)

    def op_set_authority(self, cmd, out, notes):
        levels = self.agent.standing_interest.authority.levels
        levels[Authority[cmd["level"]]] = _authority_value(cmd["value"])

    def op_qualify(self, cmd, out, notes):
        if self.session.qualify() and self.session.is_initiator:
            out.append(self._build_opportunity())
            self.opportunities += 1
        return {"qualified": self.session.phase is Phase.QUALIFIED}

    def _build_opportunity(self) -> Opportunity:
        return self.session.build_opportunity(
            structure=self.purpose,
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
            identity_status=dict(self.identity),
        )

    def op_observe(self, cmd, out, notes):
        if self.agent is None or self.agent.session is None:
            return {"state": "NO_SESSION"}
        state = self.session.state
        return {
            "state": state.value if state else None,
            "status": self.session.status().value,
            "qualified": self.session.phase is Phase.QUALIFIED,
            "opportunities_emitted": self.opportunities,
        }

    def op_opportunity(self, cmd, out, notes):
        return {"opportunity": _wire(self._build_opportunity())}

    def op_handoff(self, cmd, out, notes):
        target = cmd["target"]
        if not (isinstance(target, dict) and target.get("kind") == "protocol"):
            raise Refused("only protocol targets are supported")
        out.append(self.agent.handoff(target["protocol_ref"]))


def make(name: str):
    return {"py": PyPeer, "ts": TsPeer}[name]()

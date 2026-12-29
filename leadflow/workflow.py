from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import asdict
from typing import Any

from leadflow.crm import CRM, IdentityConflict, now
from leadflow.llm import Qualifier, ExtractionError
from leadflow.models import EvidenceQualification, LeadEvent, Status
from leadflow.scoring import Decision, decide, validate_evidence, OPT_OUT, SENSITIVE, INJECTION

MAX_MESSAGES = 3
DEMO_SLOTS = {"slot a":"Tuesday 10:00 IST (simulated)", "slot b":"Thursday 15:00 IST (simulated)"}
BOOKING_REPLY = re.compile(r"\b(slot [ab])\b.*\b(teams|google meet)\b|\b(teams|google meet)\b.*\b(slot [ab])\b", re.I)


def mask(value: str) -> str:
    value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]+", "[email]", value)
    return re.sub(r"\+?\d[\d\s()-]{6,}\d", "[number]", value)


def safe_template(action: str, qualification: EvidenceQualification) -> str | None:
    if action == "book_conversation":
        return ("Thanks for reaching out about our services. Demo calendar only: would you prefer Microsoft Teams or Google Meet? "
                "Choose Slot A (Tuesday 10:00 IST) or Slot B (Thursday 15:00 IST). No real appointment is created.")
    if action == "personalized_follow_up":
        # No arbitrary text or unverified claim from the model is interpolated.
        if qualification.budget_status == "unclear":
            return "Thanks for your enquiry. Could you share your estimated project budget and preferred start date?"
        return "Thanks for sharing your project requirements. Could you tell us when you would like to start?"
    if action == "clarify":
        return "Thanks for your message. What service do you need, and when would you like to get started?"
    return None


def conservative() -> EvidenceQualification:
    return EvidenceQualification(need=None,budget=None,timeline=None,decision_maker=None,
        company=None,location=None,fit="unknown",budget_status="unclear",urgency="unknown",
        authority="unknown",evidence_fit=None,evidence_budget=None,evidence_urgency=None,
        evidence_authority=None,sensitive=False,opted_out=False,confidence=0)


class Workflow:
    """Deterministic orchestration around the LLM qualification agent.

    The SQLite outbox is the simulated delivery mechanism. Decision, audit,
    outbox and processed marker commit in the same transaction.
    """
    def __init__(self, crm: CRM, qualifier: Qualifier):
        self.crm, self.qualifier = crm, qualifier
        with crm._connect() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS processed (
                source TEXT NOT NULL, event_id TEXT NOT NULL, result TEXT NOT NULL,
                PRIMARY KEY(source,event_id)
            );
            CREATE TABLE IF NOT EXISTS outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL REFERENCES leads(id),
                source TEXT NOT NULL,event_id TEXT NOT NULL,action TEXT NOT NULL,
                message TEXT, state TEXT NOT NULL, created_at TEXT NOT NULL,
                UNIQUE(source,event_id,action)
            );
            CREATE TABLE IF NOT EXISTS meetings (
                lead_id TEXT PRIMARY KEY REFERENCES leads(id), slot TEXT NOT NULL,
                platform TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS error_queue (
                source TEXT NOT NULL,event_id TEXT NOT NULL,stage TEXT NOT NULL,
                failure TEXT NOT NULL,attempts INTEGER NOT NULL,created_at TEXT NOT NULL,
                PRIMARY KEY(source,event_id,stage)
            );
            """)

    def _enqueue_error(self,event:LeadEvent,stage:str,error:str,attempts:int) -> None:
        with self.crm._connect() as conn:
            conn.execute("""INSERT INTO error_queue VALUES(?,?,?,?,?,?)
                ON CONFLICT(source,event_id,stage) DO UPDATE SET failure=excluded.failure,
                attempts=error_queue.attempts+excluded.attempts""",
                         (event.source,event.event_id,stage,error,attempts,now()))

    def _commit(self, event:LeadEvent, lead_id:str, q:EvidenceQualification,
                decision:Decision, model:str, version:str, usage:dict, elapsed:float) -> dict:
        with self.crm._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            previous=conn.execute("SELECT result FROM processed WHERE source=? AND event_id=?",
                                  (event.source,event.event_id)).fetchone()
            if previous:
                return {**json.loads(previous["result"]),"duplicate_event":True}
            row=conn.execute("SELECT * FROM leads WHERE id=?",(lead_id,)).fetchone()
            action=decision.action
            booking=BOOKING_REPLY.search(event.message)
            prior_hot=conn.execute("SELECT 1 FROM outbox WHERE lead_id=? AND action='book_conversation'",(lead_id,)).fetchone()
            status=Status(row["status"])
            if status == Status.OPTED_OUT or action == "opt_out":
                action="opt_out"
                target=Status.OPTED_OUT
            elif status==Status.FOLLOW_UP_SENT and prior_hot and booking and action not in {"handover","opt_out"}:
                slot,platform=(booking.group(1),booking.group(2)) if booking.group(1) else (booking.group(4),booking.group(3))
                conn.execute("INSERT OR IGNORE INTO meetings VALUES(?,?,?,?,?)",
                             (lead_id,DEMO_SLOTS[slot.casefold()],platform,"simulated_booked",now()))
                action="meeting_booked"
                target=Status.CLOSED
            elif status in {Status.HANDED_OVER, Status.CLOSED}:
                action="handover" if status==Status.HANDED_OVER else "park"
                target=status
            else:
                count=conn.execute("SELECT COUNT(*) FROM outbox WHERE lead_id=? AND message IS NOT NULL",
                                   (lead_id,)).fetchone()[0]
                if action in {"book_conversation","personalized_follow_up","clarify"} and count>=MAX_MESSAGES:
                    action="handover"
                if action=="handover":
                    target=Status.HANDED_OVER
                elif action=="park":
                    target=Status.CLOSED
                elif action=="clarify":
                    # One clarification. A low-confidence lead is visible to a
                    # human immediately, even if the prospect replies later.
                    prior=conn.execute("SELECT 1 FROM outbox WHERE lead_id=? AND action='clarify'",(lead_id,)).fetchone()
                    if prior:
                        action="handover"
                        target=Status.HANDED_OVER
                    else:
                        target=Status.QUALIFYING
                else:
                    target=Status.FOLLOW_UP_SENT
            if status != target:
                # Reuse the status transition table and explicitly record every
                # intermediate state rather than bypassing it.
                from leadflow.crm import ALLOWED
                if target in {Status.OPTED_OUT,Status.HANDED_OVER} or action=="meeting_booked":
                    path=[target]
                elif status in {Status.NEW,Status.FOLLOW_UP_SENT} and target != Status.QUALIFYING:
                    path=[Status.QUALIFYING,Status.SCORED,target]
                elif status==Status.QUALIFYING and target not in {Status.QUALIFYING,Status.HANDED_OVER,Status.OPTED_OUT}:
                    path=[Status.SCORED,target]
                else:
                    path=[target]
                for step in path:
                    if step==status:
                        continue
                    if step not in ALLOWED[status]:
                        raise ValueError(f"Invalid transition {status}->{step}")
                    self.crm._history(conn,lead_id,"status_changed",{"from":status,"to":step})
                    status=step
            message=safe_template(action,q)
            # Store a demo appointment record; no real calendar event is created.
            if action=="meeting_booked":
                # Booking acknowledgement is capped like every other outbound.
                count=conn.execute("SELECT COUNT(*) FROM outbox WHERE lead_id=? AND message IS NOT NULL",(lead_id,)).fetchone()[0]
                if count<MAX_MESSAGES:
                    message="Demo only: your selected consultation slot was recorded. No real invite was sent."
            owner="human" if target==Status.HANDED_OVER or action=="clarify" else "automation"
            if action=="clarify":
                conn.execute("INSERT OR IGNORE INTO outbox(lead_id,source,event_id,action,message,state,created_at) VALUES(?,?,?,?,?,?,?)",
                             (lead_id,event.source,event.event_id,"review_low_confidence",None,"pending_review",now()))
            conn.execute("""UPDATE leads SET extracted_fields=?,score=?,reason=?,confidence=?,
                        status=?,owner=?,updated_at=? WHERE id=?""",
                         (q.model_dump_json(),decision.score,decision.reason,decision.confidence,
                          target,owner,now(),lead_id))
            if message or action=="handover":
                conn.execute("""INSERT OR IGNORE INTO outbox(lead_id,source,event_id,action,message,state,created_at)
                            VALUES(?,?,?,?,?,?,?)""",
                             (lead_id,event.source,event.event_id,action,message,
                              "simulated_sent" if message else "pending_review",now()))
            audit={"source":event.source,"input":mask(event.message),
                   "model_output":{k: mask(v) if isinstance(v,str) else v for k,v in q.model_dump().items()},
                   "model":model,"prompt_version":version,"decision":asdict(decision),"action":action}
            self.crm._history(conn,lead_id,"decision",audit)
            result={"lead_id":lead_id,"score":decision.score,"action":action,
                    "status":target,"confidence":decision.confidence,"reason":decision.reason,
                    "fields":q.model_dump(),"usage":usage,"latency_seconds":elapsed,
                    "model":model,"prompt_version":version,"duplicate_event":False}
            conn.execute("INSERT INTO processed VALUES(?,?,?)",
                         (event.source,event.event_id,json.dumps(result)))
            return result

    def process(self,event:LeadEvent) -> dict[str,Any]:
        start=time.perf_counter()
        lead_id=None
        # Retry transient SQLite writes; do not retry identity conflicts.
        for attempt in range(1,4):
            try:
                lead_id,_=self.crm.capture(event)
                break
            except IdentityConflict:
                self._enqueue_error(event,"capture","identity_conflict",1)
                return {"score":None,"action":"handover","status":"identity_conflict","duplicate_event":False}
            except sqlite3.OperationalError:
                if attempt==3:
                    try: self._enqueue_error(event,"capture","crm_write_failed",attempt)
                    except sqlite3.Error: pass
                    raise
                time.sleep(.05*attempt)
        assert lead_id is not None
        with self.crm._connect() as conn:
            previous=conn.execute("SELECT result FROM processed WHERE source=? AND event_id=?",
                                  (event.source,event.event_id)).fetchone()
        if previous:
            return {**json.loads(previous["result"]),"duplicate_event":True}
        # A matching enquiry from another channel is a distinct source event,
        # but the same person's identical message must not trigger a second follow-up.
        with self.crm._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            matching=conn.execute("""SELECT p.result FROM events e JOIN processed p
                ON e.source=p.source AND e.event_id=p.event_id
                WHERE e.lead_id=? AND e.message=? AND NOT (e.source=? AND e.event_id=?)
                AND julianday(e.received_at) >= julianday('now','-1 day')
                ORDER BY e.received_at DESC LIMIT 1""",
                (lead_id,event.message,event.source,event.event_id)).fetchone()
            if matching:
                # Preserve any current opt-out; a duplicate cannot resurrect a lead.
                result={**json.loads(matching["result"]),"duplicate_event":False,
                        "duplicate_message":True,"usage":{"input_tokens":0,"output_tokens":0,"attempts":0},
                        "latency_seconds":time.perf_counter()-start}
                current=conn.execute("SELECT status FROM leads WHERE id=?",(lead_id,)).fetchone()["status"]
                if current==Status.OPTED_OUT:
                    result.update(action="opt_out",status=Status.OPTED_OUT)
                conn.execute("INSERT OR IGNORE INTO processed VALUES(?,?,?)",
                             (event.source,event.event_id,json.dumps(result)))
                self.crm._history(conn,lead_id,"duplicate_message",{"source":event.source})
                return result
        q=conservative()
        model,version="policy","guardrails-v1"
        usage={"input_tokens":0,"output_tokens":0,"attempts":0}
        existing=self.crm.get(lead_id)
        forced=None
        if existing["status"]==Status.OPTED_OUT or OPT_OUT.search(event.message):
            forced="opt_out"
        elif existing["status"]==Status.HANDED_OVER or SENSITIVE.search(event.message) or INJECTION.search(event.message):
            forced="handover"
        elif existing["status"]==Status.FOLLOW_UP_SENT and BOOKING_REPLY.search(event.message):
            with self.crm._connect() as conn:
                prior=conn.execute("SELECT 1 FROM outbox WHERE lead_id=? AND action='book_conversation'",(lead_id,)).fetchone()
            if prior:
                q=EvidenceQualification.model_validate_json(existing["extracted_fields"])
                # Preserve prior qualification: the new message is a booking reply.
                model,version="policy","booking-v1"
                d=Decision(existing["score"] or "Hot",0,"Explicit simulated slot selection",existing["confidence"] or 0,{},"meeting_booked")
                return self._commit(event,lead_id,q,d,model,version,usage,time.perf_counter()-start)
            forced="handover"
        else:
            try:
                extraction=self.qualifier.qualify(event.message)
                q=validate_evidence(extraction.data,event.message)
                model,version=extraction.model,extraction.prompt_version
                usage={"input_tokens":extraction.input_tokens,"output_tokens":extraction.output_tokens,
                       "attempts":extraction.attempts}
            except ExtractionError as exc:
                self._enqueue_error(event,"qualification",str(exc),exc.attempts)
                forced="handover"
        d=decide(q,event)
        if forced:
            d=Decision(d.score,d.points,d.reason,d.confidence,d.signals,forced)
        for attempt in range(1,4):
            try:
                return self._commit(event,lead_id,q,d,model,version,usage,time.perf_counter()-start)
            except sqlite3.OperationalError:
                if attempt==3:
                    try: self._enqueue_error(event,"commit","crm_or_outbox_write_failed",attempt)
                    except sqlite3.Error: pass
                    raise
                time.sleep(.05*attempt)
        raise AssertionError("unreachable")

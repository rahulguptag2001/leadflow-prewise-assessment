"""Local webhook simulator. Never expose this development server publicly."""
from __future__ import annotations
import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from leadflow.adapters import normalize_instagram, normalize_website
from leadflow.crm import CRM
from leadflow.llm import OpenAIQualifier
from leadflow.workflow import Workflow


def create_app(workflow:Workflow|None=None)->FastAPI:
    if workflow is None:
        model=os.getenv("OPENAI_MODEL")
        if not model:
            raise ValueError("Set OPENAI_MODEL to a model available to your account")
        workflow=Workflow(CRM(os.getenv("LEADFLOW_DB","leadflow.sqlite")),
                          OpenAIQualifier(model,os.getenv("PROMPT_VERSION","v1-baseline")))
    app=FastAPI(title="LeadFlow synthetic webhook demo")
    @app.get("/health")
    def health():
        return {"status":"ok","mode":"synthetic_only"}
    @app.post("/webhooks/{source}")
    def capture(source:str,payload:dict[str,Any]):
        if source not in {"instagram","website"}:
            raise HTTPException(404,"Unknown source")
        try:
            normalize={"instagram":normalize_instagram,"website":normalize_website}[source]
            event=normalize(payload)
        except (KeyError,AttributeError,TypeError,ValidationError):
            raise HTTPException(422,"Invalid synthetic source payload") from None
        return workflow.process(event)
    @app.get("/leads/{lead_id}")
    def lead(lead_id:str):
        try:
            row=workflow.crm.get(lead_id)
        except LookupError:
            raise HTTPException(404,"Lead not found") from None
        # Display masked contact details in the demo response.
        row["email"]="[masked]" if row["email"] else None
        row["phone"]="[masked]" if row["phone"] else None
        return row
    @app.get("/review")
    def review():
        with workflow.crm._connect() as conn:
            return [dict(row) for row in conn.execute(
              "SELECT lead_id,action,state,created_at FROM outbox WHERE state='pending_review' ORDER BY id")]
    @app.get("/outbox")
    def outbox():
        with workflow.crm._connect() as conn:
            return [dict(row) for row in conn.execute("SELECT lead_id,action,message,state,created_at FROM outbox ORDER BY id")]
    @app.get("/meetings")
    def meetings():
        with workflow.crm._connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM meetings")]
    return app

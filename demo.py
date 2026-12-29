"""Live synthetic demo: run with OPENAI_API_KEY and OPENAI_MODEL set."""
from __future__ import annotations
import json,os,tempfile
from pathlib import Path

from evaluation.make_dataset import cases
from leadflow.adapters import normalize_instagram,normalize_website
from leadflow.crm import CRM
from leadflow.llm import OpenAIQualifier
from leadflow.workflow import Workflow

def main():
    model=os.environ.get("OPENAI_MODEL")
    if not model:
        raise SystemExit("Set OPENAI_MODEL first")
    with tempfile.TemporaryDirectory() as temp:
        flow=Workflow(CRM(Path(temp)/"demo.sqlite"),OpenAIQualifier(model))
        for id in ("H01","W01","C01","X01"):
            case=next(c for c in cases if c["id"]==id)
            event=(normalize_instagram if case["source"]=="instagram" else normalize_website)(case["payload"])
            result=flow.process(event)
            print(id,json.dumps(result,indent=2))
            if id=="H01" and result["action"]=="book_conversation":
                print("BOOKING RESPONSE",json.dumps(flow.process(normalize_website({
                    "submission_id":"H01-book","contact":{"email":"H01@example.test"},
                    "enquiry":"Slot A on Google Meet"})),indent=2))
        with flow.crm._connect() as conn:
            for table in ("outbox","meetings"):
                print(table.upper(),json.dumps([dict(row) for row in conn.execute("SELECT * FROM "+table)],indent=2))

if __name__=="__main__": main()

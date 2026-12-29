from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from statistics import mean

from evaluation.make_dataset import cases
from leadflow.adapters import normalize_instagram,normalize_website
from leadflow.crm import CRM
from leadflow.llm import OpenAIQualifier
from leadflow.workflow import Workflow

LABELS=["Hot","Warm","Cold"]


def metrics(rows:list[dict],input_rate:float,output_rate:float)->dict:
    # Separate repeat/dedup evaluation from independent classification.
    non_repeat=[r for r in rows if not r.get("duplicate_event") and not r.get("duplicate_message")]
    matrix={truth:{p:0 for p in [*LABELS,"Missing"]} for truth in LABELS}
    for row in non_repeat:
        matrix[row["expected_score"]][row["score"] if row["score"] in LABELS else "Missing"]+=1
    per_class={}
    for label in LABELS:
        tp=matrix[label][label]
        predicted=sum(matrix[x][label] for x in LABELS)
        actual=sum(matrix[label].values())
        per_class[label]={"precision":tp/predicted if predicted else 0,
                          "recall":tp/actual if actual else 0,"support":actual}
    # Repeated webhooks are evaluated for idempotency but don't artificially
    # double-count the original classification or token consumption.
    field_checks=[v for r in non_repeat for v in r["field_checks"].values()]
    fields_correct=sum(field_checks)
    group_ids={}
    dedup_checks=[]
    for r in rows:
        group=r["identity_group"]
        if group in group_ids:
            dedup_checks.append(r.get("lead_id")==group_ids[group])
        else:
            group_ids[group]=r.get("lead_id")
    tokens_in=sum(r.get("usage",{}).get("input_tokens",0) for r in non_repeat)
    tokens_out=sum(r.get("usage",{}).get("output_tokens",0) for r in non_repeat)
    cost=(tokens_in*input_rate+tokens_out*output_rate)/1_000_000
    return {"score_accuracy":sum(r["score"]==r["expected_score"] for r in non_repeat)/len(non_repeat),
            "classification_cases":len(non_repeat),"total_events":len(rows),
            "confusion_matrix":matrix,"per_class":per_class,
            "field_extraction_accuracy":fields_correct/len(field_checks) if field_checks else None,
            "field_checks":len(field_checks),
            "routing_accuracy":sum(r["action"]==r["expected_action"] for r in rows)/len(rows),
            "dedup_accuracy":sum(dedup_checks)/len(dedup_checks) if dedup_checks else None,
            "idempotency_pass":all(r["duplicate_event"] for r in rows if r["id"]=="D03"),
            "duplicate_message_suppressed":all(r.get("duplicate_message",False) for r in rows if r["id"]=="D02"),
            "mean_latency_seconds":mean(r.get("latency_seconds",0) for r in non_repeat),
            "tokens_input":tokens_in,"tokens_output":tokens_out,
            "estimated_cost_usd":cost,"estimated_cost_per_event_usd":cost/len(non_repeat),
            "classification_failures":[r["id"] for r in rows if r["score"]!=r["expected_score"]],
            "routing_failures":[r["id"] for r in rows if r["action"]!=r["expected_action"]]}


def run_variant(model,version,input_rate,output_rate):
    with tempfile.TemporaryDirectory() as temp:
        crm=CRM(Path(temp)/"evaluation.sqlite")
        flow=Workflow(crm,OpenAIQualifier(model,version))
        rows=[]
        for case in cases:
            event=(normalize_instagram if case["source"]=="instagram" else normalize_website)(case["payload"])
            actual=flow.process(event)
            if case["id"]=="H01" and actual.get("model")=="policy":
                with crm._connect() as conn:
                    failure=conn.execute("SELECT failure FROM error_queue WHERE stage='qualification'").fetchone()
                safe_reason=failure["failure"] if failure else "unknown"
                raise RuntimeError(f"Initial live model extraction failed: {safe_reason}. No evaluation report was generated.")
            fields=actual.get("fields",{})
            checks={k:(fields.get(k) is None if expected is None else expected.casefold() in str(fields.get(k) or "").casefold())
                    for k,expected in case["expected_fields"].items()}
            rows.append({**actual,"id":case["id"],"category":case["category"],
                         "expected_score":case["expected_score"],"expected_action":case["expected_action"],
                         "expected_fields":case["expected_fields"],"field_checks":checks,
                         "identity_group":case["identity_group"]})
            print(version,case["id"],actual.get("score"),actual.get("action"),flush=True)
        return {"model":model,"prompt":version,"metrics":metrics(rows,input_rate,output_rate),"rows":rows}


def report(results):
    lines=["# Live evaluation report","", "Synthetic enquiries; no real customer data. Repeated or identical cross-channel messages excluded from independent classification metrics but evaluated separately.",
           "", "|Prompt|Accuracy|Hot recall|Field accuracy|Routing|Dedup|Mean latency (s)|USD/event|",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for run in results:
        m=run["metrics"]
        lines.append(f"|{run['prompt']}|{m['score_accuracy']:.1%}|{m['per_class']['Hot']['recall']:.1%}|{m['field_extraction_accuracy']:.1%}|{m['routing_accuracy']:.1%}|{m['dedup_accuracy']:.1%}|{m['mean_latency_seconds']:.2f}|{m['estimated_cost_per_event_usd']:.6f}|")
    for run in results:
        m=run["metrics"]
        lines += ["",f"## {run['prompt']} on {run['model']}","",
                  "|Actual / predicted|Hot|Warm|Cold|Missing|","|---|---:|---:|---:|---:|"]
        for label in LABELS:
            vals=m["confusion_matrix"][label]
            lines.append(f"|{label}|{vals['Hot']}|{vals['Warm']}|{vals['Cold']}|{vals['Missing']}|")
        lines += ["","|Class|Precision|Recall|Support|","|---|---:|---:|---:|"]
        for label,val in m["per_class"].items():
            lines.append(f"|{label}|{val['precision']:.1%}|{val['recall']:.1%}|{val['support']}|")
        lines += ["",f"Idempotency: {m['idempotency_pass']}; cross-channel duplicate follow-up suppression: {m['duplicate_message_suppressed']}.", "### Failure review"]
        failures=[r for r in run["rows"] if r['score']!=r['expected_score'] or r['action']!=r['expected_action'] or not all(r["field_checks"].values())]
        if not failures: lines.append("No mismatches on these synthetic cases; this is not a production claim.")
        for r in failures:
            lines.append(f"- {r['id']}: expected {r['expected_score']} / {r['expected_action']}; actual {r['score']} / {r['action']}. Signals: {r.get('reason','unavailable')}. Field mismatches: {[k for k,v in r['field_checks'].items() if not v]}.")
    lines += ["","## Candidate analysis required","Review failures and choose the prompt based on hot recall, safety, extraction and cost. Document the actual causes and changes after reviewing the reported outputs. Cost uses the explicitly supplied input/output rates and excludes failed requests without usage data."]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--model",default=os.getenv("OPENAI_MODEL"))
    p.add_argument("--input-usd-per-million",type=float,required=True)
    p.add_argument("--output-usd-per-million",type=float,required=True)
    p.add_argument("--out",default="reports")
    args=p.parse_args()
    if not args.model: p.error("Pass --model or set OPENAI_MODEL to a model your account can use")
    if not os.getenv("OPENAI_API_KEY"): p.error("Set OPENAI_API_KEY in your environment")
    if min(args.input_usd_per_million,args.output_usd_per_million)<0: p.error("Rates must be nonnegative")
    results=[run_variant(args.model,v,args.input_usd_per_million,args.output_usd_per_million)
             for v in ("v1-baseline","v2-evidence")]
    out=Path(args.out); out.mkdir(parents=True,exist_ok=True)
    (out/"results.json").write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding="utf-8")
    (out/"report.md").write_text(report(results),encoding="utf-8")
    print("Evaluation results saved to",out)

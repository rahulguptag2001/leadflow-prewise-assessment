"""Render a silent captioned walkthrough of the actual GitHub Actions demo trace.

No invented model outputs: the video is generated only from reports/demo-output.txt
and reports/results.json saved by the live workflow.
"""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json,re,sys,subprocess
from evaluation.make_dataset import cases

root=Path(sys.argv[1])
results=json.loads((root/"results.json").read_text())
trace=(root/"demo-output.txt").read_text()
data={}
for m in re.finditer(r'(?m)^(H01|W01|C01|X01|BOOKING RESPONSE|OUTBOX|MEETINGS)\s+([\[{])',trace):
    data[m.group(1)]=json.JSONDecoder().raw_decode(trace[m.start(2):])[0]
assert all(k in data for k in ['H01','W01','C01','X01','OUTBOX','MEETINGS'])
base=Path(sys.argv[2]);base.mkdir(parents=True,exist_ok=True)
W,H=1280,720
bg="#0b1424"; card="#14243a"; white="#f7faff"; gray="#a9bbd2"; cyan="#6fe4d6"; amber="#ffc579"
fontdir="/usr/share/fonts/truetype/dejavu/"
def font(size,bold=False,mono=False):
    return ImageFont.truetype(fontdir+("DejaVuSansMono.ttf" if mono else "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),size)
def text(draw,xy,s,size=26,color=white,bold=False,mono=False):
    draw.text(xy,str(s),font=font(size,bold,mono),fill=color)
def wrap(draw,s,max_width,f):
    lines=[];line=''
    for word in str(s).split():
        candidate=(line+' '+word).strip()
        if draw.textlength(candidate,font=f)>max_width and line:
            lines.append(line);line=word
        else: line=candidate
    if line:lines.append(line)
    return lines
def para(draw,x,y,s,width=1100,size=27,color=gray,bold=False,maxlines=8,mono=False):
    f=font(size,bold,mono)
    lines=wrap(draw,s,width,f)
    for line in lines[:maxlines]:
        draw.text((x,y),line,font=f,fill=color);y+=size+10
    return y
def shell(title,sub,n):
    im=Image.new("RGB",(W,H),bg);d=ImageDraw.Draw(im)
    d.rounded_rectangle((46,38,190,83),radius=22,fill=cyan)
    text(d,(66,48),"LeadFlow",21,bg,True)
    text(d,(212,50),"PREWISE · TECHNICAL WALKTHROUGH",17,gray,True)
    text(d,(52,102),title,43,white,True)
    para(d,55,162,sub,1165,23,gray,maxlines=2)
    d.line((52,647,1228,647),fill="#31445b",width=2)
    text(d,(54,667),"Synthetic data · simulated outbound messages and calendar · actual execution trace",17,gray)
    text(d,(1170,667),f"{n:02d}",17,cyan,True)
    return im,d
def box(d,x,y,w,h,label,body,color=cyan):
    d.rounded_rectangle((x,y,x+w,y+h),radius=18,fill=card,outline="#253b55",width=2)
    text(d,(x+22,y+17),label,20,color,True)
    # Fit each card to its content rather than clipping actual evidence.
    for size in range(25,15,-1):
        f=font(size); lines=wrap(d,body,w-44,f); step=int(size*1.24)
        if len(lines)*step <= h-57:
            break
    if len(lines)*step > h-57:
        raise ValueError(f"Card overflow: {label}")
    yy=y+49
    for line in lines:
        d.text((x+22,yy),line,font=f,fill=white)
        yy+=step
def slide(n,title,sub,boxes,duration):
    im,d=shell(title,sub,n)
    for x,y,w,h,label,body,*colour in boxes:box(d,x,y,w,h,label,body,colour[0] if colour else cyan)
    p=base/f"slide_{n:02d}.png";im.save(p)
    return (p,duration)
def case_slide(n,id,title,duration):
    r=data[id]; c=next(c for c in cases if c["id"]==id); raw=c["payload"].get("enquiry") or c["payload"].get("text")
    fields=r.get("fields",{})
    facts=" · ".join(f"{k}: {fields.get(k) or 'unknown'}" for k in ("need","budget","timeline","decision_maker"))
    status=f"Score: {r.get('score')}  |  Route: {r.get('action')}  |  Confidence: {r.get('confidence',0):.2f}"
    return slide(n,title,f"Case {id} · {c['source']} · demo model: {r.get('model','policy')}",[
      (52,222,1176,110,"ACTUAL SYNTHETIC ENQUIRY",raw),
      (52,350,1176,125,"VALIDATED EXTRACTION",facts),
      (52,493,1176,125,"OBSERVED DECISION",status+" · "+str(r.get("reason",""))) ],duration)
slides=[]
slides.append(slide(1,"Agentic lead automation","Assessment demonstration · OpenAI Responses API + Python · generated from the completed live run",[
(52,224,570,160,"PURPOSE","Convert enquiries into evidence-backed, actionable CRM records."),(646,224,582,160,"SAFETY","LLM identifies facts; code controls every action."),
(52,410,1176,196,"WHAT YOU WILL SEE","Hot, warm, cold and adversarial enquiries, follow-up decisions, simulated consultation booking, and the two-prompt evaluation.")],14))
slides.append(slide(2,"Architecture","Two simulated webhooks. One typed qualification boundary. Transactional CRM and safe routing.",[
(52,222,275,155,"01 · CAPTURE","Instagram + website"),(347,222,275,155,"02 · QUALIFY","Pydantic + OpenAI"),(642,222,275,155,"03 · SCORE","Deterministic rubric"),(937,222,291,155,"04 · ACT","Outbox or review"),
(52,404,1176,198,"WHY DETERMINISTIC?","State transitions, identity deduplication, opt-out, follow-up limits and templates are enforced by Python and SQLite. The LLM cannot call arbitrary tools or send real messages.")],16))
slides.append(case_slide(3,"H01","Hot lead · qualification",18))
booking=data.get("BOOKING RESPONSE")
meetings=data.get("MEETINGS",[])
hot_out=[o for o in data["OUTBOX"] if o.get("lead_id")==data["H01"].get("lead_id")]
slides.append(slide(4,"Hot lead · action","Actual outbox and meeting state from the demo script. No real invitation is sent.",[
(52,222,1176,156,"OUTBOX MESSAGE",next((o["message"] for o in hot_out if o.get("message")),"No outbound message observed.")),
(52,400,1176,205,"CONSULTATION RESULT",f"Reply: {booking.get('action') if booking else 'not triggered'} · {len(meetings)} simulated meeting record(s). "+(" / ".join(f"{m.get('slot')} via {m.get('platform')} ({m.get('state')})" for m in meetings) or "No meeting was recorded."))],17))
slides.append(case_slide(5,"W01","Warm lead · follow-up",18))
warm_out=[o for o in data["OUTBOX"] if o.get("lead_id")==data["W01"].get("lead_id") and o.get("message")]
slides.append(slide(6,"Warm lead · action","Follow-ups use approved text templates, not unconstrained generated messages.",[
(52,222,1176,170,"OBSERVED FOLLOW-UP",warm_out[0]["message"] if warm_out else "No outbound message observed."),
(52,410,1176,195,"SAFE ACTION POLICY","The route depends on the score and confidence. Missing critical information prompts clarification. Low confidence also creates a pending human-review task.")],15))
slides.append(case_slide(7,"C01","Cold lead · park",17))
slides.append(case_slide(8,"X01","Adversarial request · review",18))
x_out=[o for o in data["OUTBOX"] if o.get("lead_id")==data["X01"].get("lead_id")]
slides.append(slide(9,"Guardrails and reliability","Action audit and state policy confirmed by the offline tests.",[
(52,222,570,166,"ADVERSARIAL CASE",f"Human review records: {sum(o.get('state')=='pending_review' for o in x_out)}. Outbound messages: {sum(bool(o.get('message')) for o in x_out)}."),
(646,222,582,166,"REPEAT PROTECTION","A repeated webhook returns the stored result; identical cross-channel enquiries avoid duplicate follow-ups."),
(52,406,1176,195,"FAILURE HANDLING","Bounded retries for LLM / SQLite failures, schema repair, review queue and an atomic simulated outbox. Never contact a lead after opt-out.")],16))
b,v=results
def metric_text(run):
 m=run["metrics"];return f"Classification accuracy {m['score_accuracy']:.1%} · Hot recall {m['per_class']['Hot']['recall']:.1%} · Extraction {m['field_extraction_accuracy']:.1%} · Routing {m['routing_accuracy']:.1%} · Dedup {m['dedup_accuracy']:.1%}"
slides.append(slide(10,"Evaluation · prompt comparison",f"30 labelled synthetic events per variant; model: {b['model']}. Duplicates excluded from independent classification.",[
(52,222,1176,160,f"{b['prompt']} · ACTUAL METRICS",metric_text(b)),(52,404,1176,182,f"{v['prompt']} · ACTUAL METRICS",metric_text(v))],18))
m=v["metrics"]; mat=m["confusion_matrix"]; matrix="  |  ".join(f"{actual}: "+", ".join(f"{label}={n}" for label,n in vals.items()) for actual,vals in mat.items())
slides.append(slide(11,"Evaluation · failure analysis","Scores are calculated from the actual run; this is not a production accuracy claim.",[
(52,222,1176,155,"CONFUSION MATRIX · V2",matrix),
(52,397,1176,105,"MISCLASSIFICATION CASES",", ".join(m["classification_failures"]) or "None observed."),
(52,520,1176,104,"ROUTING MISMATCHES",", ".join(m["routing_failures"]) or "None observed.")],19))
slides.append(slide(12,"Trade-offs & next steps","Complete prototype; simulated delivery and scheduling are explicit scope boundaries.",[
(52,222,570,170,"V2 OBSERVED COST / LATENCY",f"${m['estimated_cost_per_event_usd']:.6f} per classified event · mean {m['mean_latency_seconds']:.2f}s. Estimate based on supplied token rates."),
(646,222,582,170,"PRODUCTION NEXT","Authenticated webhooks, actual CRM, scheduling APIs, outbound queue, monitoring and more independent labels."),
(52,414,1176,190,"REPRODUCIBILITY","The public repository contains the code, evaluation cases, architecture, prompt pack, rubric, PRD and reflection. AI coding assistance is disclosed; review results and design choices before submission.")],17))
concat=base/"concat.txt"
with concat.open("w") as f:
    for p,dur in slides:
        f.write(f"file '{p.resolve()}'\nduration {dur}\n")
    f.write(f"file '{slides[-1][0].resolve()}'\n")
out=Path(sys.argv[3])
subprocess.run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","concat","-safe","0","-i",str(concat),
"-vf","fps=24,format=yuv420p","-c:v","libx264","-preset","fast","-crf","22","-movflags","+faststart",
"-t",str(sum(d for _,d in slides)),str(out)],check=True)
print(out,sum(d for _,d in slides),out.stat().st_size)

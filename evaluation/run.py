"""Run from project root: python -m evaluation.run. Live inference costs tokens."""
import csv, json, os, statistics, time
from pathlib import Path
from collections import Counter
from dotenv import load_dotenv
from legalai.classifier import classify_case, can_match_solicitors

ROOT=Path(__file__).resolve().parent

def metrics(rows):
    labels=sorted({r['expected'] for r in rows}); n=len(rows); valid=[r for r in rows if not r['error']]; accepted=[r for r in valid if not r['abstained']]
    def f1(label):
        tp=sum(r['expected']==label and r['predicted']==label for r in rows); fp=sum(r['expected']!=label and r['predicted']==label for r in rows); fn=sum(r['expected']==label and r['predicted']!=label for r in rows)
        return 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0
    return {'cases':n,'accuracy_including_errors':sum(r['expected']==r['predicted'] for r in rows)/n,'macro_f1':statistics.mean(f1(l) for l in labels),'api_errors':n-len(valid),'valid_abstentions':sum(r['abstained'] for r in valid),'referral_coverage':len(accepted)/n,'accepted_accuracy':sum(r['expected']==r['predicted'] for r in accepted)/len(accepted) if accepted else None,'mean_latency_seconds':statistics.mean(r['latency_seconds'] for r in valid) if valid else None,'confusion':{l:dict(Counter(r['predicted'] for r in rows if r['expected']==l)) for l in labels}}

def main():
    load_dotenv(); key=os.getenv('GROQ_API_KEY','')
    if not key: raise SystemExit('Set GROQ_API_KEY first.')
    cases=list(csv.DictReader((ROOT/'cases.csv').open(encoding='utf-8'))); all_results=[]; summary={}
    for strategy in ('zero-shot','few-shot'):
        rows=[]
        for c in cases:
            r={'id':c['id'],'expected':c['expected'],'strategy':strategy,'predicted':'ERROR','abstained':False,'latency_seconds':None,'total_tokens':None,'error':''}
            try:
                a,m=classify_case(c['case'],key,strategy);r.update(predicted=a.category,abstained=not can_match_solicitors(a),latency_seconds=m['latency_seconds'],total_tokens=m['total_tokens'])
            except Exception as e: r['error']=str(e)
            rows.append(r);print(strategy,c['id'],r['predicted'],flush=True);time.sleep(1)
        all_results.extend(rows);summary[strategy]=metrics(rows)
    with (ROOT/'results.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(all_results[0]));w.writeheader();w.writerows(all_results)
    (ROOT/'results_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__': main()

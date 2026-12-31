"""Deterministic integration double; NOT an LLM or human approval.
Input is A's prompt. Only inspect diff, never labels or case IDs.
"""
import json,sys,re
prompt=sys.stdin.read()
payload=json.loads(prompt.rsplit("\nInput:\n",1)[1])
diff=payload["diff"]
findings=[]
for line in diff.splitlines():
    if line.startswith("+++ b/"): file=line[6:]
    elif line.startswith("@@"):
        m=re.search(r"\+(\d+)",line); n=int(m.group(1))
    elif line.startswith("+") and not line.startswith("+++"):
        desc=None
        if "subtotal > 100" in line: desc="At subtotal 100 free shipping is lost."
        if "subtotal >= 99" in line: desc="At subtotal 99 shipping is incorrectly free."
        if "@unittest.skip" in line: desc="A required test is skipped."
        if line.strip()=="+    return subtotal": desc="Total omits shipping."
        if desc: findings.append(dict(id="finding-"+str(len(findings)+1),file=file,line=max(1,n),type="regression",severity="medium",evidence=desc+" Added line: "+line[1:].strip(),suggested_validation="Execute the named checkout boundary and total tests."))
        n+=1
    elif line.startswith(" "): n+=1
print(json.dumps(dict(status="completed",requires_human_review=False,findings=findings)))


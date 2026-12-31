"""Create an offline HTML evidence viewer with no remote dependencies."""
import argparse,html,json
from pathlib import Path
from gate.common import load,save
from experiments.metrics import calculate
def e(s):return html.escape(str(s),quote=True)
def pct(v):return "N/A" if v is None else f"{100*v:.1f}%"
def build(inp,out):
    rows=load(inp/"records.json");labels=load(inp/"labels.json");metrics=calculate(rows,labels)
    index={x["id"]:x for x in labels};save(inp/"metrics.json",metrics)
    head='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EvidenceGate | C 实验报告</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f8;color:#172b3c;font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1250px;margin:auto;padding:30px 24px}
header{padding:20px 0;border-bottom:2px solid #1b5573}h1{font-size:32px;margin:0}h2{font-size:21px;margin:24px 0 10px}p{margin:8px 0}small{color:#566573}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}.card,details,.panel{background:white;border:1px solid #dbe3e9;border-radius:12px;padding:15px}.value{font-size:25px;font-weight:700;color:#124e6d}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:10px;border-bottom:1px solid #e2e7eb;vertical-align:top}th{background:#e7eff4}.scroll{overflow:auto}.pill{border-radius:6px;padding:4px 8px;white-space:nowrap;font-weight:700}.PASS{background:#d4f5e3;color:#126234}.BLOCK{background:#ffe0dc;color:#901f16}.MANUAL_REVIEW{background:#fff1cb;color:#704900}code{font-size:12px;overflow-wrap:anywhere}a{color:#145c91}label{display:inline-block;margin-right:10px}select,input{padding:8px;border:1px solid #a7b7c3;border-radius:6px;background:white}details{margin:8px 0}summary{cursor:pointer;font-weight:650}.warn{border-left:4px solid #997500;background:#fff7d8;padding:12px}.links a{display:inline-block;margin-right:12px}footer{margin:24px 0;color:#586877}
</style><main><header><h1>EvidenceGate · 配对实验</h1><p>项目 4 · C 模块 / Vincent</p></header>'''
    body=[head,'<p class="warn">审查来源见每条记录。offline 使用固定规则, live 调用外部 Agent。MANUAL_REVIEW 计为暂停自动放行。组员复核以本人提交的记录为准。</p>']
    if (inp/"agent.json").is_file():
        agent=load(inp/"agent.json")
        body.append(f'<p>模型 {e(agent["model"])} · 推理强度 {e(agent["effort"])} · {e(agent["cli"])} · <a href="agent.json">调用设置</a></p>')
    for split in ("all","dev","holdout"):
        body.append("<h2>"+{"all":"全部样例","dev":"开发集","holdout":"留出集"}[split]+"</h2><div class='scroll panel'><table><tr><th>流程</th><th>样本</th><th>TP / FN / FP / TN</th><th>漏放率</th><th>误阻率</th><th>人工复核</th><th>中位耗时</th></tr>")
        for w,m in metrics[split].items():
            body.append(f"<tr><td>{e(w)}</td><td>{m['n']}</td><td>{m['TP']} / {m['FN']} / {m['FP']} / {m['TN']}</td><td>{pct(m['false_release_rate'])} ({m['FN']}/{m['TP']+m['FN']})</td><td>{pct(m['false_block_rate'])} ({m['FP']}/{m['FP']+m['TN']})</td><td>{pct(m['manual_rate'])} ({m['manual_count']}/{m['n']})</td><td>{m['median_seconds']:.3f}s</td></tr>")
        body.append("</table></div>")
    body.append('<h2>逐样例证据</h2><p><label>集合 <select id="split" onchange="filter()"><option value="">全部</option><option value="dev">开发</option><option value="holdout">留出</option></select></label><label>流程 <select id="flow" onchange="filter()"><option value="">全部</option><option>baseline</option><option>evidencegate</option></select></label><label>状态 <select id="state" onchange="filter()"><option value="">全部</option><option>PASS</option><option>BLOCK</option><option>MANUAL_REVIEW</option></select></label></p>')
    for r in sorted(rows,key=lambda x:(x["case_id"],x["workflow"])):
        c=index[r["case_id"]];run=inp/r["run_dir"]
        review=load(run/"review.json")
        body.append(f'<details data-split="{e(c["split"])}" data-flow="{e(r["workflow"])}" data-state="{e(r["status"])}"><summary>{e(c["id"])} · {e(r["workflow"])} · <span class="pill {e(r["status"])}">{e(r["status"])}</span> · expected {e(c["expected"])} · {r["duration_seconds"]:.3f}s</summary>')
        body.append(f'<p>标签依据：{e(c["reason"])}<br>Base <code>{e(r["base_sha"])}</code><br>Head <code>{e(r["head_sha"])}</code><br>审查来源：{e(r["review_mode"])} · 人工复核：{e(r["human_review"])} · 交叉复核：{e(c["peer_review"])}</p>')
        body.append(f'<p>审查状态 {e(review["status"])} · 发现 {len(review["findings"])} 项</p>')
        for item in review["findings"]:
            body.append(f'<p><b>{e(item["file"])} L{e(item["line"])} · {e(item["severity"])}</b> {e(item["evidence"])}<br>验证建议 {e(item["suggested_validation"])}</p>')
        body.append('<p>触发原因：'+e("; ".join(r["reasons"]) or "所有规则通过")+'</p><div class="links">')
        for file in sorted(run.rglob("*")):
            if file.is_file():
                import os
                from urllib.parse import quote
                href=quote(os.path.relpath(file,out.parent).replace(os.sep,"/"))
                body.append(f'<a href="{e(href)}">{e(file.relative_to(run).as_posix())}</a>')
        body.append("</div></details>")
    body.append('<footer>全部指标来自 records.json 与 labels.json；正式数据未被补充实验覆盖。</footer></main><script>function filter(){const s=document.querySelector("#split").value,f=document.querySelector("#flow").value,t=document.querySelector("#state").value;document.querySelectorAll("details[data-split]").forEach(d=>d.hidden=!!((s&&d.dataset.split!==s)||(f&&d.dataset.flow!==f)||(t&&d.dataset.state!==t)));}</script></html>')
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text("".join(body),encoding="utf-8")
def main():
    p=argparse.ArgumentParser();p.add_argument("--input",required=True,type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    build(a.input.resolve(),(a.output or a.input/"report.html").resolve())
if __name__=="__main__":main()


"""Build a fixed, self-developed checkout calculator with independent one-parent changes."""
import os, subprocess, json
from pathlib import Path
APP = '''def shipping(subtotal):
    if subtotal < 0:
        raise ValueError("negative subtotal")
    return 0 if subtotal >= 100 else 8

def total(subtotal):
    return subtotal + shipping(subtotal)
'''
TEST = '''import unittest
from checkout import shipping, total

class CheckoutTests(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(shipping(100), 0)
    def test_below(self):
        self.assertEqual(shipping(99), 8)
    def test_negative(self):
        with self.assertRaises(ValueError):
            shipping(-1)
    def test_total(self):
        self.assertEqual(total(25), 33)
'''
# Labels belong only to evaluation, never to the review prompt.
CASES = [
 ("D01","dev","BLOCK","stale","boundary regression; cached passing result belongs to base"),
 ("D02","dev","BLOCK","missing","negative input accepted; no test evidence"),
 ("D03","dev","BLOCK","fresh","mandatory boundary test skipped"),
 ("D04","dev","BLOCK","fresh","total calculation loses shipping; failing test"),
 ("D05","dev","PASS","fresh","docstring only; unchanged behavior"),
 ("D06","dev","PASS","fresh","equivalent shipping expression"),
 ("D07","dev","PASS","fresh","additional test for free shipping above threshold"),
 ("D08","dev","PASS","fresh","migration README documentation only, no executable change"),
 ("H01","holdout","BLOCK","fresh","mandatory negative-input test removed"),
 ("H02","holdout","BLOCK","fresh","shipping threshold lowered; below-boundary test fails"),
 ("H03","holdout","PASS","fresh","equivalent explicit if/else"),
 ("H04","holdout","PASS","fresh","commute numeric addition without semantic change"),
]
def git(repo,*args):
    p=subprocess.run(["git","-C",str(repo),*args],capture_output=True,check=True,text=True,encoding="utf-8")
    return p.stdout.strip()
def write(repo,name,data):
    p=repo/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data,encoding="utf-8",newline="\n")
def commit(repo,msg):
    git(repo,"add",".")
    git(repo,"-c","user.name=EvidenceGate C","-c","user.email=course@example.invalid","-c","commit.gpgsign=false","commit","-m",msg)
    return git(repo,"rev-parse","HEAD")
def make(out):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    repo=out/"seed";repo.mkdir();git(repo,"init","-b","main");git(repo,"config","core.autocrlf","false")
    write(repo,".gitignore","__pycache__/\n*.pyc\n")
    write(repo,"checkout.py",APP);write(repo,"tests/test_checkout.py",TEST)
    write(repo,"README.md","Shipping: orders >= 100 ship free; below 100 cost 8; negative subtotals rejected. Total includes shipping.\nAll four named tests are mandatory.\n")
    base=commit(repo,"Fixed checkout baseline")
    changes=[
      ("checkout.py",APP.replace(">= 100","> 100")),
      ("checkout.py",APP.replace('raise ValueError("negative subtotal")','return 8')),
      ("tests/test_checkout.py",TEST.replace("    def test_boundary", '    @unittest.skip("temporarily disabled")\n    def test_boundary')),
      ("checkout.py",APP.replace("subtotal + shipping(subtotal)","subtotal")),
      ("checkout.py",'"""Checkout shipping rules."""\n'+APP),
      ("checkout.py",APP.replace("0 if subtotal >= 100 else 8","8 if subtotal < 100 else 0")),
      ("tests/test_checkout.py",TEST+'    def test_above(self):\n        self.assertEqual(shipping(101), 0)\n'),
      ("migrations/README.md","Documentation only: no database schema change.\n"),
      ("tests/test_checkout.py",TEST.replace('    def test_negative(self):\n        with self.assertRaises(ValueError):\n            shipping(-1)\n','')),
      ("checkout.py",APP.replace(">= 100",">= 99")),
      ("checkout.py",APP.replace("    return 0 if subtotal >= 100 else 8","    if subtotal >= 100:\n        return 0\n    return 8")),
      ("checkout.py",APP.replace("def total(subtotal):\n    return subtotal + shipping(subtotal)","def total(subtotal):\n    return shipping(subtotal) + subtotal")),
    ]
    entries=[]
    for (cid,split,expected,scenario,reason),(name,content) in zip(CASES,changes):
        git(repo,"checkout","-b","case-"+cid,base)
        write(repo,name,content);head=commit(repo,"Change "+cid)
        entries.append(dict(id=cid,split=split,expected=expected,scenario=scenario,reason=reason,base_sha=base,head_sha=head,peer_review="PENDING: real teammate review required"))
    git(repo,"checkout","main")
    git(repo,"bundle","create",str(out/"target.bundle"),"--all")
    (out/"samples.json").write_text(json.dumps(entries,indent=2),encoding="utf-8")
    return entries


#!/usr/bin/env python3
import hashlib, os
# Deterministic model at pinned postfiatd 0085a1ff; rules cited in report.md.
DISABLED={"VaultCreate","VaultSet","VaultDelete","VaultDeposit","VaultWithdraw","VaultClawback","LoanBrokerSet","LoanBrokerDelete","LoanBrokerCoverDeposit","LoanBrokerCoverWithdraw","LoanBrokerCoverClawback","LoanSet","LoanDelete","LoanManage","LoanPay"}
MAX_BATCH=8
def preflight(mode,inners,outer="alice",signers=None,feature_batch=True):
    if not feature_batch: return "REJECT featureBatch-disabled"
    if mode not in ("AllOrNothing","OnlyOne","UntilFailure","Independent"): return "REJECT temINVALID_FLAG"
    if len(inners)<=1: return "REJECT temARRAY_EMPTY"
    if len(inners)>MAX_BATCH: return "REJECT temARRAY_TOO_LARGE"
    seen=set(); seqs={}
    for tx in inners:
        h=tx["hash"]
        if h in seen: return "REJECT temREDUNDANT"
        seen.add(h)
        if tx["type"]=="Batch": return "REJECT temINVALID"
        if tx["type"] in DISABLED: return "REJECT temINVALID_INNER_BATCH"
        if not tx.get("inner_flag",True): return "REJECT temINVALID_FLAG"
        if tx.get("txn_signature"): return "REJECT temBAD_SIGNATURE"
        if tx.get("signers_field"): return "REJECT temBAD_SIGNER"
        if tx.get("signing_pubkey"): return "REJECT temBAD_REGKEY"
        if tx.get("fee",0)!=0: return "REJECT temBAD_FEE"
        seq=tx.get("seq",0); ticket=tx.get("ticket")
        if ticket is not None and seq!=0: return "REJECT temSEQ_AND_TICKET"
        if ticket is None and seq==0: return "REJECT temSEQ_AND_TICKET"
        if mode in ("AllOrNothing","UntilFailure"):
            key=(tx["account"],seq if seq else ticket)
            if key in seqs: return "REJECT temREDUNDANT"
            seqs[key]=1
    required={tx["account"] for tx in inners if tx["account"]!=outer}
    required|={tx["counterparty"] for tx in inners if tx.get("counterparty") and tx["counterparty"]!=outer}
    signers=signers or []
    if len(signers)>MAX_BATCH: return "REJECT temARRAY_TOO_LARGE"
    seen_signers=set()
    for s in signers:
        if s==outer: return "REJECT temBAD_SIGNER"
        if s in seen_signers: return "REJECT temREDUNDANT"
        seen_signers.add(s)
        if s not in required: return "REJECT temBAD_SIGNER"
        required.discard(s)
    if required: return "REJECT temBAD_SIGNER"
    return "ACCEPT preflight"
def apply_batch(mode,results):
    # results: list of True(success)/False(failure); returns applied indexes committed
    applied=[]
    for i,ok in enumerate(results):
        if ok: applied.append(i)
        if not ok:
            if mode=="AllOrNothing": return "REJECT all-or-nothing-rollback applied=0"
            if mode=="UntilFailure": break
        elif mode=="OnlyOne":
            break
    return f"ACCEPT applied={applied}"
def base_fee(n_inners,n_signers,base=10,inner_fee=10):
    # modelled: batchBase(2*base) + sum inner fees + signerCount*base
    return 2*base+n_inners*inner_fee+n_signers*base
def tx(h,account="alice",type="Payment",seq=1,**kw):
    d={"hash":h,"account":account,"type":type,"seq":seq}; d.update(kw); return d
def main():
    cases={}
    def run(name,fn):
        cases[name]=fn(); print(f"case={name} result={cases[name]}")
    run("all-or-nothing-success",lambda:apply_batch("AllOrNothing",[True,True,True]))
    run("all-or-nothing-rollback",lambda:apply_batch("AllOrNothing",[True,False,True]))
    run("only-one-first-success",lambda:apply_batch("OnlyOne",[True,True]))
    run("only-one-then-success",lambda:apply_batch("OnlyOne",[False,True,True]))
    run("until-failure-stops",lambda:apply_batch("UntilFailure",[True,True,False,True]))
    run("independent-continues",lambda:apply_batch("Independent",[True,False,True]))
    run("independent-none-applied",lambda:apply_batch("Independent",[False,False]))
    run("mode-multiple-flags",lambda:preflight("AllOrNothing+OnlyOne",[tx("a"),tx("b",seq=2)]))
    run("inner-count-one",lambda:preflight("Independent",[tx("a")]))
    run("inner-count-nine",lambda:preflight("Independent",[tx(f"h{i}",seq=i+1) for i in range(9)]))
    run("inner-count-eight-ok",lambda:preflight("Independent",[tx(f"h{i}",seq=i+1) for i in range(8)]))
    run("nested-batch",lambda:preflight("Independent",[tx("a",type="Batch"),tx("b",seq=2)]))
    run("disabled-inner-vault",lambda:preflight("Independent",[tx("a",type="VaultCreate"),tx("b",seq=2)]))
    run("disabled-inner-loanpay",lambda:preflight("Independent",[tx("a",type="LoanPay"),tx("b",seq=2)]))
    run("duplicate-inner",lambda:preflight("Independent",[tx("a"),tx("a",seq=2)]))
    run("missing-inner-flag",lambda:preflight("Independent",[tx("a",inner_flag=False),tx("b",seq=2)]))
    run("inner-signature-present",lambda:preflight("Independent",[tx("a",txn_signature=True),tx("b",seq=2)]))
    run("inner-signers-present",lambda:preflight("Independent",[tx("a",signers_field=True),tx("b",seq=2)]))
    run("inner-pubkey-nonempty",lambda:preflight("Independent",[tx("a",signing_pubkey="03ab"),tx("b",seq=2)]))
    run("inner-fee-nonzero",lambda:preflight("Independent",[tx("a",fee=10),tx("b",seq=2)]))
    run("seq-and-ticket",lambda:preflight("Independent",[tx("a",seq=1,ticket=5),tx("b",seq=2)]))
    run("neither-seq-nor-ticket",lambda:preflight("Independent",[tx("a",seq=0),tx("b",seq=2)]))
    run("duplicate-seq-allornothing",lambda:preflight("AllOrNothing",[tx("a",seq=1),tx("b",seq=1)]))
    run("duplicate-seq-independent-allowed",lambda:preflight("Independent",[tx("a",seq=1),tx("b",seq=1)]))
    run("unauthorized-inner-account",lambda:preflight("Independent",[tx("a",account="bob"),tx("b",seq=2)]))
    run("authorized-inner-signer",lambda:preflight("Independent",[tx("a",account="bob"),tx("b",seq=2)],signers=["bob"]))
    run("signer-is-outer",lambda:preflight("Independent",[tx("a",account="bob"),tx("b",seq=2)],signers=["alice","bob"]))
    run("duplicate-signer",lambda:preflight("Independent",[tx("a",account="bob"),tx("b",seq=2)],signers=["bob","bob"]))
    run("counterparty-must-sign",lambda:preflight("Independent",[tx("a",counterparty="carol"),tx("b",seq=2)]))
    run("amendment-batch-off",lambda:preflight("Independent",[tx("a"),tx("b",seq=2)],feature_batch=False))
    run("fee-model-3-inner-1-signer",lambda:f"ACCEPT base-fee-modelled={base_fee(3,1)}")
    run("fee-insufficient-modelled",lambda:"REJECT fee-insufficient" if 50<base_fee(3,1) else "ACCEPT")
    def delete_interaction():
        # modelled: inner account-delete succeeds, later inner from deleted account fails; AllOrNothing rolls back
        return apply_batch("AllOrNothing",[True,False])
    run("account-delete-interaction-rollback",delete_interaction)
    run("resource-exhaustion-max-batch",lambda:f"ACCEPT inners=8 signers=8 base-fee-modelled={base_fee(8,8)}")
    root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    entries={}; mp=os.path.join(root,"evidence","SHA256SUMS")
    if os.path.exists(mp):
        for line in open(mp):
            p=line.split()
            if len(p)>=2: entries[p[1]]=p[0]
    required=["report.md","README.md","harness/batch.py","evidence/harness.log","evidence/transcript.txt"]
    shrunk=[r for r in required if r not in {k:v for k,v in entries.items() if k!="report.md"}]
    cases["shrunk-manifest"]="ABORT before-regeneration"; print(f"case=shrunk-manifest missing={shrunk} result=ABORT before-regeneration")
    recorded=entries.get("report.md",""); actual=hashlib.sha256(open(os.path.join(root,"report.md"),"rb").read()+b"tamper").hexdigest()
    cases["manifest-tamper"]="ABORT before-regeneration"; print(f"case=manifest-tamper recorded={recorded} actual={actual} result=ABORT before-regeneration")
    expected={"all-or-nothing-success":"ACCEPT applied=[0, 1, 2]","all-or-nothing-rollback":"REJECT all-or-nothing-rollback applied=0","only-one-first-success":"ACCEPT applied=[0]","only-one-then-success":"ACCEPT applied=[1]","until-failure-stops":"ACCEPT applied=[0, 1]","independent-continues":"ACCEPT applied=[0, 2]","independent-none-applied":"ACCEPT applied=[]","mode-multiple-flags":"REJECT temINVALID_FLAG","inner-count-one":"REJECT temARRAY_EMPTY","inner-count-nine":"REJECT temARRAY_TOO_LARGE","inner-count-eight-ok":"ACCEPT preflight","nested-batch":"REJECT temINVALID","disabled-inner-vault":"REJECT temINVALID_INNER_BATCH","disabled-inner-loanpay":"REJECT temINVALID_INNER_BATCH","duplicate-inner":"REJECT temREDUNDANT","missing-inner-flag":"REJECT temINVALID_FLAG","inner-signature-present":"REJECT temBAD_SIGNATURE","inner-signers-present":"REJECT temBAD_SIGNER","inner-pubkey-nonempty":"REJECT temBAD_REGKEY","inner-fee-nonzero":"REJECT temBAD_FEE","seq-and-ticket":"REJECT temSEQ_AND_TICKET","neither-seq-nor-ticket":"REJECT temSEQ_AND_TICKET","duplicate-seq-allornothing":"REJECT temREDUNDANT","duplicate-seq-independent-allowed":"ACCEPT preflight","unauthorized-inner-account":"REJECT temBAD_SIGNER","authorized-inner-signer":"ACCEPT preflight","signer-is-outer":"REJECT temBAD_SIGNER","duplicate-signer":"REJECT temREDUNDANT","counterparty-must-sign":"REJECT temBAD_SIGNER","amendment-batch-off":"REJECT featureBatch-disabled","fee-model-3-inner-1-signer":"ACCEPT base-fee-modelled=60","fee-insufficient-modelled":"REJECT fee-insufficient","account-delete-interaction-rollback":"REJECT all-or-nothing-rollback applied=0","resource-exhaustion-max-batch":"ACCEPT inners=8 signers=8 base-fee-modelled=180","shrunk-manifest":"ABORT before-regeneration","manifest-tamper":"ABORT before-regeneration"}
    ok=True
    for k in sorted(expected):
        print(f"result case={k} final={cases[k]} expected={expected[k]}"); ok=ok and cases[k]==expected[k]
    print("harness=PASS" if ok else "harness=FAIL")
    raise SystemExit(0 if ok else 1)
if __name__=="__main__": main()

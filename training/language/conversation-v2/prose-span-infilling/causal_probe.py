"""Check future suffix manipulation cannot affect an earlier supervised logit."""
from study import T, MASK, common, inputs, runner, build

def main():
    _,b,s=inputs()
    k=next(i for i,p in enumerate(s) if p)
    _,_,x,y=build(b[k],s[k])
    model,_=runner.setup()
    model.eval()
    first=int(y[0].ne(-100).nonzero()[0])
    later=x[0,first+1:].ne(0)
    assert later.any() and x[0,first]==MASK
    perturbed=x[0:1].clone()
    perturbed[0,first+1:][later]=262
    with T.inference_mode():
        a=model(x[0:1])[0,:first+1]
        p=model(perturbed)[0,:first+1]
    assert T.equal(a,p)
    result=dict(batch=k+1,first_supervised_logit=first,future_tokens_changed=int(later.sum()),
        exact_logits_match=True)
    common.save('CAUSAL_PROBE.json',result)
    print(result)

if __name__=='__main__':
    main()

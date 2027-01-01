"""Replay native Qwen3 activations outside the model. No capability grants or global registration."""
import sys, os, json, time, statistics as st, hashlib, inspect
from pathlib import Path
from importlib import metadata
sys.path.insert(0, "/kit")
import qwen_t2ranking as q
import torch
torch.set_num_threads(4)
torch.manual_seed(42)
args = q.parser_for_run().parse_args([
    "--device", "ascend", "--image-id", os.environ["ACTUAL"],
    "--model", "/Qwen3-Embedding-0.6B",
    "--shard", "/data/train-00000-of-00011.parquet",
    "--steps", "1", "--queries", "1", "--length", "48"])
rt, info = q.select_device(args)
tok = q.AutoTokenizer.from_pretrained(args.model, local_files_only=True)
tok.padding_side = "right"
train, valid = q.batches(args, tok)
net = q.AutoModel.from_pretrained(args.model, local_files_only=True, dtype=torch.float32).to("npu:0")
net.requires_grad_(False)
for name, p in net.named_parameters():
    if name.endswith(("q_proj.weight", "v_proj.weight")):
        p.requires_grad_(True)
train, valid = train[0].to("npu:0"), valid[0].to("npu:0")
sample = {}
def capture(key):
    def hook(module, inputs, out):
        x = inputs[0]
        row = dict(module=module, x=x.detach().clone().requires_grad_(x.requires_grad), ref=out.detach().clone())
        sample[key] = row
        if out.requires_grad:
            def save(dy):
                row["dy"] = dy.detach().clone()
            out.register_hook(save)
    return hook
mods = dict(net.named_modules())
names = ["embed_tokens"] + ["layers.1."+s for s in (
    "input_layernorm","self_attn.q_norm","self_attn.k_norm","mlp.act_fn",
    "self_attn.q_proj","self_attn.k_proj","self_attn.v_proj","self_attn.o_proj",
    "mlp.gate_proj","mlp.down_proj")]
for phase in ("train","inference"):
    hooks = [mods[k].register_forward_hook(capture((phase,k))) for k in names]
    try:
        if phase == "train":
            net.train()
            v = q.vectors(net, train, 5)
            loss = torch.nn.functional.cross_entropy(v[:,0] @ v[0,1:].T / 0.05, torch.zeros(1,device=v.device,dtype=torch.long))
            loss.backward()
            print("native loss",loss.item())
            net.zero_grad(set_to_none=True)
        else:
            net.eval()
            with torch.inference_mode():
                scores = q.score(net, valid)
                print("native rank",1+int((scores[1:] >= scores[0]).sum()))
    finally:
        for h in hooks:
            h.remove()
rt.synchronize(0)
print("captured",len(sample))
for k in ("flagrt-framework-adapter","flagos-device-context","transformers","torch","torch-npu","pyarrow"):
    print(k,metadata.version(k))
assert len(sample)==2*len(names)
import flag_gems as fg
print("gems",metadata.version("flag_gems"))
for f in (fg.rms_norm,fg.embedding,fg.mm,fg.silu):
    p = Path(inspect.getfile(f))
    print(f.__name__,p,hashlib.sha256(p.read_bytes()).hexdigest())
def timing(a,b):
    def block(fn,n):
        rt.synchronize(0)
        start=time.perf_counter_ns()
        for j in range(n):
            y=fn()
        rt.synchronize(0)
        return (time.perf_counter_ns()-start)/1e3/n
    times=[[],[]]
    for fn in (a,b):
        block(fn,5)
    for i in range(6):
        for j in (i%2,1-i%2):
            times[j].append(block((a,b)[j],30))
    med=list(map(st.median,times))
    return dict(us=med,ratio=med[1]/med[0],groups=times)
def check(a,b):
    if a.shape!=b.shape or a.dtype!=b.dtype or a.device!=b.device:
        raise ValueError("contract mismatch")
    dif=(a.detach()-b.detach()).abs().max().item()
    if not (0<=dif<float("inf")):
        raise FloatingPointError("nonfinite")
    try:
        torch.testing.assert_close(a.detach(),b.detach())
        close=True
    except AssertionError:
        close=False
    return dict(max_abs=dif,torch_default_close=close)
def probe(phase,k,data):
    m,x=data["module"],data["x"]
    native=lambda:m(x)
    if k=="embed_tokens":
        op="embedding"
        pad=m.padding_idx if m.padding_idx is not None else -1
        assert not (m.weight.requires_grad or m.max_norm or m.sparse or m.scale_grad_by_freq)
        alt=lambda:fg.embedding(m.weight,x,pad,False,False)
    elif k.endswith("norm"):
        op="rms_norm"
        dims,eps=tuple(m.weight.shape),m.variance_epsilon
        alt=lambda:fg.rms_norm(x,dims,m.weight,eps)
    elif k.endswith("act_fn"):
        op="silu"
        alt=lambda:fg.silu(x)
    else:
        assert m.bias is None and isinstance(m,torch.nn.Linear)
        op="mm"
        alt=lambda:fg.mm(x.reshape(-1,x.shape[-1]),m.weight.T).view(*x.shape[:-1],m.out_features)
    print("start",phase,k,x.shape,flush=True)
    ref=native()
    cand=alt()
    out=dict(phase=phase,module=k,op=op,shape=list(x.shape),stride=list(x.stride()),dtype=str(x.dtype),
             out_shape=list(ref.shape),trainable=any(p.requires_grad for p in m.parameters()),
             ref_grad=ref.requires_grad,alt_grad=cand.requires_grad,baseline=check(ref,data["ref"]),
             compare=check(ref,cand),forward=timing(native,alt))
    if ref.requires_grad and cand.requires_grad:
        grad=data["dy"].contiguous()
        leaves=tuple(p for p in (x,*m.parameters()) if p.requires_grad)
        def back(y):
            return torch.autograd.grad(y,leaves,grad,retain_graph=True)
        out["grads"]=[check(a,b) for a,b in zip(back(ref),back(cand))]
        out["backward"]=timing(lambda:back(ref),lambda:back(cand))
    return out
with open("/out/operator.jsonl","x") as records:
    for (phase,k),data in sample.items():
        net.train(phase=="train")
        with torch.inference_mode(phase=="inference"):
            out=probe(phase,k,data)
        print(json.dumps(out,allow_nan=False),file=records,flush=True)
        print("RESULT",out["module"],out["op"],out["compare"],out["ref_grad"],out["alt_grad"],round(out["forward"]["ratio"],2))
print("DONE")

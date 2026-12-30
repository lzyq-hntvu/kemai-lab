"""按白名单导出规划摘要，随仓库保存。不含完整提示词、各次原始输出、评阅人身份和意见。"""
from .. import data
from . import compare, inputs

META = ("run_id", "condition", "pair", "turn", "simulated", "status", "requested_model", "resolved_models", "effort", "finished_at", "attempts", "reused_attempts", "network_retries", "tokens", "usd_list_price", "quality")


def pack(x):
    r = compare.report(x, x.frozen(), raw=False)
    if r["locked"]:
        raise data.Invalid(["评阅还没有揭示，不能导出"])
    keep = ("id", "title", "simulated", "created_at", "model", "effort", "input_version", "criteria", "rules", "status", "valid", "sealed", "ready", "locked", "revealed_at", "pairs", "compare", "effects", "remarks", "showcase", "usage")
    out = {k: r[k] for k in keep}
    out["runs"] = {k: {"meta": {f: v["meta"][f] for f in META}, "input": v["input"], "output": v["output"]} for k, v in r["runs"].items()}
    out["summary"] = {"valid_pairs": r["summary"]["valid_pairs"], "roles": {k: {f: v for f, v in s.items() if f != "notes"} for k, s in r["summary"]["roles"].items()}}
    out["routes"] = []
    return out


def write(x, to=None):
    if x.simulated and not to:
        raise data.Invalid(["模拟数据不能导出为正式结果"])
    f = (inputs.BASE / "results" if not to else to) / f"{x.id}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(inputs.dump(pack(x)), encoding="utf-8", newline="\n")
    return f

"""Use the P800 comparison launcher with this case's own workflow and verdict."""
import os
import runpy


def run(ctx):
    launcher = ctx.scripts.parents[1] / "oracle-kunlunxin" / "scripts" / "case.py"
    run_comparison = runpy.run_path(str(launcher))["run"]
    # Docker exec does not inherit the caller's BKCL settings. Only opt F04 in.
    setting = os.environ.get("BKCL_INFERENCE")
    if setting is None:
        return run_comparison(ctx)
    if setting not in ("0", "1"):
        raise ValueError("F04 expects BKCL_INFERENCE=0 or 1, or leave it unset")
    result = run_comparison(ctx, env_args=(f"BKCL_INFERENCE={setting}",))
    if result["metrics"]["bkcl_inference"] != setting:
        raise ValueError("F04 container BKCL_INFERENCE differs from the requested value")
    result["metrics"]["requested_bkcl_inference"] = setting
    return result

"""Use the P800 comparison launcher with this case's own workflow and verdict."""
import runpy


def run(ctx):
    launcher = ctx.scripts.parents[1] / "oracle-kunlunxin" / "scripts" / "case.py"
    return runpy.run_path(str(launcher))["run"](ctx)

"""Host entrypoint for P800 F02 and shared launcher for the F04/F06 comparisons."""
import json
from pathlib import Path
import shutil


def run(ctx, *, env_args=()):
    # Use the same verifier for the three comparisons, even when the case has
    # its own isolated copy of /case/scripts inside the selected team image.
    helpers = ctx.work / "validator"
    helpers.mkdir()
    shutil.copyfile(Path(__file__).with_name("comparison.py"), helpers / "comparison.py")
    shutil.copyfile(ctx.scripts / "verify.py", helpers / "verify.py")
    prefix = ["env", *env_args] if env_args else []
    ctx.exec([*prefix, ctx.python, "-B", "/case/out/validator/verify.py", ctx.group,
              *[str(card) for card in ctx.cards]], log="run.log", timeout=5400)
    return json.loads((ctx.work / "verdict.json").read_bytes())

"""Run the single-device profile and validate both original and portable results."""
import json


def run(ctx):
    mode = ctx.group
    if mode == 'components':
        ctx.exec(['bash', '-ec', 'export GEMS_VENDOR=kunlunxin FLAGTREE_BACKEND=xpu; '
                  'python -m flagprof run components.yaml --check && '
                  'python -m flagprof run components.yaml --out /case/out/job --json --progress plain'], 'workflow.log')
    else:
        ctx.exec([ctx.python, '-m', 'flagprof', 'run', 'native.yaml', '--check'], 'check.log')
        ctx.exec([ctx.python, '-m', 'flagprof', 'run', 'native.yaml', '--out', '/case/out/job', '--json',
                  '--progress', 'plain'], 'workflow.log')
    ctx.exec(['bash', '-ec', 'cd /case/out; cp /case/scripts/*.yaml .; '
              'python /case/scripts/verify.py ' + mode], 'verify.log')
    metrics = json.loads((ctx.work / 'metrics.json').read_text())
    return dict(checks=dict(binding=True, embedding=True, workflow=True, integrity=True,
                            portable_store=True, device_activity=True, attribution_accounted=True,
                            offline_render=True, component_identity=True),
                metrics=metrics, artifacts=['job/report', 'archive', 'redrawn', 'metrics.json', 'device.json'])

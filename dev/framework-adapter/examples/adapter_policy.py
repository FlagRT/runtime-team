"""Image-side preferences for flagrt-framework-adapter 0.4.0. Never creates approvals."""
from dataclasses import replace
import os

# auto: respect the qualified provider's own preference; opt_in: prefer native;
# blocked: even an explicit request cannot enable it. No rule always means native.
# Keys are device-context backend names, NOT torch device types.
_WEIGHTED = {"linear": "blocked", "embedding": "blocked"}
DEFAULTS = {
    "ascend": {"sigmoid": "auto", "silu": "opt_in", "rms_norm": "blocked", **_WEIGHTED},
    "kunlun": {"sigmoid": "auto", "silu": "opt_in", "rms_norm": "opt_in", **_WEIGHTED},
    "ppu":    {"sigmoid": "auto", "silu": "opt_in", "rms_norm": "opt_in", **_WEIGHTED},
    "cpu":    {"sigmoid": "auto", "silu": "auto", "rms_norm": "opt_in",
               "linear": "auto", "embedding": "auto"},
}


def configure(backend, config, *, opt_in=(), force_native=()):
    """Apply defaults once, before attach. config.rules comes from the trusted launcher."""
    defaults = DEFAULTS[backend]
    if opt_in and "FLAGRT_ADAPTER_OPT_IN" in os.environ:
        raise ValueError("choose --opt-in or FLAGRT_ADAPTER_OPT_IN, not both")
    if opt_in:
        config = replace(config, opt_in=tuple(opt_in))
    requested = config.requested()
    native = set(force_native)
    if native - defaults.keys() or native.intersection(requested):
        raise ValueError("unknown or conflicting native override")
    settings = dict(defaults)
    for op in requested:
        if defaults[op] != "blocked":
            settings[op] = "requested"
    for op in native:
        settings[op] = "native"
    rules = []
    for rule in config.rules:
        if rule.stack.backend != backend or settings[rule.op] in ("blocked", "native"):
            continue
        if defaults[rule.op] == "opt_in" and not rule.prefer_native:
            rule = replace(rule, prefer_native=True)
        rules.append(rule)
    # The adapter still checks the full stack, verification, backward support
    # and tensor contract. 'requested' is not evidence of a call.
    return replace(config, rules=tuple(rules)), settings

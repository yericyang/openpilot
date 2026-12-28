"""RC4 offline shadow policy. Inputs are archived samples, outputs are labels only."""
import csv
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

LIMIT = 255


@dataclass(frozen=True)
class Frame:
    t: float
    speed: float
    target: float
    acc: bool
    brake: bool
    gas: bool
    valid: bool
    standard: int
    hybrid: int
    request: bool


class Shadow:
    """One instance per excerpt. No cross-route learning or live outputs."""
    def __init__(self):
        self.last = None
        self.evidence = []
        self.conflict = False
        self.reset_motion()

    def reset_motion(self):
        self.moving = False
        self.near = self.recovery = None
        self.held = False

    def step(self, f):
        if not f.valid or not all(map(math.isfinite, (f.t, f.speed, f.target))) or not (
                0 <= f.standard <= 1023 and 0 <= f.hybrid <= 1023):
            self.__init__()
            return 'invalid'
        if self.last is not None and not 0 < f.t - self.last <= .04:
            self.__init__()
            return 'gap'
        self.last = f.t
        if f.standard:
            self.conflict = True
        if f.request and f.hybrid:
            self.evidence.append(f.hybrid)
        if self.conflict:
            self.reset_motion()
            return 'layout_conflict'
        if not f.acc or f.brake or f.gas:
            self.reset_motion()
            return 'override_or_off'
        if f.speed < -.2:
            self.reset_motion()
            return 'override_or_off'
        if f.speed > .2:
            self.moving = True
            self.near = None
            self.held = False
        else:
            self.recovery = None
            if self.moving and f.request and f.hybrid and self.layout() == 'hybrid':
                if self.near is None:
                    self.near = f.t
                self.held = f.t - self.near >= .5
                return 'hold_observed' if self.held else 'settling'
            self.reset_motion()
            return 'unconfirmed_stop'
        if f.request or f.hybrid:
            self.recovery = None
            return 'braking'
        # No verified positive torque channel. Study OEM recovery only.
        if f.target <= 0 or f.speed < 0 or f.target - f.speed < 3:
            self.recovery = None
            return 'monitor'
        if self.recovery is None or self.recovery.target != f.target:
            self.recovery = f
        if f.t - self.recovery.t < 2:
            return 'observe'
        if f.speed - self.recovery.speed >= 2:
            self.recovery = f
            return 'speed_rise'
        self.recovery = f
        return 'unresolved_gap'

    def layout(self):
        if self.conflict:
            return 'conflict'
        return 'hybrid' if len(self.evidence) >= 10 and len(set(self.evidence)) >= 3 else 'unknown'


def arbitrate(state, layout, echo):
    """Simulate a single owner for both directions. No output frames or setpoints."""
    if state in ('invalid', 'gap', 'override_or_off', 'layout_conflict'):
        return 'inactive'
    if echo is not None and not all(math.isfinite(x) and 0 <= x <= LIMIT for x in echo):
        return 'reject_range'
    if layout != 'hybrid':
        return 'insufficient_evidence'
    if echo is not None and echo[0] > 0:
        return 'reject_standard_echo'
    if state in ('hold_observed', 'settling', 'unconfirmed_stop'):
        return 'oem_no_resume'
    return 'oem_only'


def rows(path, kind):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in list(csv.reader(stream))[1:]:
            if not row:
                continue
            r = [float(v) if v else None for v in row]
            if kind == 'trip':
                yield Frame(r[0], r[2], r[7], *map(bool, (r[6], r[4], r[5], r[11])),
                            int(r[12]), int(r[13]), bool(r[14])), None
            else:
                # These exports lack a valid flag and set speed. Disable recovery classification.
                echo = (r[18], r[19]) if kind == 'mvl' else None
                yield Frame(r[0], r[2], 0, bool(r[6]), bool(r[4]), bool(r[5]), True,
                            int(r[11]), int(r[12]), bool(r[13])), echo


def replay(path, kind):
    model = Shadow()
    out = dict(samples=0, invalid=0, gaps=0, requests=0, hybrid_requests=0,
               rising_windows=0, unresolved_windows=0, hold_entries=0,
               echo_mismatch=0, echo_over_limit=0, camera_peak=0)
    last = None
    decisions = {}
    for f, echo in rows(path, kind):
        state = model.step(f)
        decision = arbitrate(state, model.layout(), echo)
        decisions[decision] = decisions.get(decision, 0) + 1
        out['samples'] += 1
        out['invalid'] += state == 'invalid'
        out['gaps'] += state == 'gap'
        out['requests'] += f.request
        out['hybrid_requests'] += f.request and f.hybrid > 0
        out['camera_peak'] = max(out['camera_peak'], f.hybrid)
        out['rising_windows'] += state == 'speed_rise'
        out['unresolved_windows'] += state == 'unresolved_gap'
        if state == 'hold_observed' and last != state:
            out['hold_entries'] += 1
            out['first_hold_confirmation_s'] = round(f.t, 3)
        if echo is not None:
            out['echo_mismatch'] += f.request and f.hybrid > 0 and echo[0] > 0 and echo[1] == 0
            out['echo_over_limit'] += max(echo) > LIMIT
        last = state
    out['decisions'] = decisions
    out['layout'] = model.layout()
    return out


if __name__ == '__main__':
    if len(sys.argv) != 5:
        raise SystemExit('Expected ACC-data.csv OEM-1.csv OEM-2.csv MVL-56.csv')
    print(json.dumps({k: replay(Path(p), k) for k, p in zip(
        ['trip', 'stop1', 'stop2', 'mvl'], sys.argv[1:])}, indent=2))

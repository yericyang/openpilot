"""Offline audit of saved RC4 observations. No live bus, actuator or device access."""
import json
import sys
from pathlib import Path


def classify_layout(rows):
  """Describe observed fields only. Never select a vehicle or change live parameters."""
  active = [r for r in rows if r[2] and (r[0] or r[1])]
  if not active:
    return "unknown"
  if all(h > 0 and s == 0 for s, h, _ in active):
    return "hybrid-field"
  if all(s > 0 and h == 0 for s, h, _ in active):
    return "standard-field"
  return "conflict"


def audit(samples, requests):
  # This retrospective definition is for comparing recordings only.
  # A stationary vehicle at engagement is not by itself a completed stop.
  if not samples or any(not r["valid"] or not r["acc"] for r in samples):
    raise ValueError("missing, invalid or disengaged state")
  if any(not 0 < b["t"] - a["t"] <= .04 for a, b in zip(samples, samples[1:])):
    raise ValueError("non-monotonic or discontinuous state trace")
  moving = [i for i, row in enumerate(samples) if abs(row["speed"]) > .2]
  if not moving or moving[-1] == len(samples) - 1:
    raise ValueError("no completed moving-to-still transition")
  held = samples[moving[-1] + 1:]
  t = held[0]["t"]
  if held[-1]["t"] - t < .5:
    raise ValueError("insufficient stationary interval")
  if any(r["pedal"] for r in samples):
    raise ValueError("driver brake intervention")
  before = [v for v in requests if samples[0]["t"] <= v[0] < t]
  after = [v for v in requests if t <= v[0] <= samples[-1]["t"]]
  if not before or not after:
    raise ValueError("missing request samples")
  trace = before + after
  if (trace[0][0] - samples[0]["t"] > .04 or samples[-1]["t"] - trace[-1][0] > .04
      or any(not 0 < b[0] - a[0] <= .04 for a, b in zip(trace, trace[1:]))):
    raise ValueError("incomplete request trace")
  return {
    "layout": classify_layout([r[1:] for r in trace]),
    "observed_stop_s": t,
    "stationary_span_s": round(held[-1]["t"] - t, 3),
    "stationary_samples": len(held),
    "standstill_edges": sum(a["still"] != b["still"] for a, b in zip(held, held[1:])),
    "gas_observed": any(r["gas"] for r in samples),
    "active_hold_flag_seen": any(r["hold"] for r in held),
    "hybrid_at_last_moving_sample": before[-1][2],
    "hybrid_peak_while_stationary": max(r[2] for r in after),
    "standard_peak": max(r[1] for r in trace),
  }


def read_excerpt(path):
  # Whitespace-separated export from the RC4 recorder, times in monotonic seconds.
  # S: t S kmh accel brake gas acc standstill set_kmh hold parking valid raw_kmh
  # can: t can bus standard hybrid request ... (one camera-side copy only)
  states, requests = [], []
  for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
    v = line.split()
    if len(v) < 2:
      continue
    if v[1] == "S":
      states.append(dict(t=float(v[0]), speed=float(v[2]), pedal=bool(int(v[4])),
                         gas=bool(int(v[5])), acc=bool(int(v[6])), still=bool(int(v[7])),
                         hold=bool(int(v[9])), valid=bool(int(v[11]))))
    elif v[1:3] == ["can", "2"]:
      requests.append((float(v[0]), int(v[3]), int(v[4]), int(v[5])))
  return states, requests


if __name__ == "__main__":
  if len(sys.argv) != 2:
    raise SystemExit("usage: python stop_audit.py single-event.txt")
  print(json.dumps(audit(*read_excerpt(sys.argv[1])), indent=2))

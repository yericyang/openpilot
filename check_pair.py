"""Simulate the startup decision only. This script has no Panda or CAN imports."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock as Mock
import sys

if not __debug__:
    raise SystemExit("Assertions are required")
path = Path(sys.argv[1])
src = path.read_text(encoding="utf8")
compile(src, str(path), "exec")
tree = ast.parse(src)
funcs = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in ("matches_odyssey_bench", "panda_ready")]
assert len(funcs) == 2
env = dict(os=Obj(environ={}), cloudlog=Mock(), Panda=Mock())
exec(compile(ast.Module(body=funcs, type_ignores=[]), "offline", "exec"), env)
p = env["Panda"].return_value.__enter__.return_value
tag = "ODY20-BENCH-1-2ac5253d-DEBUG"
for version, same_image, bootstub, skip, expect in [
    (tag, True, False, False, True),
    ("DEV-2ac5253d-DEBUG", True, False, False, False),
    (tag, False, False, False, False),
    (tag, True, True, False, False),
    (tag, True, False, True, False),
    ("", True, False, False, False),
]:
    p.bootstub = bootstub
    p.get_version.return_value = version
    p.up_to_date.return_value = same_image
    env["os"].environ = {"BOARDD_SKIP_FW_CHECK":"1"} if skip else {}
    assert env["panda_ready"]() is expect
p.get_version.side_effect = OSError("simulated failure")
assert env["panda_ready"]() is False
main = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="main")
assert not any(isinstance(n,ast.Call) and ast.unparse(n.func)=="flash_panda" for n in ast.walk(main))
guard = next(n for n in ast.walk(main) if isinstance(n,ast.If) and ast.unparse(n.test)=="not panda_ready()")
assert isinstance(guard.body[-1],ast.Return)
print("PASS: 7 mock firmware checks, no auto-flash call in main, return on mismatch")


"""Offline simulation only. No CAN access, firmware, or changes to the source checkout."""
import ast
from enum import IntFlag
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace as Obj

HERE = Path(__file__).resolve().parent
PIN = "981c4167fef5ed40054b2f31e5e82c8f24c98023"

def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)

def check_python(root):
    honda = root / "opendbc/car/honda"
    def parse(name):
        path = honda / (name + ".py")
        text = path.read_text(encoding="utf8")
        compile(text, str(path), "exec")
        return ast.parse(text)
    def evaluate(block, env):
        exec(compile(ast.Module(body=block, type_ignores=[]), "isolated-test", "exec"), env)

    parse("carstate")
    env = dict(IntFlag=IntFlag, CAR=Obj(HONDA_ODYSSEY_TWN="ody"))
    evaluate([n for n in parse("values").body if isinstance(n, ast.ClassDef)
              and n.name in ("HondaFlags", "HondaSafetyFlags")], env)
    def section(tree, name):
        func = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        return func.body
    block = section(parse("interface"), "_get_params")
    i = next(i for i,n in enumerate(block) if ast.unparse(n).startswith("observed ="))
    for car, flags, param, match in [("ody",32848,260,True),("other",32848,260,False),
                                     ("ody",80,4,False),("ody",34896,292,False),("ody",32848,4,False)]:
        cp = Obj(flags=flags, safetyConfigs=[Obj(safetyParam=param)], openpilotLongitudinalControl=True,
                 pcmCruise=True, autoResumeSng=True, alphaLongitudinalAvailable=False)
        evaluate(block[i:i+3], dict(env, ret=cp, candidate=car))
        assert cp.safetyConfigs[0].safetyParam == (772 if match else param)
        assert cp.openpilotLongitudinalControl == (not match) and cp.pcmCruise
        if match:
            assert not cp.autoResumeSng and not cp.alphaLongitudinalAvailable
    block = section(parse("carcontroller"), "update")
    i = next(i for i,n in enumerate(block) if ast.unparse(n).startswith("stock_nidec ="))
    for resume in (True,False):
        for cancel in (True,False):
            for frame in (0,1,2,10,6000):
                sends=[]
                evaluate(block[i:i+2], dict(env, self=Obj(CP=Obj(openpilotLongitudinalControl=False),frame=frame),
                  no_acc_hud=True, can_sends=sends, CC=Obj(cruiseControl=Obj(resume=resume)), pcm_cancel_cmd=cancel))
                assert not sends
    print("PASS: syntax, five selector cases, twenty isolated longitudinal dispatch cases",flush=True)

def main():
    if not __debug__ or len(sys.argv)<3:
        raise SystemExit("python verify.py PATH_TO_OPENDBC CC [compiler options]")
    repo = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        archive = root / "base.tar"
        run("git","-C",repo,"archive","-o",archive,PIN,"opendbc/safety","opendbc/car/honda")
        run("tar","-xf",archive,"-C",root)
        run("git","apply","--whitespace=error",HERE/"odyssey.patch",cwd=root)
        check_python(root)
        exe=root/("bench.exe" if sys.platform=="win32" else "bench")
        run(*sys.argv[2:],"-std=gnu11","-I",root,HERE/"offline.c","-o",exe,cwd=root)
        run(exe,cwd=root)

if __name__ == "__main__":
    main()

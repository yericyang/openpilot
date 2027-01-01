"""Offline replay of decoded C2 harness CAN frames against a host-only safety build."""
import collections
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import capnp
import zstandard
import verify

HERE = Path(__file__).resolve().parent

def replay(schema, files, exe, allow_tail):
    counts = collections.Counter()
    trace = bytearray()
    short = []
    for path in files:
        with path.open('rb') as fi:
            raw = zstandard.ZstdDecompressor().stream_reader(fi).read()
        sentinel = False
        try:
            for event in schema.Event.read_multiple_bytes(raw):
                kind = event.which()
                if kind == 'sentinel':
                    sentinel = str(event.sentinel.type) in ('endOfSegment', 'endOfRoute')
                elif kind == 'pandaStates':
                    for ps in event.pandaStates:
                        assert str(ps.safetyModel) == 'silent' and not ps.controlsAllowed
                        counts['silent_samples'] += 1
                elif kind == 'sendcan':
                    assert not len(event.sendcan)
                elif kind == 'can':
                    for a in event.can:
                        if a.src != 2:
                            continue  # only the camera-side copy, no duplicate CAN0
                        addr = a.address
                        if addr not in (506,404,829,780,228):
                            continue
                        b = a.dat
                        assert len(b) <= 8
                        trace.extend(addr.to_bytes(2,'little') + bytes([len(b)]) + b.ljust(8,b'\0'))
                        counts[hex(addr)] += 1
                        if addr == 506:
                            assert len(b) == 8
                            counts['request'] += b[2] & 1
                            counts['hybrid_request'] += bool((b[2]&1) and (int.from_bytes(b[6:], 'big')>>6))
                            counts['aeb_indicator'] += bool(b[3]&0x20 or b[5]&3)
        except capnp.KjException as e:
            if not (allow_tail and path == files[-1] and 'segmentSize' in str(e)):
                raise
            short.append('truncated last segment')
        if not sentinel:
            assert allow_tail and path == files[-1]
            short.append('last end marker missing')
    assert counts['silent_samples'] and counts['0x1fa'] and counts['0x194']
    result = subprocess.run([exe],input=bytes(trace),capture_output=True,check=True)
    routing = json.loads(result.stdout)
    assert routing['candidate_brake_pass'] == counts['0x1fa']
    assert routing['base_brake_pass'] == 0
    assert routing['factory_steer_block'] == counts['0x194'] + counts['0xe4']
    assert routing['factory_hud_block'] == counts['0x33d']
    assert routing['brake_host_rejections'] == counts['0x1fa']
    return dict(segments=len(files), warnings=short, camera_counts=dict(counts), simulated=routing)

def main():
    if not __debug__ or len(sys.argv)<6:
        raise SystemExit('python replay.py DBC_GIT SCHEMA_DIR STOP_ROOT TRIP_ROOT CC [cc args]')
    repo,d,stops,trip=map(lambda s:Path(s).resolve(),sys.argv[1:5])
    schema=capnp.load(str(d/'log.capnp'),imports=[str(d)])
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        archive=root/'dbc.tar'
        verify.run('git','-C',repo,'archive','-o',archive,verify.PIN,'opendbc/safety','opendbc/car/honda')
        verify.run('tar','-xf',archive,'-C',root)
        steer=root/'opendbc/car/honda/carcontroller.py'
        before=steer.read_text(encoding='utf8').encode().split(b'if not self.CP.openpilotLongitudinalControl:')[0]
        verify.run('git','apply','--whitespace=error',HERE/'odyssey.patch',cwd=root)
        assert b'create_steering_control' in before and steer.read_text(encoding='utf8').encode().startswith(before.rstrip())
        verify.check_python(root)
        exe=root/('run.exe' if sys.platform=='win32' else 'run')
        verify.run(*sys.argv[5:],'-std=gnu11','-I',root,HERE/'routing.c','-o',exe,cwd=root)
        reports={}
        for i in (20,21):
            reports['stop_'+str(i)]=replay(schema,[stops/str(i)/'rlog.zst'],exe,False)
        files=sorted(trip.glob('00000004--*/rlog.zst'),key=lambda f:int(f.parent.name.split('--')[-1]))
        assert [int(f.parent.name.split('--')[-1]) for f in files] == list(range(25))
        reports['trip']=replay(schema,files,exe,True)
        print(json.dumps(reports,indent=2))
        Path('replay-results.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    main()

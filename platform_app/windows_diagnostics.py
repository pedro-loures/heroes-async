"""Local Windows diagnostics. Never serialize exception text, request data or locals."""
import datetime,faulthandler,os,re,sys,threading,traceback,uuid
from pathlib import Path

base=os.environ.get('HEROES_LOG_BASE','')
if not re.fullmatch(r'session-[a-f0-9]{32}',Path(base).name):base=''
output=None
def record(event,exc=None):
    if output is None:return
    try:
        detail=''
        if exc is not None:
            detail=' '+type(exc).__name__
            for key in ('errno','winerror','code','returncode'):
                value=getattr(exc,key,None)
                if type(value) is int:detail+=f' {key}={value}'
            detail+=' '+' > '.join(f'{Path(f.f_code.co_filename).name}:{n}:{f.f_code.co_name}'
                                    for f,n in traceback.walk_tb(exc.__traceback__))
        print(datetime.datetime.now(datetime.timezone.utc).isoformat(),threading.current_thread().name,event+detail,file=output,flush=True)
    except Exception:pass

def engine_log(folder):
    return Path(base+'-engine-'+uuid.uuid4().hex+'.log') if base else folder/'run.txt'

if base:
    try:
        output=open(base+'-player.log','a',encoding='utf8')
        record('Player starting')
        faulthandler.enable(output,all_threads=True)
        sys.excepthook=lambda typ,exc,tb:record('Unhandled exception',exc)
        threading.excepthook=lambda args:record('Thread exception',args.exc_value)
        sys.unraisablehook=lambda args:record('Unraisable exception',args.exc_value)
    except (OSError,RuntimeError):pass

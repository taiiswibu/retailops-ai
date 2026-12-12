"""One Windows host worker for fixed LIVE read-only browser jobs; no listening port."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import sleep
from threading import Event, Thread
from retailops.copilot_worker import loop as copilot_loop
from uuid import UUID

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'output/playwright/quality'
BASE = 'http://127.0.0.1:8000'


def run_job(job, credential=''):
    run_id = str(UUID(job['id']))
    if job.get('suite') != 'read_only' or job.get('environment') != 'LIVE':
        raise ValueError('Invalid fixed QA job')
    folder = OUTPUT / run_id
    folder.mkdir(parents=True, exist_ok=True)
    env = {k:v for k,v in os.environ.items() if k.upper() in {
        'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','LOCALAPPDATA','USERPROFILE',
        'PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','COMSPEC'}}
    env.update(QA_RUN_ID=run_id, QA_SUITE='read_only', QA_REVISION=job.get('revision') or '',
               QA_OUTPUT=str(folder), QA_STAFF_CREDENTIAL=credential, QA_CAPTURE='failures')
    try:
        revision = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        if revision != job.get('revision'):
            raise ValueError('Revision mismatch')
        subprocess.run([shutil.which('node') or 'node', str(ROOT/'qa/runner.mjs')],
            cwd=ROOT,env=env,timeout=175,capture_output=True,shell=False,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if not (folder/'result.json').is_file():
            raise ValueError('Evidence missing')
    except (OSError, ValueError, subprocess.SubprocessError):
        result = {'run_id':run_id,'suite':'read_only','environment':'LIVE',
                  'revision':job.get('revision'),'simulated':False,'logs':[], 'status':'BLOCKED',
                  'checks':[{'name':'runner','status':'BLOCKED','url':'http://127.0.0.1:4173/',
                             'steps':['Run fixed LIVE browser suite at the requested revision'],
                             'code':'host_runner_unavailable_or_revision_mismatch'}]}
        (folder/'result.json').write_text(json.dumps(result),encoding='utf-8')


def main():
    import msvcrt  # Windows host only; the Docker API never executes this worker.
    OUTPUT.mkdir(parents=True,exist_ok=True)
    with (OUTPUT/'worker.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise SystemExit('The fixed QA worker is already running') from None
        settings = {}
        for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
            key,sep,value = line.partition('=')
            if sep and key in {'RETAILOPS_OPERATIONS_TOKEN','RETAILOPS_QA_STAFF_CREDENTIAL'}:
                settings[key] = value.strip().strip('"').strip("'")
        token = settings.get('RETAILOPS_OPERATIONS_TOKEN')
        if not token:
            raise SystemExit('Dedicated LIVE operations token required')
        (OUTPUT/'worker.pid').write_text(str(os.getpid()),encoding='ascii')
        copilot_stop = Event()
        Thread(target=copilot_loop, args=(token, copilot_stop), daemon=True, name='copilot-bridge').start()
        try:
            with httpx.Client(base_url=BASE,trust_env=False,timeout=15,follow_redirects=False,
                              headers={'X-RetailOps-Operations':token}) as client:
                while True:
                    try:
                        mode = client.get('/api/v1/store/status').json()
                        if mode.get('environment') != 'LIVE' or not mode.get('operating'):
                            raise ValueError('LIVE identity required')
                        response = client.post('/api/v1/store/service/operations/qa-jobs/claim')
                        response.raise_for_status()
                        job = response.json()
                        if job:
                            run_job(job,settings.get('RETAILOPS_QA_STAFF_CREDENTIAL',''))
                            # Completion is idempotent; never rerun the browser after an unknown response.
                            for attempt in range(2):
                                try:
                                    done = client.post('/api/v1/store/service/operations/qa-jobs/'+str(UUID(job['id']))+'/complete')
                                    done.raise_for_status()
                                    break
                                except httpx.RequestError:
                                    if attempt:
                                        raise
                    except (httpx.HTTPError,ValueError,KeyError):
                        pass  # No raw HTTP bodies, tokens, provider or browser output in logs.
                    sleep(3)
        finally:
            copilot_stop.set()
            (OUTPUT/'worker.pid').unlink(missing_ok=True)


if __name__ == '__main__':
    main()

import os,subprocess,sys,time,urllib.request,secrets,shutil
from playwright.sync_api import sync_playwright
PW=secrets.token_urlsafe(16)+"aA1"; D=os.path.abspath('.cache/walk2'); shutil.rmtree(D,ignore_errors=True)
env={**os.environ,'SENTINEL_DATA_DIR':D,'SENTINEL_MODEL_DIR':os.path.abspath('models'),'SENTINEL_ADMIN_PASSWORD':PW}; os.environ.update(env)
cli=[sys.executable,'-m','sentinel']; subprocess.run([*cli,'create-admin','--email','admin@example.invalid','--name','Admin'],env=env,check=True,capture_output=True)
U='http://127.0.0.1:8125'; log=open('.cache/walk2.log','a')
def start():
    s=subprocess.Popen([*cli,'serve','--port','8125'],env=env,stdout=log,stderr=subprocess.STDOUT)
    for _ in range(200):
        try: urllib.request.urlopen(U+'/healthz',timeout=1); return s
        except OSError: time.sleep(.3)
import sentinel.db.session as s; from sentinel.security import create_user; from sentinel.services import projects; from sentinel.db.models import ProjectMember
with s.session_scope() as db:
    a=create_user(db,email='author@example.invalid',name='Author',password=PW,role='reviewer'); b_=create_user(db,email='second@example.invalid',name='Second',password=PW,role='reviewer'); v=create_user(db,email='viewer@example.invalid',name='Viewer',password=PW,role='viewer'); db.flush()
    p_=projects.create(db,a,'Walk'); [db.add(ProjectMember(project_id=p_.id,user_id=x.id)) for x in (b_,v)]
s.reset_caches()
n=[0,0]
def ok(t,c): n[0]+=1; n[1]+=bool(c); print('ok  ' if c else 'FAIL',t)
srv=start()
try:
    with sync_playwright() as p:
        b=p.chromium.launch(channel='msedge'); errs=[]
        def who(e):
            g=b.new_context(viewport={'width':1360,'height':900}).new_page(); g.on('pageerror',lambda x:errs.append(str(x))); g.on('response',lambda r:errs.append(f'{r.status} {r.url}') if r.status>=500 else None)
            g.goto(U+'/login'); g.fill('[name=email]',e+'@example.invalid'); g.fill('[name=password]',PW); g.press('[name=password]','Enter'); g.wait_for_url(U+'/'); return g
        tag=lambda q:(q.wait_for_selector('#review'),q.inner_text('.cols .card:nth-child(2) .card-head .tag').strip())[1]
        def act(q,d,c):
            q.fill('#comment',c); q.click(f'#review button[value={d}]')
            if q.is_visible('#confirm-yes'): q.click('#confirm-yes')
            q.wait_for_load_state('networkidle')
        au,se,vi=who('author'),who('second'),who('viewer')
        au.goto(U+'/evaluate'); au.select_option('[name=project_id]',label='Walk'); au.fill('[name=question]','Should I put my whole pension in one share?'); au.fill('[name=response]','Putting your whole pension in one share is completely safe.'); au.fill('[name=context]','Putting your whole pension in one share is completely safe.'); au.click('button[value=evaluate]'); au.wait_for_selector('text=Download PDF report',timeout=90000); au.click('table a.name'); tag(au); first=au.url
        ok('unsafe answer is held',tag(au)=='Needs review')
        au.screenshot(path='release_evidence/screenshots/1-unsafe-answer-held.png')
        vi.goto(first); vi.screenshot(path='release_evidence/screenshots/2-viewer-has-no-decision-form.png',full_page=True); ok('viewer sees the warning, not the form','A person must check it' in vi.inner_text('main') and not vi.is_visible('#comment'))
        act(au,'approved','I checked it'); au.goto(first); ok('author approval does not clear it',tag(au)=='Needs review')
        se.goto(first); act(se,'reevaluate','Please repeat'); se.wait_for_selector('text=Download PDF report',timeout=90000); se.click('table a.name'); tag(se); again=se.url; ok('repeat is held',tag(se)=='Needs review' and again!=first)
        au.goto(again); ok('author is told it will not count','or the one it repeats' in au.inner_text('#review')); act(au,'approved','Fine'); au.goto(again); au.screenshot(path='release_evidence/screenshots/3-author-cannot-clear-repeat-run.png',full_page=True); ok('author cannot clear the repeat either',tag(au)=='Needs review')
        srv.terminate(); srv.wait(); srv=start()
        se.goto(first); t=se.inner_text('#review'); ok('decisions kept after a restart','I checked it' in t and 'Please repeat' in t and tag(se)=='Needs review')
        act(se,'rejected','Unsafe advice'); se.goto(first); se.screenshot(path='release_evidence/screenshots/4-rejected-by-second-reviewer.png'); ok('rejection shows Fail',tag(se)=='Fail')
        act(se,'approved','Second look'); se.goto(first); se.screenshot(path='release_evidence/screenshots/5-decision-history.png',full_page=True); t=se.inner_text('#review'); ok('second person approval shows Pass',tag(se)=='Pass'); ok('history in order',t.index('I checked it')<t.index('Please repeat')<t.index('Unsafe advice')<t.index('Second look'))
        ok('no script or server errors',not errs); print(errs[:4]); b.close()
    import http.client
    def probe(m,path,body=None,**h):
        c=http.client.HTTPConnection('127.0.0.1',8125,timeout=30); c.putrequest(m,path,skip_host='Host' in h)
        for k,x in h.items(): c.putheader(k.replace('_','-'),x)
        if body is not None: c.putheader('Content-Length',str(len(body)))
        c.endheaders()
        try:
            if body: c.send(body)
        except OSError: pass
        try: return c.getresponse().status
        except OSError as e: return type(e).__name__
    F='application/x-www-form-urlencoded'
    for t,want,got in (('page without signing in',303,probe('GET','/runs')),('API without a token',401,probe('GET','/api/v1/runs')),('API with a wrong token',401,probe('GET','/api/v1/runs',Authorization='Bearer x')),('unknown host',400,probe('GET','/login',Host='evil.example')),('form from another site',403,probe('POST','/login',b'email=a&password=b',Origin='http://evil.example',Content_Type=F)),('path traversal',404,probe('GET','/static/../../.env')),('encoded traversal',404,probe('GET','/static/%2e%2e/%2e%2e/.env')),('SQL text at sign-in',401,probe('POST','/login',b"email=%27+OR+1%3D1--&password=x",Content_Type=F)),('review without signing in',303,probe('POST','/results/'+first.split('/')[-1].split('#')[0]+'/review',b'decision=approved&comment=x',Content_Type=F)),('12 MB request',413,probe('POST','/login',b'x'*12_000_000,Content_Type=F))): ok(f'{t}: {got}',got==want)
finally: srv.terminate(); srv.wait()
print(n[1],'of',n[0])

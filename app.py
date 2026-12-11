"""LegalAI Flask research prototype. Run locally; no case data persisted to disk."""
import os, secrets, time, threading
from functools import lru_cache
from flask import Flask, render_template, request, session, jsonify, redirect, url_for
from dotenv import load_dotenv
from legalai.classifier import classify_case, ClassificationError, MAX_CHARS, referral_for, can_match_solicitors
from legalai.documents import extract_text
from legalai.guidance import ask_legal_ai, SOURCES
from legalai.solicitors import load_directory, matching_firms, CATEGORY_AREAS
from legalai.location import districts, nearby_firms, public_rows, normalize_outcode

load_dotenv()
@lru_cache(maxsize=1)
def directory(): return load_directory()

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=os.getenv('FLASK_SECRET_KEY') or secrets.token_hex(32), MAX_CONTENT_LENGTH=6*1024*1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE')=='1', GROQ_API_KEY=os.getenv('GROQ_API_KEY',''))
    if test_config: app.config.update(test_config)
    # Local, single-process research prototype. Cookie contains only opaque identifiers.
    states={}; lock=threading.RLock(); ttl=3600
    def get_state():
        now=time.monotonic()
        with lock:
            for key,val in list(states.items()):
                if now-val['touched']>ttl: states.pop(key,None)
            sid=session.get('sid')
            if not sid or sid not in states:
                if len(states)>=128: states.pop(min(states,key=lambda k:states[k]['touched']))
                sid=secrets.token_urlsafe(24); session['sid']=sid
                states[sid]={'case':'','name':'','history':[],'assessment':None,'meta':None,'matches':None,'touched':now,'csrf':secrets.token_urlsafe(24),'busy':threading.Lock()}
            state=states[sid]; state['touched']=now
            return state
    @app.before_request
    def protect():
        if request.path.startswith('/api/') and request.method=='POST':
            state=get_state()
            if not secrets.compare_digest(request.headers.get('X-CSRF-Token',''),state['csrf']):
                return jsonify(error='Session expired or invalid request. Refresh the page.'),403
    @app.after_request
    def headers(response):
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Permissions-Policy']='geolocation=(self)'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        return response
    @app.errorhandler(413)
    def too_big(_): return jsonify(error='Upload too large. Maximum file size is 5 MB.'),413
    @app.errorhandler(ValueError)
    def invalid(e): return jsonify(error=str(e)),400
    @app.errorhandler(ClassificationError)
    def llm_error(e): return jsonify(error=str(e)),502
    @app.errorhandler(RuntimeError)
    def service_error(e): return jsonify(error=str(e)),502
    def require_case(s):
        if not s['case']: raise ValueError('Upload or enter a case first.')
    def api_key():
        if not app.config['GROQ_API_KEY']: raise ValueError('Set GROQ_API_KEY in the server .env file, then restart Flask.')
        return app.config['GROQ_API_KEY']
    def body():
        data=request.get_json(silent=True)
        if not isinstance(data,dict): raise ValueError('Expected a JSON object.')
        return data
    @app.get('/')
    def home():
        s=get_state(); return render_template('index.html',csrf=s['csrf'])
    @app.get('/api/state')
    def state():
        s=get_state(); return jsonify(loaded=bool(s['case']),name=s['name'],characters=len(s['case']),history=s['history'],assessment=s['assessment'].model_dump() if s['assessment'] else None,meta=s['meta'],ready=bool(app.config['GROQ_API_KEY']))
    @app.post('/api/case')
    def upload():
        s=get_state()
        if request.form.get('consent')!='yes': raise ValueError('Confirm consent to remote LLM processing.')
        f=request.files.get('file'); text=request.form.get('description','').strip(); name='Typed case'
        if f and f.filename:
            name=f.filename.rsplit('/',1)[-1].rsplit('\\',1)[-1][:150]
            doc=extract_text(name,f.read(5*1024*1024+1)); text=(doc+'\n\n'+text).strip()
        if not text or len(text)>MAX_CHARS: raise ValueError(f'Provide case text of 1–{MAX_CHARS:,} characters.')
        with s['busy']:
            s.update(case=text,name=name,history=[],assessment=None,meta=None,matches=None)
        return jsonify(name=name,characters=len(text))
    @app.post('/api/clear')
    def clear():
        s=get_state()
        with s['busy']: s.update(case='',name='',history=[],assessment=None,meta=None,matches=None)
        return jsonify(ok=True)
    @app.post('/api/classify')
    def classify():
        s=get_state()
        with s['busy']:
            require_case(s)
            if s['assessment'] is None: s['assessment'],s['meta']=classify_case(s['case'],api_key())
            a=s['assessment']; return jsonify(assessment=a.model_dump(),meta=s['meta'],referral=referral_for(a),eligible=can_match_solicitors(a) and a.category in CATEGORY_AREAS)
    @app.post('/api/chat')
    def chat():
        s=get_state(); question=body().get('question','')
        if not isinstance(question,str): raise ValueError('Enter a question.')
        with s['busy']:
            require_case(s)
            # Compact model context: only prior question/answer, never HTML.
            context=[{'question':h['question'],'answer':h['guidance']['answer']} for h in s['history'][-8:]]
            result,meta=ask_legal_ai(s['case'],question,context,api_key())
            guidance=result.model_dump(); sources=[{'title':SOURCES[i][0],'url':SOURCES[i][1]} for i in dict.fromkeys(result.source_ids)]
            entry={'question':question,'guidance':guidance,'sources':sources,'meta':meta}; s['history']=(s['history']+[entry])[-20:]
            return jsonify(entry)
    @app.post('/api/find')
    def find():
        s=get_state(); data=body()
        with s['busy']:
            require_case(s); a=s['assessment']
            if a is None or not can_match_solicitors(a) or a.category not in CATEGORY_AREAS: raise ValueError('A supported legal specialisation is required before finding solicitors.')
            firms,_=directory(); mode=data.get('mode'); codes=[]
            if mode=='location':
                if data.get('consent') is not True: raise ValueError('Location consent is required.')
                codes=districts(lat=data.get('lat'),lon=data.get('lon'),radius=data.get('radius',10000)); result=nearby_firms(firms,a.category,codes)
            elif mode=='postcode':
                code=normalize_outcode(data.get('postcode','')); codes=districts(postcode=code,radius=data.get('radius',10000)); result=nearby_firms(firms,a.category,codes)
            elif mode=='exact':
                codes=[normalize_outcode(data.get('postcode',''))]; result=nearby_firms(firms,a.category,codes)
            elif mode=='town':
                town=str(data.get('town','')).strip()
                if not town or len(town)>100: raise ValueError('Enter a town or city.')
                result=matching_firms(firms,a.category,town=town)
            else: raise ValueError('Choose a location or enter a postcode/town.')
            s['matches']={'rows':public_rows(result),'codes':codes,'mode':mode,'category':a.category}
            return jsonify(total=len(result),rows=s['matches']['rows'][:12],codes=codes,mode=mode,category=a.category,page=1)
    @app.get('/solicitors')
    def solicitor_page():
        s=get_state(); m=s['matches']
        if not s['case'] or m is None:
            return redirect(url_for('home', view='finder'))
        total=len(m['rows']); pages=max(1,(total+11)//12)
        page=max(1,min(pages,request.args.get('page',1,type=int)))
        return render_template('solicitors.html', rows=m['rows'][(page-1)*12:page*12],
                               total=total, page=page, pages=pages, category=m['category'])
    @app.get('/api/results')
    def results():
        s=get_state(); m=s['matches']
        if m is None: raise ValueError('Find matching practices first.')
        page=request.args.get('page',1,type=int)
        if page<1: raise ValueError('Invalid page.')
        return jsonify(total=len(m['rows']),rows=m['rows'][(page-1)*12:page*12],codes=m['codes'],mode=m['mode'],category=m['category'],page=page)
    return app

app=create_app()
if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False)

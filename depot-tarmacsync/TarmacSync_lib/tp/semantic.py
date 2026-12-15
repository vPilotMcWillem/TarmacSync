# -*- coding: utf-8 -*-
"""Optional MiniLM destination resolver for TarmacPilot.

V3.4.12 rule: AI/model work never runs in the X-Plane flight loop.  The main
thread may use only the deterministic lexical fallback.  MiniLM loading and
encoding happen on a daemon worker and are cached for later reuse.
"""
import hashlib
import queue
import re
import threading
from collections import OrderedDict
from .common import _norm_text

_MODEL = None
_MODEL_TRIED = False
_MODEL_LOADING = False
_Q = queue.Queue()
_CACHE = OrderedDict()
_PENDING = set()
_LOCK = threading.RLock()
_THREAD = None
_MAX_CACHE = 128


def _tokens(text):
    raw=re.findall(r"[A-Z]+\d+[A-Z]?|[A-Z]+|\d+", str(text).upper())
    stop={"TAXI","TO","THE","PLEASE","VIA","GO","PROCEED"}
    out=set()
    for tok in raw:
        if tok in stop:
            continue
        if tok in ("GATE","RAMP","PARKING"):
            tok="STAND"
        elif tok == "RWY":
            tok="RUNWAY"
        elif tok in ("HOLD","HOLDINGPOINT"):
            tok="HOLDING"
        out.add(tok)
    return out


def _lex_score(a,b):
    ta,tb=_tokens(a),_tokens(b)
    if not ta or not tb: return 0.0
    inter=len(ta & tb); union=len(ta | tb)
    j=inter/max(1,union)
    ca=re.sub(r'[^A-Z0-9]','',_norm_text(a).upper())
    cb=re.sub(r'[^A-Z0-9]','',_norm_text(b).upper())
    bonus=0.45 if ca and (ca==cb or ca.endswith(cb) or cb.endswith(ca)) else 0.0
    return min(1.0,j+bonus)


def _key(text, candidates, threshold):
    raw=(str(text)+"\0"+"\0".join(map(str,candidates))+"\0%.3f"%float(threshold)).encode("utf-8","ignore")
    return hashlib.sha1(raw).hexdigest()


def _load_model_background():
    global _MODEL,_MODEL_TRIED,_MODEL_LOADING
    with _LOCK:
        if _MODEL_TRIED:
            _MODEL_LOADING=False
            return
        _MODEL_TRIED=True
    try:
        from sentence_transformers import SentenceTransformer
        # Never download while X-Plane is running.  Local model only.
        model=SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', local_files_only=True)
    except Exception:
        model=None
    with _LOCK:
        _MODEL=model
        _MODEL_LOADING=False


def prewarm_semantic_model():
    """Start local MiniLM loading on a daemon thread; never blocks the sim."""
    global _MODEL_LOADING
    with _LOCK:
        if _MODEL_TRIED or _MODEL_LOADING:
            return
        _MODEL_LOADING=True
    threading.Thread(target=_load_model_background, name="TarmacPilot-MiniLM-load", daemon=True).start()


def _worker():
    while True:
        item=_Q.get()
        if item is None:
            _Q.task_done(); return
        key,text,candidates,threshold=item
        result=None
        try:
            prewarm_semantic_model()
            # Loading may still be in progress.  This worker is allowed to wait;
            # X-Plane's main loop is not.
            for _ in range(200):
                with _LOCK:
                    tried=_MODEL_TRIED; loading=_MODEL_LOADING; model=_MODEL
                if tried and not loading:
                    break
                threading.Event().wait(0.025)
            with _LOCK:
                model=_MODEL
            if model is not None:
                emb=model.encode([text]+list(candidates), normalize_embeddings=True)
                q=emb[0]
                scores=[float((q*e).sum()) for e in emb[1:]]
                i=max(range(len(scores)), key=scores.__getitem__)
                result=(candidates[i],scores[i],'MiniLM') if scores[i]>=threshold else (None,scores[i],'MiniLM')
        except Exception:
            result=None
        with _LOCK:
            _PENDING.discard(key)
            if result is not None:
                _CACHE[key]=result
                _CACHE.move_to_end(key)
                while len(_CACHE)>_MAX_CACHE:
                    _CACHE.popitem(last=False)
        _Q.task_done()


def _ensure_worker():
    global _THREAD
    with _LOCK:
        if _THREAD is None or not _THREAD.is_alive():
            _THREAD=threading.Thread(target=_worker,name="TarmacPilot-MiniLM",daemon=True)
            _THREAD.start()


def queue_semantic(text,candidates,threshold=0.68):
    candidates=tuple(candidates)
    if not text or not candidates:
        return None
    key=_key(text,candidates,threshold)
    with _LOCK:
        if key in _CACHE or key in _PENDING:
            return key
        _PENDING.add(key)
    _ensure_worker()
    prewarm_semantic_model()
    _Q.put((key,str(text),candidates,float(threshold)))
    return key


def best_semantic(text, candidates, threshold=0.68):
    """Never execute neural inference on the caller/main thread.

    If a MiniLM result has already been produced in the background, use it.
    Otherwise queue it and immediately use deterministic lexical matching.
    """
    candidates=list(candidates)
    if not text or not candidates: return None,0.0,'none'
    key=_key(text,tuple(candidates),threshold)
    with _LOCK:
        cached=_CACHE.get(key)
        if cached is not None:
            _CACHE.move_to_end(key)
            return cached
    queue_semantic(text,candidates,threshold)
    scores=[_lex_score(text,c) for c in candidates]
    i=max(range(len(scores)), key=scores.__getitem__)
    return (candidates[i],scores[i],'lexical') if scores[i]>=threshold else (None,scores[i],'lexical')


def resolve_destination_semantic(net, router, text, current_rwy=None):
    """Return the same tuple shape as router.classify_input, or None."""
    labels=[]; mapping={}
    for name in net.stands:
        for label in (name,'stand '+name,'gate '+name,'ramp '+name):
            labels.append(label); mapping[label]=('stand',name)
    for rwy in router.runway_ends():
        for label in (rwy,'runway '+rwy):
            labels.append(label); mapping[label]=('rwy',rwy)
        for hp,tr in router.holds(rwy):
            for label in (hp,'holding '+hp,'holding point '+hp,'holding point %s runway %s'%(hp,rwy)):
                labels.append(label); mapping[label]=('hp',(rwy,(hp,tr)))
    best,score,method=best_semantic(text,labels)
    return (mapping.get(best),score,method) if best else (None,score,method)

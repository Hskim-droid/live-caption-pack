"""Single-user loopback review server. No file paths or remote model endpoints in requests."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import re
import secrets
import socket
import webbrowser

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse, Response
import uvicorn

from caption_pack.segments import SegmentEvent, SegmentStore, guard, check_text
from caption_pack.subtitles import MAX_CUES
from caption_pack.stabilize import LocalAgreementStabilizer
from caption_pack.export import to_ass, to_srt, to_vtt
from caption_pack.project import MAX_WIRE, Project, encode, from_events, shape, strict_json, transform
from caption_pack.runtime import label, running, options

ASSETS = Path(__file__).resolve().parent/"clients"
TYPES = {"editor.html":"text/html", "view.html":"text/html", "measure.html":"text/html", "compare.html":"text/html",
         "editor.js":"application/javascript", "view.js":"application/javascript", "measure.js":"application/javascript", "compare.js":"application/javascript", "metrics_schema.js":"application/javascript",
         "editor.css":"text/css","view.css":"text/css", "measure.css":"text/css", "compare.css":"text/css"}
WS_SIZE = 131072
ROOM_SIZE = 2 * 1024 * 1024
PROTECTION = {
    "Cache-Control":"no-store", "Referrer-Policy":"no-referrer",
    "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; connect-src 'self'; style-src 'self'; "
                               "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "Permissions-Policy":"camera=(), microphone=(), geolocation=()",
}


def allowed(scope):
    host = scope.headers.get("host", "")
    if len(scope.headers.getlist("host")) != 1 or len(scope.headers.getlist("origin"))>1:
        return False
    peer = scope.client.host if scope.client else ""
    if not ((peer=="testclient" and host=="testserver") or
            (peer in ("127.0.0.1","::1") and re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::\d{1,5})?",host))):
        return False
    return scope.headers.get("origin") in (None,"http://"+host)


async def obj(req, optional=False):
    raw=bytearray()
    async for part in req.stream():
        if len(raw)+len(part)>MAX_WIRE:
            raise HTTPException(413, "reduce request size")
        raw.extend(part)
    if optional and not raw:
        return {}
    if req.headers.get("content-type","").split(";")[0].strip().lower()!="application/json":
        raise HTTPException(415, "use application/json")
    v=strict_json(bytes(raw))
    guard(type(v)is dict,"object required")
    return v


def align(events,dst,previous):
    """Reuse same-speaker, same-text drafts. Only exact receipts retain review."""
    if previous is None:
        return from_events(events,dst)
    labels=[None]*len(events) if any(x.seg==0 for x in events) else [str(x.seg) for x in events]
    terms=previous.json()["glossary"]
    guard(dst==previous.dst,"translation direction changed")
    current={r["event"]["seg"]:r for r in previous.rows}
    keep={}
    for ev in events:
        old=current.get(ev.seg)
        if old and all(old["event"][key]==getattr(ev,key)
                       for key in ("session","lang","speaker","text")):
            keep[ev.seg]=dict(old,approval=None)
    revised=Project._build(events,labels,dst,terms,keep)
    for item in revised.rows:
        seg=item["event"]["seg"]
        old=current.get(seg)
        if old and old["receipt"]==item["receipt"]:
            keep[seg]=old
    return Project._build(events,labels,dst,terms,keep)


class Room:
    def __init__(self,sid,data):
        shape(data,[],["lang","privacy","speaker","auto_draft"])
        self.auto_draft=data.get("auto_draft",False)
        guard(type(self.auto_draft)is bool,"auto_draft must be a boolean")
        self.queued=0
        self.sid=sid
        self.lang=data.get("lang","ko")
        self.speaker=data.get("speaker","S1")
        guard(self.lang in ("ko","en") and data.get("privacy","local")=="local","local Korean and English only")
        check_text(self.speaker,96,allow_empty=True)
        self.dst="ko" if self.lang=="en" else "en"
        self.store=SegmentStore()
        self.stable=LocalAgreementStabilizer()
        self.project=None
        self.view={}
        self.clients=set()
        self.sizes={}

    def emit(self, payload):
        for queue in tuple(self.clients):
            if queue.full():
                self.disconnect(queue)
            else:
                queue.put_nowait(payload)

    def disconnect(self, queue):
        self.clients.discard(queue)
        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(None)

    def close(self):
        for queue in tuple(self.clients):
            self.disconnect(queue)
        self.store.discard(self.sid)
        self.project=None
        self.view.clear()
        self.sizes.clear()
        self.stable=LocalAgreementStabilizer()

    def update_view(self,project,always=None):
        self.project=project
        for row in project.rows:
            seg=row["event"]["seg"]
            old=self.view[seg]
            new=dict(old,target=row["target"],checked=row["checked"],issues=row["issues"],dst=project.dst)
            if always==seg or new!=old:
                self.view[seg]=new
                self.emit(new)

    def ingest(self,body):
        guard(type(body)is dict and not body.get("tr"),"supply source only")
        ev=SegmentEvent.from_dict({"lang":self.lang,"speaker":self.speaker}|body,self.sid)
        guard(ev.lang==self.lang,"language mismatch")
        old=self.store.get(self.sid,ev.seg)
        if old is not None and ev.rev<old.rev:
            raise HTTPException(409,"stale revision")
        if old is not None and ev.rev==old.rev and ev==old:
            return dict(self.view[ev.seg],outcome="duplicate")
        if old is not None and (ev.rev==old.rev or old.is_final and not ev.is_final
                                or old.state=="edited" and ev.state!="edited"):
            raise HTTPException(409,"revision conflict")
        guard(ev.text.strip(),"empty cue")
        size=len(encode(ev.to_dict()))
        guard((old is not None or len(self.sizes)<MAX_CUES) and size<=WS_SIZE and
              sum(self.sizes.values())-self.sizes.get(ev.seg,0)+size<=ROOM_SIZE,"session limit")
        if ev.is_final:
            cues=[e for e in self.store.finals(self.sid) if e.seg!=ev.seg]+[ev]
            project=align(sorted(cues,key=lambda x:(x.t0,x.seg)),self.dst,self.project)
        self.store.apply(ev)
        self.sizes[ev.seg]=size
        if ev.is_final:
            self.stable.reset_segment(ev.seg)
            fixed,tail=ev.text,""
        else:
            fixed,tail=self.stable.push_partial(ev.seg,ev.text)
        self.view[ev.seg]=dict(ev.to_dict(),committed=fixed,tail=tail,target=None,checked=False,issues=[],dst=self.dst)
        if ev.is_final:
            self.update_view(project,always=ev.seg)
        else:
            self.emit(self.view[ev.seg])
        return dict(self.view[ev.seg],outcome="accepted")


def create_app(engine=None):
    rooms={}
    busy=asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            for room in rooms.values():
                room.close()
            rooms.clear()

    app=FastAPI(title="Openbox 2",docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)

    @app.middleware("http")
    async def boundaries(request,call_next):
        if not allowed(request):
            return JSONResponse({"detail":"loopback only"},status_code=403,headers=PROTECTION)
        response=await call_next(request)
        response.headers.update(PROTECTION)
        return response

    @app.exception_handler(ValueError)
    async def invalid(req,exc):
        # No request text, model messages, local filenames or exception traces.
        detail=str(exc)
        safe=bool(re.fullmatch(r"[A-Za-z0-9 ._,/-]{1,104}", detail))
        return JSONResponse({"detail":detail if safe else "invalid input"},status_code=422)

    def get(sid):
        room=rooms.get(sid)
        if not room:
            raise HTTPException(404,"unknown session")
        return room

    def assets(item):
        if item not in TYPES:
            raise HTTPException(404)
        p=ASSETS/item
        if not p.is_file() or p.is_symlink():
            raise HTTPException(404)
        return Response(p.read_bytes(),media_type=TYPES[item])

    async def action(data):
        if data.get("op")=="translate":
            if busy.locked():
                raise HTTPException(409,"another translation is running")
            if data.get("seg")is None and data.get("segments")is None:
                guard(type(data.get("project"))is dict and type(data["project"].get("rows"))is list and
                      len(data["project"]["rows"])<=24,"choose one to eight segments for longer subtitles")
            async with busy:
                try:
                    return await asyncio.to_thread(transform,data,engine)
                except ValueError:
                    raise
                except Exception:
                    raise HTTPException(503,"local translation unavailable") from None
        return transform(data,engine)

    async def ingest(room,body):
        """Send the source first. An opted-in request waits for its own draft only."""
        receipt=room.ingest(body)
        if (not room.auto_draft or receipt["outcome"]!="accepted" or
                receipt["state"]=="partial" or receipt["target"] is not None):
            return receipt
        if room.queued>=8:
            return dict(receipt,draft="busy")
        seg=receipt["seg"]
        current=room.project
        source=current.rows[current.locate(seg)]["source"]
        def unchanged():
            if rooms.get(room.sid) is not room or room.project is None:
                return False
            row=room.project.rows[room.project.locate(seg)]
            return row["source"]==source and row["target"] is None
        room.queued+=1
        try:
            async with busy:
                if not unchanged():
                    return dict(receipt,draft="superseded")
                # Translate once, then rebase onto any unrelated events received in the meantime.
                draft=await asyncio.to_thread(current.translate,engine,seg)
                if not unchanged():
                    return dict(receipt,draft="superseded")
                row=draft.rows[draft.locate(seg)]
                p=room.project
                room.update_view(p._revise(p.events,{seg:row}))
                return dict(room.view[seg],outcome="accepted",draft="ready")
        except Exception:
            return dict(receipt,draft="failed" if unchanged() else "superseded")
        finally:
            room.queued-=1

    @app.get("/")
    async def editor():
        return assets("editor.html")

    @app.get("/clients/{item}")
    async def client_asset(item:str):
        return assets(item)

    @app.get("/health")
    async def health():
        return {"version":2,"ok":True,"engine":label(engine),"local":True,"automatic":engine is not None}

    @app.post("/api/action")
    async def review(req:Request):
        return await action(await obj(req))

    @app.post("/sessions")
    async def create(req:Request):
        if len(rooms)>=16:
            raise HTTPException(429,"close an existing room")
        data=await obj(req,True)
        sid=secrets.token_hex(16)
        new=Room(sid,data)
        guard(not new.auto_draft or engine is not None,"local engine required")
        rooms[sid]=new
        return dict(session=sid,lang=new.lang,privacy="local",target=new.dst,auto_draft=new.auto_draft)

    @app.delete("/sessions/{sid}")
    async def delete(sid:str):
        get(sid).close()
        del rooms[sid]
        return {"closed":True}

    @app.post("/sessions/{sid}/segments")
    async def post_segment(sid:str,req:Request):
        data=await obj(req)
        return await ingest(get(sid),data)

    @app.get("/sessions/{sid}/project")
    async def project(sid:str):
        p=get(sid).project
        if p is None:
            raise HTTPException(409,"no final segments")
        return {"project":p.json(),"auto_draft":get(sid).auto_draft}

    @app.post("/sessions/{sid}/apply")
    async def change(sid:str,req:Request):
        data=await obj(req)
        room=get(sid)
        p=room.project
        if p is None or data.get("expect")!=p.stamp:
            raise HTTPException(409,"refresh the meeting")
        guard(data.get("op") in ("edit","terms","translate","review","export")
              and "project"not in data and "source"not in data,"use a source revision")
        result=await action(dict(data,project=p.json()))
        if rooms.get(sid)is not room or room.project is not p:
            raise HTTPException(409,"stale answer discarded")
        if "project"in result:
            room.update_view(Project.load(result["project"]))
        return result

    def source_export(sid,fmt):
        exports={"srt":to_srt,"vtt":to_vtt,"ass":to_ass}
        guard(fmt in exports,"unsupported format")
        room=get(sid)
        events=room.store.finals(sid)
        guard(events,"no final segments")
        return dict(mode="source",lang=room.lang,fmt=fmt,text=exports[fmt](events))

    @app.get("/sessions/{sid}/export.{fmt}")
    async def export(sid:str,fmt:str,req:Request):
        guard(not req.query_params,"use apply to request a translation")
        return source_export(sid,fmt)

    @app.get("/sessions/{sid}/source.{fmt}",response_class=PlainTextResponse)
    async def source(sid:str,fmt:str,req:Request):
        guard(not req.query_params,"source only")
        result=source_export(sid,fmt)
        return PlainTextResponse(result["text"],headers={
            "X-Caption-Mode":"source","Content-Language":result["lang"],
            "Content-Disposition":f'attachment; filename="source.{fmt}"'})

    @app.websocket("/sessions/{sid}/ingest")
    async def receive(sid:str,ws:WebSocket):
        if not allowed(ws) or sid not in rooms:
            await ws.close(code=1008)
            return
        room=rooms[sid]
        await ws.accept()
        try:
            while rooms.get(sid) is room:
                raw=await ws.receive_text()
                if rooms.get(sid)is not room:
                    break
                try:
                    guard(len(raw.encode())<=WS_SIZE,"event too large")
                    await ws.send_json(await ingest(room,strict_json(raw)))
                except (ValueError,HTTPException):
                    await ws.send_json({"outcome":"rejected"})
            await ws.close()
        except (WebSocketDisconnect,RuntimeError,KeyError):
            return

    @app.websocket("/sessions/{sid}/view")
    async def watch(sid:str,ws:WebSocket):
        if not allowed(ws) or sid not in rooms or len(rooms[sid].clients)>=16:
            await ws.close(code=1008)
            return
        mode=ws.query_params.get("mode","meeting")
        if mode not in ("meeting","stage","mobile"):
            await ws.close(code=1008)
            return
        def visible(row):
            if mode=="meeting":return row
            return {k:(None if k=="target" and not row["checked"] else row[k]) for k in
                    ("seg","rev","state","speaker","lang","t0","t1","committed","tail","target","checked","dst")}
        room=rooms[sid]
        queue=asyncio.Queue(maxsize=32)
        room.clients.add(queue)
        initial=sorted(room.view.values(),key=lambda row:(row["t0"],row["seg"]))
        wait=None
        try:
            await ws.accept()
            for row in initial:
                await ws.send_json(visible(row))
            wait=asyncio.create_task(ws.receive())
            while True:
                message=asyncio.create_task(queue.get())
                try:
                    done,_=await asyncio.wait((wait,message),return_when=asyncio.FIRST_COMPLETED)
                    if wait in done:
                        if wait.result()["type"]!="websocket.disconnect":
                            await ws.close(code=1008)
                        return
                    row=message.result()
                    if row is None:
                        await ws.close(code=1001)
                        return
                    await asyncio.wait_for(ws.send_json(visible(row)),5)
                finally:
                    message.cancel()
        except (WebSocketDisconnect,RuntimeError,TimeoutError):
            pass
        finally:
            if wait:
                wait.cancel()
            room.clients.discard(queue)
    return app


app=create_app()


def serve(engine,port,auto_open):
    guard(0<=port<65536,"invalid port")
    import contextlib
    with contextlib.closing(socket.socket(socket.AF_INET,socket.SOCK_STREAM)) as server:
        server.bind(("127.0.0.1",port))
        server.setblocking(False)
        url=f"http://127.0.0.1:{server.getsockname()[1]}/"
        class LocalServer(uvicorn.Server):
            async def startup(self,*a,**kw):
                await super().startup(*a,**kw)
                if self.started:
                    print(url,flush=True)
                    if auto_open:
                        webbrowser.open(url)
        config=uvicorn.Config(create_app(engine),host="127.0.0.1",port=port,workers=1,access_log=False,
                              log_level="warning",proxy_headers=False,server_header=False,ws_max_size=WS_SIZE)
        try:
            LocalServer(config).run(sockets=[server])
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Openbox 2 local review")
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--open",action="store_true")
    options(parser)
    args=parser.parse_args()
    with running(args)as active:
        serve(active,args.port,args.open)

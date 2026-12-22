import threading
import unittest
from fastapi.testclient import TestClient
from caption_pack.local_mt import Candidate
import gateway


class Clock:
    privacy = "local"
    name = "test"
    profile = {"engine":"test","kind":"clock"}

    def __init__(self):
        self.start=threading.Event()
        self.proceed=threading.Event()

    def render_pair(self,*args):
        self.start.set()
        if not self.proceed.wait(timeout=5):
            raise RuntimeError("missing edit")
        return Candidate("Open the door.")


def body(**changes):
    return {"seg":1,"rev":1,"state":"final","text":"문을 여세요.","t0":0.,"t1":3.} | changes


class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.model=Clock()
        self.client=TestClient(gateway.create_app(self.model))
        self.client.__enter__()
        response=self.client.post("/sessions",json={"lang":"ko","privacy":"local"})
        self.assertEqual(response.status_code,200)
        self.room="/sessions/"+response.json()["session"]

    def tearDown(self):
        self.client.__exit__(None,None,None)

    def emit(self,**data):
        return self.client.post(self.room+"/segments",json=body(**data))

    def action(self,op,**kwargs):
        data=self.client.get(self.room+"/project").json()
        return self.client.post(self.room+"/apply",json={"op":op,"expect":data["project"]["stamp"],**kwargs})

    def test_network(self):
        self.assertEqual(self.client.get("/health",headers={"Host":"other.invalid"}).status_code,403)
        self.assertEqual(self.client.post("/sessions",headers={"Origin":"https://other.invalid"},json={}).status_code,403)
        self.assertEqual(self.client.post("/sessions",json={"privacy":"cloud"}).status_code,422)
        self.assertEqual(self.client.post("/sessions",content='{"lang":"ko","lang":"en"}',
                                          headers={"content-type":"application/json"}).status_code,422)
        self.assertGreaterEqual(self.client.post("/api/action",data={"op":"upload"}).status_code,400)
        self.assertEqual(self.client.get("/clients/../gateway.py").status_code,404)
        self.assertEqual(self.emit(session="other").status_code,422)
        self.assertEqual(self.emit(tr={"en":"anything"}).status_code,422)
        self.assertEqual(self.emit(lang="en").status_code,422)

    def test_conflict(self):
        self.assertEqual(self.emit().status_code,200)
        self.assertEqual(self.emit().json()["outcome"],"duplicate")
        self.assertEqual(self.emit(text="덮지 마세요.").status_code,409)
        self.assertEqual(self.emit(rev=2,state="edited").status_code,200)
        self.assertEqual(self.emit(rev=3).status_code,409)
        self.assertEqual(self.emit().status_code,409)
        self.assertEqual(self.client.delete(self.room).status_code,200)
        self.assertEqual(self.emit().status_code,404)

    def test_late_answer_is_discarded(self):
        self.emit()
        answers=[]
        worker=threading.Thread(target=lambda:answers.append(self.action("translate",seg=1)))
        worker.start()
        try:
            self.assertTrue(self.model.start.wait(timeout=3))
            self.assertEqual(self.emit(rev=2,state="edited",text="창문을 여세요.").status_code,200)
        finally:
            self.model.proceed.set()
            worker.join(5)
        self.assertEqual(answers[0].status_code,409)
        self.assertIsNone(self.client.get(self.room+"/project").json()["project"]["rows"][0]["target"])
        self.assertEqual(self.action("export",mode="draft",fmt="vtt").status_code,422)

    def test_view_and_apply(self):
        with self.client.websocket_connect(self.room+"/ingest") as writer:
            writer.send_json(body(state="partial"))
            self.assertEqual(writer.receive_json()["outcome"],"accepted")
            self.assertEqual(self.client.get(self.room+"/project").status_code,409)
            with self.client.websocket_connect(self.room+"/view") as viewer:
                self.assertEqual(viewer.receive_json()["committed"],"")
                self.assertEqual(self.emit(rev=2).status_code,200)
                self.assertEqual(viewer.receive_json()["committed"],"문을 여세요.")
                self.model.proceed.set()
                self.assertEqual(self.action("translate",seg=1).status_code,200)
                self.assertEqual(viewer.receive_json()["target"],"Open the door.")
                self.assertEqual(self.action("review",seg=1).status_code,200)
                self.assertTrue(viewer.receive_json()["checked"])
                self.assertIn("Open the door.",self.action("export",mode="reviewed",fmt="srt").json()["text"])
                self.assertEqual(self.emit(seg=2,text="다음입니다.",t0=4,t1=6).status_code,200)
                rows=self.client.get(self.room+"/project").json()["project"]["rows"]
                self.assertTrue(rows[0]["checked"])
                self.assertFalse(rows[1]["checked"])
                self.assertEqual(self.emit(state="edited",rev=3,text="수정됨").status_code,200)
                self.assertIsNone(self.client.get(self.room+"/project").json()["project"]["rows"][0]["target"])

    def test_preserve_draft_on_timing_but_require_reapproval(self):
        self.emit().raise_for_status()
        self.action("edit",seg=1,target="Open the door.").raise_for_status()
        for rev,t1 in [(2,3.),(3,4.)]:
            self.action("review",seg=1).raise_for_status()
            self.emit(rev=rev,t1=t1).raise_for_status()
            project=self.client.get(self.room+"/project").json()["project"]
            row=project["rows"][0]
            self.assertEqual(row["target"],"Open the door.")
            self.assertFalse(row["checked"])
            self.assertEqual(row["event"]["t1"],t1)
            self.assertEqual(self.action("export",mode="reviewed",fmt="srt").status_code,422)
        self.emit(rev=4,speaker="S2").raise_for_status()
        self.assertIsNone(self.client.get(self.room+"/project").json()["project"]["rows"][0]["target"])

    def test_source_export_is_explicit(self):
        self.emit().raise_for_status()
        for fmt in ("srt","vtt","ass"):
            api=self.client.get(self.room+"/export."+fmt).json()
            self.assertEqual(api["mode"],"source")
            download=self.client.get(self.room+"/source."+fmt)
            self.assertEqual(download.headers["X-Caption-Mode"],"source")
            self.assertIn("source."+fmt,download.headers["Content-Disposition"])
            self.assertEqual(download.text,api["text"])
            self.assertIn("문을 여세요.",download.text)
        self.assertEqual(self.client.get(self.room+"/export.srt?mode=reviewed").status_code,422)

    def opt_in(self):
        res=self.client.post("/sessions",json={"auto_draft":True})
        res.raise_for_status()
        self.room="/sessions/"+res.json()["session"]
        self.assertTrue(res.json()["auto_draft"])

    def test_local_event_drafts_after_final_only_and_stripped_from_stage(self):
        self.opt_in()
        self.emit(state="partial").raise_for_status()
        self.assertFalse(self.model.start.is_set())
        self.model.proceed.set()
        with self.client.websocket_connect(self.room+"/ingest") as ingest:
            ingest.send_json(body(rev=2))
            result=ingest.receive_json()
            self.assertEqual(result["draft"],"ready")
            self.assertFalse(result["checked"])
            self.assertEqual(result["target"],"Open the door.")
            self.model.start.clear()
            ingest.send_json(body(rev=2))
            self.assertEqual(ingest.receive_json()["outcome"],"duplicate")
            self.assertFalse(self.model.start.is_set())
        for view in ("stage","mobile"):
            with self.client.websocket_connect(self.room+"/view?mode="+view) as viewer:
                row=viewer.receive_json()
                self.assertIsNone(row["target"])
                self.assertNotIn("issues",row)
        self.action("review",seg=1).raise_for_status()
        with self.client.websocket_connect(self.room+"/view?mode=stage") as viewer:
            self.assertEqual(viewer.receive_json()["target"],"Open the door.")
            self.emit(rev=3,t1=4).raise_for_status()
            self.assertIsNone(viewer.receive_json()["target"])
            self.assertFalse(self.model.start.is_set())

    def test_manual_edit_beats_a_late_local_draft(self):
        self.opt_in()
        replies=[]
        first=threading.Thread(target=lambda:replies.append(self.emit().json()))
        first.start()
        try:
            self.assertTrue(self.model.start.wait(2))
            self.action("edit",seg=1,target="Manually translated.").raise_for_status()
        finally:
            self.model.proceed.set()
            first.join(4)
        self.assertEqual(replies[0]["draft"],"superseded")
        self.assertEqual(self.client.get(self.room+"/project").json()["project"]["rows"][0]["target"],
                         "Manually translated.")

    def test_reject_automatic_without_local_model(self):
        with TestClient(gateway.create_app()) as c:
            self.assertEqual(c.post("/sessions",json={"auto_draft":True}).status_code,422)
        self.assertEqual(self.client.post("/sessions",json={"auto_draft":"yes"}).status_code,422)

    def test_engine_failure_preserves_final_source(self):
        self.opt_in()
        def failure(*args):
            raise RuntimeError("no details")
        self.model.render_pair=failure
        res=self.emit()
        self.assertEqual(res.json()["draft"],"failed")
        self.assertNotIn("details",res.text)
        self.assertIsNone(self.client.get(self.room+"/project").json()["project"]["rows"][0]["target"])

"""Local stdio tools. No path input, file writes, microphone, server ports or approval method."""
import asyncio

from .review import flags, glossary
from .project import Project, encode, pair
from .segments import guard


def fields(properties,optional=()):
    return {"type":"object","properties":properties,"additionalProperties":False,
            "required":[k for k in properties if k not in optional]}


def server_for(engine):
    from mcp.server import Server
    from mcp.types import Tool, ToolAnnotations
    from .cli import receipt

    server=Server("Openbox 2",version="0.2.0")
    hints=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)
    lang={"type":"string","enum":["ko","en"]}
    text={"type":"string","minLength":1,"maxLength":4096}
    num={"type":"integer","minimum":0}
    codes={"type":"array","items":{"type":"string"}}
    common=dict(src=lang,dst=lang,terms={"type":"object","maxProperties":100,
              "propertyNames":{"minLength":1,"maxLength":96},
              "additionalProperties":{"type":"string","minLength":1,"maxLength":96}})
    unchecked={"type":"boolean","const":False}
    inspect=Tool(name="openbox_check_translation",annotations=hints,
        description="Flag differences in a Korean/English text pair. No automatic approval.",
        inputSchema=fields(dict(common,text=text,translation=text),["terms"]),
        outputSchema=fields(dict(issues=codes,approved=unchecked)))
    draft=Tool(name="openbox_subtitle_draft",annotations=hints,
        description="Use a local model for up to eight plain SRT or VTT cues. Returns draft VTT with warnings.",
        inputSchema=fields(dict(common,subtitles=dict(text,maxLength=8192)),["terms"]),
        outputSchema=fields(dict(draft_vtt={"type":"string"},approved=unchecked,stamp={"type":"string"},
            source=lang,target=lang,segments=num,translated=num,reviewed={"type":"integer","const":0},
            issues={"type":"array","items":fields(dict(seg=num,codes=codes))})))

    @server.list_tools()
    async def available():
        return [inspect,draft] if engine is not None else [inspect]

    def process(name,a):
        guard(name in (inspect.name,draft.name),"unknown tool")
        pair(a["src"],a["dst"])
        guard(len(encode(a))<=8192,"short text only")
        terms=glossary(a.get("terms",{}))
        if name==inspect.name:
            return {"issues":list(flags(a["text"],a["translation"],terms)),"approved":False}
        guard(engine is not None,"local model required")
        p=Project.parse(a["subtitles"],a["src"],a["dst"],terms=terms)
        guard(len(p.rows)<=8,"at most eight cues")
        q=p.translate(engine)
        out={"draft_vtt":q.export("vtt","draft"),"approved":False,**receipt(q)}
        guard(len(encode(out))<=16384,"reduce cue count")
        return out

    limited=asyncio.Lock()
    @server.call_tool()
    async def handle(name,arguments):
        guard(not limited.locked(),"another job is running")
        async with limited:
            try:
                return await asyncio.to_thread(process,name,arguments)
            except Exception:
                raise ValueError("check input, language pair, size or local engine") from None
    return server


async def serve(engine):
    from mcp.server.stdio import stdio_server
    server=server_for(engine)
    async with stdio_server()as(read,write):
        await server.run(read,write,server.create_initialization_options())

"""Test MCP locale su copie temporanee di un progetto misto e uno audio."""
import asyncio
import json
from pathlib import Path
import shutil
import sys
import tempfile
import soundfile as sf

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def verify(exe, audio, mixed):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for source, name in [(audio, "Audio.band"), (mixed,"Mixed.band")]:
            shutil.copytree(source,root/name)
        spec = StdioServerParameters(command=str(Path(exe).resolve()),args=[str(root)])
        async with stdio_client(spec) as (r,w), ClientSession(r,w) as c:
            await c.initialize()
            tools = await c.list_tools()
            print([t.name for t in tools.tools])
            assert len(tools.tools)==8

            async def call(tool, bad=False, **args):
                result = await c.call_tool("lgs_"+tool,args)
                assert result.isError == bad, result.content
                if not bad:
                    return json.loads(result.content[0].text)

            assert (await call("list"))["total"]==2
            assert (await call("list",limit=1,offset=1))["items"]==["Mixed.band"]
            catalog = await call("effects")
            settings = catalog["parameters"]
            assert {"bass","mid","treble","ratio","limiter","echo","feedback","delay_ms",
                    "reverb","damping","decay"}<=settings.keys()
            assert "Sala da concerto" in catalog["spaces"]
            excerpt = next((root/"Mixed.band"/"Media"/"Audio Files").glob("*.wav"))
            samples,hz = sf.read(excerpt,start=441000,frames=441000,dtype="float32")
            sf.write(root/"short.wav",samples,hz,subtype="FLOAT")
            fx = {"op":"fx","track":1,"settings":{"bass":3,"mid":-2,"treble":4,"limiter":-1}}
            await call("export",project="short.wav",output="render.wav",effects=[fx],bits=32)
            assert sf.info(root/"render.wav").frames==len(samples)
            fx["settings"].update(reverb=22,echo=25,feedback=20,delay_ms=200,decay=1.5)
            await call("export",project="short.wav",output="room.wav",effects=[fx],bits=32)
            assert sf.info(root/"room.wav").frames==len(samples)+round(1.5*hz)
            assert (await call("analyze",file="render.wav"))["peak_dbfs"] is not None
            await call("export",True,project="short.wav",output="bad.wav",effects=[dict(fx,settings={"bass":90})])
            if "--demucs" in sys.argv:
                parts = await call("separate",file="short.wav",folder="Parti")
                assert len(parts["wav"])==4
                assert all(sf.info(root/"Parti"/file).frames==len(samples) for file in parts["wav"])
                print("Demucs",parts["device"])
            await call("inspect",True,project="../Mixed.band")
            await call("inspect",True,project=str(root/"Mixed.band"))
            start = await call("inspect",project="Mixed.band")
            assert start["track_count"]==9 and start["regions"]["total"]==9
            a = await call("inspect",project="Audio.band")
            assert a["track_count"]==4
            notes = await call("notes",project="Mixed.band",region=1,limit=1)
            assert len(notes["items"])==1
            edits = [{"op":"split","region":1,"seconds":96},
                     {"op":"split","region":3,"seconds":96},
                     {"op":"edit","region":4,"clip_gain":-3},
                     dict(fx,track=2),
                     {"op":"normalize","track":2,"unit":"peak","target":-3},
                     {"op":"note","region":1,"index":1,"velocity":64}]
            change = dict(project="Mixed.band",output="Cut.band",actions=edits)
            assert (await call("edit",**change))["regions"]==11
            await call("edit",True,**change)
            cut = await call("inspect",project="Cut.band")
            assert cut["regions"]["items"][3]["clip_gain"]==-3
            assert cut["regions"]["items"][2]["fx"]==cut["regions"]["items"][3]["fx"]==fx["settings"]
            assert abs((await call("analyze",file="Cut.band",track=2))["peak_dbfs"]+3)<.1
            assert cut["track_count"]==9 and cut["frames"]==start["frames"]
            assert (await call("notes",project="Cut.band",region=1,limit=1))["items"][0][3]==64
            assert (await call("inspect",project="Mixed.band"))==start
            await call("export",project="Cut.band",output="Notes.mid")
            await call("export",True,project="Cut.band",output="Notes.mid")
            await call("export",True,project="Cut.band",output="../Other.wav")
            await call("export",project="Cut.band",output="Track.mp3",track=2,bitrate=128)
            await call("edit",project="Mixed.band",output="Import.band",actions=[{"op":"import","file":"Track.mp3"}])
            assert (await call("inspect",project="Import.band"))["track_count"]==10
            edits = [{"op":"new_track","kind":"mono","name":"Voce"},
                     {"op":"insert_audio","file":"short.wav","track":10,"seconds":2},
                     {"op":"track_type","track":10,"kind":"stereo"},
                     {"op":"remove_track","track":1}]
            await call("edit",project="Mixed.band",output="Voice.band",actions=edits)
            voice = await call("inspect",project="Voice.band")
            last = voice["regions"]["items"][-1]
            assert voice["track_count"]==9 and last["kind"]=="stereo" and last["name"]=="Voce"
            assert abs(last["start_seconds"]-2)<.0001 and not last["empty"]
            print("MCP OK")


if __name__=="__main__":
    asyncio.run(verify(*sys.argv[1:4]))

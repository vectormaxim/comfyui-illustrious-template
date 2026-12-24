"""The server part of "Watch in ComfyUI": pass a run's progress on to the tabs that watch it.

ComfyUI sends a run's progress only to the client id that queued it, and holds one socket per id (server.py: `sockets[sid] = ws`).
A tab that took that id would cut off whoever queued the run, ishikawa's own progress. So a watching tab keeps the id it has, and
what is sent to the run's client is sent to the watching tabs too. The run's client gets exactly what it got before.

A watcher joins in the middle of a run: the page needs `execution_start` to know the run, and the nodes done so far. `Run` keeps
that much of the run in progress, and `replay` sends it once the page has the graph on its canvas."""
import logging

# protocol.BinaryEventTypes; ComfyUI has kept these numbers since they exist, and the browser reads the first three by number
PREVIEW_IMAGE, UNENCODED_PREVIEW_IMAGE, TEXT, PREVIEW_IMAGE_WITH_METADATA = 1, 2, 3, 4
LATEST = ("execution_start", "execution_cached", "progress_state", "executing", "progress")  # of each, the newest says it all
ENDS = ("execution_success", "execution_error", "execution_interrupted")


class Run:
    """What a tab that joins now has to be told about the run in progress."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.latest, self.executed = {}, []

    def note(self, event, data):
        if event in ENDS or event == "execution_start" or (event == "executing" and data.get("node") is None):
            self.clear()
        if event == "executing":
            self.latest.pop("progress", None)  # the last node's
        if event == "executed":
            self.executed.append(data)
        elif event in LATEST and not (event == "executing" and data.get("node") is None):
            self.latest[event] = data

    def messages(self, prompt_id):
        """[(event, data)] in the order a page expects them; none when the run in progress is another one by now."""
        start = self.latest.get("execution_start")
        if not start or start.get("prompt_id") != prompt_id:
            return []
        latest = dict(self.latest)
        return ([(k, latest[k]) for k in LATEST[:2] if k in latest] + [("executed", d) for d in list(self.executed)]
                + [(k, latest[k]) for k in LATEST[2:] if k in latest])


class Follow:
    def __init__(self, server):
        self.server, self.watchers, self.run = server, set(), Run()
        self.send = server.send_sync
        self.warned = False

    def send_sync(self, event, data, sid=None):
        """In place of PromptServer.send_sync. It is called from inside the running prompt, so nothing here may raise into it."""
        self.send(event, data, sid)
        if sid is None or sid != self.server.client_id:
            return  # sent to every tab already, or not a run's message
        try:
            if isinstance(data, dict):
                self.run.note(event, data)
            if self.watchers:
                self.pass_on(event, data, sid)
        except Exception:
            if not self.warned:
                logging.exception("ishikawa_follow: could not pass a run's progress on; the run is not affected")
            self.warned = True

    def pass_on(self, event, data, sid):
        if event == TEXT:
            return  # encoded for what the run's own client understands, which a watching tab may read differently
        if event == UNENCODED_PREVIEW_IMAGE:  # what a client that is no ComfyUI page gets; the page draws only the kind that names its node
            now = self.run.latest.get("progress") or {}
            node = now.get("node")
            if node is None:
                return
            event, data = PREVIEW_IMAGE_WITH_METADATA, (data, {
                "node_id": node, "display_node_id": node, "real_node_id": node, "parent_node_id": None, "prompt_id": now.get("prompt_id")})
        for tab in list(self.watchers):
            if tab not in self.server.sockets:
                self.watchers.discard(tab)  # closed; one that only lost its connection asks again within seconds
            elif tab != sid:
                self.send(event, data, tab)

    def look(self, sid, have):
        """Make the tab `sid` a watcher and answer with the running prompt, its graph too unless the tab has it."""
        if sid in self.server.sockets:
            self.watchers.add(sid)
        running = self.server.prompt_queue.get_current_queue_volatile()[0]
        if not running:
            return {"prompt_id": None}
        prompt_id, graph, extra = running[0][1:4]
        if prompt_id == have:
            return {"prompt_id": prompt_id}
        return {"prompt_id": prompt_id, "prompt": graph, "workflow": (extra.get("extra_pnginfo") or {}).get("workflow")}

    def replay(self, sid, prompt_id):
        messages = self.run.messages(prompt_id) if sid in self.server.sockets else []
        for event, data in messages:
            self.send(event, data, sid)
        return len(messages)


def install(server):
    from aiohttp import web

    follow = Follow(server)
    server.send_sync = follow.send_sync

    @server.routes.get("/ishikawa/follow")
    async def look(request):
        sid = request.query.get("sid")
        if not sid:  # ishikawa asks whether this pod can be watched
            return web.json_response({"follow": 1})
        return web.json_response(follow.look(sid, request.query.get("have")))

    @server.routes.post("/ishikawa/follow/replay")
    async def replay(request):
        return web.json_response({"sent": follow.replay(request.query.get("sid"), request.query.get("prompt_id"))})

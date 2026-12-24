#!/usr/bin/env python3
"""Self-check: "Watch in ComfyUI" (src/ishikawa_follow), no ComfyUI and no pod needed.

The server part runs against a stand-in for PromptServer; the page's logic.js runs under node (skipped without node).

Run: python3 tools/test_follow.py        (stdlib only)
"""
import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parents[1] / "src" / "ishikawa_follow"
spec = importlib.util.spec_from_file_location("follow", PACK / "follow.py")
follow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(follow)

GRAPH = {"3": {"class_type": "KSampler", "inputs": {"seed": 1}}}


class Server:
    """What follow.py uses of ComfyUI's PromptServer."""

    def __init__(self):
        self.client_id, self.sockets, self.sent, self.running = "ishikawa-1", {"ishikawa-1": 1, "tab": 1, "tab2": 1}, [], []
        self.prompt_queue = self

    def send_sync(self, event, data, sid=None):
        self.sent.append((sid, event, data))

    def get_current_queue_volatile(self):
        return self.running, []


class ServerPart(unittest.TestCase):
    def setUp(self):
        self.server = Server()
        self.follow = follow.Follow(self.server)

    def run_sends(self, event, data, sid="ishikawa-1"):
        self.follow.send_sync(event, data, sid)

    def got(self, sid):
        return [(e, d) for s, e, d in self.server.sent if s == sid]

    def start(self, prompt_id="p1", extra=None):
        self.server.running = [(0, prompt_id, GRAPH, extra or {}, [])]
        self.run_sends("execution_start", {"prompt_id": prompt_id})
        self.run_sends("execution_cached", {"nodes": [], "prompt_id": prompt_id})

    def test_the_runs_client_gets_what_it_got_and_every_watching_tab_a_copy(self):
        self.follow.look("tab", "")
        self.follow.look("tab2", "")
        self.start()
        self.run_sends("executing", {"node": "3", "prompt_id": "p1"})
        self.assertEqual([e for e, _ in self.got("ishikawa-1")], ["execution_start", "execution_cached", "executing"])
        self.assertEqual(self.got("tab"), self.got("ishikawa-1"))
        self.assertEqual(self.got("tab2"), self.got("ishikawa-1"))

    def test_nothing_is_copied_without_a_watching_tab_nor_what_is_not_the_runs(self):
        self.start()
        self.assertEqual({s for s, _, _ in self.server.sent}, {"ishikawa-1"})
        self.follow.look("tab", "")
        self.server.sent.clear()
        self.run_sends("status", {}, None)  # every tab gets it already
        self.run_sends("feature", {}, "tab2")
        self.assertEqual([s for s, _, _ in self.server.sent], [None, "tab2"])

    def test_a_tab_that_queued_the_run_itself_gets_it_once(self):
        self.server.client_id = "tab"
        self.follow.look("tab", "")
        self.run_sends("executing", {"node": "3"}, "tab")
        self.assertEqual(len(self.got("tab")), 1)

    def test_a_closed_tab_is_forgotten(self):
        self.follow.look("tab", "")
        del self.server.sockets["tab"]
        self.start()
        self.assertEqual(self.got("tab"), [])
        self.assertEqual(self.follow.watchers, set())
        self.follow.look("tab", "")
        self.assertEqual(self.follow.watchers, set(), "no socket: nothing to send to")

    def test_a_look_answers_with_the_graph_only_when_the_tab_lacks_it(self):
        self.assertEqual(self.follow.look("tab", ""), {"prompt_id": None})
        self.start(extra={"extra_pnginfo": {"workflow": {"nodes": []}}})
        self.assertEqual(self.follow.look("tab", ""), {"prompt_id": "p1", "prompt": GRAPH, "workflow": {"nodes": []}})
        self.assertEqual(self.follow.look("tab", "p1"), {"prompt_id": "p1"})

    def test_a_tab_that_joins_late_is_told_the_start_what_is_done_and_the_node_at_work(self):
        self.start()
        self.run_sends("executing", {"node": "1", "prompt_id": "p1"})
        self.run_sends("progress", {"node": "1", "value": 1, "prompt_id": "p1"})
        self.run_sends("executed", {"node": "1", "prompt_id": "p1"})
        self.run_sends("progress_state", {"nodes": {"1": {}, "3": {}}, "prompt_id": "p1"})
        self.run_sends("executing", {"node": "3", "prompt_id": "p1"})
        self.assertEqual(self.follow.replay("tab", "p1"), 5)
        self.assertEqual([e for e, _ in self.got("tab")], ["execution_start", "execution_cached", "executed", "progress_state", "executing"])
        self.assertEqual(self.got("tab")[-1][1]["node"], "3")

    def test_no_replay_of_another_run_nor_of_one_that_is_over(self):
        self.start()
        self.assertEqual(self.follow.replay("tab", "p2"), 0)
        for over in (("execution_success", {"prompt_id": "p1"}), ("execution_error", {"prompt_id": "p1"}), ("executing", {"node": None})):
            self.start()
            self.run_sends(*over)
            self.assertEqual(self.follow.replay("tab", "p1"), 0, over)

    def test_a_bare_preview_reaches_the_tab_with_its_node(self):
        self.follow.look("tab", "")
        self.start()
        self.run_sends("progress", {"node": "3", "value": 1, "prompt_id": "p1"})
        self.run_sends(follow.UNENCODED_PREVIEW_IMAGE, ("JPEG", "picture", 512))
        event, (picture, about) = self.got("tab")[-1]
        self.assertEqual((event, picture), (follow.PREVIEW_IMAGE_WITH_METADATA, ("JPEG", "picture", 512)))
        self.assertEqual((about["display_node_id"], about["prompt_id"]), ("3", "p1"))
        self.assertEqual(self.got("ishikawa-1")[-1][0], follow.UNENCODED_PREVIEW_IMAGE)

    def test_a_failure_here_never_reaches_the_run(self):
        self.follow.look("tab", "")
        self.follow.pass_on = lambda *a: 1 / 0
        with self.assertLogs(level="ERROR"):
            self.start()
        self.assertEqual(len(self.got("ishikawa-1")), 2)


PAGE = """
import { flatDetail, flatPrompt, layoutFor, nodesOf, signature } from "@@LOGIC@@"
const sub = { id: "u-1", nodes: [{ id: 12, type: "VAEDecode", mode: 4 }], links: [] }
const workflow = { nodes: [{ id: 50, type: "u-1" }, { id: 3, type: "KSampler" }, { id: 9, type: "Note" }], definitions: { subgraphs: [sub] } }
const fits = (w, p) => layoutFor(w, p) === w
const odd = { nodes: [{ id: 46, type: "u-1" }], definitions: { subgraphs: [
  { id: "u-1", nodes: [{ id: "undefined", type: "u-2" }, { id: 45, type: "Detect" }], links: [{ id: 1, origin_id: 45, origin_slot: 0, target_id: "undefined", target_slot: 0 }] },
  { id: "u-2", nodes: [{ id: 40, type: "Detailer" }], links: [] }] } }
const mended = layoutFor(odd, { "46:45": { class_type: "Detect" }, "46:0:40": { class_type: "Detailer" } })
const prompt = { "3": { class_type: "KSampler", inputs: { seed: 5 } }, "50:12": { class_type: "VAEDecode", inputs: { samples: ["3", 0], size: [1, 2] } } }
console.log(JSON.stringify({
  ids: [...nodesOf(workflow).keys()],
  fits: [fits(workflow, prompt), fits(workflow, { "3": { class_type: "Other" } }), fits(workflow, { "4": { class_type: "KSampler" } }), layoutFor(null, prompt) !== null, layoutFor(workflow, {}) !== null],
  mended: [[...nodesOf(mended).keys()], mended.definitions.subgraphs[0].links[0].target_id, odd.definitions.subgraphs[0].nodes[0].id],
  asIs: layoutFor(odd, { "46:undefined:40": { class_type: "Detailer" } }) === odd,
  same: [signature(prompt) === signature({ "50:12": prompt["50:12"], "3": { class_type: "KSampler", inputs: { seed: 6 } } }), signature(prompt) === signature({ "3": prompt["3"] })],
  flat: flatPrompt({ ...prompt, "7": { class_type: "SaveImage", inputs: { images: ["50:12", 0] } } }),
  executing: [flatDetail("executing", "50:12"), flatDetail("executing", null), flatDetail("status", "50:12")],
  state: flatDetail("progress_state", { prompt_id: "a:b", nodes: { "50:12": { node_id: "50:12", display_node_id: "50:12", parent_node_id: null, prompt_id: "a:b", value: 1 } } }),
  cached: flatDetail("execution_cached", { nodes: ["3", "50:12"] })
}))
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PagePart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", PAGE.replace("@@LOGIC@@", (PACK / "js" / "logic.js").as_uri())],
                             capture_output=True, text=True, timeout=30)
        assert out.returncode == 0, out.stderr
        cls.got = json.loads(out.stdout)

    def test_a_workflow_fits_when_it_holds_every_queued_node(self):
        self.assertEqual(self.got["ids"], ["50:12", "3", "9"])
        self.assertEqual(self.got["fits"], [True, False, False, False, False])

    def test_the_node_saved_as_undefined_is_found_under_the_id_ishikawa_queues_it_with(self):
        self.assertEqual(self.got["mended"], [["46:0:40", "46:45"], 0, "undefined"])
        self.assertTrue(self.got["asIs"])

    def test_runs_that_differ_in_values_only_share_the_canvas(self):
        self.assertEqual(self.got["same"], [True, False])

    def test_without_subgraphs_graph_and_messages_agree_on_the_ids(self):
        self.assertEqual(list(self.got["flat"]), ["3", "7", "50_12"])
        self.assertEqual(self.got["flat"]["7"]["inputs"]["images"], ["50_12", 0])
        self.assertEqual(self.got["flat"]["50_12"]["inputs"], {"samples": ["3", 0], "size": [1, 2]})
        self.assertEqual(self.got["executing"], ["50_12", None, "50:12"])
        self.assertEqual(self.got["state"], {"prompt_id": "a:b", "nodes": {"50_12": {
            "node_id": "50_12", "display_node_id": "50_12", "parent_node_id": None, "prompt_id": "a:b", "value": 1}}})
        self.assertEqual(self.got["cached"]["nodes"], ["3", "50_12"])


if __name__ == "__main__":
    unittest.main()

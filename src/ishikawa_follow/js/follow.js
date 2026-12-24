// The page part of "Watch in ComfyUI" (ishikawa #705). Opened as `/?follow=1`, this tab shows the run that is going: its graph on
// the canvas in one workflow tab, the working node lit up by ComfyUI itself from the messages follow.py passes on, and the next
// run in the same tab. It only watches: it never queues, answers or stops anything.
import { app } from "../../scripts/app.js"
import { api } from "../../scripts/api.js"
import { flatDetail, flatPrompt, layoutFor, nodesOf, signature } from "./logic.js"

const EVERY_MS = 2000
const NAME = "Running now"  // the workflow tab the runs are shown in
const CURRENT = "workflows/ishikawa/_current.json"  // ishikawa writes a draft here, laid out by hand, before it queues it

// ComfyUI drops the address's parameters once it opens a workflow, so a reload is recognised by what this tab was opened for.
const KEEP = "ishikawa.follow"
const reloaded = performance.getEntriesByType("navigation")[0]?.type === "reload"
const FOLLOWING = new URLSearchParams(location.search).get("follow") === "1" || (reloaded && sessionStorage.getItem(KEEP) === "1")
if (FOLLOWING) sessionStorage.setItem(KEEP, "1")
else sessionStorage.removeItem(KEEP)

let shown = null  // the prompt id on the canvas
let shape = null  // its signature
let tab = null  // its workflow tab
let flat = false  // the canvas has no subgraphs: the graph as queued, laid out by ComfyUI
let missed = false  // the socket was gone for a while

const workflows = () => app.extensionManager.workflow
const inFront = () => !tab || workflows().activeWorkflow === tab
const call = async (route, options) => (await api.fetchApi(route, options)).json()

async function laidOut(run) {
  const sent = layoutFor(run.workflow, run.prompt)
  if (sent) return sent
  const r = await api.fetchApi("/userdata/" + encodeURIComponent(CURRENT))
  return r.ok ? layoutFor(await r.json(), run.prompt) : null
}

async function putOnCanvas(run) {
  const workflow = await laidOut(run)
  // A tab of this name left by an earlier visit (ComfyUI restores its tabs): use it again.
  const old = tab ?? workflows().openWorkflows.find((w) => w.isTemporary && w.filename === NAME)
  if (old && workflows().activeWorkflow !== old) await workflows().openWorkflow?.(old)
  if (workflow) {
    const graph = structuredClone(workflow)
    const nodes = nodesOf(graph)
    for (const id of Object.keys(run.prompt)) nodes.get(id).mode = 0  // it runs, whatever the last draft had bypassed
    flat = false
    await app.loadGraphData(graph, true, true, NAME)
  } else {
    flat = true
    await app.loadApiJson(flatPrompt(run.prompt), NAME)
    app.rootGraph.arrange(60)
  }
  tab = workflows().activeWorkflow
}

async function fitView() {
  await new Promise((done) => setTimeout(done, 300))  // nodes get their size once drawn
  await app.extensionManager.command.execute("Comfy.Canvas.FitView")
}

/** The run's own values (its seed, its prompt) on the nodes of the top level; the ones inside a subgraph are the workflow's. */
function setValues(prompt) {
  for (const [id, node] of Object.entries(prompt)) {
    const widgets = app.rootGraph.getNodeById(id)?.widgets ?? []  // the canvas may be inside a subgraph you opened
    for (const w of widgets) {
      const value = node.inputs?.[w.name]
      if (value !== undefined && !Array.isArray(value) && w.value !== value) w.value = value
    }
  }
  app.canvas.setDirty(true, true)
}

/** Tell the page that this run is the one of this workflow tab. The page of the pinned ComfyUI (1.58) lights up any run while it has
 *  none of its own; later ones (seen on 1.62) only a run they queued from the workflow in front. The page offers extensions no way
 *  to say so, so this goes to its store; where that is not to be found, nothing happens. */
function claim(promptId) {
  const stores = document.getElementById("vue-app")?.__vue_app__?.config.globalProperties.$pinia?._s
  stores?.get("execution")?.ensureSessionWorkflowPath?.(promptId, tab.path, tab.instanceId)
}

async function look() {
  if (!inFront()) return  // you are looking at another workflow: it stays; back on this one, the run is followed again
  const run = await call(`/ishikawa/follow?sid=${encodeURIComponent(api.clientId)}&have=${encodeURIComponent(shown ?? "")}`)
  if (!run.prompt_id) return
  if (run.prompt) {
    shown = run.prompt_id
    const next = signature(run.prompt)
    const other = next !== shape
    if (other) await putOnCanvas(run)
    shape = next
    claim(run.prompt_id)
    setValues(flat ? flatPrompt(run.prompt) : run.prompt)
    if (other) await fitView()
  } else if (!missed) return
  missed = false
  await call(`/ishikawa/follow/replay?sid=${encodeURIComponent(api.clientId)}&prompt_id=${encodeURIComponent(run.prompt_id)}`, { method: "POST" })
}

let looking = false
let again = false
async function step() {
  again = true
  if (looking) return
  looking = true
  while (again) {
    again = false
    try {
      if (api.clientId) await look()
    } catch (e) {
      console.warn("ishikawa_follow:", e)
    }
  }
  looking = false
}

/** cg-image-filter's page answers the pod by itself: it asks for its pictures again on every tick, and cancels when a run is
 *  interrupted. Here nobody is asked: the pick stays where the run was started, in ishikawa. */
function onlyWatch() {
  api.addEventListener("cg-image-filter-images", (e) => e.stopImmediatePropagation())
  let interrupted = false
  const dispatch = api.dispatchCustomEvent
  api.dispatchCustomEvent = function (type, detail) {
    interrupted = type === "execution_interrupted"
    try {
      return dispatch.call(this, type, flat && inFront() ? flatDetail(type, detail) : detail)
    } finally {
      interrupted = false
    }
  }
  const fetchApi = api.fetchApi
  api.fetchApi = function (route, options) {
    if (interrupted && String(route).startsWith("/cg-image-filter-message")) return Promise.resolve(new Response("{}"))
    return fetchApi.call(this, route, options)
  }
}

if (FOLLOWING) {
  onlyWatch()  // now, before any extension's setup(), so that listener is the first one
  app.registerExtension({
    name: "ishikawa.follow",
    // On a fresh pod ComfyUI greets its first visitor with the template browser, over the canvas. Not here.
    init: () => app.extensionManager.setting.set("Comfy.TutorialCompleted", true),
    setup() {
      api.addEventListener("execution_start", () => step())  // the next run, without waiting for the next look
      api.addEventListener("reconnected", () => { missed = true; step() })
      setInterval(step, EVERY_MS)
      step()
    }
  })
}

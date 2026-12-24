// The parts of follow.js that need no page, so tools/test_follow.py can run them under node.

const parts = (id) => String(id).split(":")

/** Every node of an editor workflow by the id the queue knows it by ("50", or "50:12" inside a subgraph). */
export function nodesOf(workflow) {
  const subgraphs = new Map((workflow?.definitions?.subgraphs ?? []).map((s) => [s.id, s]))
  const out = new Map()
  const walk = (nodes, prefix) => {
    for (const n of nodes ?? []) {
      const id = prefix + n.id
      const inner = subgraphs.get(n.type)
      if (inner) walk(inner.nodes, id + ":")
      else out.set(id, n)
    }
  }
  walk(workflow?.nodes, "")
  return out
}

/** Is `workflow` the laid out form of the queued graph `prompt`: does it hold each of its nodes, under the same id and of the same type? */
function fits(workflow, prompt) {
  const nodes = nodesOf(workflow)
  const ids = Object.keys(prompt)
  return ids.length > 0 && ids.every((id) => nodes.get(id)?.type === prompt[id].class_type)
}

/** This template's detailer stages hold a node saved with the id "undefined"; ishikawa queues it as 0 (its flatten.py). */
function mended(workflow) {
  const id = (v) => (v === "undefined" ? 0 : v)
  const subgraph = (s) => ({
    ...s,
    nodes: s.nodes.map((n) => ({ ...n, id: id(n.id) })),
    links: s.links.map((l) => ({ ...l, origin_id: id(l.origin_id), target_id: id(l.target_id) }))
  })
  return { ...workflow, definitions: { ...workflow.definitions, subgraphs: workflow.definitions.subgraphs.map(subgraph) } }
}

/** `workflow` as the canvas needs it to show the queued graph `prompt`, or null when it is not that graph's. */
export function layoutFor(workflow, prompt) {
  if (fits(workflow, prompt)) return workflow
  const other = workflow?.definitions?.subgraphs?.length ? mended(workflow) : null
  return fits(other, prompt) ? other : null
}

/** Two runs of one graph have the same signature: only values differ, so the canvas can stay as it is. */
export function signature(prompt) {
  return Object.keys(prompt).sort().map((id) => id + " " + prompt[id].class_type).join("\n")
}

/** "50:12" names a node inside a subgraph. On a canvas without subgraphs it needs a plain id. */
export const flatId = (id) => parts(id).join("_")

/** The queued graph with plain ids, for a canvas without subgraphs. */
export function flatPrompt(prompt) {
  const link = (v) => (Array.isArray(v) && v.length === 2 && typeof v[0] === "string" && v[0] in prompt ? [flatId(v[0]), v[1]] : v)
  return Object.fromEntries(Object.entries(prompt).map(([id, n]) => [
    flatId(id),
    { ...n, inputs: Object.fromEntries(Object.entries(n.inputs ?? {}).map(([k, v]) => [k, link(v)])) }
  ]))
}

const NODE_FIELDS = new Set(["node", "display_node", "node_id", "display_node_id", "parent_node_id", "real_node_id",
  "nodeId", "displayNodeId", "parentNodeId", "realNodeId"])
const RUN_EVENTS = new Set(["executing", "executed", "execution_cached", "execution_error", "execution_interrupted",
  "progress", "progress_state", "b_preview_with_metadata"])

/** What the page is told about a run, with the ids `flatPrompt` gave its nodes. */
export function flatDetail(type, detail) {
  if (!RUN_EVENTS.has(type) || detail == null) return detail
  if (typeof detail !== "object") return flatId(detail)  // executing: the node itself
  const out = { ...detail }
  for (const k of Object.keys(out)) if (NODE_FIELDS.has(k) && out[k] != null) out[k] = flatId(out[k])
  if (Array.isArray(out.nodes)) out.nodes = out.nodes.map(flatId)
  else if (out.nodes) out.nodes = Object.fromEntries(Object.entries(out.nodes).map(([id, n]) => [flatId(id), flatDetail("progress", n)]))
  return out
}

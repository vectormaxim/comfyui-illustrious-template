# Illustrious SDXL Detailer Pipeline, ComfyUI on RunPod

SDXL/Illustrious generation followed by a cascade of Impact-Pack detailer passes — face, eyes,
mouth, hands, body, hips — then an Ultimate SD Upscale pass and a final detailer pass on the
upscaled image. Four workflows ship — three are the same job at different sizes, and one adds a
batch-and-pick step; see [Which workflow](#which-workflow).

## Before you deploy

Click Edit Template and open the environment variables tab. Set `download_illustrious` to `true`.
It is off by default. A pod with the flag off boots a working but empty ComfyUI: the workflow
opens with blank loader dropdowns and looks broken.

This template ships **no checkpoint and no LoRAs of its own** — those are the only two things you
have to supply. Both slots carry the placeholder `Your_Character_LoRA_Here.safetensors`; bring your
own via `CIVITAI_CHECKPOINTS` / `CIVITAI_LORAS` (see below), then pick your file from each loader's
dropdown once it has landed.

Everything else is fetched for you: the ControlNets, all the detector models, and the
`4x-AnimeSharp` upscale model come down with `download_illustrious`, and the DWPose and
DepthAnything weights are pulled on first use and cached on the network volume. The `LoadImage`
nodes are the exception — upload your own reference images and point the loaders at them.

FYI: this template is built for CUDA 13.0 and above.

## Environment variables

| Variable | Default | What it does |
|---|---|---|
| `download_illustrious` | false | Downloads the shared models (ControlNets, upscaler, detector models) and copies the workflow |
| `download_anima` | false | Copies the Anima keeper-filter detailer workflow and downloads the stock text encoder (Qwen3 0.6B), VAE (Qwen-Image), detectors and upscaler. The Anima diffusion model itself comes from `CIVITAI_DIFFUSION_MODELS` |
| `download_wan` | false | Downloads what the Wan 2.2 image-to-video graph shares with any Wan 2.2 I2V A14B model: the umt5 text encoder, the Wan 2.1 VAE, the lightx2v 4-step LoRA pair (1022) and RIFE 4.26 for frame interpolation. It copies no workflow (that comes with `download_wan_experts`); on its own it is enough to run a Wan merge from CivitAI through a graph you already have |
| `download_wan_experts` | false | Copies `Wan/Wan22_I2V` and downloads everything it names, including the two 14 GB fp8 experts (high and low noise). About 37 GB in all |
| `CIVITAI_CHECKPOINTS` | empty | Comma-separated CivitAI version IDs, downloaded to `models/checkpoints`. This is how you get the SDXL/Illustrious checkpoint. |
| `CIVITAI_DIFFUSION_MODELS` | empty | Comma-separated CivitAI version IDs (or CivitAI URLs), downloaded to `models/diffusion_models`. This is how you get an Anima model: `2983680` is WAI-ANIMA v1.0. Needs `civitai_token`. |
| `CIVITAI_TEXT_ENCODERS` | empty | Same, into `models/text_encoders`. For an Anima finetune that ships its own text encoder — see [Anima models that ship their own text encoder](#anima-models-that-ship-their-own-text-encoder). Needs `civitai_token`. |
| `CIVITAI_LORAS` | empty | Comma-separated CivitAI version IDs, downloaded to `models/loras`. This is how you get your character/style LoRAs. |
| `civitai_token` | empty | Your CivitAI API token. Also feeds Civicomfy (see below), so leave its in-app API Key field blank. `CIVITAI_TOKEN` and `CIVITAI_API_KEY` work too. |
| `HF_TOKEN` | empty | Optional. Raises your Hugging Face rate limit, which makes a first boot less likely to stall. |

## Once it is up

Click Connect, then open port 8188 for ComfyUI or port 8888 for JupyterLab. The boot log is at
`/workspace/comfyui.log`.

Open the Workflows tab in ComfyUI and look in the `Illustrious` folder. The pod also writes three
notes into the top of that list on first boot: Welcome, Adding Models, and Troubleshooting.

The two older workflows carry notes in the graph explaining each group of nodes. The subgraph
workflow does not — its stages are named and self-contained, and the walkthrough below replaces
them.

### Watching a run

Open ComfyUI as `/?follow=1` (ishikawa's `Watch in ComfyUI` button does) and the tab shows the run that is going, whoever queued
it: its graph on the canvas in one workflow tab, `Running now`, fitted to the window, the working node lit up with its previews.
The next run takes the same tab. As many tabs and devices as you like can watch at once.

It only watches. It queues nothing and stops nothing, and it does not show the Image Filter's popup: pick where you started the
run (in ishikawa, or in a ComfyUI tab opened without `?follow=1`). ComfyUI's own Run and Stop buttons still work there when you
press them. Open another workflow and it stays in front; go back to `Running now` and the tab catches up. Close `Running now` to
stop watching. Values inside a subgraph are those of the draft last sent to ComfyUI; those on the top level are the run's own.

### Downloading models on the fly

Civicomfy is installed, for pulling checkpoints and LoRAs from CivitAI mid-session without
restarting the pod. Open it from the **Civicomfy** button at the top right.

**Do not type your API key into its settings panel.** The key is already supplied from the pod
environment and the field is meant to stay empty: Civicomfy checks the settings field first and the
`CIVITAI_API_KEY` environment variable second, so anything typed there overrides your pod env for
that browser. Whichever of `civitai_token`, `CIVITAI_TOKEN` or `CIVITAI_API_KEY` you set is mapped
onto the name Civicomfy reads at boot; the log line `🔑 Civicomfy will authenticate from the
environment` confirms it.

Leave **Global Download Root** empty as well. Empty means Civicomfy uses ComfyUI's normal model
paths, which this template symlinks onto the network volume, so downloads persist across restarts
and appear in the loader nodes straight away. Setting a global root writes to
`custom_nodes/Civicomfy/root_settings.json`, which is container-local and lost on the next restart.

The rest of its settings live in your browser, not on the pod, so set them once per machine:

| Setting | Default | Worth knowing |
|---|---|---|
| Hide R-rated (Mature) images in search | off | Blurs mature previews in search results; click one to reveal it. Turn this on if you browse CivitAI with someone looking over your shoulder. |
| NSFW Blur Threshold (`nsfwLevel`) | 4 | CivitAI's own 0-128 rating scale, and the point at which a preview gets blurred. Lower blurs more aggressively, higher lets more through; `0` blurs essentially everything. Independent of the checkbox above, which only covers the R-rated tier. |
| Default Model Type | Checkpoint | Where a one-click download lands when the model page is ambiguous. Set it to **Lora** if you mostly pull LoRAs. |
| Switch to Status tab after starting download | off | Jumps to the progress view on each download. |

Downloads keep running in the background while you queue prompts; three run concurrently.

### Anima models that ship their own text encoder

Anima is three files — a diffusion model, a Qwen3-0.6B text encoder and the Qwen-Image VAE.
`download_anima` fetches the stock encoder and the VAE; the diffusion model is yours to bring
via `CIVITAI_DIFFUSION_MODELS`.

Some Anima finetunes replace the encoder too. They upload a second file on the CivitAI version,
typed **Text Encoder** and usually named `..._txt.safetensors`, and expect to run against it
rather than `qwen_3_06b_base`. `CIVITAI_DIFFUSION_MODELS` will not bring it down: a version
resolves to its **primary** file, which on a multi-file version is always the Model-type one. So
you get the model, the `TEXT ENCODER` dropdown offers nothing but the stock encoder, and the
pairing the finetune was trained with is silently missing — the run still completes, it just
conditions on the wrong encoder.

`CIVITAI_TEXT_ENCODERS` is that missing half. Alongside plain version IDs it takes any identifier
that names a specific *file*: an AIR (`civitai:<model>@<version>+<file>`) or a CivitAI URL with
`fileId`. For [One obsession_Anima](https://civitai.com/models/2695493) v4.0:

    CIVITAI_DIFFUSION_MODELS=3301424
    CIVITAI_TEXT_ENCODERS=civitai:2695493@3301424+3186759

Both land on the volume, then open `Anima_Detailer_Filter` and pick
`oneObsessionAnima_v40.safetensors` in `DIFFUSION MODEL` and
`oneObsessionAnima_v40_txt.safetensors` in `TEXT ENCODER`. That version's VAE is the stock
`qwen_image_vae`, so the VAE loader needs no change.

For another model, read `https://civitai.com/api/v1/model-versions/<version id>` and take the
`id` of the file whose `type` is `Text Encoder`; the AIR is then
`civitai:<modelId>@<version id>+<that id>`. A version with no such file is a plain Anima
finetune — leave `TEXT ENCODER` on `qwen_3_06b_base.safetensors`.

**A file ID needs the runtime's downloader.** A pod carries two programs called
`download_with_aria.py`: the base image bakes in an older one that only understands a bare
version ID, and the runtime vendors a newer one that parses URLs and AIRs. The hook prefers the
runtime copy and falls back to the baked one for plain version IDs, so on an older `runtime_ref`
a file-ID identifier is refused with a message rather than failing halfway. If you see
`needs the runtime CivitAI downloader` in the boot log, the pod's `pins.json` `runtime_ref`
predates that downloader — download the encoder by hand into
`$NETWORK_VOLUME/ComfyUI/models/text_encoders/` instead.

### Which workflow

Four ship in the `Illustrious` folder. The first three do the same job at
different sizes; the fourth adds a pick step:

| Workflow | Nodes | Notes |
|---|---|---|
| `Illustrious_Detailer_Subgraphs` | 51 | **Start here.** Each detailer stage is one node built from subgraphs. No rgthree, so "Nodes 2.0" is safe. |
| `Illustrious_Detailer_Pipeline_Ultimate` | 156 | The flat version. Same features, everything on one canvas. |
| `Illustrious_Detailer_Pipeline` | 207 | The original reference build, kept deliberately flat, plus an XY-plot stage. |
| `Illustrious_Detailer_Filter` | 68 | `Subgraphs` plus a **pick step**: generates a batch of 10, pops up a window, and only the images you pick go through the detailers. Then a **fix step**: paint over anything that should be redone. |

### Driving the subgraph workflow

**Set the two placeholders first.** It will not run until you do — both read
`Your_Character_LoRA_Here.safetensors`:

- `CHECKPOINT -- set once` → your SDXL/Illustrious checkpoint
- `LoRA 1 (all stages)` → your character LoRA, or bypass it with **Ctrl+B** if
  you do not want one. `LoRA 2` / `LoRA 3` are bypassed spares for stacking.

**Write the prompt.** Five boxes (`Quality and look`, `Character`, `Outfit`, `Pose and action`, `Scene and effects`; the older workflows still say `Prompt 1`–`Prompt 5`), joined with `", "` in
order; empty ones are skipped, so use them as categories — quality, character,
outfit, pose, scene. `Negative prompt` is a single box feeding base generation
and every detailer. The joined result is shown in `Merged prompt`, which is
exactly what the sampler receives.

**Turn stages on and off with Ctrl+B.** Each stage is one node, and a bypassed
stage passes its image straight through, so any combination is valid. On by
default: `FACE (bbox)`, `FACE (segm)`, `HIPS/GROIN (bbox)`. Off: `EYES`,
`MOUTH`, `HANDS`, `BREASTS`, the other HIPS variants, and both `POST-UPSCALE`
stages.

The four `HIPS/GROIN` stages are alternatives — **enable one**. `(bbox)` uses
an NSFW detector, `(pose)` derives the region from the pose skeleton and works
over clothing, `(manual mask)` takes an image you paint in MaskEditor.

**Tune the detailers in one place.** Double-click a stage to open it: you get
its detector and a nested `Detail regions (shared)` node. Double-click that,
and the sampler settings inside are **shared by every stage** — change
`denoise` once and all of them follow. Defaults are 30 steps, cfg 8,
euler/normal, denoise 0.5, guide_size 512. What stays per-stage, on each
stage's own canvas, is the detector model and its `threshold`.

**Optional extras**, all bypassed:

- *Upscale* — un-bypass `upscale model` **and** `UPSCALE (Ultimate SD Upscale)`
  together (1.5x at denoise 0.2), then optionally the `POST-UPSCALE` stages.
- *ControlNet* — un-bypass the four OpenPose nodes and load a reference image.
  In `Illustrious_Detailer_Filter` a Depth branch sits below it (`Depth from
  reference`, `Depth ControlNet`, `Apply Depth`, `depth preview`; T2I-Adapter
  depth-zoe at strength 0.7, off at 80%) and reads the same reference image.
  Pose and depth chain, so un-bypass either or both, plus the reference loader.
- *LLM prompt helper* — needs `OPENROUTER_API_KEY` in the pod environment. It
  is deliberately not wired into the prompt chain: it prints Danbooru tags for
  you to copy into a Prompt box, so a missing key can never break a run.
  Its model defaults to `qwen/qwen3-vl-235b-a22b-instruct` at temperature 0.25. On
  8 of your favorites it recovered the most of each image's original tags (39%),
  ahead of `qwen/qwen3.8-27b` (33-36%); `qwen/qwen3.7-plus` was refused by its
  provider's content filter on 5 of 8 NSFW images. Small sample: treat as a hint.
  The same helper also ships on its own as `LLM/LLM_Prompt_Helper` (Illustrious
  and Anima system prompts side by side, nothing bypassed), copied with either
  `download_illustrious` or `download_anima`.

**Outputs.** Seed control is `randomize`, so every run differs. Two images are
saved: `00_base` (before any detailing) and `99_FINAL` (the end of the chain,
whatever stages are on). Comparing those two shows what the detailers did; the
crop previews inside each stage show before/after per detected region.

One extra knob: `FACE LoRA` feeds only the face stages, through their own
pipe. Set it if you want a style LoRA on faces alone.

In `Illustrious_Detailer_Filter`, `EYES` has its own pipe too, prompted from
`EYES prompt` rather than the merged scene prompt. An eye crop is a few dozen
pixels upscaled to 512, and given the whole scene prompt at denoise 0.5 the
sampler paints the scene into it: a tiny figure inside a glasses lens, extra
glasses over an eye. Put only what belongs in the crop there (eye colour,
glasses).

### Picking from a batch

`Illustrious_Detailer_Filter` is `Subgraphs` with one extra stage spliced in
between the base generation and the detailers:

    decode base -> Image Filter -> Image List From Batch -> FACE (bbox) -> ...

`Resolution` is set to a batch of 10. When the run reaches `PICK KEEPERS`, a
popup appears with the ten images. Click the ones worth keeping (their border
turns green) and press **Send** — only those go through the detailer cascade,
so you are not paying for detailing on images you were going to throw away.
Hover an image and press **Space** to zoom it fullscreen, arrow keys to move
between them, **Escape** to cancel the run.

Two knobs on the `PICK KEEPERS` node:

- `pick_list` — leave empty for the popup. Put a comma-separated list of
  indices in it (e.g. `0,3`) and those get selected automatically with no
  popup, which is how you turn the pause off without rewiring anything. Zero
  indexed, or set `pick_list_start` to 1 to count from one.
- `timeout` / `ontimeout` — 600 seconds by default, then `send none`, which
  cancels. A forgotten popup times out instead of holding the queue open.

`Image List From Batch` after it is **not optional**: Impact-Pack's detailers
reject image batches outright (`DetailerForEach does not allow image batches`),
so the picks have to become a list, which is also what makes the chain run once
per picked image.

### Fixing a spot: the FIX stage

Both keeper-filter workflows (`Illustrious_Detailer_Filter`, `Anima_Detailer_Filter`)
end their detailer chain with `FIX (paint a mask)`, before the optional upscale:

    ... -> HIPS/GROIN stages -> FIX (paint a mask) -> UPSCALE -> 99_FINAL

When the run gets there, the mask editor opens on each kept image in turn.

- **Something to fix** (a belt that shouldn't be there, a strap, the thing
  between the breasts): paint over it generously and press **Save**. Only
  that area is repainted, at denoise 0.7, with the result blended back in.
- **Nothing to fix**: press **Save** without painting. The image goes through
  unchanged. A popup left alone for 600 s does the same.
- **Cancel stops the whole run**, including the other kept images. Don't use
  it to skip an image.

What gets painted there is steered by two boxes next to the FACE pipe:

- `FIX: add to prompt (what should be there)` — appended to the main prompt for
  the repaint only, e.g. `bare skin, cleavage` or `smooth bodysuit`.
- `FIX: add to negative (what to get rid of)` — appended to the negative. It
  starts with `belt, strap, harness, buckle, o-ring, ribbon, string, extra
  object`; name the thing you're removing here.

If the object comes back, raise `denoise` inside the stage (double-click it,
`repaint the masked area`) to 0.8, and paint a bit wider than the object: the
sampler needs some surroundings to paint over. Rule of thumb: the lower the
denoise, the more of the old shape survives. Ctrl+B on the stage turns the pause off entirely.

The popup is cg-image-filter's `Mask Image Filter`. Its release 1.9.1 (pinned)
is the one that works with this frontend's mask editor, but it sorts saved masks
by `st_birthtime`, which Linux Python does not have, so pressing Save crashed.
`src/hooks/pre_launch.sh` patches that to `st_mtime` at boot. The stage also
feeds the node a blank mask of the image's size, which is what it falls back to
when nothing is saved; without it a timeout errors out looking for a file.

### "Nodes 2.0" and the older workflows

ComfyUI's new node rendering is opt-in from the app menu. It has documented
breakage in two rgthree nodes: **Fast Groups Bypasser** and **Power Lora
Loader** inside collapsed subgraphs.

`Illustrious_Detailer_Subgraphs` and `Illustrious_Detailer_Filter` use **no
rgthree nodes at all** and are safe to run with Nodes 2.0 on. The other two are not: the Ultimate pipeline has 11
rgthree nodes and the reference pipeline 18, both including the group bypasser
that switches their detailer stages on and off. Keep Nodes 2.0 off for those —
if group toggles stop responding or a loader renders blank, that is why.

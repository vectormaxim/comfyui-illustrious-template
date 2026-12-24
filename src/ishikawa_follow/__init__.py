"""ishikawa's "Watch in ComfyUI": this pod's ComfyUI opened as `/?follow=1` shows the run that is going (ishikawa #705).

No nodes: a server part (follow.py) that passes a run's progress on to the tabs that watch, and a page part (js/follow.js)
that puts the running graph on the canvas. A tab opened without `?follow=1` is untouched."""
from server import PromptServer

from . import follow

NODE_CLASS_MAPPINGS = {}
WEB_DIRECTORY = "./js"

follow.install(PromptServer.instance)

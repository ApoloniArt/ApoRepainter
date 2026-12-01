"""ApoRepainter - background removal (colour-to-alpha), object erase and exact-size crop for ComfyUI.
Author: Apolonia (ApoloniArt)  https://github.com/ApoloniArt"""
from .nodes.aporepainter_node import ApoRepainter

NODE_CLASS_MAPPINGS = {
    "ApoRepainter": ApoRepainter,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ApoRepainter": "ApoRepainter",
}

WEB_DIRECTORY = "./web"   # the house-style banner lives here

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]

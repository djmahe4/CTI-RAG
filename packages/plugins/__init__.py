from ..plugins._obsidian_wiki import ObsidianWikiManager
from ..plugins._ocr import OCRPlugin
from ..plugins._vision import VisionPlugin

ocr = OCRPlugin()
vision = VisionPlugin()

__all__ = ["ObsidianWikiManager", "ocr", "vision"]
"""独立美术路线。故事、表演和画幅由工程保留。"""
from fieldspec import require, words

STYLES = {
    "live": "Live-action cinema. Natural skin texture, motivated practical light, restrained highlight roll-off and real fabric weight.",
    "cg": "High-fidelity cinematic 3D. Fine hair breakup, physically based surfaces, subsurface skin and grounded contact shadows.",
    "gothic": "Gothic dark fantasy cinema. Weathered masonry, silver edge light, deep velvet blacks and shafts of ash-lit air. Keep eyes legible.",
    "comic": "American comic panels in motion. Bold spotted blacks, angular silhouettes, selective halftone and clean shape separation.",
    "anime": "Japanese hand-drawn 2D. Controlled contour weight, flat cel shadows, painted backgrounds and expressive held poses.",
    "webtoon": "Korean webtoon. Tapered linework, luminous eye detail, soft gradient planes and selective rim highlights.",
    "hybrid": "Semi-realistic 2.5D. Painted contours on dimensional forms, layered parallax and coherent cast shadows.",
    "guoman": "Realistic Chinese 3D animation. Sculpted features, anisotropic silk, layered hair and atmospheric mountain depth.",
    "oil": "Impasto oil painting. Broken pigment, visible bristle edges and thick highlights. Stabilize strokes across motion.",
    "toon": "Stylized 3D animation. Readable silhouettes, simplified planes, soft bounce and elastic but consistent anatomy.",
}


def resolve(plan):
    prod = plan["production"]
    style = prod["style"]
    require(isinstance(style, str) and style in STYLES, "未知画风 " + str(style))
    direction = words(prod.get("direction", "Preserve screen direction and motivated light."), "direction")
    plan["style_prompt"] = STYLES[style] + " " + direction

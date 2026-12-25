# Reusing symbols and illustrations

## Choose by role

Inspect the [local icon library](../assets/icons/index.html) alongside the selected references and the project's accepted figures. Where the project and references leave the choice open, start with native symbols for small marks and blue line art for actors and equipment. Match the dark rounded outlines, white bodies, pale blue accents and shallow shading of `agent-right`.

During concept exploration, use relevant examples as style cues and leave the composition open. Apply the [selection gate and its exceptions](../SKILL.md#choose-how-to-draft) before preparing reconstruction assets. For a missing object, use a native symbol if it reads clearly or generate a matching variant within the authorized budget. A library match adds no approval step.

| Job | Treatment |
|---|---|
| Small symbol in a table, legend or schematic | Use a native PowerPoint path or shape with a distinct silhouette. An imported SVG alone does not establish editability. |
| Recurring agent or object | Choose a family that suits the selected reference, such as line art, soft illustration or technical artwork. Match perspective, outline weight, lighting and apparent scale among peers. |
| Project-specific scene or apparatus | Keep the identifying details that explain the mechanism. Use the project's own imagery or generate a tailored illustration within existing authorization. Follow the [picture boundary](hybrid-figures.md#keep-pictures-at-the-object-boundary) for annotations and links. |

## Keep identity stable

Keep one shared list in the source notes for a figure series. Record each repeated role, asset ID or local file, action, direction, color meaning and editable state. If an overview and a close-up show an agent writing a record, use `agent-right` and `open-ledger` in both. In the close-up, mark the changed field in native text. For a scene, keep the original and the crop coordinates so an inset shows the same interaction.

Check gaze, hands and ports against the action and arrow direction. Avoid mirroring text or asymmetric equipment. Use separate native marks for conditions and outcomes. For example, pair `desktop-monitor` with `warning` for a failed request.

## Use the files

Open [index.html](../assets/icons/index.html) locally to search, compare small previews and save artwork. Use **Select IDs** to collect candidates and copy their IDs into the brief. Selections last for the current page. PNG names match the IDs in [art.json](../assets/icons/art.json). Inspect the edges on the actual panel color. Use the PNG at its original aspect ratio.

For native symbols, [native_icons.py](../scripts/native_icons.py) reads [symbols.json](../assets/icons/symbols.json). Both PowerPoint and SVG use the same 24-unit paths and round strokes. To run the example, put the skill's `scripts` directory on the Python path and provide a blank `python-pptx` slide. It places one editable freeform and one movable picture. SVG export alone needs only standard Python.

```python
from native_icons import ICONS, PALETTE, add_symbol, export_svg
from pptx.util import Pt

symbol = add_symbol(slide, "shield", Pt(6), Pt(6), Pt(15), color=PALETTE["mintStroke"])
actor = slide.shapes.add_picture(str(ICONS / "agent-right.png"), Pt(30), Pt(6), width=Pt(48))
actor.name = "Record writer"
svg = export_svg("shield", color=PALETTE["mintStroke"])
```

The gallery swatches, SVG and PowerPoint use the same [palette](default-palette.json) as the plots. For a project palette, pass the agreed colors with or without the leading `#`. Preserve the relative layout of `scripts/native_icons.py`, `references/default-palette.json`, `assets/icons/symbols.json` and the PNGs used by the builder. Recheck stroke weight after resizing and follow [native inspection](native-powerpoint.md) on the resulting figure.

## Compare at placement size

If the style is uncertain after selection, compare two treatments of the same role in one panel. For example, try `server-stack` and `server-rack` on white. Keep the labels, layout, links and available space fixed. Compare the exports at the smallest intended width alongside related figures. Can readers distinguish the actors and follow the action? Check aspect ratios and remove details that merge in print. Keep the stronger treatment through later spacing and wording edits.

Record icon feedback by ID, date, context and the author's words in the project's `figure-preferences/index.md` or designated feedback file. Follow the [project storage rules](gallery/index.md#grow-the-record-through-use). Merge confirmed icon preferences under **Asset feedback** below in the source skill. The numbered gallery tracks figure examples separately. A composition choice alone does not approve its assets. Keep private examples local and share only cleared material.

## Grow the library

The maintainer supplied the robot sheet, all five soft illustrations and the original technical rack from prior figure work. ImageGen used `agent-right` as the style reference for the line-art equipment and ledger. A separate ImageGen edit adapted the technical rack for transparent backgrounds. The native symbols use the 24-unit grid and rounded strokes of the maintainer's CatchBench figures.

In the source skill, give a new design a stable lowercase ID. Keep existing IDs for the same artwork. Add a PNG and its family and description to `art.json`, or add a path to `symbols.json` using space-separated absolute M, L, C and Z commands with one command per segment. Begin with M and use coordinates from 0 to 24 with up to two decimal places. Record the source and any reuse limits here. Run `python scripts/build_icon_gallery.py` from the skill directory, inspect both preview sizes and run it again with `--check`.

## Asset feedback

2026-12-24 · `agent-right`, `agent-thinking`, `agent-left`, `coding-agent-right`, `coding-agent-left`. In a comparison of the same figure with studio and line-art robots, the author preferred the line-art set for that layout (“相对而言我喜欢这个”). Use that preference when comparing small actors in a similar mechanism. The equipment pairing is a proposed extension.

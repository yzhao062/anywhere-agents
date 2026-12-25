# Default figure palette

The user selected CatchBench, Cat-DPO and No Attacker Needed as the lab's default color references on 2026-09-05. Use this visual family as a fallback for new paper, proposal and GitHub README figures. A selected reference with confirmed color feedback, the current user request, or an existing document palette takes priority. The 2026-09-26 feedback strongly likes MemoHarness (gallery 14), including its colors; preserve that direction when choosing it as the style donor. Avoid the heavy color treatment disliked in gallery 15. This preference concerns visual identity; it does not prescribe those papers' layouts, icon styles or scientific claims.

For proposal composition, the separately selected [proposal examples](proposal-style-exemplars.md) guide visual richness and hierarchy. Their composition lessons do not by themselves change a palette, but explicit color feedback in the gallery does override these fallback defaults. Preserve an established manuscript palette unless the current request changes it.

The author's [later feedback](gallery/preferences.md) rates CatchBench's overall figure as average while confirming its colors. Do not use the palette choice as approval of that composition. Richly colored scenes, maps, icons, and logos are also liked: these tokens organize schematic elements, not a requirement to recolor all source imagery into mint and coral.

`default-palette.json`, beside this file, is the canonical source of exact color values. Use it directly in a builder or copy its tokens into the figure's working brief. It is self-contained, so ordinary figure work does not depend on downloading the reference papers again.

## Roles and use

| Tokens | Default use |
|---|---|
| `background` | White canvas and open space. |
| `mint` | Main comparison, original record or supporting structure. |
| `coral` | Focal method, intervention, changed object or highlighted result. |
| `teal`, `gold` | Additional categories or methods when mint and coral are insufficient. |
| `gray`, `slate` | Context, baselines, inactive objects or neutral series. Outline gray bars in slate and slate bars in ink. When both neutral series appear as curves, distinguish them by line style, marker and direct label. |
| `ink`, `mutedText` | Navy text, default icons and structural arrows. Blue-gray secondary labels on white. |
| `rule` | Quiet separators and non-data structure. |
| `mintStroke`, `coralStroke`, `tealStroke`, `goldStroke` | Outlines, symbols and thin curves on white, paired with each category's fill. |

Use `ink` for text on the four category fills. Keep category labels beside a colored mark on white when the mark is small. A blue laptop or gold badge can retain its natural color without identifying a series.

Use a subset suited to the message. A compact mechanism or comparison figure often needs only mint, coral and neutrals. An overview can use the full family, with teal and gold distinguishing regions or categories alongside naturally colored scenes, maps, icons, and logos. Gallery 01 and 09 support rich color without making it a requirement for every figure. Use `pairOrder` for a new two-series comparison; `categoricalOrder` is a four-series preset, not a sequence to truncate for fewer series. With three series, retain the main mint/coral contrast and choose an additional color by its role. Establish a semantic mapping in the working brief and retain it across panels and related figures; existing identities take priority over either preset's order. Coral identifies the focal element, so it does not universally mean success, failure, danger or the proposed method. If a comparison is also shown in a results panel, its identities should retain their colors.

Pastel fills work with dark text and visible outlines. Use the darker stroke tokens where a light fill would disappear as a thin line. For small scientific curves, retain distinguishable markers, line styles and direct labels; do not rely on a mint/coral hue difference alone. Check the actual document width and grayscale legibility. Keep a white figure canvas for README exports unless the repository has an explicit dark theme.

## Source evidence and existing variants

In December 2026 the author retained the four fills and chose navy and blue-gray text with dark green and burnt orange strokes. Teal and gold have matching dark strokes for thin marks. Slate preserves the darker neutral used in the benchmark example.

These papers share a visual family, not an identical set of historical HEX values. The canonical tokens standardize future work; do not claim every token was used in all three papers or recolor their existing artifacts without a request.

Locators below are relative to the `internal-writing` repository unless a public link is given:

- **CatchBench** ([paper](https://arxiv.org/abs/2608.22808)): `papers/iclr-2027-auditablebench/figures-preamble.tex` declares mint, coral and gray used by the paper. The editable Figure 1 and Gold mechanism builders under `figure-src/` supplied the earlier ink, secondary text, separator and outline colors. Their existing mint/coral fills are `#C2DFD1` and `#ED986C`, slightly softer variants of the canonical pair. Those exact fills govern both revisions and new figures in that document unless the user requests a palette change. Do not mix both variants in a single new figure.
- **Cat-DPO: Category-Adaptive Safety Alignment** (Tiankai Yang and coauthors): [paper](https://arxiv.org/abs/2604.17299); local figures `references/style-exemplars/catdpo/figures/per_category_harm_bars_top8_floor.pdf` and `balance_panels.pdf`. RGB values recovered from their vector drawing objects are exactly the canonical mint, teal, gold and coral tokens. The overview `method_overview.pdf` also uses light mint and gold regions. Its illustrations are composition references, not artwork to copy.
- **No Attacker Needed: Unintentional Cross-User Contamination in Shared-State LLM Agents** (Tiankai Yang and coauthors): [arXiv v1 PDF](https://arxiv.org/pdf/2604.01350v1). Inspected Figure 1 on page 1 and Figure 2 on page 3 for pale green/warm fills, teal/gold accents, dark outlines and white space. The PDF also contains pale green `#D7E4BD` and pink `#F2DCDB` in Figure 1, and blue `#779BB8` and rose `#E37F80` in later plots. These document the reference's variants; they are not additional default categorical colors. New work should use the canonical tokens to keep the three-reference visual family consistent.

Source inspection date: 2026-09-05. CatchBench and Cat-DPO were checked from local source and figure PDFs; No Attacker Needed was checked from its public arXiv PDF. Existing document colors or an explicit user request override this starting palette.

"""Publish the editable-figure library from the installed skill layout."""

from pathlib import Path

from mkdocs.structure.files import File
from mkdocs.utils import get_relative_url


def on_files(files, config):
    skill = Path(config.docs_dir).parent / "skills/editable-figure"
    guide = "references/visual-library.md"
    markdown = (skill / guide).read_text(encoding="utf-8")
    markdown = markdown.replace("../SKILL.md#", "../editable-figure.md#")
    page = File.generated(config, "skills/" + guide, content=markdown)
    files.append(page)

    icons = skill / "assets/icons"
    index = "skills/assets/icons/index.html"
    gallery = (icons / "index.html").read_text(encoding="utf-8")
    gallery = gallery.replace("../../" + guide, get_relative_url(page.url, index))
    files.append(File.generated(config, index, content=gallery))

    for path in (skill / "scripts/native_icons.py", skill / "references/default-palette.json",
                 icons / "art.json", icons / "symbols.json", *icons.glob("*.png")):
        files.append(File.generated(config, "skills/" + path.relative_to(skill).as_posix(), abs_src_path=str(path)))

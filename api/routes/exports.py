"""Export routes for Novel Codex API."""

import io
import zipfile
from typing import Annotated

from database import get_db
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from models import Act, Book, Chapter, Character, LoreDocument, LoreFolder, Project
from pydantic import BaseModel
from routes.books import _assign_chapters_to_acts, _to_kebab
from sqlalchemy.orm import Session
from utils.publish_exporter import export_for_publishing, publish_dir

router = APIRouter(
    prefix="/exports",
    tags=["Exports"],
    responses={404: {"description": "Not found"}},
)


class PublishExportResponse(BaseModel):
    """Response from the publish export."""

    series_exported: int
    books_exported: int
    errors: list[str]
    output_dir: str
    message: str


@router.post("/publish", response_model=PublishExportResponse)
def export_publish(db: Annotated[Session, Depends(get_db)]):
    """
    Export all publishable books to the publish folder (PUBLISH_DIR).

    ```
    <publish dir>/
      series-slug/
        metadata.json     # Series metadata
        series.png        # Series cover (if available)
        book-slug/
          metadata.json   # Book metadata
          synopsis.txt    # Book synopsis
          cover.png       # Book cover, plus cover.webp thumbnail if available
          01-title.epub   # Generated EPUB of the latest published edition
    ```

    Only books with `publish_to_web=True`, a series and a published edition are exported.
    """
    try:
        output_path = publish_dir(db)
        stats = export_for_publishing(db, output_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}") from e

    message = (
        f"Exported {stats['books_exported']} books from {stats['series_exported']} series "
        f"to {output_path}"
    )
    if stats["errors"]:
        message += f" with {len(stats['errors'])} errors"

    return PublishExportResponse(
        series_exported=stats["series_exported"],
        books_exported=stats["books_exported"],
        errors=stats["errors"],
        output_dir=str(output_path),
        message=message,
    )


def _unique_path(used: set[str], path: str) -> str:
    """Disambiguate duplicate titles: foo.md, foo-2.md, foo-3.md, ..."""
    if path not in used:
        used.add(path)
        return path
    stem, dot, ext = path.rpartition(".")
    n = 2
    while f"{stem}-{n}{dot}{ext}" in used:
        n += 1
    result = f"{stem}-{n}{dot}{ext}"
    used.add(result)
    return result


def _lore_folder_paths(folders: list[LoreFolder]) -> dict[int, str]:
    """Map folder id → slash-joined kebab path of its ancestry."""
    by_id = {f.id: f for f in folders}
    paths: dict[int, str] = {}

    def path_of(folder: LoreFolder) -> str:
        if folder.id in paths:
            return paths[folder.id]
        segment = _to_kebab(folder.name) or f"folder-{folder.id}"
        parent = by_id.get(folder.parent_folder_id) if folder.parent_folder_id else None
        full = f"{path_of(parent)}/{segment}" if parent else segment
        paths[folder.id] = full
        return full

    for folder in folders:
        path_of(folder)
    return paths


def _character_markdown(character: Character) -> str:
    lines = [f"# {character.name}", ""]
    if character.aliases:
        lines += [f"**Aliases:** {character.aliases}", ""]
    lines.append(character.description or "")
    return "\n".join(lines)


@router.get("/project/{project_id}/markdown")
def export_project_as_markdown(project_id: int, db: Annotated[Session, Depends(get_db)]):
    """Export an entire project as a zip of Markdown files.

    Structure:
    ```
    project.md                                  # title + description
    books/<book>/[<act>/]NN-<chapter>.md        # chapters organised by act
    lore/<folder>/.../<document>.md             # lore tree mirrored as folders
    characters/<name>.md                        # one profile per character
    ```
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    books = db.query(Book).filter(Book.project_id == project_id).order_by(Book.title).all()
    lore_folders = db.query(LoreFolder).filter(LoreFolder.project_id == project_id).all()
    lore_docs = (
        db.query(LoreDocument)
        .filter(LoreDocument.project_id == project_id, LoreDocument.is_archived.is_(False))
        .order_by(LoreDocument.position, LoreDocument.title)
        .all()
    )
    characters = (
        db.query(Character)
        .filter(Character.project_id == project_id)
        .order_by(Character.name)
        .all()
    )

    folder_paths = _lore_folder_paths(lore_folders)
    used_paths: set[str] = set()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        project_md = f"# {project.title}\n\n{project.description or ''}\n"
        zf.writestr("project.md", project_md.encode("utf-8"))

        for book in books:
            book_dir = f"books/{_to_kebab(book.title) or f'book-{book.id}'}"
            if book.synopsis:
                path = _unique_path(used_paths, f"{book_dir}/synopsis.md")
                zf.writestr(path, f"# {book.title}\n\n{book.synopsis}\n".encode())

            chapters = (
                db.query(Chapter)
                .filter(Chapter.book_id == book.id)
                .order_by(Chapter.sequence)
                .all()
            )
            acts = (
                db.query(Act).filter(Act.book_id == book.id).order_by(Act.starts_at_chapter).all()
            )
            for act_folder, chapter in _assign_chapters_to_acts(chapters, acts):
                title_kebab = _to_kebab(chapter.title or f"chapter-{chapter.sequence}")
                filename = f"{chapter.sequence:02d}-{title_kebab}.md"
                path = (
                    f"{book_dir}/{act_folder}/{filename}"
                    if act_folder
                    else f"{book_dir}/{filename}"
                )
                zf.writestr(_unique_path(used_paths, path), (chapter.content or "").encode("utf-8"))

        for doc in lore_docs:
            doc_kebab = _to_kebab(doc.title) or f"document-{doc.id}"
            folder = folder_paths.get(doc.folder_id) if doc.folder_id else None
            path = f"lore/{folder}/{doc_kebab}.md" if folder else f"lore/{doc_kebab}.md"
            zf.writestr(_unique_path(used_paths, path), (doc.content or "").encode("utf-8"))

        for character in characters:
            name_kebab = _to_kebab(character.name) or f"character-{character.id}"
            path = _unique_path(used_paths, f"characters/{name_kebab}.md")
            zf.writestr(path, _character_markdown(character).encode("utf-8"))

    buf.seek(0)
    filename = f"{_to_kebab(project.title) or f'project-{project.id}'}-export.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

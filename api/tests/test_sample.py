"""The bundled sample project must stay loadable as the models change."""

from models import Book, Chapter, Character, LoreDocument
from scripts.load_sample import load_sample


def test_sample_loads_once(db_session):
    project = load_sample(db_session)

    assert project is not None  # nosec
    book = db_session.query(Book).filter(Book.project_id == project.id).one()
    assert db_session.query(Chapter).filter(Chapter.book_id == book.id).count() == 37  # nosec
    assert db_session.query(Character).filter(Character.project_id == project.id).count() == 4  # nosec
    assert db_session.query(LoreDocument).filter_by(project_id=project.id).count() == 5  # nosec
    assert load_sample(db_session) is None  # nosec


def test_sample_word_counts_match_the_text(db_session):
    project = load_sample(db_session)
    book = db_session.query(Book).filter(Book.project_id == project.id).one()

    for chapter in db_session.query(Chapter).filter(Chapter.book_id == book.id):
        assert chapter.word_count == len((chapter.content or "").split()), chapter.title  # nosec

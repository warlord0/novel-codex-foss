"""baseline schema

Replaces the ten incremental migrations that built this schema. The DDL below
is the schema the application actually runs against (the models' tables plus
the history triggers), so a database created here is identical to the
production one; existing databases are moved onto this
revision with `alembic stamp e5a1c0b7d3f2`.

The vec_* and fts_* search tables are not part of the migrations: the app
creates them at startup.

Revision ID: e5a1c0b7d3f2
Revises:
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e5a1c0b7d3f2"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = [
    r"""CREATE TABLE acts (
	id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	title VARCHAR NOT NULL, 
	sequence INTEGER NOT NULL, 
	starts_at_chapter INTEGER NOT NULL, 
	description TEXT, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(book_id) REFERENCES books (id)
)""",
    r"""CREATE TABLE book_characters (
	id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	character_id INTEGER NOT NULL, 
	role VARCHAR, 
	notes TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(book_id) REFERENCES books (id), 
	FOREIGN KEY(character_id) REFERENCES characters (id)
)""",
    r"""CREATE TABLE books (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	series_id INTEGER, 
	series_number INTEGER, 
	title VARCHAR NOT NULL, 
	synopsis TEXT, 
	cover_image VARCHAR, 
	cover_image_thumbnail VARCHAR, 
	cover_x FLOAT NOT NULL, 
	cover_y FLOAT NOT NULL, 
	cover_zoom FLOAT NOT NULL, 
	word_count INTEGER NOT NULL, 
	asin VARCHAR, 
	isbn VARCHAR, 
	goodreads_id VARCHAR, 
	published_date DATETIME, 
	publish_to_web BOOLEAN NOT NULL, 
	age_rating VARCHAR, 
	genres TEXT, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, dedication TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(series_id) REFERENCES series (id)
)""",
    r"""CREATE TABLE chapter_characters (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	chapter_id INTEGER NOT NULL, 
	character_id INTEGER NOT NULL, 
	notes TEXT, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, 
	FOREIGN KEY(chapter_id) REFERENCES chapters (id) ON DELETE CASCADE, 
	FOREIGN KEY(character_id) REFERENCES characters (id) ON DELETE CASCADE
)""",
    r"""CREATE TABLE "chapter_history" (
	id INTEGER NOT NULL, 
	chapter_id INTEGER NOT NULL, 
	sequence INTEGER NOT NULL, 
	book_id INTEGER, 
	title VARCHAR NOT NULL, 
	content TEXT, 
	word_count INTEGER, 
	created_at DATETIME, 
	updated_at DATETIME, 
	history_created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, 
	PRIMARY KEY (id)
)""",
    r"""CREATE TABLE chapter_temporal_markers (
	id INTEGER NOT NULL, 
	chapter_id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	series_id INTEGER, 
	temporal_relation VARCHAR, 
	relation_type VARCHAR(14) NOT NULL, 
	relation_target_chapter_id INTEGER, 
	relation_target_event_id INTEGER, 
	duration VARCHAR, 
	duration_value INTEGER, 
	duration_unit VARCHAR(7), 
	chapter_duration_value INTEGER, 
	chapter_duration_unit VARCHAR(7), 
	precision VARCHAR(11), 
	confidence VARCHAR(6), 
	evidence_quote TEXT, 
	source VARCHAR NOT NULL, 
	calculated_start_day INTEGER, 
	calculated_end_day INTEGER, 
	calculation_error VARCHAR, 
	notes TEXT, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (chapter_id), 
	CONSTRAINT only_one_relation_target CHECK ((relation_target_chapter_id IS NULL OR relation_target_event_id IS NULL)), 
	CONSTRAINT duration_consistency CHECK ((duration_value IS NULL AND duration_unit IS NULL) OR (duration_value IS NOT NULL AND duration_unit IS NOT NULL)), 
	FOREIGN KEY(chapter_id) REFERENCES chapters (id), 
	FOREIGN KEY(book_id) REFERENCES books (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(series_id) REFERENCES series (id), 
	FOREIGN KEY(relation_target_chapter_id) REFERENCES chapters (id), 
	FOREIGN KEY(relation_target_event_id) REFERENCES timeline_events (id)
)""",
    r"""CREATE TABLE "chapters" (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	sequence INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	title VARCHAR NOT NULL, 
	content TEXT, 
	word_count INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	FOREIGN KEY(book_id) REFERENCES books (id)
)""",
    r"""CREATE TABLE "character_history" (
	id INTEGER NOT NULL, 
	character_id INTEGER NOT NULL, 
	project_id INTEGER, 
	name VARCHAR NOT NULL, 
	aliases VARCHAR, 
	description TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	history_created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, 
	PRIMARY KEY (id)
)""",
    r"""CREATE TABLE character_name_candidates (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	name VARCHAR NOT NULL, 
	occurrences INTEGER NOT NULL, 
	status VARCHAR NOT NULL, 
	matched_character_id INTEGER, 
	first_seen VARCHAR, 
	ignored BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(matched_character_id) REFERENCES characters (id)
)""",
    r"""CREATE TABLE characters (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	name VARCHAR NOT NULL, 
	aliases VARCHAR, 
	description TEXT, 
	skip_in_character_finder BOOLEAN NOT NULL, 
	is_favourite BOOLEAN NOT NULL, 
	portrait_image VARCHAR, 
	portrait_x FLOAT NOT NULL, 
	portrait_y FLOAT NOT NULL, 
	portrait_zoom FLOAT NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
)""",
    r"""CREATE TABLE edition_acts (
	id INTEGER NOT NULL, 
	edition_id INTEGER NOT NULL, 
	sequence INTEGER NOT NULL, 
	title VARCHAR, 
	description TEXT, 
	starts_at_chapter INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(edition_id) REFERENCES editions (id)
)""",
    r"""CREATE TABLE edition_chapters (
	id INTEGER NOT NULL, 
	edition_id INTEGER NOT NULL, 
	chapter_id INTEGER NOT NULL, 
	sequence INTEGER NOT NULL, 
	title VARCHAR NOT NULL, 
	word_count INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(edition_id) REFERENCES editions (id)
)""",
    r"""CREATE TABLE editions (
	id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	edition_number INTEGER NOT NULL, 
	label VARCHAR, 
	notes TEXT, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(book_id) REFERENCES books (id), 
	CONSTRAINT uq_editions_book_number UNIQUE (book_id, edition_number)
)""",
    r"""CREATE TABLE lore_documents (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	folder_id INTEGER, 
	title VARCHAR NOT NULL, 
	content TEXT, 
	position INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, is_archived BOOLEAN DEFAULT 0 NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(folder_id) REFERENCES lore_folders (id)
)""",
    r"""CREATE TABLE lore_folders (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	parent_folder_id INTEGER, 
	name VARCHAR NOT NULL, 
	position INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(parent_folder_id) REFERENCES lore_folders (id)
)""",
    r"""CREATE TABLE lore_history (
	id INTEGER NOT NULL, 
	document_id INTEGER NOT NULL, 
	project_id INTEGER, 
	folder_id INTEGER, 
	title VARCHAR NOT NULL, 
	content TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	history_created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, 
	PRIMARY KEY (id)
)""",
    r"""CREATE TABLE projects (
	id INTEGER NOT NULL, 
	title VARCHAR NOT NULL, 
	description TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
)""",
    r"""CREATE TABLE series (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	title VARCHAR NOT NULL, 
	description TEXT, 
	cover_image VARCHAR, 
	genres VARCHAR, 
	rating VARCHAR, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
)""",
    r"""CREATE TABLE tag_books (
	id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE, 
	FOREIGN KEY(book_id) REFERENCES books (id) ON DELETE CASCADE
)""",
    r"""CREATE TABLE tag_chapters (
	id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	chapter_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE, 
	FOREIGN KEY(chapter_id) REFERENCES chapters (id) ON DELETE CASCADE
)""",
    r"""CREATE TABLE tag_characters (
	id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	character_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE, 
	FOREIGN KEY(character_id) REFERENCES characters (id) ON DELETE CASCADE
)""",
    r"""CREATE TABLE tag_series (
	id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	series_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE, 
	FOREIGN KEY(series_id) REFERENCES series (id) ON DELETE CASCADE
)""",
    r"""CREATE TABLE tags (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	name VARCHAR NOT NULL, 
	color VARCHAR, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
)""",
    r"""CREATE TABLE timeline_events (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	series_id INTEGER, 
	name VARCHAR NOT NULL, 
	description TEXT, 
	calculated_day INTEGER, 
	is_anchor BOOLEAN NOT NULL, 
	source_chapter_id INTEGER, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(series_id) REFERENCES series (id), 
	FOREIGN KEY(source_chapter_id) REFERENCES chapters (id)
)""",
    r"""CREATE INDEX idx_edition_acts_edition ON edition_acts (edition_id)""",
    r"""CREATE INDEX idx_edition_chapters_chapter ON edition_chapters (chapter_id)""",
    r"""CREATE INDEX idx_edition_chapters_edition ON edition_chapters (edition_id)""",
    r"""CREATE INDEX idx_temporal_chapter ON chapter_temporal_markers (chapter_id)""",
    r"""CREATE INDEX idx_temporal_project_day ON chapter_temporal_markers (project_id, calculated_start_day)""",
    r"""CREATE INDEX idx_temporal_series_day ON chapter_temporal_markers (series_id, calculated_start_day)""",
    r"""CREATE INDEX idx_timeline_event_project ON timeline_events (project_id, calculated_day)""",
    r"""CREATE INDEX idx_timeline_event_series ON timeline_events (series_id, calculated_day)""",
    r"""CREATE INDEX ix_chapter_characters_id ON chapter_characters (id)""",
    r"""CREATE INDEX ix_character_name_candidates_project_id ON character_name_candidates (project_id)""",
    r"""CREATE TRIGGER store_chapter_history
AFTER UPDATE ON chapters
FOR EACH ROW
WHEN (OLD.content IS NULL AND NEW.content IS NOT NULL) OR
     (OLD.content IS NOT NULL AND NEW.content IS NULL) OR
     (OLD.content IS NOT NULL AND NEW.content IS NOT NULL AND OLD.content != NEW.content)
BEGIN
    INSERT INTO chapter_history (
        chapter_id, sequence, book_id, title, content, word_count, created_at, updated_at
    )
    VALUES (
        OLD.id, OLD.sequence, OLD.book_id, OLD.title, OLD.content, OLD.word_count,
        OLD.created_at, OLD.updated_at
    );
END""",
    r"""CREATE TRIGGER store_character_history
    AFTER UPDATE ON characters
    FOR EACH ROW
    WHEN (OLD.description IS NULL AND NEW.description IS NOT NULL) OR
         (OLD.description IS NOT NULL AND NEW.description IS NULL) OR
         (OLD.description IS NOT NULL AND NEW.description IS NOT NULL AND OLD.description != NEW.description)
    BEGIN
        INSERT INTO character_history (
            character_id, project_id, name, aliases, description, created_at, updated_at
        )
        VALUES (
            OLD.id, OLD.project_id, OLD.name, OLD.aliases, OLD.description, OLD.created_at, OLD.updated_at
        );
    END""",
    r"""CREATE TRIGGER store_lore_history
    AFTER UPDATE ON lore_documents
    FOR EACH ROW
    WHEN (OLD.content IS NULL AND NEW.content IS NOT NULL) OR
         (OLD.content IS NOT NULL AND NEW.content IS NULL) OR
         (OLD.content IS NOT NULL AND NEW.content IS NOT NULL AND OLD.content != NEW.content)
    BEGIN
        INSERT INTO lore_history (
            document_id, project_id, folder_id, title, content, created_at, updated_at
        )
        VALUES (
            OLD.id, OLD.project_id, OLD.folder_id, OLD.title, OLD.content, OLD.created_at, OLD.updated_at
        );
    END""",
]

TABLES = [
    "acts",
    "book_characters",
    "books",
    "chapter_characters",
    "chapter_history",
    "chapter_temporal_markers",
    "chapters",
    "character_history",
    "character_name_candidates",
    "characters",
    "edition_acts",
    "edition_chapters",
    "editions",
    "lore_documents",
    "lore_folders",
    "lore_history",
    "projects",
    "series",
    "tag_books",
    "tag_chapters",
    "tag_characters",
    "tag_series",
    "tags",
    "timeline_events",
]


def upgrade() -> None:
    for statement in SCHEMA:
        op.execute(statement)


def downgrade() -> None:
    # Dropping a table drops its indexes and triggers.
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")

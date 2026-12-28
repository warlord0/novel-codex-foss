"""Tests for the backup endpoints (VACUUM INTO snapshots + retention)."""

import sqlite3
import zipfile  # noqa: F401  (parallel import style with test_exports)


def test_create_backup(client, tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))

    response = client.post("/api/v1/backups/")
    assert response.status_code == 200
    data = response.json()

    filename = data["backup"]["filename"]
    assert filename.startswith("novel_codex-")
    assert filename.endswith(".db")
    assert data["pruned"] == []

    backup_path = tmp_path / filename
    assert backup_path.exists()
    assert data["backup"]["size_bytes"] == backup_path.stat().st_size

    # The snapshot must be a readable SQLite database
    conn = sqlite3.connect(backup_path)
    try:
        conn.execute("PRAGMA integrity_check")
    finally:
        conn.close()


def test_list_backups(client, tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))

    assert client.get("/api/v1/backups/").json() == []

    created = client.post("/api/v1/backups/").json()["backup"]["filename"]
    # Unrelated files in the directory are ignored
    (tmp_path / "notes.txt").write_text("not a backup")
    (tmp_path / "novel_codex-borked.db").write_text("wrong name shape")

    listed = client.get("/api/v1/backups/").json()
    assert [b["filename"] for b in listed] == [created]


def test_backup_retention_prunes_oldest(client, tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("BACKUP_KEEP", "3")

    # Seed old backups with valid timestamped names (sortable = chronological)
    old_names = [f"novel_codex-2026010{i}-000000.db" for i in range(1, 5)]
    for name in old_names:
        (tmp_path / name).write_bytes(b"stale")

    response = client.post("/api/v1/backups/")
    assert response.status_code == 200
    data = response.json()

    # 4 seeded + 1 new = 5; keep 3 → the two oldest go
    assert data["pruned"] == old_names[:2]
    remaining = {p.name for p in tmp_path.glob("novel_codex-*.db")}
    assert remaining == set(old_names[2:]) | {data["backup"]["filename"]}

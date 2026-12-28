"""Tests for file upload validation and security."""

import io

from PIL import Image


def create_test_image(format="PNG", size=(100, 100), mode="RGB"):
    """Create a test image in memory."""
    img = Image.new(mode, size, color="red")
    img_bytes = io.BytesIO()
    img.save(img_bytes, format=format)
    img_bytes.seek(0)
    return img_bytes


def test_upload_valid_image(client, sample_book):
    """Test uploading a valid image."""
    img_data = create_test_image("PNG", (800, 600))

    files = {"file": ("test.png", img_data, "image/png")}
    response = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files,
    )

    assert response.status_code == 200
    data = response.json()
    assert "cover_image" in data
    assert data["cover_image"] is not None


def create_uncompressed_test_image(size=(2000, 2000)) -> io.BytesIO:
    """Create a PNG saved without compression so file size is predictable.

    A solid-colour image compressed at the default PNG level shrinks to a
    few KB regardless of dimensions — too small to test the 10 MB limit.
    compress_level=0 tells zlib to store blocks literally (no deflation),
    so the on-disk size ≈ height × (1 + width × 3) bytes (RGB + filter byte
    per row).  At 2000×2000 that's ~12 MB, reliably above the 10 MB limit.
    """
    img = Image.new("RGB", size, color=(128, 64, 192))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG", compress_level=0)
    img_bytes.seek(0)
    return img_bytes


def test_upload_image_too_large(client, sample_book):
    """Test uploading an image that exceeds the 10 MB size limit."""
    img_data = create_uncompressed_test_image((2000, 2000))

    # Sanity-check that the helper actually produces a large-enough file
    file_size = len(img_data.getvalue())
    assert file_size > 10 * 1024 * 1024, (
        f"Test helper produced only {file_size / 1024 / 1024:.1f} MB — "
        "increase image dimensions or check compress_level"
    )
    img_data.seek(0)

    files = {"file": ("large.png", img_data, "image/png")}
    response = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files,
    )

    assert response.status_code == 413
    assert "too large" in response.json()["detail"].lower()


def test_upload_invalid_mime_type(client, sample_book):
    """Test uploading a file with invalid MIME type."""
    # Create a text file disguised as an image
    text_data = io.BytesIO(b"This is not an image")

    files = {"file": ("fake.exe", text_data, "application/x-msdownload")}
    response = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files,
    )

    assert response.status_code == 400
    assert "Invalid file type" in response.json()["detail"]


def test_upload_invalid_extension(client, sample_book):
    """Test uploading a file with invalid extension."""
    img_data = create_test_image("PNG")

    files = {"file": ("test.exe", img_data, "image/png")}
    response = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files,
    )

    assert response.status_code == 400
    assert "Invalid file extension" in response.json()["detail"]


def test_upload_corrupted_image(client, sample_book):
    """Test uploading a corrupted image file."""
    # Create corrupted data
    corrupted_data = io.BytesIO(b"\\x89PNG\\r\\n\\x1a\\n" + b"corrupted data")

    files = {"file": ("corrupted.png", corrupted_data, "image/png")}
    response = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files,
    )

    assert response.status_code == 400
    assert "Invalid or corrupted image" in response.json()["detail"]


def test_upload_image_dimensions_too_large(client, sample_book):
    """Test uploading an image with dimensions exceeding limits."""
    # Create image with dimensions > 5000x5000
    img_data = create_test_image("PNG", (6000, 6000))

    files = {"file": ("huge.png", img_data, "image/png")}
    response = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files,
    )

    assert response.status_code == 400
    assert "too large" in response.json()["detail"]


def test_upload_replace_existing_image(client, sample_book):
    """Test uploading a new image replaces the old one."""
    # Upload first image
    img1 = create_test_image("PNG", (100, 100))
    files1 = {"file": ("first.png", img1, "image/png")}
    response1 = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files1,
    )
    assert response1.status_code == 200
    first_path = response1.json()["cover_image"]

    # Upload second image
    img2 = create_test_image("PNG", (200, 200))
    files2 = {"file": ("second.png", img2, "image/png")}
    response2 = client.post(
        f"/api/v1/books/{sample_book.id}/cover-image",
        files=files2,
    )
    assert response2.status_code == 200
    second_path = response2.json()["cover_image"]

    # Paths should be different
    assert first_path != second_path


def test_upload_different_image_formats(client, sample_book):
    """Test uploading different valid image formats."""
    formats = [
        ("PNG", "image/png", ".png"),
        ("JPEG", "image/jpeg", ".jpg"),
        ("WEBP", "image/webp", ".webp"),
    ]

    for format_name, mime_type, extension in formats:
        img_data = create_test_image(format_name)
        files = {"file": (f"test{extension}", img_data, mime_type)}
        response = client.post(
            f"/api/v1/books/{sample_book.id}/cover-image",
            files=files,
        )
        assert response.status_code == 200, f"Failed for format {format_name}"


def test_upload_to_nonexistent_book(client):
    """Test uploading an image to a non-existent book."""
    img_data = create_test_image("PNG")
    files = {"file": ("test.png", img_data, "image/png")}

    response = client.post(
        "/api/v1/books/99999/cover-image",
        files=files,
    )

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

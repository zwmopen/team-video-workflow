from pathlib import Path


def test_adjacent_thumbnail_prefetch():
    content = (Path(__file__).resolve().parents[1] / "Album/ContentView.swift").read_text(encoding="utf-8-sig")
    detail = content.split("adjacentThumbnailRequests.removeAll()", 1)[1].split("func viewForZooming", 1)[0]
    compare = content.split("private func prepareComparePrefetch", 1)[1].split("@objc private func toggleLayoutMode", 1)[0]
    for section, index in [(detail, "index"), (compare, "pageIndex")]:
        assert f"[currentIndex + 1, currentIndex - 1] where entry.images.indices.contains({index})" in section
        assert section.count(".loadImage(") == 1
        assert "isThumbnail: true" in section and "isThumbnail: false" not in section
    assert "prefetchNextFullImage" not in content

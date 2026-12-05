# -*- coding: utf-8 -*-
"""T15 (offline compare similarity) & T16 (3-level AI edit sessions, Magpie task, atomic revision confirm)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ai_image_editor as aie  # noqa: E402


def _make_png(path: Path, color: tuple[int, int, int], size=(120, 160)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, format="PNG")
    return path


def test_next_revision_filename_never_stacks_suffixes():
    assert aie.next_revision_filename("P1.png", 0) == ("P1（修改版1）.png", 1)
    assert aie.next_revision_filename("P1（修改版1）.png", 1) == ("P1（修改版2）.png", 2)
    assert aie.next_revision_filename("P1（修改版 2）.jpg", 2) == ("P1（修改版3）.jpg", 3)


def test_presets_crud_and_instant_send(tmp_path):
    mgr = aie.AiImageEditorManager(tmp_path, magpie_base="http://127.0.0.1:1")
    init = mgr.get_presets()
    assert init["ok"] is True
    assert init["defaultCount"] == 9
    labels = [p["label"] for p in init["presets"]]
    assert "去AI味" in labels and "全面质检修复" in labels
    assert "去杂物路人" in labels and "自然光线" in labels
    de_ai = next(p for p in init["presets"] if p["id"] == "de_ai")
    assert "原相机" in de_ai["prompt"] and "严禁改动" in de_ai["prompt"]

    updated = mgr.update_presets(
        add_preset={"id": "p_custom", "label": "去路人", "prompt": "清理画面右下角无关路人，保持风景自然。"},
        instant_send=True,
    )
    assert updated["instantSend"] is True
    assert any(p["id"] == "p_custom" for p in updated["customPresets"])

    after_del = mgr.update_presets(delete_id="p_custom", instant_send=False)
    assert after_del["instantSend"] is False
    assert all(p["id"] != "p_custom" for p in after_del["customPresets"])


def test_per_page_session_isolation_generate_conflict_and_atomic_confirm(tmp_path):
    work_dir = tmp_path / "shelf" / "太湖测试作品"
    p1 = _make_png(work_dir / "P1.png", (210, 40, 40))
    p2 = _make_png(work_dir / "P2.png", (40, 180, 70))
    (work_dir / "metadata.json").write_text(json.dumps({
        "workId": "W_TEST_T16",
        "title": "太湖测试作品",
        "pageMap": [
            {"pageIndex": 1, "outputImage": "P1.png"},
            {"pageIndex": 2, "outputImage": "P2.png"},
        ],
        "canonical": {"outputs": [{"filename": "P1.png"}, {"filename": "P2.png"}]},
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    def fake_edit(src: Path, prompt: str, dest: Path, **_kw) -> Path:
        return _make_png(dest, (30, 100, 220), size=(120, 160))

    mgr = aie.AiImageEditorManager(tmp_path / "state", edit_fn=fake_edit)
    s1 = mgr.load_session("W_TEST_T16", 1, work_title="太湖测试作品", active_file="P1.png")
    s2 = mgr.load_session("W_TEST_T16", 2, work_title="太湖测试作品", active_file="P2.png")
    assert s1["sessionId"] != s2["sessionId"]

    t = mgr.start_generate_task(
        work_id="W_TEST_T16",
        page_index=1,
        work_title="太湖测试作品",
        active_image_path=p1,
        prompt="降低饱和度，保持自然实拍感",
        device_name="Xiaomi-15",
    )
    task_id = t["taskId"]
    for _ in range(30):
        st = mgr.get_task_status(task_id)
        if st and st["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert st["status"] == "done"
    cand_id = st["candidateId"]
    cand_file = mgr.get_candidate_path(s1["sessionId"], cand_id)
    assert cand_file and cand_file.is_file()

    # P2 session remains untouched and completely isolated from P1
    s2_after = mgr.load_session("W_TEST_T16", 2, work_title="太湖测试作品", active_file="P2.png")
    assert len(s2_after["messages"]) == 0

    # Wrong expectedBaseFile triggers conflict without mutating formal files
    try:
        mgr.confirm_candidate(
            work_id="W_TEST_T16",
            page_index=1,
            candidate_id=cand_id,
            active_image_path=p1,
            expected_base_file="OTHER.png",
        )
        assert False, "Expected conflict"
    except RuntimeError as exc:
        assert "conflict:" in str(exc)

    res = mgr.confirm_candidate(
        work_id="W_TEST_T16",
        page_index=1,
        candidate_id=cand_id,
        active_image_path=p1,
        expected_base_file="P1.png",
        device_name="Xiaomi-15",
    )
    assert res["ok"] is True
    assert res["newFile"] == "P1（修改版1）.png"
    assert res["revision"] == 1
    assert not p1.exists()
    assert (work_dir / "P1（修改版1）.png").is_file()
    assert p2.is_file()
    assert (work_dir / res["backupRelPath"]).is_file()
    meta = json.loads((work_dir / "metadata.json").read_text(encoding="utf-8"))
    assert meta["pageMap"][0]["outputImage"] == "P1（修改版1）.png"
    assert meta["aiEditHistory"][0]["newFile"] == "P1（修改版1）.png"


def test_t15_offline_similarity_handles_source_and_missing(tmp_path):
    src = _make_png(tmp_path / "src.png", (120, 160, 80))
    out = _make_png(tmp_path / "out.png", (120, 160, 80))
    res = aie.compute_work_similarity([(1, src, out), (2, None, out)])
    assert res["ok"] is True
    assert res["hasSourceCount"] == 1
    assert res["pages"][0]["status"] == "ok"
    assert res["pages"][0]["histSim"] >= 0.99
    assert res["pages"][1]["status"] == "no_source"


def test_choose_edit_size_matches_local_aspect_and_official_3_4(tmp_path):
    land = _make_png(tmp_path / "land.png", (50, 60, 70), size=(320, 180))
    sq = _make_png(tmp_path / "sq.png", (50, 60, 70), size=(200, 200))
    port = _make_png(tmp_path / "port.png", (50, 60, 70), size=(180, 320))

    assert aie._choose_edit_size(land, False) == ("1152x1536", "严格3:4竖版")
    assert aie._choose_edit_size(land, True) == ("1536x1152", "保持原图横版画幅比例不变")
    assert aie._choose_edit_size(sq, True) == ("1024x1024", "保持原图方形画幅比例不变")
    assert aie._choose_edit_size(port, True) == ("1152x1536", "保持原图竖版画幅比例不变")

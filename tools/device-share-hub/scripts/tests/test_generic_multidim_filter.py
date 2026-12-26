# -*- coding: utf-8 -*-
"""通用目录驱动 + 可选 _gallery_filter_rules.json 热加载 + 删除性能回归测试。"""

import http.server
import json
import os
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_SCRIPTS = Path(__file__).resolve().parents[1]
if str(ROOT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(ROOT_SCRIPTS))

import online_gallery_service as ogs  # noqa: E402


def _make_work(work_dir: Path, title: str = "", copy_text: str = "测试文案内容"):
    work_dir.mkdir(parents=True, exist_ok=True)
    # 1x1 valid PNG bytes
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    (work_dir / "P1.png").write_bytes(png)
    (work_dir / "文案.txt").write_text(copy_text, encoding="utf-8")
    if title:
        (work_dir / "manifest.json").write_text(
            json.dumps({"title": title}, ensure_ascii=False), encoding="utf-8"
        )


def test_prefix_strip_and_collision_fallback():
    raw_to_disp, disp_to_raw = ogs.WorkScanner._build_generic_l1_display_map(
        ("01_精准团建", "02_纯泛流量", "行政HR成品"), strip_prefix=True
    )
    assert raw_to_disp == {
        "01_精准团建": "精准团建",
        "02_纯泛流量": "纯泛流量",
        "行政HR成品": "行政HR成品",
    }
    assert disp_to_raw["精准团建"] == "01_精准团建"

    # 重名冲突必须自动回退原名，绝不合并错乱
    r2d_col, _ = ogs.WorkScanner._build_generic_l1_display_map(
        ("01_测试", "02_测试", "03_正常"), strip_prefix=True
    )
    assert r2d_col["01_测试"] == "01_测试"
    assert r2d_col["02_测试"] == "02_测试"
    assert r2d_col["03_正常"] == "正常"

    r2d_keep, _ = ogs.WorkScanner._build_generic_l1_display_map(
        ("01_精准团建",), strip_prefix=False
    )
    assert r2d_keep["01_精准团建"] == "01_精准团建"


def test_generic_nested_dirs_without_json_config():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # 1 级、2 级、3 级任意新目录（0 JSON 配置）
        _make_work(root / "01_数码评测" / "手机测评_A", "旗舰机横向对比")
        _make_work(root / "02_团建业务" / "01月" / "安吉温泉方案", "安吉冬日温泉")
        _make_work(root / "02_团建业务" / "12月" / "桐庐" / "桐庐滑雪两日", "桐庐滑雪")

        scanner = ogs.WorkScanner(str(root), library_profile="generic")
        works = scanner.scan(force=True)
        assert len(works) == 3

        by_raw = {w["rawTitle"]: w for w in works}
        assert by_raw["手机测评_A"]["destination"] == "数码评测"
        assert by_raw["手机测评_A"]["categoryRaw"] == "01_数码评测"
        assert by_raw["手机测评_A"]["subCategory"] == ""
        assert by_raw["手机测评_A"]["thirdCategory"] == ""

        assert by_raw["安吉温泉方案"]["destination"] == "团建业务"
        assert by_raw["安吉温泉方案"]["subCategory"] == "01月"
        assert by_raw["安吉温泉方案"]["thirdCategory"] == ""
        assert by_raw["安吉温泉方案"]["month"] == "01月"

        assert by_raw["桐庐滑雪两日"]["destination"] == "团建业务"
        assert by_raw["桐庐滑雪两日"]["subCategory"] == "12月"
        assert by_raw["桐庐滑雪两日"]["thirdCategory"] == "桐庐"
        assert by_raw["桐庐滑雪两日"]["month"] == "12月"

        cats = scanner.generic_category_entries(works, scanner._cached_scan_revision)
        assert [c["name"] for c in cats] == ["数码评测", "团建业务"]
        assert [c["count"] for c in cats] == [1, 2]

        # 3/4/5 段相对路径均可安全直读
        assert scanner._generic_file_path("01_数码评测/手机测评_A/P1.png", ogs.IMAGE_EXTENSIONS)
        assert scanner._generic_file_path("02_团建业务/01月/安吉温泉方案/P1.png", ogs.IMAGE_EXTENSIONS)
        assert scanner._generic_file_path("02_团建业务/12月/桐庐/桐庐滑雪两日/P1.png", ogs.IMAGE_EXTENSIONS)
        # 路径穿越与下划线目录仍被拒绝
        assert scanner._generic_file_path("01_数码评测/../P1.png", ogs.IMAGE_EXTENSIONS) is None
        assert scanner._generic_file_path("_hidden/a/P1.png", ogs.IMAGE_EXTENSIONS) is None


def test_rules_json_hot_reload_and_remove():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _make_work(root / "01_业务" / "01月" / "安吉滑雪方案", "安吉冬日滑雪")
        rules_file = root / "_gallery_filter_rules.json"
        rules_file.write_text(
            json.dumps(
                {
                    "stripNumberPrefix": True,
                    "dimensions": [
                        {
                            "key": "city",
                            "label": "目的地",
                            "multi": True,
                            "matchFrom": ["title"],
                            "keywords": ["安吉", "桐庐"],
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        scanner = ogs.WorkScanner(str(root), library_profile="generic")
        works = scanner.scan(force=True)
        assert len(works) == 1  # _gallery_filter_rules.json 绝不被扫成作品
        assert works[0]["facets"]["city"] == ["安吉"]
        assert works[0]["destination"] == "业务"

        # 移除规则文件后热回退为空维度
        rules_file.unlink()
        works2 = scanner.scan(force=True)
        assert works2[0]["facets"] == {}
        assert works2[0]["destination"] == "业务"

        # 测试改规则关闭前缀剥离
        rules_file.write_text(
            json.dumps({"stripNumberPrefix": False, "dimensions": []}, ensure_ascii=False),
            encoding="utf-8",
        )
        works3 = scanner.scan(force=True)
        assert works3[0]["destination"] == "01_业务"


def test_generic_http_filter_options_and_fast_delete():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _make_work(root / "01_测试类" / "12月" / "样本作品", "安吉滑雪测试")
        (root / "_gallery_filter_rules.json").write_text(
            json.dumps(
                {
                    "stripNumberPrefix": True,
                    "dimensions": [
                        {"key": "city", "label": "目的地", "multi": True, "keywords": ["安吉"]}
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        scanner = ogs.WorkScanner(str(root), library_profile="generic", enable_legacy_writes=True)
        works = scanner.scan(force=True)
        work_id = works[0]["id"]

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ogs.OnlineGalleryHandler)
        srv.scanner = scanner
        ogs.OnlineGalleryHandler.scanner = scanner
        srv.port = srv.server_address[1]
        srv.enable_adb = False
        old_managed = getattr(ogs.OnlineGalleryHandler, "managed", None)
        old_preview = getattr(ogs.OnlineGalleryHandler, "local_preview", False)
        ogs.OnlineGalleryHandler.managed = {
            "access": "direct",
            "legacy_writes": True,
            "processing": False,
            "ai": False,
            "transfer": False,
            "profile": "generic",
        }
        ogs.OnlineGalleryHandler.local_preview = False
        srv.managed = ogs.OnlineGalleryHandler.managed
        srv.local_preview = False
        srv.phone_sync = None
        srv.auth_manager = None
        srv.remote_bridge = None
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{srv.port}"
        try:
            fo = json.loads(urllib.request.urlopen(f"{base}/api/online/filter-options", timeout=5).read().decode("utf-8"))
            assert fo["ok"] is True
            assert fo["facetDefs"][0]["key"] == "city"
            assert fo["facetDefs"][0]["options"] == [{"name": "安吉", "count": 1}]
            assert fo["months"] == [{"name": "12月", "count": 1}]
            assert fo["subCategoriesByCategory"]["测试类"] == [{"name": "12月", "count": 1}]

            # 同时支持用显示名和原始名按分类查询
            w_disp = json.loads(urllib.request.urlopen(f"{base}/api/online/works?category=" + urllib.parse.quote("测试类"), timeout=5).read().decode("utf-8"))
            w_raw = json.loads(urllib.request.urlopen(f"{base}/api/online/works?category=" + urllib.parse.quote("01_测试类"), timeout=5).read().decode("utf-8"))
            assert w_disp["total"] == 1 and w_raw["total"] == 1

            # 实测删除接口耗时（同盘移动 + 不阻塞软链扫描）
            req = urllib.request.Request(
                f"{base}/api/online/delete-work",
                data=json.dumps({"workId": work_id, "deviceName": "pytest"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            t0 = time.perf_counter()
            res = json.loads(urllib.request.urlopen(req, timeout=5).read().decode("utf-8"))
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert res["ok"] is True, res
            assert elapsed_ms < 500.0, f"Delete too slow: {elapsed_ms:.1f}ms"
            assert res["remainingWorks"] == 0
            print(f"FAST_DELETE_MS={elapsed_ms:.1f}")
        finally:
            ogs.OnlineGalleryHandler.managed = old_managed
            ogs.OnlineGalleryHandler.local_preview = old_preview
            srv.shutdown()
            srv.server_close()

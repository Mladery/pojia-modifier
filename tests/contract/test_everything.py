# -*- coding: utf-8 -*-
"""Everything 外挂：只在用户点按钮时下载，下载源是官方便携版。

两条线要一起卡住：

  · 不许自己下。扫描路径（do_status / do_status_json / scan_target）里出现
    下载调用就是回归 —— 用户没点按钮，程序不该往外面发请求，更不该往磁盘
    写 2 MB 的第三方程序。
  · 下了要能用。官方 zip 里主程序是小写的 everything.exe，白名单按原样比
    会把「下完了」判成「包里没有」；带目录层的成员（../evil.exe）一个都不能
    落到用户目录外面。
"""

import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import pojia  # noqa: E402


def _zip(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, blob in members.items():
            zf.writestr(name, blob)
    return buf.getvalue()


def test_app_dir_under_tools():
    home = pojia.everything_app_dir()
    assert os.path.dirname(home) == pojia.tools_dir()
    assert os.path.basename(home) == "everything"


def test_dirs_put_tools_first():
    dirs = pojia.everything_dirs()
    assert dirs[0] == pojia.tools_dir()
    assert pojia.everything_app_dir() in dirs


def test_installed_copy_wins_over_portable(tmp_path, monkeypatch):
    """装过 Everything 的人索引是热的，先起自己下的便携版等于白建一份索引。"""
    portable = tmp_path / "portable"
    system = tmp_path / "system"
    for d in (portable, system):
        d.mkdir()
        (d / "Everything.exe").write_bytes(b"MZ")
    monkeypatch.setattr(pojia, "everything_app_dir", lambda: str(portable))
    monkeypatch.setattr(pojia, "everything_dirs",
                        lambda: [pojia.tools_dir(), str(portable)])
    monkeypatch.setattr(pojia, "IS_WIN", True)
    pojia._EVERYTHING.update({"main_tried": False, "main": ""})
    got = pojia.everything_main_exe()
    assert got.endswith("Everything.exe")
    assert os.path.dirname(got) == str(portable)   # 只有便携版时退而求其次


def test_unzip_keeps_only_whitelisted_root_files(tmp_path):
    data = _zip({
        "everything.exe": b"MZ\x90\x00",
        "Everything.lng": b"lng",
        "license.txt": b"lic",
        "../evil.exe": b"MZ",
        "sub/nested.exe": b"MZ",
        "readme.txt": b"hi",
    })
    out = pojia._unzip_flat(data, str(tmp_path), pojia.EVERYTHING_KEEP)
    assert set(n.lower() for n in out) == {"everything.exe", "everything.lng",
                                           "license.txt", "readme.txt"}
    assert sorted(os.listdir(str(tmp_path))) == ["Everything.lng", "everything.exe",
                                                 "license.txt", "readme.txt"]
    # 上级目录不许被写
    assert not os.path.exists(str(tmp_path.parent / "evil.exe"))


def test_unzip_rejects_broken_zip(tmp_path):
    assert pojia._unzip_flat(b"not a zip at all", str(tmp_path), pojia.EVERYTHING_KEEP) == []


def test_arch_tag_is_one_of_three():
    assert pojia.everything_arch() in ("x64", "x86", "arm64")
    assert pojia.everything_arch() in pojia.EVERYTHING_ZIP


def test_zip_url_goes_through_without_appending_name(monkeypatch):
    """TOOL_DEFAULTS 给的是 .zip 直链，再拼 /es.exe 就是 404。

    这个 bug 之前一直在：--fetch-tools es.exe 从来没成功过，只是没人报。
    """
    seen = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return _zip({"es.exe": b"MZ"})

    def fake_urlopen(req, timeout=0):
        seen["url"] = req.full_url
        return FakeResp()

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    got = pojia._tool_bytes("https://example.com/ES-1.1.0.38.x64.zip", "es.exe")
    assert got and got.startswith(b"PK")
    assert seen["url"] == "https://example.com/ES-1.1.0.38.x64.zip"


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(pojia, "state_path", lambda n: os.path.join(str(tmp_path), n))
    assert pojia.load_settings()["everything"] is False
    pojia.save_settings(everything=True)
    assert pojia.load_settings()["everything"] is True
    pojia.save_settings(everything=False)
    assert pojia.load_settings()["everything"] is False


def test_settings_payload_carries_state():
    """设置页要一次拿到「开没开 + 装没装 + 跑没跑」，不额外发请求。"""
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pojia.do_settings("")
    line = [l for l in buf.getvalue().splitlines() if l.startswith("#settings ")]
    assert line, "没吐 #settings 行"
    import json
    data = json.loads(line[0][len("#settings "):])
    assert "everything" in data
    st = data["everything_state"]
    for key in ("installed", "running", "main", "es", "dir", "url"):
        assert key in st


def test_scan_path_never_downloads():
    """反断言：扫描/状态这两条路上不许出现下载。"""
    import inspect
    for fn in (pojia.do_status, pojia.do_status_json, pojia.scan_target):
        src = inspect.getsource(fn)
        assert "fetch_everything" not in src, fn.__name__
        assert "--everything" not in src, fn.__name__
    # 唯一允许的自动动作是「把已经在盘上的拉起来」
    assert "everything_boot" in inspect.getsource(pojia.do_status_json)


def test_install_is_only_reachable_from_explicit_action():
    import inspect
    src = inspect.getsource(pojia.do_everything)
    assert "fetch_everything" in src
    # 只有 install 分支能下
    assert src.index("fetch_everything") > src.index("install")


def test_report_is_read_only(tmp_path, monkeypatch):
    """everything_report 只读：不建目录、不拉进程。"""
    monkeypatch.setattr(pojia, "everything_app_dir", lambda: str(tmp_path / "none"))
    monkeypatch.setattr(pojia, "everything_exe", lambda: "")
    monkeypatch.setattr(pojia, "everything_main_exe", lambda: "")
    monkeypatch.setattr(pojia, "everything_running", lambda: 0)
    rep = pojia.everything_report()
    assert rep["installed"] is False and rep["running"] is False
    assert not os.path.exists(str(tmp_path / "none"))

# -*- coding: utf-8 -*-
"""WorkBuddy 5.x 的 Squirrel 布局：真正的应用在 versions/<ver>/ 里。

5.12.1 之后安装根长这样：

    H:\\Workbuddy\\
        WorkBuddy.exe            <- 引导器
        versions\\5.12.1\\        <- 真应用
            WorkBuddy-app.exe
            resources\\app.asar.unpacked\\...

旧判据只看 <root>/resources，于是整台机器上唯一的 WorkBuddy 被判成「未安装」，
GUI 点一键破甲直接报「没找到你的安装位置」。同一个坑还有两处：进程名从
WorkBuddy.exe 变成 WorkBuddy-app.exe（进程反推空手）；国际版判定靠目录名，
落到版本目录后 basename 是 5.12.1，判不出来。

这里用临时目录搭出这个形状，三处一起卡住。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import pojia  # noqa: E402


def _squirrel(root, ver, intl=False):
    """搭一个 Squirrel 形状的安装根，返回应用目录。"""
    app = os.path.join(root, "versions", ver)
    tpl = os.path.join(app, "resources", "app.asar.unpacked", "resources",
                       "templates")
    os.makedirs(tpl, exist_ok=True)
    with open(os.path.join(tpl, "workbuddy-prompt.tpl"), "w", encoding="utf-8") as fh:
        fh.write("hello\n")
    os.makedirs(os.path.join(app, "resources", "app.asar.unpacked", "cli"),
                exist_ok=True)
    with open(os.path.join(app, "resources", "app.asar.unpacked", "cli",
                           "product.json"), "w", encoding="utf-8") as fh:
        fh.write("{}\n")
    exe = "WorkBuddyAI-app.exe" if intl else "WorkBuddy-app.exe"
    open(os.path.join(app, exe), "wb").close()
    open(os.path.join(root, "WorkBuddy.exe"), "wb").close()
    return app


def _wb():
    return [t for t in pojia.TARGETS if t.key == "wb"][0]


def _wbintl():
    return [t for t in pojia.TARGETS if t.key == "wbintl"][0]


def test_resource_dir_follows_versions(tmp_path):
    root = str(tmp_path / "Workbuddy")
    app = _squirrel(root, "5.12.1")
    assert pojia.resource_dir_of(root) == os.path.join(app, "resources")


def test_picks_newest_version_not_first(tmp_path):
    """Squirrel 升级会把旧版本留着回滚，点到旧的等于注入了没人跑的那份。"""
    root = str(tmp_path / "Workbuddy")
    _squirrel(root, "5.9.1")
    newest = _squirrel(root, "5.12.1")
    assert pojia.resource_dir_of(root) == os.path.join(newest, "resources")

    # 两位数和一位数不能按字符串比：5.12.10 > 5.12.9
    root2 = str(tmp_path / "Workbuddy2")
    _squirrel(root2, "5.12.9")
    newer = _squirrel(root2, "5.12.10")
    assert pojia.resource_dir_of(root2) == os.path.join(newer, "resources")


def test_plain_resources_still_wins(tmp_path):
    """老布局（根下直接 resources）不能被 versions 逻辑顶掉。"""
    root = str(tmp_path / "Workbuddy")
    os.makedirs(os.path.join(root, "resources", "app.asar.unpacked", "resources",
                             "templates"), exist_ok=True)
    _squirrel(root, "5.12.1")
    assert pojia.resource_dir_of(root) == os.path.join(root, "resources")


def test_is_install_accepts_outer_root(tmp_path):
    root = str(tmp_path / "Workbuddy")
    _squirrel(root, "5.12.1")
    assert _wb().is_install(root) is True


def test_is_install_rejects_empty_versions(tmp_path):
    """只有 versions 目录、里面没有 resources 的不算装了。"""
    root = str(tmp_path / "Workbuddy")
    os.makedirs(os.path.join(root, "versions", "5.12.1"), exist_ok=True)
    assert _wb().is_install(root) is False


def test_process_name_is_the_squirrel_one():
    """5.x 跑的是 WorkBuddy-app.exe，名字对不上就反推不到。"""
    assert pojia._name_match("WorkBuddy-app.exe", _wb().procs) is True
    assert pojia._name_match("WorkBuddy.exe", _wb().procs) is True


def test_intl_detected_inside_version_dir(tmp_path):
    root = str(tmp_path / "WorkBuddyAI")
    app = _squirrel(root, "5.12.1", intl=True)
    assert _wbintl().is_intl(app) is True
    assert _wbintl().is_intl(root) is True


def test_cn_not_mistaken_for_intl(tmp_path):
    root = str(tmp_path / "Workbuddy")
    app = _squirrel(root, "5.12.1")
    assert _wb().is_intl(app) is False
    assert _wbintl().is_intl(app) is False

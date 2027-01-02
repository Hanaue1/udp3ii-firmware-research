# -*- coding: utf-8 -*-
"""统一路径解析（审核 r2 P1-1）——原机工作区布局或交接包布局。

原机布局（设 UDP3II_WORKSPACE=<ws>）：   <ws>/.temp  +  <ws>/UDP-3ii_DFU只读探测
交接包布局（自动）：  <pkg>/repo/firmware-rev-c/build/ 的上 4 级 = <pkg>
                      → <pkg>/temp_scripts + <pkg>/early_dfu_probe
可单独覆盖：UDP3II_TEMP / UDP3II_PRJ / UDP3II_DUMP
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _pkg_root():
    # <pkg>/repo/firmware-rev-c/build → 上 4 级就是 <pkg>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))


def resolve():
    ws = os.environ.get("UDP3II_WORKSPACE", "")
    tmp = os.environ.get("UDP3II_TEMP", "")
    prj = os.environ.get("UDP3II_PRJ", "")
    dump = os.environ.get("UDP3II_DUMP", "")
    if ws:
        tmp = tmp or os.path.join(ws, ".temp")
        prj = prj or os.path.join(ws, "UDP-3ii_DFU只读探测")
    if not (tmp and prj):
        pkg = _pkg_root()
        if os.path.isdir(os.path.join(pkg, "early_dfu_probe")) or os.path.isdir(os.path.join(pkg, "temp_scripts")):
            tmp = tmp or os.path.join(pkg, "temp_scripts")
            prj = prj or os.path.join(pkg, "early_dfu_probe")
    dump = dump or (os.path.join(prj, "dump") if prj else "")
    if not (tmp and prj) or not dump or not os.path.isdir(dump):
        sys.stderr.write(
            "路径解析失败：未找到工作区/交接包布局。\n"
            "  原机布局：设 UDP3II_WORKSPACE=<工作空间根>（含 .temp 与 UDP-3ii_DFU只读探测）\n"
            "  交接包布局：从 <pkg>/repo/firmware-rev-c/build/ 运行（<pkg>/early_dfu_probe 存在即可）\n"
            "  或分别设 UDP3II_TEMP / UDP3II_PRJ / UDP3II_DUMP。当前 tmp=%r prj=%r dump=%r\n" % (tmp, prj, dump))
        raise SystemExit(2)
    return os.path.normpath(tmp), os.path.normpath(prj), os.path.normpath(dump)


def need(path, what):
    if not os.path.exists(path):
        sys.stderr.write("缺少输入（%s）：%s\n" % (what, path))
        raise SystemExit(2)
    return path
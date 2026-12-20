# -*- coding: utf-8 -*-
"""
TopazStarlightUI 授权补丁 —— 幂等，可重复运行
修复 neuroserver exit 15 / "No valid license or auth found"

用法:
    python fix_license_patch.py [topaz_ui.py 路径]
    双击同目录的 一键修复授权补丁.bat

行为:
    - 已打过补丁 -> 跳过，不重复修改
    - 未打补丁   -> 自动备份原文件后写入修复
    - 结构不匹配 -> 报错退出，绝不改动文件（防止项目大改后误改）
"""
import ast
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

PATCH_MARK = 'neuroserver 浮点授权 checkout 同时依赖两个变量'

# 每行都不含基础缩进，运行时按原代码缩进整体补齐
NEW_LINES = [
    "# 授权(实测沉淀,勿删):neuroserver 浮点授权 checkout 同时依赖两个变量——",
    "#   TOPAZLABS_LICENSE -> 指向 VR.lic / Topaz.lic 授权文件",
    "#   TVAI_MODEL_DIR    -> 模型元数据目录(含 apo-8.json 等),缺失则 checkout 失败,",
    '#                        回退到 auth 文件检查 → "No valid license or auth found" (exit 15)。',
    "# 原实现把两者都 pop 掉,导致超分必失败。系统已设置就沿用,缺失则回退到库目录。",
    "if not env.get('TOPAZLABS_LICENSE') and MODEL_STORE:",
    "    for _lic in (MODEL_STORE.parent / 'VR.lic', MODEL_STORE.parent / 'Topaz.lic'):",
    "        if _lic.is_file():",
    "            env['TOPAZLABS_LICENSE'] = str(_lic)",
    "            break",
    "if MODEL_META:",
    "    env['TVAI_MODEL_DIR'] = str(MODEL_META)",
    "else:",
    "    env.pop('TVAI_MODEL_DIR', None)",
]

# 首选：两行连续的原始代码（容忍注释与空白差异、单双引号）
OLD_PAIR = re.compile(
    r"^([ \t]*)env\.pop\(['\"]TVAI_MODEL_DIR['\"], None\)[^\n]*\n"
    r"[ \t]*env\.pop\(['\"]TOPAZLABS_LICENSE['\"], None\)[^\n]*",
    re.M,
)
# 兜底：只找到 TOPAZLABS_LICENSE 一行（项目更新后另一行可能被改动）
OLD_SINGLE = re.compile(
    r"^([ \t]*)env\.pop\(['\"]TOPAZLABS_LICENSE['\"], None\)[^\n]*",
    re.M,
)


def build_block(indent):
    return '\n'.join(indent + line for line in NEW_LINES)


def main():
    here = Path(__file__).resolve().parent
    if len(sys.argv) > 1:
        target = Path(sys.argv[1]).expanduser().resolve()
    else:
        target = here / 'topaz_ui.py'

    if not target.is_file():
        print('[ERROR] Target not found:', target)
        print('Usage: python fix_license_patch.py [path/to/topaz_ui.py]')
        return 1

    text = target.read_text(encoding='utf-8')

    if PATCH_MARK in text:
        print('[SKIP] License patch already applied. Nothing changed.')
        return 0

    m = OLD_PAIR.search(text)
    mode = 'pair'
    if not m:
        m = OLD_SINGLE.search(text)
        mode = 'single'
    if not m:
        print('[ERROR] Target code block not found.')
        print('The project structure may have changed. Check run_upscale() in topaz_ui.py.')
        print('No files were modified.')
        return 2

    indent = m.group(1)
    new_block = build_block(indent)
    new_text = text[:m.start()] + new_block + text[m.end():]

    try:
        ast.parse(new_text)
    except SyntaxError as e:
        print('[ERROR] Result would break syntax, aborting:', e)
        return 3

    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup = target.with_name(target.name + f'.bak_patch_{stamp}')
    shutil.copy2(target, backup)
    target.write_text(new_text, encoding='utf-8')

    print(f'[OK] Mode: {mode}')
    print(f'[OK] Backup: {backup.name}')
    print(f'[OK] Patched: {target}')
    print('[OK] Syntax check passed. Restart the UI and run an upscale job.')
    return 0


if __name__ == '__main__':
    sys.exit(main())

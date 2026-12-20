# 星光超分失败 `neuroserver 失败 (exit 15)` 问题与修复

> 项目：[LoveRain1997/TopazStarlightUI](https://github.com/LoveRain1997/TopazStarlightUI)  
> 适用版本：Rev.5.x（实测环境 Topaz Video 1.7.1 引擎），Windows / NVIDIA GPU  
> 修复日期：2026-12-20



---

## 1. 问题现象

在界面里跑「星光超分」时任务失败，日志如下：

```
[10:58:56] [超分] 模型 slp-26 | 720x1280 → 1080x1920 (x1.5) | 强度 1.0 | 显存上限 14.0GiB | GPU Auto
[10:58:59] [超分] INFO:local_model_service:Using device: 0
[10:58:59] [超分] WARNING:topserving.fy8kzpmd8436:TVAI_MODEL_DIR is not set
[10:58:59] [超分] WARNING:topserving.fy8kzpmd8436:Could not determine floating license status, falling back to auth file check
[10:58:59] [超分] ERROR:local_model_service:No valid license or auth found. Please ensure you have a valid license or auth to run the model.
[10:58:59] ✘ 失败: neuroserver 失败 (exit 15),详见日志 —— 跳过,继续下一个
```

界面提示 `失败: neuroserver 失败 (exit 15)`。

---

## 2. 排查过程

### 2.1 先看本机授权是否齐全

系统环境变量里本来就有授权文件：

```
TOPAZLABS_LICENSE = C:\ProgramData\Topaz Labs LLC\Topaz Video\models\VR.lic
```

文件内容是一份有效的浮点授权：

```
LICENSE topazlabs tvai_floating 2025.7 permanent uncounted hostid=ANY max_roam=7 customer="Team V.R" sig=...
```

授权文件存在且有效，说明不是「没授权」，而是**引擎没拿到授权**。

### 2.2 定位到代码里主动删掉了授权变量

`topaz_ui.py` 的 `run_upscale()` 里，构造子进程环境时有这么两行：

```python
env.pop('TVAI_MODEL_DIR', None)     # 安装版授权走本机默认环境
env.pop('TOPAZLABS_LICENSE', None)
```

注释写的是「安装版授权走本机默认环境」，但实际效果是把授权相关的两个变量都从子进程环境里移除了。

### 2.3 用对比实验确认到底缺哪个

写了一个最小复现脚本，直接调 `neuroserver.exe --once` 跑 1 帧，对比三种环境变量组合：

| 组合 | `TOPAZLABS_LICENSE` | `TVAI_MODEL_DIR` | 结果                                                     |
| -- | ------------------- | ---------------- | ------------------------------------------------------ |
| A  | 保留（VR.lic）          | 未设置              | **exit 15**，`No valid license or auth found`           |
| B  | 保留（VR.lic）          | 设置为模型元数据目录       | **exit 0**，`Floating license checked out successfully` |
| C  | 指向 Topaz.lic        | 设置为模型元数据目录       | **exit 0**，`Floating license checked out successfully` |

结论很明确：**浮点授权 checkout 同时依赖这两个变量**。缺 `TVAI_MODEL_DIR` 时 checkout 失败，回退到 auth 文件检查，再失败，最终 exit 15。

其中 `TVAI_MODEL_DIR` 应指向 `C:\ProgramData\Topaz Labs LLC\Topaz Video\models`（含 `apo-8.json` 等模型元数据）。值得注意的是，项目里插帧函数 `run_fi()` 本来就会用 `MODEL_META` 设置这个变量，唯独超分函数把它 pop 掉了——这应该是一处疏漏。

---

## 3. 根因

`run_upscale()` 错误地移除了 neuroserver 浮点授权所需的两个环境变量，导致超分任务在启动阶段就因授权校验失败而退出（exit 15）。

---

## 4. 修复方案

修改 `topaz_ui.py` 的 `run_upscale()`，把原来删除环境变量的两行替换为保留 / 回退逻辑。

**修改前：**

```python
env.pop('TVAI_MODEL_DIR', None)     # 安装版授权走本机默认环境
env.pop('TOPAZLABS_LICENSE', None)
```

**修改后：**

```python
# 授权(实测沉淀,勿删):neuroserver 浮点授权 checkout 同时依赖两个变量——
#   TOPAZLABS_LICENSE -> 指向 VR.lic / Topaz.lic 授权文件
#   TVAI_MODEL_DIR    -> 模型元数据目录(含 apo-8.json 等),缺失则 checkout 失败,
#                        回退到 auth 文件检查 → "No valid license or auth found" (exit 15)。
# 原实现把两者都 pop 掉,导致超分必失败。系统已设置就沿用,缺失则回退到库目录。
if not env.get('TOPAZLABS_LICENSE') and MODEL_STORE:
    for _lic in (MODEL_STORE.parent / 'VR.lic', MODEL_STORE.parent / 'Topaz.lic'):
        if _lic.is_file():
            env['TOPAZLABS_LICENSE'] = str(_lic)
            break
if MODEL_META:
    env['TVAI_MODEL_DIR'] = str(MODEL_META)
else:
    env.pop('TVAI_MODEL_DIR', None)
```

要点：

1. 系统已设置 `TOPAZLABS_LICENSE` 就沿用；缺失时回退到模型库目录下的 `VR.lic` / `Topaz.lic`。
2. 用 `MODEL_META` 设置 `TVAI_MODEL_DIR`，让浮点授权 checkout 能成功。

---

## 5. 验证

用真实视频 `TEST.mp4`（720×1280，24fps）只跑 2 帧做端到端验证：

```
[超分] INFO:topserving.fy8kzpmd8436:Floating license checked out successfully
[超分] {"status": "RUNNING", "progress": 100, ...}
[超分] INFO:models.slp25.rx095brph7m1:Saved 3 frames to ...\_tvai_verify_out.mp4
[超分] single_shot_process status: TopServingErrorCode.OK, {}
```

- 授权日志从 `No valid license` 变成 `Floating license checked out successfully`
- 进度跑到 100%，输出 mp4 正常生成
- 退出码 0，不再出现 exit 15

---

## 6. 一键补丁

项目更新后 `topaz_ui.py` 会被覆盖，修复也会丢失。仓库里附了两个文件，方便重新打补丁：

- `fix_license_patch.py` —— 补丁核心逻辑（纯标准库，无第三方依赖）
- `一键修复授权补丁.bat` —— 双击即可运行的入口

**用法：** 项目更新后，双击 `一键修复授权补丁.bat`。

**安全设计：**

- **幂等**：检测补丁标记，已打过就跳过，重复运行不会改坏文件
- **自动备份**：改写前生成 `topaz_ui.py.bak_patch_<时间戳>`
- **语法校验**：AST 解析通过才写盘，不留语法错误
- **结构不匹配则拒绝**：项目更新后若目标代码块变了，报错退出且不改动任何文件，避免误改

**输出示例：**

```
[OK] Mode: pair
[OK] Backup: topaz_ui.py.bak_patch_20261220_111628
[OK] Patched: topaz_ui.py
[OK] Syntax check passed. Restart the UI and run an upscale job.
```

若看到 `[SKIP] License patch already applied`，说明补丁仍在，无需处理。

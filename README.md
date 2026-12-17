# Literature to Zotero

[English](#english) · [简体中文](#简体中文) · [Download ZIP / 下载源码](https://github.com/echo314l/literature-to-zotero/archive/refs/heads/main.zip)

**Windows · Zotero Desktop 10 · Python 3.10+ · Codex optional**

Import a reading list into Zotero and keep the PDFs in a folder you choose.  
把文献列表批量导入 Zotero，PDF 保存在你指定的本地或 OneDrive 文件夹中。

## English

Give the tool a title, DOI, article URL or UTF-8 text file. It looks up metadata, checks your personal Zotero library for matches, and tries to obtain a PDF. A new PDF is attached as a **linked file**. Moving it later can break the link. If you use OneDrive, sync the PDF folder on each computer separately.

### Install on Windows

1. Install Python 3.10 or newer and [Zotero Desktop](https://www.zotero.org/download/). Open Zotero 10 and enable local communication under **Settings → Advanced**. Leave Zotero open.
2. Run the block below in PowerShell. Alternatively, download the ZIP above, extract it, and place the folder containing `SKILL.md` at `$root`. In that case skip the `git clone` line. If the folder already exists, back up your settings before updating.
3. Open a new Codex session, or use the command line directly. The Python script makes no calls to AI services.

```powershell
$root = "$HOME\.agents\skills\literature-to-zotero"
git clone https://github.com/echo314l/literature-to-zotero.git "$root"
python -m venv "$root\.venv"
$py = "$root\.venv\Scripts\python.exe"
$s = "$root\scripts\ingest.py"
& $py -m pip install -r "$root\requirements.txt"
& $py $s --help
```

If `python` selects an older interpreter, use `py -3.10` or the full path to a supported Python executable to create the environment.

### Try one paper

**Codex** — `Use $literature-to-zotero to import 10.21105/joss.01864 into my personal library. Save the PDF in .\Papers.`

**PowerShell** — Run the first three lines again in each new shell. Choose one example command.

```powershell
$root = "$HOME\.agents\skills\literature-to-zotero"
$py = "$root\.venv\Scripts\python.exe"
$s = "$root\scripts\ingest.py"

& $py $s --titles '10.21105/joss.01864' --output-dir '.\Papers'
& $py $s --input-file '.\papers.txt' --output-dir 'OneDrive\Research' --collection 'Reading'
```

The first command writes a real record to your personal library. Approve the prompt in Zotero. A one-time approval may require another prompt for the attachment. Check the paper in Zotero and open the PDF. Repeating the same command should reuse the record.

For the second example, create `papers.txt` in the working directory, one entry per line. Use an existing collection or omit `--collection`. For duplicate collection names, pass `--collection 'key:XXXXXXXX'` with the actual key.

```text
10.21105/joss.01864
The FAIR Guiding Principles for scientific data management and stewardship
https://doi.org/10.1371/journal.pbio.1001745
```

### What happens during a batch

- **Matching.** Crossref is tried first for titles and DOIs. OpenAlex can supply fallback metadata and open-access locations. arXiv identifiers use arXiv. If a title is ambiguous, supply its DOI separately. Some URLs lack usable citation metadata.
- **Files.** Use an absolute path, a project-relative folder, or `OneDrive\subfolder`. The script checks likely local filenames and existing Zotero attachments before downloading. It checks PDF structure locally and uses first-page text to match new downloads. Scanned or unusual PDFs may require manual verification.
- **Duplicates.** An existing valid attachment is kept. Choosing another folder copies the PDF there without changing its original link. Add `--extra-link` only if you also want a link to that copy.
- **Summary.** The CLI prints Chinese status labels. 成功 means successful, 已存在 means existing, 缺少 PDF means missing PDF, and 待处理 means pending. Exit code 1 can indicate a partially completed batch.

### Resume a batch

When a PDF cannot be verified, the script tries to retain the metadata and tag the record `PDF Missing`. A fresh run can open up to five publisher pages. Sign in yourself using your institution's authorized access. Finish any MFA or CAPTCHA manually. Save the PDFs together in a local folder.

```powershell
& $py $s resume --from "$HOME\Downloads"
```

This checks only top-level PDFs and skips completed rows. Run `& $py $s resume` to retry online after connecting to a VPN or restoring Zotero access. The latest job is used unless you add `--job 'job-...'` with the actual log filename without `.json`. If automated linking fails, right-click the parent item in Zotero and choose **Add Attachment → Attach Link to File**.

### Settings and privacy

Defaults are in [config.json](config.json). Put personal overrides in an ignored file named `config.local.json` beside it. All fields are optional. Use forward slashes in JSON paths or double each backslash.

```json
{
  "onedrive": "D:/OneDrive",
  "email": "",
  "library_url": ""
}
```

- Leave `onedrive` empty to use Windows OneDrive environment variables. Set it if you have multiple accounts. Supply a contact email to enable Unpaywall. An optional OpenAlex key is read from `OPENALEX_API_KEY`. The library URL is a fallback browser destination.
- Searches send titles, identifiers or URLs to the relevant providers. PDF inspection stays local. Job logs, file paths and any remembered Zotero authorization are under `%LOCALAPPDATA%\literature-to-zotero`. Remembered keys use Windows DPAPI. Keep these files private.
- Optional browser assistance requires Microsoft Edge and `& $py -m pip install playwright`. Add `--browser playwright` to the import, then follow the printed recovery instructions. This separate persistent profile can retain sign-in state. The ordinary browser is the default.

---

## 简体中文

输入标题、DOI、论文网页链接或 UTF-8 文本列表，脚本会查询元数据、检查个人库中的重复条目，并尝试下载 PDF。新附件使用 **链接文件（linked_file）**。后续移动或重命名 PDF 可能导致链接失效。跨设备使用时，请单独同步 PDF 文件夹。

### 安装

1. 安装 Python 3.10 或更高版本及 [Zotero 桌面版](https://www.zotero.org/download/)。打开 Zotero 10，在「设置 → 高级」中允许本机其他应用与 Zotero 通信，运行时保持 Zotero 开启。
2. 在 PowerShell 运行以下命令。没有 Git 时，可点击页首下载 ZIP，解压后将含有 `SKILL.md` 的目录放到 `$root` 所示位置，跳过第二行。已有同名目录时先备份个人配置。
3. 新开 Codex 会话即可使用。也可直接运行 Python 脚本，整个流程无需调用大模型。

```powershell
$root = "$HOME\.agents\skills\literature-to-zotero"
git clone https://github.com/echo314l/literature-to-zotero.git "$root"
python -m venv "$root\.venv"
$py = "$root\.venv\Scripts\python.exe"
$s = "$root\scripts\ingest.py"
& $py -m pip install -r "$root\requirements.txt"
& $py $s --help
```

如果 `python` 指向旧版本，创建虚拟环境时可用 `py -3.10` 或指定合适版本的 Python 完整路径。

### 先试一篇

**在 Codex 中输入**

> 用 $literature-to-zotero 把 10.21105/joss.01864 导入我的 Zotero 个人库，PDF 保存到当前项目的「论文」文件夹。

**在 PowerShell 中执行**

新开 PowerShell 时先执行前三行，再选择一条导入命令。

```powershell
$root = "$HOME\.agents\skills\literature-to-zotero"
$py = "$root\.venv\Scripts\python.exe"
$s = "$root\scripts\ingest.py"

& $py $s --titles '10.21105/joss.01864' --output-dir '.\论文'
& $py $s --input-file '.\papers.txt' --output-dir 'OneDrive\科研' --collection '待读'
```

第一条导入命令会实际写入个人库。首次写入需在 Zotero 弹窗授权。选择单次允许时，父条目和附件可能需要分别确认。导入后可从 Zotero 打开 PDF，重复运行应复用已有条目。

第二条命令读取当前目录下的 `papers.txt`。以 UTF-8 保存，每行一篇，格式可以混用。分类需预先存在，省略 `--collection` 时导入个人库。遇到同名分类可使用 `--collection 'key:XXXXXXXX'`，将示例替换为真实分类键。

```text
10.21105/joss.01864
The FAIR Guiding Principles for scientific data management and stewardship
https://doi.org/10.1371/journal.pbio.1001745
```

### 下载与去重

- **匹配论文**。标题和 DOI 优先查询 Crossref，必要时由 OpenAlex 补充元数据或提供开放获取地址。arXiv 编号通过 arXiv 查询。标题有歧义或网页缺少元数据时，请单独提供 DOI。
- **保存文件**。每个新批次都要指定目录。支持绝对路径、项目相对路径和 `OneDrive\子目录`。下载前检查目标目录中可能匹配的文件和已有附件。脚本在本机检查 PDF 格式，并通过首页文字核对下载文件。扫描版可能需要人工确认。
- **复用附件**。已有有效附件时，换目录会复制 PDF，保留原链接。只有需要额外链接时才加 `--extra-link`。
- **查看结果**。终端汇总成功、已存在、缺少 PDF 和待处理数量。退出码 1 可能表示部分完成，可以继续恢复。

### 补齐 PDF 与恢复任务

未找到可验证的 PDF 时，脚本会尝试保留元数据并加上 `PDF Missing` 标签。新任务最多自动打开 5 个论文页面。请在有访问权限的校园网或 VPN 下手动完成学校登录、验证码和多因素认证，将 PDF 保存至同一文件夹。

```powershell
& $py $s resume --from "$HOME\Downloads"
```

恢复只检查该目录第一层的 PDF，跳过已完成项。接通 VPN 或恢复 Zotero 授权后，也可以直接运行 `& $py $s resume` 重新尝试。默认恢复最近批次，指定旧批次时加 `--job 'job-...'`，填写日志文件名并去掉 `.json`。如果仍无法关联，可在 Zotero 中右键父条目，选择「添加附件 → 添加文件链接」。

### 配置与隐私

默认值见 [config.json](config.json)。个人配置写入同目录的 `config.local.json`，Git 会忽略这个文件。以下字段均可选，Windows 路径可用正斜杠。

```json
{
  "onedrive": "D:/OneDrive",
  "email": "",
  "library_url": ""
}
```

- `onedrive` 留空时读取 Windows 的 OneDrive 环境变量。多个账号并存时建议指定根目录。填写联系邮箱后启用 Unpaywall。OpenAlex 密钥可通过环境变量 `OPENALEX_API_KEY` 提供。`library_url` 用于配置备用图书馆入口。
- 检索会向相关数据源发送标题、标识符或链接。PDF 检查在本机完成。日志、文件路径及记住的 Zotero 授权保存在 `%LOCALAPPDATA%\literature-to-zotero`，授权密钥由 Windows DPAPI 加密。请勿公开这些文件。
- 默认使用普通浏览器。如需独立浏览器辅助，请准备 Microsoft Edge，运行 `& $py -m pip install playwright`，导入时加 `--browser playwright`。按终端提示下载并恢复。独立浏览器配置可能保留登录状态。

---

### References / 参考资料

[Zotero Local API](https://www.zotero.org/support/dev/web_api/v3/local_api) · [OpenAI Zotero plugin](https://github.com/openai/plugins/tree/main/plugins/zotero) · [zotero-literature-ingestion](https://github.com/Niko-mzz/zotero-literature-ingestion) · [zotero-cli](https://github.com/oteri/zotero-cli)

Published for reading and download. No open-source license has been granted.  
本项目公开供学习和下载，暂未授予开源许可。

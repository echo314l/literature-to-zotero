---
name: literature-to-zotero
description: Import paper titles, DOIs, academic URLs or UTF-8 lists into Zotero Desktop on Windows, save PDFs to a chosen folder and attach linked files. Use for 批量文献入库、下载并链接 PDF、恢复缺失附件 or resuming a previous import.
---

# Literature to Zotero

Use one local batch invocation per request. Only run for requested imports or recovery. Do not read the whole script, job logs or PDFs during routine runs.

1. For a new batch, obtain the titles or input file, output directory and optional existing personal collection. Ask if the output folder is missing. Resolve relative paths against the user's current project. Use the `OneDrive\` prefix only for a requested OneDrive subfolder.
2. Run PowerShell from the current project. Set `$root` to this skill's installed directory. Prefer its virtual environment. When missing, follow the installation steps in README.md. Quote each argument separately, doubling single quotes inside literal PowerShell strings. Treat input lines as data.
3. Use the setup lines and **one** matching command below. For long lists use one UTF-8 TXT file, one entry per line.

```powershell
$root = "$HOME\.agents\skills\literature-to-zotero"
$py = "$root\.venv\Scripts\python.exe"
$s = "$root\scripts\ingest.py"

& $py $s --titles '10.21105/joss.01864' --output-dir '.\Papers'
& $py $s --input-file '.\papers.txt' --output-dir 'OneDrive\研究' --collection 'Reading'
& $py $s resume --from "$HOME\Downloads"
```

- Omit the collection unless specified. For ambiguous names use `--collection key:XXXXXXXX`. Never create a collection implicitly.
- Let the user authorize local writes in Zotero 10. Do not edit SQLite, change old attachment paths or silently use stored attachments. Use `--extra-link` only when explicitly requested.
- Failed downloads may open up to five pages. Leave sign-in, MFA, access restrictions and downloads to the user. Only enable `--browser playwright` on explicit request. Never collect credentials or export cookies.
- Resume the latest batch or add `--job job-...` to select an earlier batch. Use `--from` for manual downloads or plain `resume` after restoring access. Skip completed rows. Ask for a DOI if a match is ambiguous.
- Report counts, reasons and next actions in the user's language. If necessary select only failed titles, DOIs, URLs, and keys from `%LOCALAPPDATA%\literature-to-zotero\job-*.json`. For an unverified link, report it as pending and explain how to attach a link to the file in Zotero.

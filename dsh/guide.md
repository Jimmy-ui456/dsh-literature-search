## Start with a research question

Enter `/literature` in a session for help. Or copy an example from the plugin panel, replace the topic or attach your files, then send it.

**No article needed for your first run.** Look for the search terms and the path to the plan in the reply.

```text
/literature-research Create an offline search plan for photonic crystal fibers. Return the keywords and the plan file path.
```

## Choose a workflow

- **Search and review** · Use `/literature-research` to trace claims to passages and identify gaps in a draft. Offline planning does not query literature databases.
- **Tables and pages** · Use `/paper-data-extraction` to export tables for review in Excel. Scanned pages require Tesseract for OCR.
- **Citations and originals** · Use `/word-zotero-citations` to scan bracketed DOI citations in Word. Writing live citations also requires Windows, Word and the Zotero add-in.

Tools require Python 3.10+ and the relevant dependencies. See the [setup guide](https://github.com/Jimmy-ui456/dsh-literature-search/blob/main/docs/DEEPSEEK_HARNESS.md). Enabling the plugin does not install dependencies.

## Updates and removal

The plugin checks automatically. You choose when to install with Git and GitHub access. Disabling removes the commands, skills and update notices. Uninstalling preserves your files, outputs and Python environment.

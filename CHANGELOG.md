# Changelog

## 0.2.0

### Bugs fixed

- **URLs and email addresses were being split.** Text was cut into words before the URL/email
  check ran, so the check never saw a whole URL. `https://www.thisisalongdomainname.com` became
  `https://www.this is along domain name.com` and `firstnamelastname@company.com` became
  `first name lastname@company.com`. The check now runs on whole whitespace-separated chunks,
  and also covers bare domains (`example.com/page`), paths and kebab-case.
- **Names were cut into letters.** `BaderiaGlobalInstitute` became `Bader i a Global Institute`,
  the exact case the confidence gate's docstring said it rejected. A lowercase `i` in mixed-case
  text, two one-letter words in a row, non-word two-letter fragments (`token iz ation`) and short
  rare fragments (`Abhi shek`) are now rejected.
- **PDF input lost all paragraph breaks.** pdfplumber does not put blank lines between paragraphs,
  so every page became a single paragraph. Paragraphs are now found from line spacing, words
  hyphenated across lines are rejoined, and headings are detected by font size/weight and saved
  as real Word headings.
- **`--llm` and `--groq-key` did nothing.** The CLI printed a note and ran the normal pass. The LLM
  pass is now wired into both .docx and .pdf fixing.
- **LLM output was trusted blindly.** Any reply (a reworded sentence, an added "Here is the fixed
  text:") replaced the paragraph. It is now used only if it adds spaces and changes nothing else.
- **.docx files gained empty header/footer parts.** Reading `section.header` creates one when it is
  missing. Headers and footers are now read without creating anything.
- **Text in many places was never checked**: hyperlink text, text boxes and shapes (common in
  converter output), nested tables, first-page/even-page headers, footnotes, endnotes, comments.
- **Words split across runs were missed.** Each run was checked on its own, so `Thisisapara`
  (bold) + `graphabout` (regular) was never seen as one word. Paragraphs are now read as a whole
  and spaces written back into the run they belong to, keeping each run's style.
- **Rewriting `run.text` could delete content** inside the run (python-docx clears the whole run on
  assignment). Only `<w:t>` text nodes are edited now.
- Acronyms next to words were mis-split: `JSONnumbers` -> `JSO Nnumbers`, `CPUs` -> `CP Us`,
  `USAlast` -> `US A last`.
- `__version__` said 0.1.0 while the package was 0.1.1.

### Added

- Capital letters used as word boundaries (`TheUniversityofCambridge`), with known mixed-case
  words kept whole (`JavaScript`, `GitHub`, `iPhone`) and `lowerCamelCase` identifiers left alone.
- `respacer fix FOLDER -o OUTDIR` batch mode, `--dry-run`, `--keep` / `--keep-file`,
  `--x-tolerance` (PDF), `--model` (LLM), `--version`.
- `respacer text "..."` (or stdin) for quick checks.
- `fix_docx` and `fix_pdf` importable from `respacer`; pass `None` as output for a dry run.
- Clear CLI errors for a missing input, unsupported type, output overwriting input, or a missing API key.
- Tests: 7 -> 60, covering .docx (runs, tables, nested tables, hyperlinks, text boxes, headers,
  footnotes), PDF, LLM validation (mocked, no network) and the CLI.
- `benchmarks/bench.py`: offline accuracy benchmark.
- GitHub Actions test workflow (Python 3.9 to 3.13, plus Windows and macOS). The publish
  workflow now runs the tests and checks the tag matches the version before uploading.

### Changed

- Requires Python 3.9+ (3.8 is end-of-life).
- `pyproject.toml` uses the SPDX `license = "MIT"` form; the old table form stops building
  with setuptools in February 2027.
- `requests` is imported only when the LLM pass is used.

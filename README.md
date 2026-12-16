# respacer

[![Tests](https://github.com/abhi1628/respacer/actions/workflows/tests.yml/badge.svg)](https://github.com/abhi1628/respacer/actions/workflows/tests.yml)

Fix missing spaces in text mangled by PDF-to-Word conversion, without changing the formatting.

```
ThisisaparagraphaboutAI  ->  This is a paragraph about AI
```

If you have ever converted a PDF to Word and got a wall of `ThisIsWhatItLooksLikeInsteadOfNormalText`,
this tool fixes the whole document in one pass and leaves headings, bold text, tables and images as they were.

## Why this happens

PDFs don't store words. They store individual characters placed at exact X/Y positions on
the page, and converters have to guess where one word ends from the gaps between characters.
Tight kerning, justified text, some fonts, and PDFs made by unusual tools make word gaps look
the same as letter gaps, so the converter glues the words together.

## How it works

**Stage 1: dictionary segmentation (local, free, always on)**

1. Each paragraph is split on whitespace. Chunks that are URLs, email addresses, bare domains
   (`example.com/page`), paths, `snake_case` or `kebab-case` identifiers are copied through unchanged.
2. Only runs of letters at least `--min-length` characters long (default 12) are considered.
3. Capital letters are used as free word boundaries: `TheUniversityofCambridge` becomes
   `The` / `Universityof` / `Cambridge`. Acronyms are kept whole (`JSONnumbers` -> `JSON numbers`,
   `ThePDFswere` -> `The PDFs were`), as are known mixed-case names (`JavaScript`, `GitHub`, `iPhone`).
4. Whatever is still glued is split with frequency-based Viterbi segmentation
   ([wordninja](https://github.com/keredson/wordninja)).
5. Every proposed split passes a confidence gate. It is rejected if it would change or lose a
   character, produce one-letter fragments other than `a`/`I`, cut a name into a rare fragment
   (`Abhishek` -> `Abhi shek`), or split a real word at a prefix (`counter intuitively`).
   When in doubt, the text is left as it was.

**Stage 2: LLM second opinion (optional, needs your own Groq API key)**

Paragraphs that still contain a suspicious token after stage 1 can be sent to an LLM. Its
answer is used only if it differs from the input by added spaces and nothing else, so the
model cannot reword, drop or invent text. No network call is made unless you pass a key.

**Formatting preservation**

For `.docx` input, respacer never rebuilds the document. It only inserts space characters into
the existing text nodes. Runs, styles, fonts, colours, tables, images and fields are not touched.
Each paragraph is read as a whole, so a word that the converter split across two runs
(`Thisisapara` in bold + `graphabout` in regular) is still found and fixed, and each run keeps its own style.

Text is fixed in the body, tables (including nested tables), text boxes and shapes, hyperlink
text, headers, footers, footnotes, endnotes and comments.

For `.pdf` input there are no runs to keep, so respacer extracts the text and builds a new `.docx`.
Paragraph breaks are recovered from line spacing, words hyphenated across a line break are
rejoined, and larger or bold lines become headings. Fonts, tables and images are not carried over.
**If you already have a converted `.docx` that looks wrong, fix that file instead**: it keeps all of the original formatting.

## Installation

```bash
pip install "respacer[pdf]"        # .docx and .pdf
pip install respacer               # .docx only
pip install "respacer[pdf,llm]"    # plus the optional LLM pass
```

From source:

```bash
git clone https://github.com/abhi1628/respacer.git
cd respacer
pip install -e ".[dev]"
```

Python 3.9 or newer.

## Usage

### Command line

```bash
# Fix a broken docx (formatting kept)
respacer fix input.docx -o output.docx

# Fix directly from a PDF
respacer fix input.pdf -o output.docx

# Fix every .docx and .pdf in a folder
respacer fix scans/ -o fixed/

# See what would change without writing anything
respacer fix input.docx --dry-run -v

# Never split these words (names, product terms)
respacer fix input.docx -o output.docx --keep Baderia,Abhishek --keep-file names.txt

# Only touch tokens 15+ characters long (default is 12)
respacer fix input.docx -o output.docx --min-length 15

# Quick check on a piece of text (or pipe text on stdin)
respacer text "TheUniversityofCambridge published ThePDFsweregenerated"
```

Example run on `tests/data/sample.pdf`:

```
$ respacer fix tests/data/sample.pdf -o sample_fixed.docx -v
fixed 4 item(s).
  "Introductiontothetopic" -> "Introduction to the topic"  (confidence 0.85)
  "Thisisthefirstparagraphofthedocument" -> "This is the first paragraph of the document"  (confidence 0.85)
  "Ashortthirdparagraph" -> "A short third paragraph"  (confidence 0.85)
  "machinelearningmodels" -> "machine learning models"  (confidence 1.0)
Saved: sample_fixed.docx
```

The URL `https://www.examplesitename.com/gettingstarted` in the same file is left alone.

### Python API

```python
from respacer import respace_text

print(respace_text("ThisisaparagraphaboutAI and machine learning."))
# This is a paragraph about AI and machine learning.
```

```python
from respacer import fix_docx, fix_pdf

report = fix_docx("input.docx", "output.docx", keep_words={"baderia"})
for change in report:
    print(change["original"], "->", change["fixed"], change["confidence"])

fix_pdf("input.pdf", "output.docx")
report = fix_docx("input.docx", None)   # dry run: report only
```

### Optional: LLM pass

```bash
export GROQ_API_KEY=...
respacer fix input.docx -o output.docx --llm
respacer fix input.docx -o output.docx --llm --model <groq-model-name>
```

```python
from respacer.llm_enhancer import respace_text_with_llm

fixed = respace_text_with_llm(text, api_key="your-groq-api-key")
```

Only paragraphs still broken after stage 1 are sent, so API use grows with how messy the
document is, not with its length. The default model is `llama-3.1-8b-instant`. Groq retires
models from time to time; if it has been removed, pass `--model` or set `RESPACER_LLM_MODEL`.

## Accuracy

`benchmarks/bench.py` measures accuracy on prose from the Python language reference that ships
with CPython, so it runs offline with no data download. It glues 4 to 8 consecutive words
together, the way a converter does, and checks whether respacer restores the exact original.
It also runs respacer over the untouched sentences to count false fixes.

| Test (Python 3.13, 545 sentences)       | Exact restore | Clean text wrongly changed |
| --------------------------------------- | ------------- | -------------------------- |
| glued lowercase words                   | 88.5%         | 0.4% (2 of 545)            |
| glued Title Case words (`--title`)      | 95.0%         | 0.4% (2 of 545)            |

Most misses are real ambiguities in English (`maybe` vs `may be`, `overall` vs `over all`)
and technical words missing from the dictionary (`lexicographically`). The two false fixes are
CamelCase class names (`RuntimeError`, `UnboundLocalError`). On the same test, v0.1.1 restored
88.5% (lowercase) and 88.5% (Title Case), and wrongly changed 6 clean sentences.

```bash
python benchmarks/bench.py           # lowercase
python benchmarks/bench.py --title   # Title Case headings
```

## What it will not touch

- URLs, email addresses and bare domains
- `snake_case`, `kebab-case`, `lowerCamelCase` identifiers, paths, and anything with digits
- Words shorter than `--min-length` (default 12 characters)
- Words outside plain ASCII letters (`naïve`, other alphabets)
- Words you list with `--keep` / `keep_words`
- Any split that fails the confidence gate

## Known limitations

- **CamelCase ambiguity**: `CamelCaseVariable` (a code identifier) and `BaderiaGlobalInstitute`
  (a heading that lost its spaces) look the same. respacer splits both. If your document mixes
  prose and code, check the `--verbose` report, use `--keep`, or use the LLM pass.
- Short glued words such as `ofthe` (below `--min-length`) are left alone on purpose.
- A glued run that contains a word missing from the dictionary (jargon, names), such as
  `thecoroutineisdone`, is usually left unsplit rather than guessed. The LLM pass handles these.
- English only.
- PDF input rebuilds the document from scratch. It keeps paragraphs and headings, not fonts or tables.
- For PDFs with very tight letter spacing, try `--x-tolerance 1.5`: pdfplumber then finds more
  word gaps from character positions before the dictionary pass runs.

## Running tests

```bash
pip install -e ".[dev]"
pytest
ruff check respacer tests benchmarks
```

## Project structure

```
respacer/
├── respacer/
│   ├── __init__.py         # public API: respace_text, fix_docx, fix_pdf
│   ├── detector.py         # decides which tokens are safe to touch
│   ├── segmenter.py        # case-aware dictionary segmentation + confidence gate
│   ├── docx_handler.py     # in-place fixing for .docx (all text locations)
│   ├── pdf_handler.py      # extraction + rebuild for .pdf
│   ├── llm_enhancer.py     # optional Groq second pass, validated
│   └── cli.py              # command-line interface
├── tests/                  # pytest suite + tests/data/sample.pdf
├── benchmarks/bench.py     # offline accuracy benchmark
├── .github/workflows/      # tests on push/PR, publish to PyPI on release
├── CHANGELOG.md
├── pyproject.toml
└── LICENSE
```

## Roadmap

- [x] Batch mode (fix a whole folder)
- [ ] Keep font/style info when reading PDFs directly (character-level bounding boxes)
- [ ] `.pptx` support (the same problem shows up in slide decks)
- [ ] A user dictionary for domain words, so jargon is split correctly as well as kept whole
- [ ] Multi-language dictionaries (currently English only)

## Contributing

Issues and pull requests are welcome. If respacer makes a wrong call on your document, please
open an issue with the (anonymised) before and after text. Real failure cases are the best way
to improve the confidence rules.

## License

MIT, see [LICENSE](LICENSE).

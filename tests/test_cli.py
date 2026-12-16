import pytest
from docx import Document

from respacer import __version__
from respacer.cli import main


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert __version__ in capsys.readouterr().out


def test_text_command(capsys):
    main(["text", "ThisisaparagraphaboutAI"])
    assert capsys.readouterr().out == "This is a paragraph about AI\n"


def test_fix_docx(plain_docx, tmp_path, capsys):
    out = tmp_path / "out.docx"
    main(["fix", str(plain_docx), "-o", str(out), "-v"])
    assert Document(out).paragraphs[0].text == "This is a paragraph about machine learning"
    assert "fixed 1 item" in capsys.readouterr().out


def test_fix_folder(plain_docx, sample_docx, tmp_path):
    out_dir = tmp_path / "fixed"
    main(["fix", str(tmp_path), "-o", str(out_dir)])
    assert sorted(p.name for p in out_dir.iterdir()) == ["in.docx", "plain.docx"]


def test_dry_run(plain_docx, tmp_path, capsys):
    main(["fix", str(plain_docx), "--dry-run"])
    assert "fixed 1 item" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["plain.docx"]


@pytest.mark.parametrize(
    "argv, message",
    [
        (["fix", "missing.docx", "-o", "x.docx"], "Input not found"),
        (["fix", "{src}"], "-o"),
        (["fix", "{src}", "-o", "{src}"], "overwrite"),
        (["fix", "{src}", "-o", "out.pdf"], "must end in .docx"),
        (["fix", "{src}", "-o", "x.docx", "--llm"], "Groq API key"),
    ],
)
def test_errors(plain_docx, monkeypatch, argv, message):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    argv = [a.replace("{src}", str(plain_docx)) for a in argv]
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert message in str(exc.value)


def test_unsupported_type(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("hi")
    with pytest.raises(SystemExit) as exc:
        main(["fix", str(f), "-o", str(tmp_path / "o.docx")])
    assert "Unsupported" in str(exc.value)

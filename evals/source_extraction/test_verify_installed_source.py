"""The evaluation must detect stale or incomplete installed modules."""

from verify_installed_source import mismatched_python_sources


def test_compares_installed_contents_and_missing_modules(tmp_path):
    source = tmp_path / "source"
    installed = tmp_path / "installed"
    (source / "sub").mkdir(parents=True)
    (installed / "sub").mkdir(parents=True)
    (source / "__init__.py").write_text("version = 2\n")
    (installed / "__init__.py").write_text("version = 1\n")
    (source / "sub" / "added.py").write_text("value = 1\n")
    assert mismatched_python_sources(source, installed) == ["__init__.py", "sub/added.py"]
    (installed / "__init__.py").write_text("version = 2\n")
    (installed / "sub" / "added.py").write_text("value = 1\n")
    assert mismatched_python_sources(source, installed) == []

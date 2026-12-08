import os

from taggpx import system


def test_find_exiftool_env(monkeypatch, tmp_path):
    exe = tmp_path / "exiftool.exe"
    exe.write_text("")
    monkeypatch.setenv("TAGGPX_EXIFTOOL", str(exe))
    assert system.find_exiftool() == str(exe)
    monkeypatch.setenv("TAGGPX_EXIFTOOL", str(tmp_path / "absent"))
    assert system.find_exiftool() is None


def test_popen_kwargs_and_dirs():
    kw = system.popen_kwargs()
    if system.IS_WINDOWS:
        assert "creationflags" in kw
    else:
        assert kw == {"start_new_session": True}
    assert system.cache_dir().name in ("taggpx", "cache")
    assert all(os.path.isabs(r) for r in system.roots())

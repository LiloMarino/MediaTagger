from pathlib import Path

from mediatagger.evaluation.inbox import count_inbox_photos


def test_the_inbox_count_takes_the_subfolders_and_leaves_the_videos_out(tmp_path: Path) -> None:
    (tmp_path / "viagem" / "dia1").mkdir(parents=True)
    for name in ("a.jpg", "b.JPEG", "viagem/c.heic", "viagem/dia1/d.png", "viagem/e.webp"):
        (tmp_path / name).write_bytes(b"x")
    for name in ("filme.mp4", "viagem/clipe.mov", "notas.txt", "foto.jpg.xmp"):
        (tmp_path / name).write_bytes(b"x")

    assert count_inbox_photos(str(tmp_path)) == 5


def test_an_unset_or_missing_inbox_has_no_count(tmp_path: Path) -> None:
    assert count_inbox_photos("") is None
    assert count_inbox_photos(str(tmp_path / "nao_existe")) is None


def test_the_inbox_count_skips_hidden_folders_and_the_syncthing_leftovers(tmp_path: Path) -> None:
    for name in ("a.jpg", "viagem/b.jpg", ".stfolder/c.jpg", ".stversions/d.jpg", ".oculta.jpg"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "~syncthing~e.jpg.tmp").write_bytes(b"x")

    assert count_inbox_photos(str(tmp_path)) == 2

import tempfile
import unittest
from pathlib import Path

from build import ASSETS, build


class BuildTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name)
        self.output = self.source / "dist"
        for name in ASSETS:
            if name != "lab.js":
                (self.source / name).parent.mkdir(exist_ok=True)
                (self.source / name).write_bytes(name.encode())

    def test_only_public_files_and_no_reuse(self) -> None:
        (self.source / "lab.js").write_bytes(b"script")
        (self.source / ".env").write_bytes(b"private")
        build(self.source, self.output)
        self.assertEqual({p.relative_to(self.output).as_posix() for p in self.output.rglob("*") if p.is_file()}, {*ASSETS, "index.html"})
        self.assertEqual((self.output / "index.html").read_bytes(), b"simulator.html")
        with self.assertRaises(FileExistsError):
            build(self.source, self.output)

    def test_missing_or_empty_input_fails_before_publish(self) -> None:
        for value in (None, b""):
            with self.subTest(value=value):
                if value is not None:
                    (self.source / "lab.js").write_bytes(value)
                with self.assertRaisesRegex(ValueError, "lab.js"):
                    build(self.source, self.output)
                self.assertFalse(self.output.exists())

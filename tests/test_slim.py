"""The repository ignores its own worktrees. Run: python3 -m unittest tests.test_slim -v"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class WorktreeIgnoreTest(unittest.TestCase):
    def test_the_repository_ignores_qoder_worktrees(self):
        self.assertIn('/.qoder/worktrees/', (ROOT / '.gitignore').read_text().splitlines())


if __name__ == '__main__':
    unittest.main()

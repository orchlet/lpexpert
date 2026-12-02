import json
import tempfile
import unittest
from pathlib import Path

from lpexpert.git import git
from lpexpert.kernel import KernelSettings, KernelTrees
from lpexpert.store import Release, Store
from repos import ELSEWHERE, ack_like, commit, release_lists, run


class KernelCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "upstream"
        self.hashes = ack_like(self.source)
        self.store = Store(self.root / "lpexpert.db")
        settings = KernelSettings(
            url=str(self.source),
            releases=release_lists(self.root / "lists", self.source, "b1", "b2"),
            branches=("b1", "b2"),
        )
        self.trees = KernelTrees(self.root / "ack", settings, self.store)

    def tip(self, branch: str) -> str:
        return run(self.source, "rev-parse", branch).strip()


class KernelTreesTests(KernelCase):
    def test_update_clones_the_configured_branches_and_checks_out_worktrees(self):
        self.trees.update()
        clone = self.trees.repository
        self.assertEqual(
            git("branch", "--format=%(refname:short)", repo=clone).split(), ["b1", "b2"]
        )
        self.assertEqual(git("tag", repo=clone).split(), ["b1_r1", "b1_r2", "b2_r1", "b2_r2"])
        for branch in ("b1", "b2"):
            head = git("rev-parse", "HEAD", repo=self.trees.worktree(branch)).strip()
            self.assertEqual(head, self.tip(branch))
        self.assertEqual(self.trees.version("b1"), "6.1.5")
        self.assertEqual(self.trees.version("b2"), "6.2")

    def test_update_keeps_the_published_releases_of_each_branch_oldest_first(self):
        self.trees.update()
        fix, backport = self.hashes["fix"], self.hashes["backport"]
        citer = run(self.source, "rev-parse", "b2~1").strip()
        self.assertEqual(
            self.store.releases("b1"),
            [
                Release("b1_r1", "2026-11-01", self.hashes["root"], 16001),
                Release("b1_r2", "2026-11-02", fix, 16002),
            ],
        )
        self.assertEqual(
            self.store.releases("b2"),
            [
                Release("b2_r1", "2026-11-01", citer, 16001),
                Release("b2_r2", "2026-11-02", backport, 16002),
            ],
        )
        self.assertEqual(self.store.releases("elsewhere"), [])

    def test_update_refuses_a_release_that_is_not_in_the_clone_where_the_list_has_it(self):
        path = self.root / "lists" / "gki-b1-release-builds.json"
        listed = json.loads(path.read_text())
        listed["branches"][0]["releases"][1]["sha1"] = "0" * 40
        path.write_text(json.dumps(listed))
        with self.assertRaisesRegex(RuntimeError, "b1_r2 at 0{40}.*at " + self.hashes["fix"]):
            self.trees.update()

    def test_update_advances_the_worktrees_and_undoes_what_was_done_in_them(self):
        self.trees.update()
        worktree = self.trees.worktree("b1")
        (worktree / "a.c").write_text("edited\n")
        (worktree / "notes.txt").write_text("left behind\n")
        (worktree / "a.o").write_text("build output\n")
        later = commit(self.source, "net: fix yet another bug\n")
        self.trees.update()
        self.assertEqual(git("rev-parse", "HEAD", repo=worktree).strip(), later)
        self.assertEqual(git("status", "--porcelain", repo=worktree), "")
        self.assertFalse((worktree / "a.o").exists())

    def test_a_branch_added_to_the_settings_gets_a_worktree(self):
        run(self.source, "branch", "b3", "b1_r1")
        release_lists(self.root / "lists", self.source, "b3")
        self.trees.update()
        self.trees.settings = self.trees.settings.model_copy(update={"branches": ("b1", "b3")})
        self.trees.update()
        head = git("rev-parse", "HEAD", repo=self.trees.worktree("b3")).strip()
        self.assertEqual(head, self.tip("b3"))


class BranchTests(KernelCase):
    def setUp(self):
        super().setUp()
        self.trees.update()

    def test_a_commit_of_the_branch_carries_itself_however_it_is_spelled(self):
        fix = self.hashes["fix"]
        spellings = [fix, fix[:12], fix[:11]]
        self.assertEqual(self.trees.branch("b1").carriers(spellings), {s: fix for s in spellings})

    def test_a_backport_carries_the_upstream_commit(self):
        branch = self.trees.branch("b2")
        for spelling in (self.hashes["fix"], self.hashes["fix"][:12]):
            self.assertEqual(branch.carriers([spelling]), {spelling: self.hashes["backport"]})

    def test_a_citation_does_not_carry_the_commit_it_names(self):
        branch = self.trees.branch("b2")
        followup = self.hashes["followup"]
        citer = git("rev-parse", "b2~1", repo=self.source).strip()
        self.assertEqual(branch.carriers([followup]), {})
        cited = branch.citations([followup, followup[:11]])
        self.assertEqual(set(cited.values()), {citer})

    def test_commits_the_branch_lacks_are_left_out(self):
        branch = self.trees.branch("b1")
        self.assertEqual(branch.carriers(["0" * 40, "0" * 12]), {})
        self.assertEqual(branch.carriers([self.hashes["backport"]]), {})

    def test_a_commit_shared_by_branches_is_indexed_once(self):
        rows = self.store.backports()
        self.assertEqual(rows.count((ELSEWHERE, self.hashes["root"], False)), 1)
        self.assertIn((self.hashes["fix"], self.hashes["backport"], True), rows)

    def test_numbers_that_are_not_commits_are_not_indexed(self):
        self.assertNotIn("123456789012345", [upstream for upstream, _, _ in self.store.backports()])

    def test_commits_the_branch_gains_are_indexed_on_the_next_update(self):
        named = "b" * 40
        commit(self.source, f"net: fix a bug\n\n(cherry picked from commit {named})\n")
        self.trees.update()
        self.assertEqual(self.trees.branch("b1").carriers([named]), {named: self.tip("b1")})

    def test_a_rewritten_branch_is_read_again_and_forgotten_commits_stop_counting(self):
        fix = self.hashes["fix"]
        self.assertEqual(self.trees.branch("b1").carriers([fix]), {fix: fix})
        run(self.source, "reset", "--hard", "-q", "HEAD~2")
        named = "c" * 40
        commit(self.source, f"net: fix a different bug\n\ncommit {named} upstream.\n")
        self.trees.update()
        branch = self.trees.branch("b1")
        self.assertEqual(branch.carriers([fix]), {})
        self.assertEqual(branch.carriers([named]), {named: self.tip("b1")})

    def test_blobs_and_configuration_come_from_the_tip(self):
        b1, b2 = self.trees.branch("b1"), self.trees.branch("b2")
        shared = {".gitignore", "a.c", "arch/arm64/configs/gki_defconfig"}
        self.assertEqual(b1.blobs.keys(), shared | {"Makefile"})
        self.assertEqual(b2.blobs.keys(), shared | {"Makefile", "b2-only.c"})
        self.assertEqual(b1.blobs["a.c"], b2.blobs["a.c"])
        self.assertNotEqual(b1.blobs["Makefile"], b2.blobs["Makefile"])
        self.assertEqual(self.trees.config("b1"), {"CONFIG_A": "y", "CONFIG_D": "y"})
        self.assertEqual(self.trees.config("b2"), {"CONFIG_A": "y"})


if __name__ == "__main__":
    unittest.main()

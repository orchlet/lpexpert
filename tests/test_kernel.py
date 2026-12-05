import json
import tempfile
import unittest
from pathlib import Path

from lpexpert.git import git
from lpexpert.kernel import (
    INDEXED,
    KernelSettings,
    KernelTrees,
    Landing,
    Scene,
)
from lpexpert.store import Release, Store
from repos import ELSEWHERE, ack_like, announcing, commit, release_lists, run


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
        self.base, self.fix, self.followup, self.backport = (
            self.hashes[name] for name in ("root", "fix", "followup", "backport")
        )
        self.citer = run(self.source, "rev-parse", "b2~1").strip()
        self.store.save_announcements(
            [announcing(self.base, self.fix, self.followup, self.backport)]
        )

    def blob(self, revision: str, path: str) -> str:
        return run(self.source, "rev-parse", f"{revision}:{path}").strip()

    def test_a_commit_lands_in_the_first_release_that_has_it_however_it_is_spelled(self):
        branch = self.trees.branch("b1")
        for spelling in (self.fix, self.fix[:12], self.fix[:11]):
            self.assertEqual(branch.landing([spelling]), {spelling: Landing(1, self.fix, 2, None)})
        self.assertEqual(branch.landing([self.base]), {self.base: Landing(0, self.base, 2, None)})

    def test_a_backport_lands_the_upstream_commit(self):
        branch = self.trees.branch("b2")
        for spelling in (self.fix, self.fix[:12]):
            self.assertEqual(
                branch.landing([spelling]), {spelling: Landing(1, self.backport, 2, None)}
            )

    def test_a_citation_does_not_land_the_commit_it_names(self):
        branch = self.trees.branch("b2")
        for spelling in (self.followup, self.followup[:11]):
            self.assertEqual(
                branch.landing([spelling]), {spelling: Landing(2, None, 0, self.citer)}
            )

    def test_what_no_release_of_the_branch_has_is_nowhere(self):
        branch = self.trees.branch("b1")
        spellings = ["0" * 40, "0" * 12, self.backport, self.followup]
        nowhere = Landing(2, None, 2, None)
        self.assertEqual(branch.landing(spellings), dict.fromkeys(spellings, nowhere))

    def test_a_scene_shows_the_files_and_commits_a_release_has(self):
        b1, b2 = self.trees.branch("b1"), self.trees.branch("b2")
        broken = self.blob("b1_r1", "a.c")
        self.assertEqual(b1.scene(0, ["a.c"], [self.fix]), Scene((broken,), (False,), (False,)))
        self.assertEqual(
            b1.scene(1, ["a.c", "gone.c"], [self.fix]),
            Scene((self.blob("b1_r2", "a.c"), None), (True,), (False,)),
        )
        self.assertEqual(
            b2.scene(0, ["a.c", "b2-only.c"], [self.fix, self.followup]),
            Scene((broken, self.blob("b2_r1", "b2-only.c")), (False, False), (False, True)),
        )

    def test_scenes_are_the_same_where_the_code_and_the_listed_commits_are(self):
        b1 = self.trees.branch("b1")
        same = b1.scene(0, ["Makefile"], [self.followup])
        self.assertTrue(same.same(b1.scene(1, ["Makefile"], [self.followup])))
        self.assertFalse(same.same(b1.scene(1, ["a.c"], [self.followup])))
        self.assertFalse(same.same(b1.scene(1, ["Makefile"], [self.fix])))

    def test_the_version_and_the_configuration_follow_the_revision(self):
        b1, b2 = self.trees.branch("b1"), self.trees.branch("b2")
        self.assertEqual((b1.version(0), b2.version(1)), ("6.1.5", "6.2"))
        self.assertEqual(b1.config(0), {"CONFIG_A": "y", "CONFIG_D": "y"})
        self.assertEqual(b2.config(1), {"CONFIG_A": "y"})
        self.assertIn("CONFIG_A=y\n", b2.config_text(1))

    def test_the_worktree_is_put_at_a_release_and_loses_what_was_done_in_it(self):
        branch = self.trees.branch("b1")
        worktree = branch.worktree
        (worktree / "a.c").write_text("edited\n")
        (worktree / "notes.txt").write_text("left behind\n")
        branch.checkout(0)
        self.assertEqual(git("rev-parse", "HEAD", repo=worktree).strip(), self.base)
        self.assertEqual(git("status", "--porcelain", repo=worktree), "")
        self.assertFalse((worktree / "notes.txt").exists())

    def test_a_branch_without_a_release_is_judged_at_its_tip(self):
        settings = self.trees.settings.model_copy(update={"branches": ("elsewhere",)})
        release_lists(self.root / "lists", self.source, "elsewhere")
        trees = KernelTrees(self.trees.repository.parent, settings, self.store)
        trees.update()
        branch = trees.branch("elsewhere")
        tip = run(self.source, "rev-parse", "elsewhere").strip()
        self.assertEqual(branch.releases, [])
        self.assertEqual(branch.revisions, [Release("elsewhere", "", tip, 0)])
        self.assertEqual(branch.landing([self.base]), {self.base: Landing(0, self.base, 1, None)})

    def test_a_commit_shared_by_branches_is_indexed_once(self):
        rows = self.store.backports()
        self.assertEqual(rows.count((ELSEWHERE, self.base, False)), 1)
        self.assertIn((self.fix, self.backport, True), rows)

    def test_numbers_that_are_not_commits_are_not_indexed(self):
        self.assertNotIn("123456789012345", [upstream for upstream, _, _ in self.store.backports()])

    def test_a_store_indexed_before_the_index_changed_reads_every_branch_again(self):
        # What an earlier lpexpert left: the tip under the name the key had, and nothing else.
        store = Store(self.root / "earlier.db")
        store.sync_set("backports:b1", self.tip("b1"))
        trees = KernelTrees(self.trees.repository.parent, self.trees.settings, store)
        trees.update()
        self.assertEqual(store.sync_get(INDEXED.format("b1")), self.tip("b1"))
        self.assertIn((self.followup[:12], self.citer, False), store.backports())

    def test_an_abbreviation_made_of_digits_is_indexed_when_the_clone_has_the_commit(self):
        # The follow-up is abbreviated to digits alone (`ack_like`), and the citer names it so.
        self.assertTrue(self.followup[:12].isdigit())
        self.assertEqual(self.store.backports().count((self.followup[:12], self.citer, False)), 1)

    def test_commits_the_branch_gains_are_indexed_on_the_next_update(self):
        named = "b" * 40
        gained = commit(self.source, f"net: fix a bug\n\n(cherry picked from commit {named})\n")
        self.assertEqual(
            self.trees.branch("b1").landing([named]), {named: Landing(2, None, 2, None)}
        )
        run(self.source, "tag", "b1_r3")
        release_lists(self.root / "lists", self.source, "b1", "b2")
        self.trees.update()
        self.assertEqual(
            self.trees.branch("b1").landing([named]), {named: Landing(2, gained, 3, None)}
        )

    def test_a_rewritten_branch_is_read_again_and_forgotten_commits_stop_counting(self):
        run(self.source, "reset", "--hard", "-q", "HEAD~2")
        named = "c" * 40
        gained = commit(self.source, f"net: fix a different bug\n\ncommit {named} upstream.\n")
        run(self.source, "tag", "-f", "b1_r2")
        release_lists(self.root / "lists", self.source, "b1", "b2")
        self.trees.update()
        branch = self.trees.branch("b1")
        self.assertEqual(branch.landing([named]), {named: Landing(1, gained, 2, None)})
        self.assertEqual(branch.landing([self.fix]), {self.fix: Landing(2, None, 2, None)})


if __name__ == "__main__":
    unittest.main()

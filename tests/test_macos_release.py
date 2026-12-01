import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
from version_checker import newest_snapshot


class SnapshotOrderingTests(unittest.TestCase):
    def test_build_sequence_not_publication_order(self):
        def release(sequence, sha):
            return {"tag_name": "macos-build-" + sha * 40,
                    "prerelease": True, "draft": False,
                    "body": f"Build sequence: {sequence}",
                    "assets": [{"name": "eBL_Photo_Stitcher_macOS_arm64.zip",
                                "state": "uploaded", "size": 1}]}
        older, newer = release(4, "a"), release(5, "b")
        self.assertEqual(newest_snapshot([newer, older], "arm64"),
                         (5, newer["tag_name"]))
        newer["draft"] = True
        self.assertEqual(newest_snapshot([newer, older], "arm64")[0], 4)
        self.assertIsNone(newest_snapshot([older], "x86_64"))


@unittest.skipUnless(shutil.which("jq") and shutil.which("bash"), "requires jq and bash")
class ReleaseRecoveryTests(unittest.TestCase):
    def test_release_paths(self):
        for scenario in ("new", "draft", "published", "incomplete", "wrong_commit", "upload_failure"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                work = Path(directory)
                sha = "a" * 40
                names = [f"dependencies-{arch}.txt" for arch in ("arm64", "x86_64")]
                names += [f"eBL_Photo_Stitcher_macOS_{arch}.zip{suffix}"
                          for arch in ("arm64", "x86_64") for suffix in ("", ".sha256")]
                (work / "packages").mkdir()
                for name in names:
                    (work / "packages" / name).write_text("test")
                state = {"isDraft": scenario == "draft", "isPrerelease": True,
                         "targetCommitish": "b" * 40 if scenario == "wrong_commit" else sha,
                         "assets": [{"name": n, "state": "uploaded", "size": 1} for n in names]}
                if scenario == "incomplete":
                    state["assets"].pop()
                if scenario not in ("new", "upload_failure"):
                    (work / "state.json").write_text(json.dumps(state))
                mock = work / "gh"
                mock.write_text("#!" + sys.executable + "\n" + '''
import json, os, sys
from pathlib import Path
p = Path("state.json")
args = sys.argv[1:]
with open("calls", "a") as log:
    log.write(" ".join(args[:2]) + "\\n")
if args[:2] == ["release", "view"]:
    if not p.exists():
        sys.exit(1)
    print(p.read_text())
elif args[:2] == ["release", "create"]:
    p.write_text(json.dumps({"isDraft": True, "isPrerelease": True,
                             "targetCommitish": os.environ["GITHUB_SHA"], "assets": []}))
elif args[:2] == ["release", "upload"]:
    if os.environ["SCENARIO"] == "upload_failure":
        sys.exit(1)
    state = json.loads(p.read_text())
    state["assets"] = [{"name": f.name, "state": "uploaded", "size": 1}
                       for f in Path("packages").iterdir()]
    p.write_text(json.dumps(state))
elif args[:2] == ["release", "edit"]:
    state = json.loads(p.read_text())
    state["isDraft"] = False
    p.write_text(json.dumps(state))
elif args[0] == "api":
    print(os.environ["GITHUB_SHA"])
else:
    sys.exit(2)
''')
                mock.chmod(0o755)
                env = dict(os.environ, PATH=str(work) + os.pathsep + os.environ["PATH"],
                           GITHUB_SHA=sha, GITHUB_RUN_NUMBER="5", GITHUB_RUN_ID="10",
                           GITHUB_SERVER_URL="https://github.com", GITHUB_REPOSITORY="test/repo",
                           GH_REPO="test/repo", SCENARIO=scenario)
                result = subprocess.run(["bash", str(ROOT / "scripts/publish-macos-snapshot.sh")],
                                        cwd=work, env=env, capture_output=True, text=True)
                success = scenario in ("new", "draft", "published")
                self.assertEqual(result.returncode == 0, success, result.stderr)
                calls = (work / "calls").read_text()
                if scenario in ("published", "incomplete", "wrong_commit"):
                    self.assertNotIn("release upload", calls)
                if scenario == "upload_failure":
                    self.assertTrue(json.loads((work / "state.json").read_text())["isDraft"])


if __name__ == "__main__":
    unittest.main()

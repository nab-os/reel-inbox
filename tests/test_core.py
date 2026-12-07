"""Run: python3 -m unittest discover -s tests  (no network, no GPU)."""

import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from reel_inbox import fetch, server, worker  # noqa: E402
from reel_inbox.store import Store  # noqa: E402


class Links(unittest.TestCase):
    def test_canonical_instagram_forms_match(self):
        want = "https://www.instagram.com/p/ABC123/"
        for u in ["https://www.instagram.com/reel/ABC123/?igsh=xyz",
                  "https://instagram.com/p/ABC123", "https://www.instagram.com/reels/ABC123/"]:
            self.assertEqual(fetch.canonical(u), want)

    def test_canonical_youtube_keeps_video_id(self):
        self.assertEqual(fetch.canonical("https://www.youtube.com/watch?v=jNQXAC9IVRw&si=a&t=3"),
                         "https://www.youtube.com/watch?v=jNQXAC9IVRw")

    def test_extract_url_from_shared_text(self):
        self.assertEqual(fetch.extract_url("Look https://www.instagram.com/reel/X/?igsh=a, nice."),
                         "https://www.instagram.com/reel/X/?igsh=a")
        self.assertIsNone(fetch.extract_url("no link here"))


class Folders(unittest.TestCase):
    def test_clean_folder(self):
        cases = {"../Fun/": "Fun", "  Tech ": "Tech", ".hidden": "hidden",
                 "a/b": "a-b", "": "Inbox", "---": "Inbox"}
        for raw, want in cases.items():
            self.assertEqual(server.clean_folder(raw, "Inbox"), want, raw)


class Note(unittest.TestCase):
    def test_image_post_has_no_transcript_section(self):
        post = fetch.Post(id="X", date="2026-01-01", author="me", caption="Hello\nworld",
                          tags=["a"], url="u", site="instagram",
                          files=[pathlib.Path("01.jpg"), pathlib.Path("02.jpg")], multi=True)
        text = worker.note(post, "Tech", [])
        self.assertIn("# Hello", text)
        self.assertNotIn("Transcript", text)


class Queue(unittest.TestCase):
    def test_concurrent_add_and_claim(self):
        """HTTP threads and the worker share one connection; each job must be
        claimed exactly once and reads must never return another job's row."""
        st = Store(pathlib.Path(tempfile.mkdtemp()) / "jobs.db")
        n, claimed, errors = 400, [], []

        def adder(k):
            for i in range(n // 8):
                job, _ = st.add(f"https://x/{k}/{i}", "F")
                if st.get(job.id).url != f"https://x/{k}/{i}":
                    errors.append("wrong row")

        def work():
            while len(claimed) < n:
                job = st.claim()
                if job:
                    claimed.append(job.id)
                    st.finish(job.id, "ok")

        threads = [threading.Thread(target=adder, args=(k,)) for k in range(8)]
        threads.append(threading.Thread(target=work))
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        self.assertEqual(errors, [])
        self.assertEqual(len(claimed), n)
        self.assertEqual(len(set(claimed)), n)

    def test_duplicate_share_returns_existing_job(self):
        st = Store(pathlib.Path(tempfile.mkdtemp()) / "jobs.db")
        a, created_a = st.add("https://x/1", "F")
        b, created_b = st.add("https://x/1", "F")
        self.assertTrue(created_a)
        self.assertFalse(created_b)
        self.assertEqual(a.id, b.id)


if __name__ == "__main__":
    unittest.main()

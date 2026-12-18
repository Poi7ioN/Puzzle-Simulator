"""Unit tests for the 33-engine registry, daily child-folder layout, Rolling Curves variants & Studio."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request

from dashboard.server import StudioHandler, StudioRuntime, build_state_payload, list_queue_dates
from engines.registry import ENGINE_CATALOG, engine_daily_dir, ensure_daily_engine_dirs
from orchestrator import daily_orchestrator

HAS_RENDER_DEPS = (
    importlib.util.find_spec("numpy") is not None
    and importlib.util.find_spec("PIL") is not None
)


class RegistryAndDailyLayoutTests(unittest.TestCase):
    def test_33_engines_and_daily_child_folders(self) -> None:
        self.assertEqual(len(ENGINE_CATALOG), 33)
        self.assertEqual([e.num for e in ENGINE_CATALOG], list(range(1, 34)))
        self.assertEqual(len({e.engine_id for e in ENGINE_CATALOG}), 33)

        with tempfile.TemporaryDirectory() as td:
            created = ensure_daily_engine_dirs("2026-12-19", daily_root=Path(td))
            self.assertEqual(len(created), 33)
            for eid, p in created.items():
                self.assertTrue(p.is_dir(), f"Missing folder for {eid}")

    @unittest.skipUnless(HAS_RENDER_DEPS, "Requires numpy + Pillow")
    def test_rolling_curves_multi_ratio_variants(self) -> None:
        from engines.rolling_curves import build_rolling_curve_puzzle

        seen_ratios: set[int] = set()
        for seed in (0, 1, 2):
            pz = build_rolling_curve_puzzle(seed=seed)
            seen_ratios.add(pz.ratio)
            self.assertNotEqual(pz.correct_key, pz.naive_trap_key)
        self.assertEqual(seen_ratios, {2, 3, 4})


class OrchestratorAndStudioTests(unittest.TestCase):
    def test_build_remake_skip_schedule_and_studio_state(self) -> None:
        calls: list[int] = []

        def fake_runner(out_dir: Path, *, seed: int = 0, file_prefix: str = "puzzle", **kwargs):
            calls.append(seed)
            out_dir.mkdir(parents=True, exist_ok=True)
            q_png = out_dir / f"{file_prefix}_question.png"
            r_mp4 = out_dir / f"{file_prefix}_reel.mp4"
            q_png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            r_mp4.write_bytes(b"fake_mp4_bytes")
            return {
                "engine_id": "01_rolling_curves_tusi_couple",
                "seed": seed,
                "topology_fingerprint": f"rc_seed_{seed}",
                "correct_key": "C",
                "naive_trap_key": "A",
                "question_png": str(q_png),
                "reel_mp4": str(r_mp4),
                "image_caption": "A wheel rolls inside a ring. Which path does the dot trace?",
                "reel_caption": "Watch the deterministic kinematic path unfold.",
                "meta": {"ratio": 2},
            }

        orig = daily_orchestrator._get_engine_runner
        daily_orchestrator._get_engine_runner = lambda _eid: fake_runner
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                d_root = root / "output" / "daily"
                q_dir = root / "state" / "queues"

                res = daily_orchestrator.build_daily_batch("2026-12-20", pair_count=2, base_seed=10, daily_root=d_root, queues_dir=q_dir)
                self.assertEqual(len(res["pairs"]), 2)
                self.assertTrue(engine_daily_dir("2026-12-20", "33_orbital_rendezvous_hohmann", daily_root=d_root).is_dir())
                self.assertIn("2026-12-20", list_queue_dates(q_dir))

                remade = daily_orchestrator.remake_pair("2026-12-20", "2026-12-20_pair_01", daily_root=d_root, queues_dir=q_dir)
                self.assertEqual(remade["seed"], 11)

                skipped = daily_orchestrator.skip_pair("2026-12-20", "2026-12-20_pair_02", queues_dir=q_dir)
                self.assertEqual(skipped["status"], "SKIPPED")

                sched = daily_orchestrator.schedule_daily_batch("2026-12-20", queues_dir=q_dir)
                self.assertFalse(sched["publish_enabled"])
                self.assertEqual(sched["scheduled"], ["2026-12-20_pair_01"])
                self.assertEqual(sched["skipped"], ["2026-12-20_pair_02"])

                ui = build_state_payload("2026-12-20", queues_dir=q_dir, daily_root=d_root)
                self.assertEqual(ui["total_catalog_count"], 33)
                self.assertEqual(ui["engine_folders_count"], 33)
                self.assertEqual(len(ui["pairs"]), 2)
                self.assertTrue(ui["pairs"][0]["question_url"].startswith("/media/2026-12-20/01_rolling_curves_tusi_couple/"))
        finally:
            daily_orchestrator._get_engine_runner = orig

    def test_studio_http_smoke(self) -> None:
        from http.server import ThreadingHTTPServer

        class Bound(StudioHandler):
            pass

        Bound.runtime = StudioRuntime()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Bound)
        Bound.server_instance = srv
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r1:
                self.assertEqual(r1.status, 200)
                self.assertIn(b"Puzzle Simulator Studio", r1.read())
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5) as r2:
                self.assertEqual(r2.status, 200)
                self.assertIn(b"total_catalog_count", r2.read())
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

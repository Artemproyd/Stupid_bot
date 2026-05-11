"""Минимальная проверка: Mini App отдаёт /health без поднятого сервера."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
deps = ROOT / ".deps"
if deps.is_dir():
    sys.path.insert(0, str(deps))

from webapp.app_simple import app  # noqa: E402


class HealthTest(unittest.TestCase):
    def test_health_ok(self) -> None:
        with app.test_client() as client:
            response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True).strip(), "ok")


if __name__ == "__main__":
    unittest.main()

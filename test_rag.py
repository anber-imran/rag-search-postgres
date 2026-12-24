import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from io import BytesIO

import rag


class UnitTests(unittest.TestCase):
    def test_overlap_and_coverage(self):
        parts = list(rag.chunks(" ".join(map(str, range(271))).encode(), ".txt"))
        self.assertEqual([len(t.split()) for _, t in parts], [150, 150, 31])
        self.assertEqual(parts[0][1].split()[-30:], parts[1][1].split()[:30])
        self.assertTrue(parts[-1][1].endswith("270"))

    def test_invalid_text(self):
        for raw in [bytes([255]), bytes([0])]:
            with self.assertRaises(ValueError):
                list(rag.chunks(raw, ".md"))

    def test_empty_evidence(self):
        self.assertEqual(rag.answer("why", []), "No supporting passages found.")

    def test_extract(self):
        with patch.dict(os.environ, OLLAMA_MODEL=""):
            self.assertEqual(rag.answer("why", [{"text": "answer"}]), "answer [1]")

    def test_citation_guard(self):
        with patch.dict(os.environ, OLLAMA_MODEL="demo"):
            for text in ["wrong [2]", "missing", "valid [1]"]:
                raw = json.dumps({"response": text}).encode()
                with patch("rag.urlopen", return_value=BytesIO(raw)):
                    result = rag.answer("test", [{"text": "source"}])
                    self.assertEqual(result == text, text == "valid [1]")

    def test_bad_query(self):
        for question in ("", " ", "x" * 501):
            with self.assertRaises(ValueError):
                rag.search(None, question)


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "requires PostgreSQL + pgvector")
class IntegrationTests(unittest.TestCase):
    def test_sync(self):
        import psycopg
        from uuid import uuid4
        vector = [1.0] + [0.0] * 383
        other = [0.0, 1.0] + [0.0] * 382

        def embed(texts):
            return [vector if "quiz" in t else other for t in texts]

        with tempfile.TemporaryDirectory() as tmp, psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            # Keep all test DDL and writes inside a disposable schema.
            with db.transaction(force_rollback=True):
                name = "test_" + uuid4().hex
                db.execute("CREATE SCHEMA " + name)
                db.execute("SET LOCAL search_path TO " + name + ", public")
                root = Path(tmp)
                a, b = root / "a.txt", root / "b.md"
                a.write_text("quiz midnight")
                b.write_text("certificate")
                self.assertEqual(rag.sync(db, root, embed)["indexed"], 2)
                self.assertEqual(rag.sync(db, root, None)["unchanged"], 2)
                self.assertEqual(rag.search(db, "exam", vector=vector)[0]["source"], "a.txt")
                self.assertEqual(rag.search(db, "certificate", vector=other)[0]["lexical"], 1)
                a.write_text("quiz noon")
                b.write_text("")
                with self.assertRaises(ValueError):
                    rag.sync(db, root, embed)
                self.assertEqual(rag.search(db, "quiz", vector=vector)[0]["text"], "quiz midnight")
                b.unlink()
                self.assertEqual(rag.sync(db, root, embed)["removed"], 1)
                self.assertEqual(rag.search(db, "certificate", vector=other), [])
                self.assertEqual(rag.search(db, "midnight", vector=other), [])
                a.unlink()
                with self.assertRaises(ValueError):
                    rag.sync(db, root, embed)

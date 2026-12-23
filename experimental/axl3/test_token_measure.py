import tempfile
import unittest
from pathlib import Path

from token_measure import load_full_text_tokenizer


class TokenMeasureTests(unittest.TestCase):
    def test_full_text_with_saved_inference_settings(self):
        try:
            from tokenizers import Tokenizer, models, pre_tokenizers
        except ImportError:
            self.skipTest("optional tokenizers dependency unavailable")
        t = Tokenizer(models.WordLevel({"[UNK]": 0, "[PAD]": 1}, unk_token="[UNK]"))
        t.pre_tokenizer = pre_tokenizers.Whitespace()
        t.enable_truncation(max_length=4)
        t.enable_padding(length=4, pad_id=1, pad_token="[PAD]")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tokenizer.json"
            t.save(str(p))
            original = p.read_bytes()
            measured = load_full_text_tokenizer(p)
            for words in (1, 3, 4, 5, 100):
                text = " ".join(["word"] * words)
                self.assertEqual(len(t.encode(text).ids), 4)
                self.assertEqual(len(measured.encode(text, add_special_tokens=False).ids), words)
            self.assertEqual(p.read_bytes(), original)

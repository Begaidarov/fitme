import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "eval_prompt.py"
spec = importlib.util.spec_from_file_location("eval_prompt", SCRIPT)
eval_prompt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_prompt)


def test_size_match_ignores_notes_in_brackets():
    acceptable = ["ONE SIZE", "ЕДИНЫЙ", "ОДИН РАЗМЕР"]
    assert eval_prompt.size_matches("Один размер (единственный в карточке)", acceptable)
    assert eval_prompt.size_matches("one size", acceptable)
    assert eval_prompt.size_matches("M (46)", ["M"])
    assert eval_prompt.size_matches("  m ", ["M"])


def test_size_match_rejects_other_sizes():
    assert not eval_prompt.size_matches("L (48)", ["M"])
    assert not eval_prompt.size_matches("XM", ["M"])
    assert not eval_prompt.size_matches("ERROR", ["M"])

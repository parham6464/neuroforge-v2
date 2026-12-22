from pathlib import Path


def test_project_contract_exists() -> None:
    root = Path(__file__).resolve().parents[1]
    assert (root / ".neurocode").is_file()
    assert (root / ".neuroforge" / "state.json").is_file()

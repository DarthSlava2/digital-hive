import json

from app.seed_demo import main


def test_seed_dry_run_does_not_require_api(capsys):
    assert main(["--dry-run"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["apiaries"] == 3
    assert result["hives"] == 45
    assert result["rental_listings"] == 2
    assert result["mercury_documents"] == 1

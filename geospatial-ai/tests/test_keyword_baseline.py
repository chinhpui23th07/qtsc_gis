from evaluation.baselines.keyword import keyword_baseline


def test_keyword_precedence_and_raw_quotes():
    result = keyword_baseline("Choose sites for 2 charging stations in Zone B")
    assert result.task == "spatial_optimization"
    assert result.stated.action == "Choose"
    assert result.stated.quantity.value == 2
    assert result.stated.entity == "charging stations"


def test_keyword_baseline_abstains_without_task():
    result = keyword_baseline("There are 3 trees.")
    assert result.task is None
    assert result.clarifications[0].field == "task"

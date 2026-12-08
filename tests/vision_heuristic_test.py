from packages.plugins._vision import should_use_vision, calculate_image_coverage_ratio


def test_should_use_vision_ignores_low_image_coverage():
    assert should_use_vision(0.02, "short text") is False


def test_should_use_vision_triggers_on_sparse_text_with_images():
    assert should_use_vision(0.08, "figure 1 shows attack flow") is True


def test_should_use_vision_triggers_on_high_coverage_moderate_text():
    text = " ".join(["word"] * 500)
    assert should_use_vision(0.20, text) is True


def test_should_use_vision_skips_wall_of_text():
    text = " ".join(["word"] * 1200)
    assert should_use_vision(0.15, text) is False


def test_calculate_image_coverage_ratio_clamps_to_one():
    page_rect = (0.0, 0.0, 100.0, 100.0)
    rects = [(0.0, 0.0, 80.0, 80.0), (20.0, 20.0, 100.0, 100.0)]
    ratio = calculate_image_coverage_ratio(page_rect, rects)
    assert ratio == 1.0

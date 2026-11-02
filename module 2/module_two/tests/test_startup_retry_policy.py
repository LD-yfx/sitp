"""Infrastructure restart eligibility must never select better algorithm outcomes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'integration'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'ros2_ws/src/quality_localization_benchmark'))
from retry_startup_failures import eligible_startup_retry


def startup_failure():
    return dict(valid_evidence=False, leg_actions=[],
                exception='TimeoutError: startup_timeout_no_independent_navigation_chain')


def test_only_lifecycle_startup_before_navigation_activation_can_restart():
    assert eligible_startup_retry(startup_failure(), 'Configuring controller_server')
    assert eligible_startup_retry(startup_failure(), 'Configuring controller_server\nActivating amcl')
    assert eligible_startup_retry(startup_failure(), 'Configuring map_server\nresponse timeout')
    assert not eligible_startup_retry(startup_failure(), 'Configuring controller_server\nActivating bt_navigator')
    assert not eligible_startup_retry(startup_failure(), 'localization lost after initialization')


def test_started_navigation_is_not_retried_even_with_contradictory_timeout_text():
    result = startup_failure(); result['leg_actions'] = [dict(action_status=6, timeout=True)]
    assert not eligible_startup_retry(result, 'Configuring controller_server')


def test_valid_algorithm_failure_or_unknown_exception_is_not_a_startup_retry():
    result = startup_failure();result['valid_evidence'] = True
    assert not eligible_startup_retry(result, 'Configuring controller_server')
    result = startup_failure();result['exception'] = 'RuntimeError: controller_collision'
    assert not eligible_startup_retry(result, 'Configuring controller_server')

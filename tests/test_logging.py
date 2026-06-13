import pytest

from src.logging_config import add_context_vars, request_id_var, setup_logging, task_id_var


def test_setup_logging_configures_structlog():
    setup_logging()
    import structlog
    configured = structlog.get_config()
    assert configured is not None


def test_add_context_vars_includes_request_id():
    request_id_var.set("req-123")
    event_dict = {}
    result = add_context_vars(None, None, event_dict)
    assert result["request_id"] == "req-123"
    request_id_var.set(None)


def test_add_context_vars_includes_task_id():
    task_id_var.set("task-456")
    event_dict = {}
    result = add_context_vars(None, None, event_dict)
    assert result["task_id"] == "task-456"
    task_id_var.set(None)


def test_add_context_vars_includes_both():
    request_id_var.set("req-789")
    task_id_var.set("task-012")
    event_dict = {}
    result = add_context_vars(None, None, event_dict)
    assert result["request_id"] == "req-789"
    assert result["task_id"] == "task-012"
    request_id_var.set(None)
    task_id_var.set(None)


def test_add_context_vars_skips_none_values():
    request_id_var.set(None)
    task_id_var.set(None)
    event_dict = {"existing": "value"}
    result = add_context_vars(None, None, event_dict)
    assert "request_id" not in result
    assert "task_id" not in result
    assert result["existing"] == "value"


def test_add_context_vars_preserves_existing():
    request_id_var.set("req-abc")
    event_dict = {"existing": "value", "other": 123}
    result = add_context_vars(None, None, event_dict)
    assert result["existing"] == "value"
    assert result["other"] == 123
    assert result["request_id"] == "req-abc"
    request_id_var.set(None)

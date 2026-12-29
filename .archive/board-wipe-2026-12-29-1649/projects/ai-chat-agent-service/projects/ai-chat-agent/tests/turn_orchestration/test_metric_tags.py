import pytest

from app.turn_orchestration import check_tags


def test_check_tags_tenant_identity_label_raises_value_error():
    # Arrange
    tags = {"tenant_id": "tenant-42"}

    # Act / Assert
    with pytest.raises(ValueError):
        check_tags("turn_outcome", tags)

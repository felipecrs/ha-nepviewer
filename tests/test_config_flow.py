"""Test the NEPViewer config flow."""

from unittest.mock import ANY, AsyncMock, MagicMock, patch

from aionepviewer import AuthData, NepAuthError, NepConnectionError
import pytest
from pytest_homeassistant.common import MockConfigEntry, load_json_object_fixture

from custom_components.nepviewer.const import DOMAIN
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

USER_INPUT = {
    CONF_EMAIL: "test@example.com",
    CONF_PASSWORD: "test_password",
}

pytestmark = pytest.mark.usefixtures("mock_setup_entry")


@pytest.mark.usefixtures("mock_nepviewer")
async def test_form_creates_entry(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Test that a valid login creates a config entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == USER_INPUT[CONF_EMAIL]
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == "test_uid"
    assert len(mock_setup_entry.mock_calls) == 1


@pytest.mark.parametrize(
    ("side_effect", "expected_error"),
    [
        pytest.param(NepAuthError, "invalid_auth", id="invalid_auth"),
        pytest.param(NepConnectionError, "cannot_connect", id="cannot_connect"),
        pytest.param(Exception, "unknown", id="unknown"),
    ],
)
async def test_form_errors(
    hass: HomeAssistant,
    mock_nepviewer: MagicMock,
    side_effect: type[Exception],
    expected_error: str,
) -> None:
    """Test that errors are shown for auth, connection and unknown failures."""
    mock_nepviewer.authenticate.side_effect = side_effect

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected_error}

    # Recover from the error by fixing credentials
    mock_nepviewer.authenticate.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_nepviewer")
async def test_duplicate_entry_aborts(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test that duplicate entries are rejected."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


def mock_other_account(mock_nepviewer: MagicMock) -> None:
    """Make the mock client log in to another NEPViewer account."""
    auth = load_json_object_fixture("auth.json", DOMAIN)
    auth["userInfo"]["uid"] = "other_uid"
    mock_nepviewer.authenticate.return_value = AuthData(auth)


async def test_reauth(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
) -> None:
    """Test that reauthentication updates the password of the entry."""
    mock_config_entry.add_to_hass(hass)

    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"]["email"] == USER_INPUT[CONF_EMAIL]

    with patch(
        "custom_components.nepviewer.config_flow.NepViewer",
        return_value=mock_nepviewer,
    ) as mock_cls:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PASSWORD: "new_password"}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    mock_cls.assert_called_once_with(ANY, USER_INPUT[CONF_EMAIL], "new_password")
    assert mock_config_entry.data == {
        CONF_EMAIL: USER_INPUT[CONF_EMAIL],
        CONF_PASSWORD: "new_password",
    }


@pytest.mark.parametrize(
    ("side_effect", "expected_error"),
    [
        pytest.param(NepAuthError, "invalid_auth", id="invalid_auth"),
        pytest.param(NepConnectionError, "cannot_connect", id="cannot_connect"),
        pytest.param(Exception, "unknown", id="unknown"),
    ],
)
async def test_reauth_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    side_effect: type[Exception],
    expected_error: str,
) -> None:
    """Test that reauthentication shows errors and recovers from them."""
    mock_config_entry.add_to_hass(hass)
    mock_nepviewer.authenticate.side_effect = side_effect

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new_password"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected_error}

    # Recover from the error by fixing the password
    mock_nepviewer.authenticate.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new_password"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_PASSWORD] == "new_password"


async def test_reauth_wrong_account(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
) -> None:
    """Test that reauthentication with another account aborts."""
    mock_config_entry.add_to_hass(hass)
    mock_other_account(mock_nepviewer)

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new_password"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"
    assert mock_config_entry.data == USER_INPUT


@pytest.mark.parametrize(
    ("title", "expected_title"),
    [
        pytest.param("test@example.com", "new@example.com", id="email_title"),
        pytest.param("Roof", "Roof", id="custom_title"),
    ],
)
async def test_reconfigure(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    title: str,
    expected_title: str,
) -> None:
    """Test that reconfiguration updates the credentials of the entry."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, title=title)

    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    new_input = {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "new_password"}
    with patch(
        "custom_components.nepviewer.config_flow.NepViewer",
        return_value=mock_nepviewer,
    ) as mock_cls:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], new_input
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    mock_cls.assert_called_once_with(ANY, "new@example.com", "new_password")
    assert mock_config_entry.title == expected_title
    assert mock_config_entry.data == new_input


@pytest.mark.parametrize(
    ("side_effect", "expected_error"),
    [
        pytest.param(NepAuthError, "invalid_auth", id="invalid_auth"),
        pytest.param(NepConnectionError, "cannot_connect", id="cannot_connect"),
        pytest.param(Exception, "unknown", id="unknown"),
    ],
)
async def test_reconfigure_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    side_effect: type[Exception],
    expected_error: str,
) -> None:
    """Test that reconfiguration shows errors and recovers from them."""
    mock_config_entry.add_to_hass(hass)
    mock_nepviewer.authenticate.side_effect = side_effect

    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected_error}

    # Recover from the error by fixing credentials
    mock_nepviewer.authenticate.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_wrong_account(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
) -> None:
    """Test that reconfiguration with another account aborts."""
    mock_config_entry.add_to_hass(hass)
    mock_other_account(mock_nepviewer)

    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_EMAIL: "other@example.com", CONF_PASSWORD: "other_password"},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"
    assert mock_config_entry.data == USER_INPUT

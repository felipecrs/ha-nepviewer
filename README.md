# NEPViewer for Home Assistant

The **NEPViewer** integration lets you monitor the production of your solar microinverter system from [NEP (Northern Electric Power)](https://northernep.com) in Home Assistant.
It connects to [NEPViewer](https://nepviewer.com), the monitoring service from NEP, and uses the data of the sites and devices in your NEPViewer account.

Use case: See how much solar power your system produces, add its production to the [Energy dashboard](https://www.home-assistant.io/docs/energy/solar-panels/), and compare the production of individual panels.

<!-- ha-marketplace:exclude-start -->
## Installation

Install the integration from the Marketplace:

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=felipecrs&repository=ha-nepviewer&category=integration)

Then add the integration:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nepviewer)
<!-- ha-marketplace:exclude-end -->

## Prerequisites

1. Create an account on [NEPViewer](https://nepviewer.com), if you don't have one yet.
2. In NEPViewer, make sure that your site and its devices show up in your account.
3. Sign out of NEPViewer, and avoid using the same account in other places while Home Assistant is using it. Only one session per account can be active at a time. For details, refer to [Known limitations](#known-limitations).

## Configuration

1. Go to **Settings** > **Devices & services**.
2. In the bottom right corner, select **Add integration**.
3. From the list, select **NEPViewer**.
4. Enter the following, and select **Submit**:
   - **Email**: The email address of your NEPViewer account.
   - **Password**: The password for your NEPViewer account.

## Supported functionality

The **NEPViewer** integration adds the following devices to Home Assistant:

- **Site**: Each site in your NEPViewer account.
- **Gateway or microinverter**: Each gateway or microinverter in your NEPViewer account.
- **Panel**: Each panel that NEPViewer reports for a gateway or microinverter, shown as part of that device. The panels of each gateway or microinverter are named **Panel 1**, **Panel 2**, and so on, by the number that NEPViewer reports for them.

### Sensors

Every site, gateway, microinverter, and panel has the following sensors:

- **Current power**: The solar power that is currently produced, in watts (W).
- **Energy today**: The solar energy produced today, in kilowatt-hours (kWh).

Every site, gateway, and microinverter also has the following sensor:

- **Lifetime energy**: The total solar energy produced so far, in kilowatt-hours (kWh).

Every gateway and microinverter also has the following sensor:

- **Last reported**: When the device last sent data to NEPViewer. The sensor stays available when the device stops reporting.

You can use the **Energy today** and **Lifetime energy** sensors as solar production in the [Energy dashboard](https://www.home-assistant.io/docs/energy/solar-panels/).
A site, its gateways and microinverters, and its panels all report production of the same system.
To avoid counting the same energy more than once, add only one of these levels, and only one of the two sensors for each device.

## Data updates

The **NEPViewer** integration polls data from the NEPViewer cloud every 5 minutes.

NEPViewer keeps returning the last values of a device that stopped reporting, for example during a power outage.
The integration marks a gateway or microinverter and its panels as unavailable when the device hasn't reported for 90 minutes, or for 24 hours if its last reported power was 0 W, as is normal at night.
A site becomes unavailable when all its gateways and microinverters are unavailable.

At every update, the integration also retrieves the sites, gateways, and microinverters in your NEPViewer account.
New sites, gateways, microinverters, and panels are added to Home Assistant automatically.
Sites, gateways, and microinverters that are no longer in your NEPViewer account are removed from Home Assistant, together with their panels and sensors.

## Reconfiguration

If you changed the email address or the password of your NEPViewer account, you can update the integration without removing it:

1. Go to **Settings** > **Devices & services** and select **NEPViewer**.
2. Select the three dots ⋮ menu next to the entry, and select **Reconfigure**.
3. Enter the email address and the password of your NEPViewer account, and select **Submit**.

The credentials must belong to the same NEPViewer account. To use another account, add the integration again.

If the name of the entry is still the old email address, it changes to the new one. A name you gave the entry yourself stays.

## Known limitations

- The integration requires an internet connection, because it retrieves all data from the NEPViewer cloud.
- NEPViewer allows only one active session per account. If you sign in with the same account in another place, such as the NEPViewer website or mobile app, the session of Home Assistant ends. At the next update, Home Assistant signs in again, which ends your session in the other place. If the other place signs in again at the same moment, the sensors are unavailable until the following update.
- Panels don't have a **Lifetime energy** sensor. NEPViewer splits the lifetime energy of a gateway or microinverter across its panels by each panel's share of the energy produced today, so the value of a panel rises and falls during the day and isn't a meter reading.
- If the last power that a device reported in the evening isn't 0 W, the device becomes unavailable 90 minutes later, until NEPViewer resets the power at midnight.
- If a device stops reporting and the day ends, NEPViewer resets its power to 0 W. The device then shows 0 W until it hasn't reported for 24 hours.
- If only some of the devices of a site stop reporting, the values of the site still include their last values.
- The integration only provides solar production data. Other data in NEPViewer, such as grid and battery power, is not available.
- The integration can't control your devices or change settings in NEPViewer.
- The integration retrieves up to 100 sites and up to 100 gateways and microinverters per account. When an account reaches either limit, the integration doesn't remove anything, because it can't tell whether hardware is gone or only beyond the limit.
- A panel that NEPViewer no longer reports becomes unavailable, but isn't removed. If you removed the panel, delete it from its device page in Home Assistant: select the three dots ⋮ menu, and select **Delete**. The same works for a site, gateway, or microinverter that is no longer in your NEPViewer account.
- If NEPViewer returns no sites or no gateways and microinverters at all, the integration doesn't remove anything, because that can be a temporary NEPViewer problem.

## Troubleshooting

When you [report an issue](https://github.com/felipecrs/ha-nepviewer/issues), attach the diagnostics of the integration.
To download them, go to **Settings** > **Devices & services** and select **NEPViewer**. Then, select the three dots ⋮ menu next to the entry, and select **Download diagnostics**.
Passwords, email addresses, names, addresses, and serial numbers are removed from the file.

<details>
<summary>NEPViewer rejects the password</summary>

### Symptom: All sensors are unavailable after you changed your NEPViewer password

All sensors of the integration are unavailable and don't update anymore.
**Settings** > **Devices & services** shows that the integration needs to be reauthenticated.
The logs can show the message "Authentication with NEPViewer failed."

#### Description

NEPViewer rejected the password that Home Assistant uses, for example because you changed your password.
The integration stops updating until you enter the new password.

#### Resolution

1. Go to **Settings** > **Devices & services**.
2. On the **NEPViewer** entry that needs attention, select **Reconfigure**.
3. Enter the new password of your NEPViewer account, and select **Submit**.

If you also changed the email address of your account, use [Reconfiguration](#reconfiguration) instead.

</details>

<details>
<summary>Invalid authentication</summary>

### Symptom: "Invalid authentication"

When you set up the integration, the form shows the message "Invalid authentication".

#### Description

NEPViewer rejected the email address or the password.

#### Resolution

1. Check that you can sign in to [NEPViewer](https://nepviewer.com) with the same email address and password.
2. Sign out of NEPViewer again.
3. In Home Assistant, enter the credentials again.

</details>

<details>
<summary>Failed to connect</summary>

### Symptom: "Failed to connect" or "Could not connect to the NEPViewer API"

When you set up the integration, the form shows the message "Failed to connect".
Or, all sensors are unavailable.
After a restart, the integration can also show the message "Could not connect to the NEPViewer API." while it retries the setup.

#### Description

Home Assistant can't reach the NEPViewer cloud.

#### Resolution

1. Check the internet connection of Home Assistant.
2. Check that the [NEPViewer](https://nepviewer.com) website is available.
3. If you are setting up the integration, submit the form again. Otherwise, wait for the integration to recover. It tries again automatically.

</details>

<details>
<summary>A microinverter is unavailable</summary>

### Symptom: A gateway or microinverter is unavailable, but **Last reported** is available

#### Description

The device stopped sending data to NEPViewer, for example because of a power outage or a problem with its internet connection.
The NEPViewer website can still show the device as online.

#### Resolution

1. Check the power and the internet connection of the device.
2. Wait for the device to report again. The sensors become available at the next update.

</details>

<details>
<summary>New hardware is missing in Home Assistant</summary>

### Symptom: New hardware is missing in Home Assistant

You added a site, gateway, microinverter, or panel to your NEPViewer account, but it doesn't show up in Home Assistant.

#### Description

The integration adds new hardware at the next update, up to 5 minutes after it shows up in your NEPViewer account.
A panel is added when NEPViewer reports data for it.

#### Resolution

1. Check that the hardware shows up in your NEPViewer account, then sign out of NEPViewer.
2. Wait up to 5 minutes for the next update.

</details>

## Removing the integration

This integration follows standard integration removal. No extra steps are required.

1. Go to **Settings** > **Devices & services** and select **NEPViewer**.
2. Select the three dots ⋮ menu next to the entry, and select **Delete**.

To also remove the files of the integration, uninstall it in the Marketplace.

## Development

Open the repository in its [dev container](https://containers.dev), or install [uv](https://docs.astral.sh/uv/) and run `uv sync`. Then:

```shell
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
```

To validate the integration with [hassfest](https://github.com/home-assistant/actions#hassfest), the same check that CI runs:

```shell
docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest
```

To run the tests in the dev container from a terminal, with the [Dev Container CLI](https://github.com/devcontainers/cli):

```shell
devcontainer up --workspace-folder .
devcontainer exec --workspace-folder . uv run pytest
```

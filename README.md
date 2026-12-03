<!-- ha-marketplace:exclude-start -->
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/nepviewer/brand/dark_logo.png">
    <img alt="NEPViewer" src="custom_components/nepviewer/brand/logo.png" width="300">
  </picture>
</p>
<!-- ha-marketplace:exclude-end -->

# NEPViewer for Home Assistant

The **NEPViewer** integration lets you monitor your solar microinverter system from [NEP (Northern Electric Power)](https://northernep.com) in Home Assistant.
It connects to [NEPViewer](https://nepviewer.com), the monitoring service from NEP, and uses the data of the sites and devices in your NEPViewer account.

You can see how much solar power your system produces right now, add its production to the [Energy dashboard](https://www.home-assistant.io/docs/energy/solar-panels/), and compare your panels to spot one that produces less than the others.

## Supported devices

The integration works with the gateways and microinverters that report to NEPViewer, because it gets their data from the NEPViewer cloud instead of from the devices.
It's known to work with the following devices:

- **BDM-2250** microinverter with 4 panels, Wi-Fi firmware 3.01.25

## Prerequisites

1. Create an account on [NEPViewer](https://nepviewer.com), if you don't have one yet.
2. In NEPViewer, make sure that your site and its devices show up in your account.
3. Sign out of NEPViewer.

> [!IMPORTANT]
> NEPViewer allows only one active session per account. Avoid using the same account in other places while Home Assistant is using it. For details, refer to [Known limitations](#known-limitations).

<!-- ha-marketplace:exclude-start -->
## Installation

Install the integration from the Marketplace. Once it's installed, Home Assistant starts the setup.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=felipecrs&repository=ha-nepviewer&category=integration)
<!-- ha-marketplace:exclude-end -->

## Configuration

To add the integration to your Home Assistant instance, use this My button:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nepviewer)

You can also add it manually:

1. Go to **Settings** > **Devices & services**.
2. In the bottom right corner, select **Add integration**.
3. From the list, select **NEPViewer**.
4. Enter the following, and select **Submit**.

| Field | Description |
| --- | --- |
| **Email** | The email address of your NEPViewer account. |
| **Password** | The password for your NEPViewer account. |

## Supported functionality

### Devices

| Device | Description |
| --- | --- |
| **Site** | Each site in your NEPViewer account. |
| **Gateway or microinverter** | Each gateway or microinverter in your NEPViewer account. |
| **Panel** | Each panel that NEPViewer reports for a gateway or microinverter, shown as part of that device. The panels are named **Panel 1**, **Panel 2**, and so on, by the number that NEPViewer reports for them. |

### Sensors

| Sensor | Description | Site | Gateway or microinverter | Panel |
| --- | --- | :---: | :---: | :---: |
| **Current power** | The solar power that is currently produced, in watts (W). | ✓ | ✓ | ✓ |
| **Energy today** | The solar energy produced today, in kilowatt-hours (kWh). | ✓ | ✓ | ✓ |
| **Lifetime energy** | The total solar energy produced so far, in kilowatt-hours (kWh). | ✓ | ✓ | |
| **Last reported** | When the device last sent data to NEPViewer. It stays available when the device stops reporting. | | ✓ | |
| **AC voltage** | The AC voltage that the device last measured, in volts (V). | | ✓ | |
| **AC frequency** | The AC frequency that the device last measured, in hertz (Hz). | | ✓ | |
| **Temperature** | The temperature of the device, in degrees Celsius (°C). It's listed under **Diagnostic** on the device page. | | ✓ | |

> [!NOTE]
> A gateway or microinverter only gets the **AC voltage**, **AC frequency**, and **Temperature** sensors that NEPViewer has data for.

You can use the **Energy today** and **Lifetime energy** sensors as solar production in the [Energy dashboard](https://www.home-assistant.io/docs/energy/solar-panels/).

> [!IMPORTANT]
> A site, its gateways and microinverters, and its panels all report production of the same system. To avoid counting the same energy more than once, add only one of these levels to the Energy dashboard, and only one of the two sensors for each device. **Settings** > **Energy** suggests every energy sensor that isn't in the dashboard yet, so dismiss the ones you don't add.

## Examples

> [!TIP]
> You don't need to edit YAML to use these examples. Copy a YAML snippet from this page, open the visual automation editor in Home Assistant, and press Ctrl+V (or Cmd+V on Mac). Home Assistant converts the pasted YAML into the visual editor format.

### Automation: Get notified when a microinverter stops reporting during the day

A microinverter that stops reporting during the day can mean a power outage or a lost internet connection, and NEPViewer keeps showing its last values.
Microinverters also stop reporting every night, so this automation only notifies while the sun is more than 10° above the horizon. When the sun gets there in the morning, it also checks that the microinverter started reporting again. It doesn't notify when the whole integration is unavailable, for example because NEPViewer itself is down.
If your microinverters start reporting later in the morning, or the sun stays lower than 10° in winter where you live, change the 10° in both places.

- **Triggers**:
  - Entity: **State changed**: **Current power** of the microinverter changes to **Unavailable**, for at least 5 minutes
  - Sun: **Sun elevation crossed threshold**: above 10°
- **Conditions**:
  - Entity: **State**: **Current power** of the microinverter is **Unavailable**
  - Sun: **Sun elevation**: above 10°
  - Building blocks: **Not**, with Entity: **State**: **Last reported** of the microinverter is **Unavailable**
- **Action**: Notifications: **Send a persistent notification**

<details>
<summary>YAML example for a notification when a microinverter stops reporting during the day</summary>

```yaml
alias: Notify when a microinverter stops reporting during the day
triggers:
  - trigger: state
    entity_id: sensor.microinverter_current_power
    to: unavailable
    for:
      minutes: 5
  - trigger: sun.elevation_crossed_threshold
    options:
      threshold:
        type: above
        value:
          number: 10
conditions:
  - condition: state
    entity_id: sensor.microinverter_current_power
    state: unavailable
  - condition: sun.elevation
    options:
      threshold:
        type: above
        value:
          number: 10
  - condition: not
    conditions:
      - condition: state
        entity_id: sensor.microinverter_last_reported
        state: unavailable
actions:
  - action: notify.persistent_notification
    data:
      title: Microinverter stopped reporting
      message: The microinverter stopped reporting to NEPViewer during the day. Check its power and internet connection.
```

</details>

## Data updates

The **NEPViewer** integration polls data from the NEPViewer cloud every 5 minutes.
At every update, it also retrieves the sites, gateways, and microinverters in your NEPViewer account:

- New sites, gateways, microinverters, and panels are added to Home Assistant automatically.
- Sites, gateways, and microinverters that are no longer in your NEPViewer account are removed from Home Assistant, together with their panels and sensors.

NEPViewer keeps returning the last values of a device that stopped reporting, for example during a power outage.
So the integration marks the sensors of live measurements as unavailable when their device stops reporting:

| Sensors | Unavailable when |
| --- | --- |
| **Current power**, **AC voltage**, **AC frequency**, and **Temperature** of a gateway or microinverter, and **Current power** of its panels | The device hasn't reported for 90 minutes, or has never reported. |
| **Current power** of a site | None of its gateways and microinverters has reported in the last 90 minutes. |

Microinverters stop reporting every night, so these sensors are unavailable from 90 minutes after the last report of the evening until the first report of the morning.
**Energy today**, **Lifetime energy**, and **Last reported** stay available with the last values in NEPViewer.

The **AC voltage**, **AC frequency**, and **Temperature** sensors are unknown while the device reports, but NEPViewer has no reading of them from the last 90 minutes.
While the time zone of the site is unknown, the integration can't tell when a device last reported. **Last reported** is then unknown, **Current power** of a device that has reported keeps the last value in NEPViewer, and the **AC voltage**, **AC frequency**, and **Temperature** sensors are unavailable, because the times of their readings depend on it. If NEPViewer returns a time zone that Home Assistant doesn't know, the log shows a warning.

## Reconfiguration

If you changed the email address or the password of your NEPViewer account, you can update the integration without removing it:

1. Go to **Settings** > **Devices & services** and select **NEPViewer**.
2. Select the three dots ⋮ menu next to the entry, and select **Reconfigure**.
3. Enter the email address and the password of your NEPViewer account, and select **Submit**.

If the name of the entry is still the old email address, it changes to the new one. A name you gave the entry yourself stays.

> [!NOTE]
> The credentials must belong to the same NEPViewer account. To use another account, add the integration again.

## Known limitations

### Connection

- The integration requires an internet connection, because it retrieves all data from the NEPViewer cloud.
- NEPViewer allows only one active session per account. If you sign in with the same account in another place, such as the NEPViewer website or mobile app, the session of Home Assistant ends. At the next update, Home Assistant signs in again, which ends your session in the other place. If the other place signs in again at the same moment, the sensors are unavailable until the following update.

### Features

- Besides solar production, the integration only provides the AC voltage, AC frequency, and temperature that gateways and microinverters report. Other data in NEPViewer, such as grid and battery power, is not available.
- The integration can't control your devices or change settings in NEPViewer.
- Panels don't have a **Lifetime energy** sensor. NEPViewer splits the lifetime energy of a gateway or microinverter across its panels by each panel's share of the energy produced today, so the value of a panel rises and falls during the day and isn't a meter reading.

### Reported values

- If only some of the devices of a site stop reporting, the values of the site still include their last values.

### Hardware changes

- If NEPViewer returns no sites or no gateways and microinverters at all, the integration doesn't remove anything, because that can be a temporary NEPViewer problem.
- A panel that NEPViewer no longer reports becomes unavailable, but isn't removed. If you removed the panel, delete it from its device page in Home Assistant: select the three dots ⋮ menu, and select **Delete**. The same works for a site, gateway, or microinverter that is no longer in your NEPViewer account.

## Troubleshooting

When you [report an issue](https://github.com/felipecrs/ha-nepviewer/issues), attach the diagnostics of the integration.
To download them, go to **Settings** > **Devices & services** and select **NEPViewer**. Then, select the three dots ⋮ menu next to the entry, and select **Download diagnostics**.

> [!NOTE]
> Passwords, email addresses, names, addresses, and serial numbers are removed from the diagnostics file.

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
<summary>The current power of a microinverter is unavailable during the day</summary>

### Symptom: The **Current power** of a gateway or microinverter is unavailable during the day

#### Description

The device hasn't sent data to NEPViewer for 90 minutes, for example because of a power outage or a problem with its internet connection.
The NEPViewer website can still show the device as online.
At night, this is normal: microinverters stop reporting when there is no sunlight.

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

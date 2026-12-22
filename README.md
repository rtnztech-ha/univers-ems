# Univers EMS for Home Assistant

This integration reads solar and grid power from the Envision Univers EMS cloud and adds it to Home Assistant.

It is unofficial. Envision and Univers did not make it and do not support it, and it can stop working if they change their portal. The Univers name and logo belong to Univers.

<!-- ha-marketplace:exclude-start -->
## Install

You need Home Assistant 2026.11 or later.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=rtnztech-ha&repository=univers-ems&category=integration)

Open the link, add the repository and install it.
<!-- ha-marketplace:exclude-end -->

## Set up

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=univers_ems)

1. Go to Settings > Devices & services > Add integration and choose Univers EMS.
2. Sign in with your Envision portal account.
3. Choose your site. To add another site, run the setup again.

It only works with accounts on Envision's `eu2` portal (`app-portal-eu2.envisioniot.com`).

## Entities

| Entity | Unit | What it is |
|---|---|---|
| Solar Production Power | kW | Solar output now |
| Grid Import Power | kW | House use minus solar, never below 0 |
| Grid Export Power | kW | Power going to the grid |
| Grid Usage Power | kW | House use minus solar, below 0 when solar is higher |
| The same four, ending in Energy | kWh | Added up from the power readings |
| Usage Rate, Solar Export Rate, Fixed Daily Charge | text | Your prices, which you type in |
| Usage Rate, Solar Export Rate | per kWh | The same prices as sensors, for the Energy dashboard |
| Fixed Daily Charge | your currency | Running total that goes up by the daily charge at midnight |
| Daily Charge | kWh | Always 0. Add it to the Energy dashboard with Fixed Daily Charge as its cost, so the daily charge is counted |

Power is read every 10 seconds.

## Known limits

- The energy figures are calculated in Home Assistant, so they will differ a little from your meter.
- Nothing is counted while Home Assistant is off. If the portal can't be reached, counting stops after a minute.
- Grid Import does not take a home battery into account. With a battery, the figure can be too high.
- Grid Usage Energy can go down, and Home Assistant then treats it as a meter reset. Use Grid Import and Grid Export in the Energy dashboard.

## Your account

Home Assistant stores your username and password and sends them only to the Envision portal. The integration does not write them, or the portal's access tokens, to the log.

## Problems

Open an [issue](https://github.com/rtnztech-ha/univers-ems/issues) with your Home Assistant version and the log lines from `univers_ems`.

## Licence

[MIT](LICENSE)

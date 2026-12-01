# Hatch Rest for Home Assistant

[![Validate](https://github.com/thehamsti/ha-hatch-rest/actions/workflows/validate.yml/badge.svg)](https://github.com/thehamsti/ha-hatch-rest/actions/workflows/validate.yml)
[![Tests](https://github.com/thehamsti/ha-hatch-rest/actions/workflows/tests.yml/badge.svg)](https://github.com/thehamsti/ha-hatch-rest/actions/workflows/tests.yml)

A small custom integration that controls a **Hatch Rest 2nd gen** sound machine and night light
from Home Assistant, via Hatch's cloud (AWS IoT device shadows, push updates).

It is a from-scratch rewrite that is loosely based on [dahlb/ha_hatch](https://github.com/dahlb/ha_hatch).
It deliberately does less: one light, one media player and a few helper entities per device, and no
favourites or scenes. In exchange it focuses on keeping state in sync when someone presses the
device's own buttons or uses the Hatch app.

## Install (HACS custom repository)

1. In Home Assistant, open **HACS** (the built-in Marketplace on Home Assistant 2026.11 and later).
2. Open the **⋮** menu, choose **Custom repositories**, and add
   `https://github.com/thehamsti/ha-hatch-rest` with the type **Integration**.
3. Find **Hatch Rest** and download it.
4. Restart Home Assistant if HACS asks you to.

Manual install: copy `custom_components/hatch_rest` into your `config/custom_components/` folder,
then restart.

## Setup

**Settings > Devices & services > Add integration > Hatch Rest**, then sign in with the email
and password of your Hatch app account. Each Hatch Rest 2nd gen on the account becomes a device.
Assign it to an area as usual.

If Hatch later rejects the saved password, Home Assistant asks you to sign in again
(reauthentication) instead of failing silently.

## Entities

For a device named "Nursery":

| Entity | What it does |
| --- | --- |
| `light.nursery_light` | Night light (RGB + brightness). `light.turn_on` without a colour restores the last colour and brightness the light showed; before any is seen it uses a dim warm amber (30 %). |
| `media_player.nursery` | Sound. `playing` / `idle`. Play resumes the last sound (White noise before any is seen), stop stops only the sound and leaves the light alone. Volume and the built-in sounds (sound mode) are supported. |
| `switch.nursery_clock_display` | Clock display on/off. Turning it on restores the last clock brightness. |
| `switch.nursery_toddler_lock` | Toddler lock (disables the device's buttons). |
| `sensor.nursery_mode` | What is driving the device: `none`, `remote` (app or Home Assistant) or `routine`. |
| `binary_sensor.nursery_connectivity` | Whether the device is connected to Hatch's cloud. Stays available while the device is offline; the other entities become `unavailable`. |
| `sensor.nursery_battery` | Battery level. Only created once the device reports one. |

## How state stays in sync

Hatch pushes device shadow updates over MQTT. The integration:

- handles every push on Home Assistant's event loop (the MQTT library calls back from its own
  thread, and updating entities from there loses or crashes updates, see
  [ha_hatch#135](https://github.com/dahlb/ha_hatch/issues/135));
- requests the full shadow every 60 seconds and whenever the MQTT connection resumes;
- signs in again when the connection resumes without its session, or when no shadow has arrived
  for 3.5 minutes, at most once every 15 minutes;
- renews the hourly AWS credentials about 10 minutes before they expire.

## Known limitations

- Only the **Hatch Rest 2nd gen** (`riot`, `riotPlus`) is supported. Other Hatch models on the
  account are logged and skipped. PRs for more models are welcome.
- No favourites, routines or scenes: they go stale when edited in the app
  ([ha_hatch#370](https://github.com/dahlb/ha_hatch/issues/370)). Use the light and media player.
- Sound mode lists the built-in sounds only.
- Devices added to the account after setup appear after reloading the integration.
- It depends on Hatch's undocumented cloud API, via
  [hatch-rest-api](https://pypi.org/project/hatch-rest-api/). Hatch can change or rate-limit it.
- Setup blocks the event loop briefly while the library subscribes to each device's shadow.

## Development

```bash
uv venv --python 3.14 && uv pip install --group test --group lint
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest
```

The tests run a real `hatch_rest_api.RestIot` against a mocked AWS IoT shadow client, using
[pytest-homeassistant](https://pypi.org/project/pytest-homeassistant/) pinned to the supported
Home Assistant release.

## Credits

- [dahlb/ha_hatch](https://github.com/dahlb/ha_hatch) (MIT, originally by fuatakgun), which this
  integration is loosely based on.
- [hatch-rest-api](https://pypi.org/project/hatch-rest-api/), which does the cloud and MQTT work.

Not affiliated with or endorsed by Hatch Baby, Inc. "Hatch" and "Rest" are their trademarks.

## License

[MIT](LICENSE).

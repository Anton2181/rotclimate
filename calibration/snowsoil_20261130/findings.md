# G3 snowy-interior cold spring: e175 snow-to-soil routing + frozen-ground runoff, e175b snow as wet ground (vs r66)

Cause found: the soil bucket took all snowfall at once in winter (soil_w += (P - E) dt), so the spring soil was full and
wet_cooling took 2-7 C off May-July (Middle Volga budget: wet_cooling -2.4 May, -6.1 Jun, -6.6 Jul). Coldest springs
(r66 MAM bias): Yukon -5.1, N Alberta bk_58n_110w -4.4, Alaska bk_63n_150w -3.9 (Jun -7.9), Middle Volga -4.3.
(The coldest of all, bk_60n_47e, bk_58n_60e, Lapland, Iceland, are cold all year: Nordic ocean heat, r70.)

| variant | S142 | T | P | finalist | worst |
|---|---|---|---|---|---|
| ss1 (snow waits for melt) | 1.0018 | +0.3 % | +0.1 % | 1.0271 | Greenland ice 1.17 |
| ss1f3 (+30 % frozen runoff) | 1.0014 | 0.0 | +0.3 % | 1.0283 | |
| ss1f6 | 1.0014 | -0.5 % | +0.8 % | 1.0334 | |
| ss1f9 | 1.0026 | -1.2 % | +1.7 % | 1.0451 | Greenland 1.18-1.23 |
| sw9a (f9 + snow_wet 0.5) | 1.0011 | -1.4 % | +1.6 % | 1.0337 | Greenland 1.15 |
| sw9b (snow_wet 1.0) | 1.0023 | -0.9 % | +1.4 % | 1.0360 | Siberia bk_66n_111e 1.20 |
| sw6b (f6 + snow_wet 1.0) | 1.0018 | -0.3 % | +0.7 % | 1.0225 | bk_66n_111e 1.12 |

ss1f9 spring (Apr-Jun bias): Alaska -3.8/-6.7/-7.9 -> -3.8/-4.1/-5.4; N Alberta -4.7/-5.4/-4.4 -> -4.1/-3.5/-3.7;
Middle Volga only +0.5. Greenland ice summer turns 2-4 C warm (perennial snow keeps the bucket empty), which e175b
fixes but at Siberian cost. Temperature gains are real (up to -1.4 %), paid back in rain (+1.6 %: the drier boreal soil
recycles less summer rain). NOT adopted. The Middle Volga spring cold has another cause (continental and land_eq
stages -2.7/-1.3 C in April). Code stays (default off); worth re-trying jointly with a rain-recycling refit at r70.

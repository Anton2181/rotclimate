# e173 basin heat (open-sea share within 800 km -> SST warmth at 52-78 deg): screen 1 vs r66, NEGATIVE

| variant | S142 | T | P | finalist | worst |
|---|---|---|---|---|---|
| bh4 (4 K) | 0.9941 | +0.2 % | -1.4 % | 1.0212 | bk_68n_166e 1.18, western_europe 1.14, bk_69n_26w 1.11 |
| bh8 | 0.9953 | +1.6 % | -2.5 % | 1.0675 | western_europe 1.35, Bering coast 1.35, E Greenland 1.34 |
| bh8s (share 0.55) | 0.9958 | +1.3 % | -2.1 % | 1.0630 | |
| bh12s (12 K, 0.6) | 1.0029 | +2.6 % | -2.0 % | 1.1278 | E Greenland 1.64 |

Open-sea share separates the Norwegian Sea from the Kara (corr +0.45) but also warms the cold-current coasts (East
Greenland, Bering/Chukchi) and doubles the Atlantic warmth on western Europe. It cannot tell warm inflow from cold
polar outflow. A real fix needs the direction of ocean heat transport (an overturning/gyre term), at r70. Code stays
(default off).

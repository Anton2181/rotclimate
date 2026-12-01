# W44 (subpolar North Atlantic: e183b west-side heat + e197 island maritime vs r71): FAIL, r71 stands

41 points, 0 failed; best design obj 1.0009. Emulator LOO corr 0.955; sensitivity island_sea_c 0.27, island_lat0 0.25,
subpolar_lat0 0.20, island_maritime 0.17, subpolar_heat 0.08. Emulated optimum 0.999 with island_maritime OFF and
subpolar heat ~20 K west-side from 58 deg. Screened (s20): S142 0.9992, finalist 1.0013 (Kolyma coast bk_68n_166e 1.032,
SE Greenland 1.009). Iceland bk_64n_19w improves only 4.95 -> 4.46 C. Not adopted.
Conclusion: the island term does not help jointly; west-side subpolar heat reaches Iceland only weakly (its coastal
seas are excluded by subpolar_offshore_km and the box is a 600 m interior). Iceland needs its own coastal sea warm.

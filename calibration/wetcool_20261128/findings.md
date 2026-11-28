# e156 energy-limited wet cooling (28 Nov 2026, vs r64b)

r64b's cold interiors are damped: Oct-Jan 4-9 C too warm (Okhotsk inland, Amur, Yukon, Hudson lowland)
and Apr-Jul 2-5 C too cool (Middle Volga Apr -5.2, Jul -3.0; prairies, Yukon, Okhotsk Jul -3 to -4).
The v8 wet_cooling term takes wet_cooling x wetness x max(T - annual mean, 0): largest where the swing is
largest (5-7 C off the Volga's June-July in r55). Evaporation is energy-limited; e156 caps the cooling
at wet_cooling_cap K x wetness x sunshine / 480 W m-2 (0 = off).

Screen 1 (screen1.log), S97 vs r64b; finalist obj (finalist.py):
  wc3 1.0023 obj 1.0447 | wc5 0.9943 [0.9895,0.9995] obj 1.0075 (Ungava 1.115) | wc8 0.9966 [0.9947,0.9985] obj 0.9980
wc5 helps alps 0.918, middle_volga 0.922, british_isles 0.926, E Europe 0.949, prairies 0.956, Pacific NW 0.959;
hurts the warm-biased east: u2_59n_76w 1.115, s3_56n_124e 1.050, u2_58n_95e 1.040, u_53n_92w 1.039.

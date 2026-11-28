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

Screen 2 (screen2.log): wc6 0.9940 obj 0.9987 | wc5i3 (+snow_inversion 3) 0.9894 obj 1.0080 | wc6i2 0.9901 obj 0.9981.
Finalist (finalist.py over all six): wc8 obj 0.9980 (wc6i2 0.9981 essentially tied; rule picks wc8).
Gates vs r64b: dev6 PASS (0.9966, q95 0.9985); fine28 0.9988 PASS; sentinel S 1.0055, max sn_69n_156e 1.076 PASS.
Sealed MM declared (declaration_MM.json) before the draw.

Sealed MM per box (s, T mae r64b->wc8, annual bias):
  bk_25n_63e   1.000  T 2.86->2.86  bias -2.86->-2.86
  bk_50n_75w   0.985  T 2.17->2.14  bias +2.03->+2.06
  bk_58n_102w  0.967  T 2.11->1.97  bias +0.65->+0.80
  bk_38n_99e   1.000  T 2.56->2.56  bias +2.33->+2.33
  bk_53n_135e  0.974  T 2.65->2.53  bias +2.12->+2.34
  bk_62n_107w  1.083  T 4.07->4.01  bias +3.07->+3.32
  bk_29n_114w  1.000  T 2.32->2.32  bias +0.75->+0.75
  bk_48n_82w   1.001  T 1.97->1.99  bias +1.97->+1.99
  bk_63n_141e  0.970  T 8.83->8.43  bias +4.62->+5.03
  bk_35n_82e   1.000  T 2.28->2.28  bias +2.15->+2.15
  bk_52n_93e   1.023  T 1.74->1.85  bias -0.30->-0.16
  bk_61n_88e   0.961  T 2.59->2.34  bias -1.92->-1.65

## e128 snow_inversion on top of r65 (screen_inv_on_r65.log)
i1 S97 0.9976 obj 1.0005 | i2 0.9960 obj 1.0030 | i3 0.9951 obj 1.0075 -> none passes M3 (obj < 1).
Same dipole as 25 Nov: helps the warm east (u_53n_92w 0.926, s3_56n_124e 0.930, u2_56n_135e 0.937, u2_49n_93w 0.939)
and cools the cold west further (kazakh_steppe 1.041, u2_58n_95e 1.033, middle_volga 1.031, bc_coast 1.024).
The inversion needs a discriminator (clear dry anticyclonic winter air in the east vs cloudy Atlantic-fed west).

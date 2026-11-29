# W34 closed (no adoption)
Joint sea-ice refit, 7 knobs, 48/49 points evaluated on v8 pool vs r65.
- Best by mean: w1_033 obj 0.9906 (S145 0.9721). Emulator LOO corr 0.98.
- Finalist (obj < 1 required): none pass. Best w1_017 1.0103.
- Wave-2 predicted 0.9857 = gain 0.0049 < 0.005 declared threshold -> not run.
- Persistent tails: Tatar bk_50n_139e ~1.215 (any broad_km >= ~600),
  SW Greenland bk_63n_47w 1.06-1.30 (every point), Bering coast bk_68n_166e
  (large open_km), E Greenland bk_69n_26w (high dark_s without open_km).
Conclusion: mean polar gain (~3%) is real, but the tails are structural; next
step is diagnosing SW Greenland and Tatar rather than more knob fitting.

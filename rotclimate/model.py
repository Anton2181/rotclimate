"""The 2-D seasonal climate model.

One model year = 73 five-day weeks.  For every week:

1. **Radiation / zonal climate** - the planet-wide EBM (ebm.py) gives the
   sea-surface temperature and the "deep continental" temperature at every
   latitude for that day, for the chosen axial tilt.
2. **Sea surface** - boundary currents warm or cool coasts (which side
   depends on the spin direction), enclosed seas get continental swings.
3. **Winds** - a three-cell circulation whose belts (ITCZ, subtropical
   highs, storm track) migrate with the seasons, plus thermally driven winds
   from land/sea temperature contrasts (monsoons, winter highs), turned by
   Coriolis (sign flips for retrograde spin) and slowed over mountains.
4. **Air temperature** - air masses are advected by the wind and relax to
   the local surface (sea or land) temperature; then cooled with height.
5. **Moisture** - precipitable water evaporates from warm seas, is carried
   by the wind, re-evaporates from wet land, and rains out according to
   relative humidity, convergence (ITCZ, monsoon lows), the storm track,
   subtropical subsidence and forced ascent over mountains.
6. **Snow** - accumulates when cold, melts by degree-days.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from functools import lru_cache

import numpy as np
from scipy import ndimage as ndi

from .astronomy import daily_insolation, declination, distance_factor
from .config import Params
from .ebm import ZonalClimate
from .geography import Grid, build_grid
from .solver import AdvectionSolver
from .temperature import temperature_update, iterate_temperature, TemperatureConvergenceError

DAY = 86400.0


@lru_cache(maxsize=64)
def _gauss_kernel_fft(sigma: float, n: int, radius: int):
    from scipy import fft as sfft

    x = np.arange(-radius, radius + 1, dtype=float)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    full = np.zeros(n)
    full[: radius + 1] = k[radius:]               # kernel centred on index 0 (circular)
    full[n - radius:] = k[:radius]
    return sfft.rfft(full)


def gauss(a: np.ndarray, sigma: float, mode: str = "nearest") -> np.ndarray:
    """Same result as ndi.gaussian_filter(a, sigma, mode=mode) (truncate
    4), computed by FFT for the wide kernels (300-500 km) used every step,
    which is several times faster than a direct convolution. Edges are
    extended to an FFT-friendly length with the requested edge rule; the kernel only
    reaches `radius` cells, so the extra extension does not change the result."""
    if mode not in ("nearest", "reflect"):
        raise ValueError('Gaussian edge mode must be nearest or reflect')
    if sigma < 6.0:
        return ndi.gaussian_filter(a, sigma, mode=mode)
    from scipy import fft as sfft

    radius = int(4.0 * sigma + 0.5)
    out = np.asarray(a, float)
    for axis in (0, 1):
        n0 = out.shape[axis]
        n = sfft.next_fast_len(n0 + 2 * radius, real=True)
        pad = [(0, 0), (0, 0)]
        pad[axis] = (radius, n - n0 - radius)
        b = np.pad(out, pad, mode="edge" if mode == "nearest" else "symmetric")
        kf = _gauss_kernel_fft(round(float(sigma), 9), n, radius)
        shape = [1, 1]
        shape[axis] = -1
        c = sfft.irfft(sfft.rfft(b, axis=axis) * kf.reshape(shape), n=n, axis=axis)
        out = c[radius:radius + n0] if axis == 0 else c[:, radius:radius + n0]
    return out


def w_sat(T):
    """Saturated precipitable water [mm] for a column with surface temp T [C]."""
    T = np.maximum(T, -45.0)
    es = 6.112 * np.exp(17.67 * T / (T + 243.5))            # hPa
    rho_v = es * 100.0 / (461.5 * (T + 273.15))             # kg m-3
    return rho_v * 2200.0                                    # vapour scale height


GYRE_LAT = (30.0, 40.0)          # e42: open sea poleward to 30 deg: no cold current; to 40 deg: the full one
DEEP_SEA_M = (100.0, 400.0)      # e50: winter overturning reaches stored heat in none of a sea this shallow, all of one this deep
SHELF_KM = (50.0, 150.0)         # e50: ... where no depth is known, the shelf ends this far from the coast
LAND_FRICTION_KM = 300.0         # e57: scale over which a surface wind slows from the sea's to the land's
TROPICAL_SST = (26.0, 28.0)      # e47: tropical disturbances form over seas this warm (none below, all above)
TROPICAL_OPEN = (0.3, 0.6)       # e47: ... and this open (sea share within TROPICAL_OPEN_KM)
TROPICAL_OPEN_KM = 800.0
COLD_HIGH_C = 10.0               # e48: a high's air this far below freezing steers all of its storms around
DESCENT_KM = (4000.0, 1500.0, 890.0, 780.0)   # e49: the descent lies this far west of the heating (east with reversed spin), +- spread, and this far poleward, +- spread
DESCENT_RAIN0 = 4.0              # e49: land rain (mm/day) beyond which the heating drives remote descent
DESCENT_ASCENT_KM = 800.0        # e49: ... and lifts the air over itself, over this radius (the net is the descent)
EARTH_TILT = 23.44                # e137: the tilt every latitude setting was fitted at
SWING_FIELDS = ("itcz_shift", "hadley_shift", "itcz_plateau_gain")
SWING_FIELDS_SENTINEL = ("itcz_shift_ocean",)
BAND_FIELDS = ("hadley_edge", "itcz_mean", "storm_width", "subsidence_width", "current_cold_lat1", "current_warm_lat1",
               "storm_plateau_offset_deg", "onset_base_lat", "onset_gap_deg", "sst_damping_lat", "sst_tropical_lat",
               "subsidence_branch_gate_winter_deg", "subsidence_branch_gap", "edge_itcz_width", "subtropical_high_width",
               "dyn_omega_lat0", "dyn_omega_lat1", "obs_pw_nudge_wet_lat0", "obs_pw_nudge_wet_lat1",
               "convective_omega_lat0", "convective_omega_lat1", "monsoon_descent_tropics_lat0",
               "monsoon_descent_tropics_lat1", "root_lat0", "root_lat1", "lapse_tropical_lat0", "lapse_tropical_lat1", "relief_lapse_lat0", "relief_lapse_lat1", "ws_height_lat0", "ws_height_lat1")
BAND_FIELDS_SENTINEL = {"itcz_shift_ocean": lambda v: v < 0, "itcz_mean_land": lambda v: v <= -90,
                        "current_cold_lat0": lambda v: v <= 0, "current_warm_lat0": lambda v: v <= 0,
                        "storm_baroclinic_max_deg": lambda v: v <= 0, "storm_plateau_reach_deg": lambda v: v <= 0,
                        "continental_depth_lat": lambda v: v <= 0, "continentality_lat": lambda v: v <= 0,
                        "subsidence_warming_taper": lambda v: v <= 0, "subsidence_branch_gate_lat": lambda v: v <= 0,
                        "subsidence_warming_gap_land": lambda v: v < 0, "subsidence_warming_land_minlat": lambda v: v <= 0, "subsidence_warming_land_maxlat": lambda v: v <= 0,
                        "maritime_mean_lat": lambda v: v <= 0, "edge_itcz_poleward_width": lambda v: v <= 0}
DESCENT_LAT = 40.0               # e49: ... from heating within this many degrees of the equator


def descent_weight(east_km, poleward_km, prograde=True):
    """e49: weight of a heating source at (east_km, poleward_km) from the
    sinking place: the Rossby-wave response to monsoon heating (Gill 1980;
    Rodwell & Hoskins 1996) sinks ~4,000 km west of the heating and ~900 km
    poleward of it (east with reversed spin). Per unit area: the sum of
    heating x area x weight is the mean heating of the source area."""
    L0, LX, Y0, LY = DESCENT_KM
    x = east_km if prograde else -east_km
    return np.exp(-((x - L0) / LX) ** 2 - ((poleward_km - Y0) / LY) ** 2) / (np.pi * LX * LY)


def ascent_weight(east_km, north_km):
    """e49: ... and the heating lifts the air over itself: weight of a source
    for the mean heating within ~DESCENT_ASCENT_KM. Inside a monsoon (north
    India lies in the descent of the Bay's and Burma's heating) the local
    ascent wins: the net descent is the remote one less this."""
    return np.exp(-(east_km ** 2 + north_km ** 2) / DESCENT_ASCENT_KM ** 2) / (np.pi * DESCENT_ASCENT_KM ** 2)
FLUX_DIV_MAX = 1e-5              # e17: 1/s, cap on that divergence (~0.9 per day)
MARITIME_KM = 400.0              # e28: reach of the nearby sea's annual mean onto land
SNOW_COVER_MM = 10.0
BAROCLINIC_SMOOTH_KM = 2000.0    # e68: along-latitude smoothing of the baroclinic zone             # e16: snow water (mm) that covers 63 % of the ground
LAND_COUPLING_SREF = 480.0      # W m-2: summer subtropical sunshine, where land coupling has its fitted strength
LAND_RADIATIVE_DAYS = 30.0      # radiative relaxation of the air over land when the sun is low
UPWELLING_KM = 150.0            # how far offshore upwelled water cools the sea surface
OMEGA = 7.292e-5                 # e5: rotation rate (1/s) for the boundary-layer wind balance
RHO_AIR = 1.2                    # e5: kg/m3
MONSOON_MAX_MS = 6.0             # e4b: cap of the heating-driven meridional wind
MONSOON_SMOOTH_KM = 600.0        # e4b: scale of the rain heating that drives it
MARINE_SOFTNESS_M = 150.0        # e4: softness of the marine layer's terrain test
MARINE_SST_KM = 100.0            # e4: the coastal sea temperature: Gaussian mean of nearby sea
EDDY_RAINOUT_STEPS = 6           # e3: steps of the eddy moisture mixing that each meet the terrain
CONTINENTAL_FETCH_DAYS = 4.0     # memory of the land the air has crossed (~1,700 km at 5 m/s)
DEEP_FETCH_KM = 5100.0           # e23: memory of the westerlies' land share (3x the ~1,700 km continental fetch)


def lowest_crest_from_sea(land, barrier):
    """For every cell, the lowest possible highest barrier on any 8-connected
    path from the sea to it, the cell itself included (Priority-Flood,
    Barnes et al. 2014). Sea cells are 0."""
    import heapq

    ny, nx = land.shape
    z = np.where(land, np.inf, 0.0)
    heap = [(0.0, i, j) for i, j in zip(*np.nonzero(~land))]
    heapq.heapify(heap)
    while heap:
        h, i, j = heapq.heappop(heap)
        if h > z[i, j]:
            continue
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                a, b = i + di, j + dj
                if (di or dj) and 0 <= a < ny and 0 <= b < nx:
                    nh = max(h, barrier[a, b])
                    if nh < z[a, b]:
                        z[a, b] = nh
                        heapq.heappush(heap, (nh, a, b))
    return z


def enclosed_directions(land, reach_cells, n_dir=16):
    """Share of n_dir compass directions in which a ray from each cell meets
    land within reach_cells (rays leaving the grid count as open)."""
    ny, nx = land.shape
    out = np.zeros((ny, nx))
    steps = max(1, int(np.ceil(reach_cells)))
    for k in range(n_dir):
        th = 2 * np.pi * k / n_dir
        hit = np.zeros((ny, nx), bool)
        for n in range(1, steps + 1):
            di, dj = int(round(-n * np.sin(th))), int(round(n * np.cos(th)))
            shifted = np.zeros((ny, nx), bool)
            ys, yd = (slice(di, ny), slice(0, ny - di)) if di >= 0 else (slice(0, ny + di), slice(-di, ny))
            xs, xd = (slice(dj, nx), slice(0, nx - dj)) if dj >= 0 else (slice(0, nx + dj), slice(-dj, nx))
            shifted[yd, xd] = land[ys, xs]
            hit |= shifted
        out += hit
    return out / n_dir


def eddy_exchange_rate(base_rate, storm, season, contrast=0.):
    """Regional seasonal exchange in 1/s; season +1 summer, -1 winter.

    Contrast scales the whole exchange, including the background floor. Its
    time-mean multiplier is one for a sinusoidal season, but the full annual
    exchange is not conserved because the storm envelope also varies.
    """
    rate = base_rate * (0.15 + storm) / DAY
    return rate if contrast == 0. else rate * (1. - contrast * season)


@dataclass
class Result:
    params: Params
    grid: Grid
    days: np.ndarray        # [nt] day-of-year (0-based) at step centre
    T: np.ndarray           # [nt, ny, nx] surface air temperature (C)
    Tsl: np.ndarray         # sea-level-equivalent temperature (C)
    P: np.ndarray           # precipitation (mm / day)
    W: np.ndarray           # precipitable water (mm)
    u: np.ndarray           # eastward wind (m/s)
    v: np.ndarray           # northward wind (m/s)
    snow: np.ndarray        # snow water equivalent (mm)
    E: np.ndarray           # evaporation (mm / day)
    moisture_budget: dict | None = None  # optional cropped diagnostic terms [nt, map_y, map_x]
    numerics: dict | None = None         # observed solver/temperature/moisture status, including spinup
    layer_water: np.ndarray | None = None  # optional [nt,2,ny,nx], independently solved moisture states

    @property
    def nt(self):
        return len(self.days)


class ClimateModel:
    f_swing = 1.0                    # e137 defaults (Earth tilt); set per planet in __init__
    f_band = 1.0
    tap = None

    def heat_face(self):
        """e108: the low air of a plain does not trade heat freely with the air over the plateau or range beside it
        (north India and the Tibetan side, 3-4 C too cold all year). Each face between neighbours passes
        exp(-|elevation step| / heat_barrier_km) of its exchange; None when off."""
        p, g = self.p, self.g
        if p.heat_barrier_km <= 0:
            return None
        if getattr(self, '_heat_face', None) is None:
            h = np.where(g.land, np.maximum(np.asarray(g.elev, float), 0.0), 0.0) / 1000.0
            f = lambda a: np.exp(-np.abs(h - a) / p.heat_barrier_km)
            self._heat_face = (f(np.roll(h, -1, 1)), f(np.roll(h, 1, 1)), f(np.roll(h, -1, 0)), f(np.roll(h, 1, 0)))
        return self._heat_face          # diagnostics: callable(name, day, field) at the land-temperature stages (None = off)
    def __init__(self, params: Params, grid=None):
        if params.eddy_moisture_scheme not in ('legacy', 'conservative', 'conservative-rainout'):
            raise ValueError('Unknown eddy_moisture_scheme')
        if params.eddy_moisture_scheme == 'conservative' and params.eddy_rainout > 0:
            raise ValueError('Conservative exchange requires eddy_rainout=0; crest clipping has no accounted rainfall')
        if params.eddy_moisture_scheme == 'conservative-rainout':
            if not np.isfinite(params.eddy_rainout) or params.eddy_rainout <= 0:
                raise ValueError('Conservative rainout requires finite positive eddy_rainout')
        if not np.isfinite(params.eddy_seasonality) or not 0 <= params.eddy_seasonality < 1:
            raise ValueError('eddy_seasonality must be in [0, 1)')
        if not np.isfinite(params.t_relaxation) or not 0 < params.t_relaxation <= 1:
            raise ValueError('t_relaxation must be in (0, 1]')
        if params.t_adaptive_retries not in (0,1,2):
            raise ValueError('t_adaptive_retries must be 0, 1 or 2')
        if not np.isfinite(params.moisture_relaxation) or not 0 < params.moisture_relaxation <= 1:
            raise ValueError('moisture_relaxation must be in (0, 1]')
        if not np.isfinite(params.moisture_residual_tol) or params.moisture_residual_tol < 0 or params.picard_iters < 1:
            raise ValueError('Moisture tolerance must be nonnegative and picard_iters positive')
        if params.moisture_residual_tol > 0 and params.transport_scheme != 'upwind':
            raise ValueError('Moisture convergence checking currently requires upwind transport')
        if params.moisture_require_convergence and params.moisture_residual_tol == 0:
            raise ValueError('Required moisture convergence needs a positive moisture_residual_tol')
        if not np.isfinite(params.orographic_gust_ms) or params.orographic_gust_ms < 0:
            raise ValueError('orographic_gust_ms must be finite and nonnegative')
        if (not np.isfinite(params.moisture_pressure_drag_ratio)
                or not .25 <= params.moisture_pressure_drag_ratio <= 1):
            raise ValueError('moisture_pressure_drag_ratio must be in [0.25, 1]')
        if params.moisture_pressure_drag_ratio != 1:
            if params.slp_large <= 0 and params.slp_local <= 0:
                raise ValueError('Column pressure shear requires pressure-driven winds')
            if params.moisture_wind_factor != 1 or params.wind_cap != 0:
                raise ValueError('Column pressure shear requires moisture_wind_factor=1 and wind_cap=0')
        if (not np.isfinite(params.moisture_thermal_height_km)
                or not 0 <= params.moisture_thermal_height_km <= 4):
            raise ValueError('moisture_thermal_height_km must be in [0,4]')
        if params.moisture_thermal_height_km > 0:
            if params.moisture_pressure_drag_ratio != 1 or params.moisture_wind_factor != 1 or params.wind_cap != 0:
                raise ValueError('Thermal shear requires no pressure shear, wind multiplier or wind cap')
        if params.column_saturation_scheme not in ('legacy','pressure-lapse','pressure-moist'):
            raise ValueError('Unknown column_saturation_scheme')
        if params.moisture_transport_form not in ('concentration','flux'):
            raise ValueError('Unknown moisture_transport_form')
        if not 0 <= params.shelf_warm_currents <= 1:
            raise ValueError('shelf_warm_currents must be in [0, 1]')
        if not 0 <= params.monsoon_westerly <= 1:
            raise ValueError('monsoon_westerly must be in [0, 1]')
        if not 0 <= params.zonal_land_friction < 1:
            raise ValueError('zonal_land_friction must be in [0, 1)')
        if not 0.0 <= params.subsidence_warming <= 10.0 or not 0.0 <= params.subsidence_warming_taper <= 30.0 \
                or not 0.0 <= params.subsidence_warming_wet <= 1.0 or not 0.0 <= params.subsidence_warming_chi0 < 1.0 \
                or params.subsidence_warming_rain < 0 or params.subsidence_warming_top_m < 0:
            raise ValueError('subsidence_warming must be in [0, 10] K, its taper in [0, 30] deg, its wet gate in [0, 1] and chi0 in [0, 1)')
        if not 0.0 <= params.subsidence_branch_drying <= 2.0 or params.subsidence_branch_dry_rain < 0:
            raise ValueError('subsidence_branch_drying must be in [0, 2] per day (and its rain gate >= 0)')
        if not 0.0 <= params.subsidence_branch <= 1.0 or not 0.0 <= params.subsidence_branch_gap <= 20.0:
            raise ValueError('subsidence_branch must be in [0, 1] and subsidence_branch_gap in [0, 20] deg')
        if params.wet_sun < 0 or not 0 <= params.wet_sun_ref <= 1:
            raise ValueError('wet_sun must be >= 0 and wet_sun_ref in [0, 1]')
        if params.wet_sun > 0 and params.soil_bucket_mm <= 0:
            raise ValueError('wet_sun needs the soil bucket (soil_bucket_mm > 0)')
        if not 0 <= params.storm_baroclinic <= 1:
            raise ValueError('storm_baroclinic must be in [0, 1]')
        if not 0 <= params.storm_baroclinic_humid_rh < 1:
            raise ValueError('storm_baroclinic_humid_rh must be in [0, 1)')
        if not 0 <= params.storm_plateau <= 1 or params.storm_plateau_km <= 0 or params.storm_plateau_m <= 0 \
                or params.storm_plateau_area_km2 <= 0 or not 0 <= params.storm_plateau_offset_deg <= 15 \
                or not (-1.25 <= params.storm_plateau_season <= 1.0 or params.storm_plateau_season == 9.0) \
                or not (params.storm_plateau_reach_deg == 0 or 5.0 <= params.storm_plateau_reach_deg <= 40.0):
            raise ValueError('storm_plateau must be in [0, 1] with positive height, distance and area, offset in [0, 15] deg')
        if not 0 <= params.continental_sea_air <= 1 or not 5 <= params.continental_sea_lag_days <= 180:
            raise ValueError('continental_sea_air must be in [0, 1] and continental_sea_lag_days in [5, 180]')
        if params.continental_sea_air > 0 and params.continentality <= 0:
            raise ValueError('continental_sea_air needs the advected land share (continentality > 0)')
        if not 0 <= params.warm_current_seasonality <= 1:
            raise ValueError('warm_current_seasonality must be in [0, 1]')
        if not 0 <= params.ebm_land_ice <= 1:
            raise ValueError('ebm_land_ice must be in [0, 1]')
        if not 0 <= params.shelf_air_coupling <= 1 or not 1 <= params.shelf_air_lag_days <= 180:
            raise ValueError('shelf_air_coupling must be in [0, 1] and shelf_air_lag_days in [1, 180]')
        if not 0 <= params.inland_sea_lag_days <= 120:
            raise ValueError('inland_sea_lag_days must be in [0, 120]')
        if not (0 <= params.heat_land_friction < 1 and 0 <= params.water_land_friction < 1):
            raise ValueError('heat_land_friction and water_land_friction must be in [0, 1)')
        if (params.heat_land_friction > 0 or params.water_land_friction > 0) and params.wind_source != 'model':
            raise ValueError('heat_land_friction and water_land_friction need the model winds')
        if not 0 <= params.ocean_column_air <= 1 or (params.ocean_column_air > 0 and params.column_saturation_scheme != 'legacy'):
            raise ValueError('ocean_column_air must be in [0, 1] and needs the legacy column saturation')
        if not 0 <= params.ocean_column_warm <= 1 or (params.ocean_column_warm > 0 and params.column_saturation_scheme != 'legacy'):
            raise ValueError('ocean_column_warm must be in [0, 1] and needs the legacy column saturation')
        if params.eddy_cap_contrast_k < 0 or (params.eddy_cap_contrast_k > 0 and params.eddy_rh_cap <= 0):
            raise ValueError('eddy_cap_contrast_k must be >= 0 and needs eddy_rh_cap > 0')
        if not 0 <= params.eddy_upwind_days <= 3 or (params.eddy_upwind_days > 0 and params.eddy_rate <= 0):
            raise ValueError('eddy_upwind_days must be in [0, 3] and needs eddy_rate > 0')
        if params.monsoon_pressure_hpa < 0 or (params.monsoon_pressure_hpa > 0 and params.slp_large <= 0 and params.slp_local <= 0):
            raise ValueError('monsoon_pressure_hpa must be >= 0 and needs the pressure winds (slp_large or slp_local > 0)')
        if params.wind_source not in ('model', 'observed'):
            raise ValueError('wind_source must be "model" or "observed"')
        if params.wind_source == 'observed' and (grid is None or getattr(grid, 'obs_wind', None) is None):
            raise ValueError('wind_source="observed" needs an Earth grid with obs_wind')
        if params.dry_heating < 0 or (params.dry_heating > 0 and params.soil_bucket_mm <= 0):
            raise ValueError('dry_heating must be >= 0 and needs the soil bucket (soil_bucket_mm > 0)')
        if not 0 <= params.dry_heating_chi0 < 1 or (params.dry_heating_chi0 > 0 and params.continentality <= 0):
            raise ValueError('dry_heating_chi0 must be in [0, 1) and needs the advected land share (continentality > 0)')
        if params.dry_heating_warm_c != -99.0 and not -20.0 <= params.dry_heating_warm_c <= 30.0:
            raise ValueError('dry_heating_warm_c must be -99 (off) or in [-20, 30] C')
        if params.dry_heating_arid != -1.0 and not 0.0 <= params.dry_heating_arid < 1.0:
            raise ValueError('dry_heating_arid must be -1 (off) or in [0, 1)')
        if params.dry_heating_mean_c != -99.0 and (not -20.0 <= params.dry_heating_mean_c <= 30.0 or params.continentality <= 0):
            raise ValueError('dry_heating_mean_c must be -99 (off) or in [-20, 30] C, and needs continentality > 0')
        if params.moisture_transport_form == 'flux' and (params.flux_convergence != 0 or params.transport_scheme != 'upwind'):
            raise ValueError('Flux moisture transport requires flux_convergence=0 and upwind transport')
        if params.moisture_flux_scheme not in ('upwind', 'exponential'):
            raise ValueError('Unknown moisture_flux_scheme')
        if params.moisture_flux_scheme == 'exponential' and (
                params.moisture_transport_form != 'flux' or params.moisture_two_layer or params.moisture_mass_tracer):
            raise ValueError('Fitted moisture flux requires single-column flux transport without mass weighting')
        if not isinstance(params.moisture_mass_balance, (bool, np.bool_)):
            raise ValueError('moisture_mass_balance must be boolean')
        if params.moisture_mass_balance and (params.moisture_transport_form != 'flux'
                or params.moisture_wind_factor != 1 or params.wind_cap != 0):
            raise ValueError('Mass-balanced moisture requires flux form, no wind multiplier and no wind cap')
        if not isinstance(params.moisture_thermal_divergent_return,(bool,np.bool_)):
            raise ValueError('moisture_thermal_divergent_return must be boolean')
        if params.moisture_thermal_divergent_return and not params.moisture_thermal_layer_winds:
            raise ValueError('Divergent thermal return requires thermal layer winds')
        if not isinstance(params.moisture_thermal_anomaly_decay,(bool,np.bool_)):
            raise ValueError('moisture_thermal_anomaly_decay must be boolean')
        if params.moisture_thermal_anomaly_decay and (not params.moisture_thermal_layer_winds
                or params.moisture_reservoir_lapse_k_km>=9.80665/1004.*1000):
            raise ValueError('Thermal anomaly decay requires thermal layer winds and a dry-stable lapse')
        if not isinstance(params.moisture_thermal_layer_winds,(bool,np.bool_)):
            raise ValueError('moisture_thermal_layer_winds must be boolean')
        if params.moisture_thermal_layer_winds and (not params.moisture_reservoirs
                or params.moisture_reservoir_temperature_profile!='environmental'
                or params.moisture_thermal_height_km<=0):
            raise ValueError('Thermal layer winds require independent reservoirs, environmental profile and positive lower thermal height')
        if not isinstance(params.moisture_two_layer,(bool,np.bool_)):
            raise ValueError('moisture_two_layer must be boolean')
        if not np.isfinite(params.moisture_upper_q_ratio) or not 0 <= params.moisture_upper_q_ratio <= 1:
            raise ValueError('moisture_upper_q_ratio must be in[0,1]')
        if params.moisture_two_layer and not params.moisture_mass_balance:
            raise ValueError('Two-layer transport requires the stationary dry-column mass basis')
        if not isinstance(params.moisture_mass_tracer,(bool,np.bool_)):
            raise ValueError('moisture_mass_tracer must be boolean')
        if params.moisture_mass_tracer:
            if not params.moisture_mass_balance or params.eddy_moisture_height_km!=0:
                raise ValueError('Mass tracer needs the mass basis and no separate storm-mass height')
            if params.eddy_rate>0 and params.eddy_moisture_scheme not in ('conservative','conservative-rainout'):
                raise ValueError('Mass tracer needs conservative storm transport')
        if not isinstance(params.moisture_reservoirs,(bool,np.bool_)):
            raise ValueError('moisture_reservoirs must be boolean')
        if not np.isfinite(params.moisture_reservoir_mixing_days) or params.moisture_reservoir_mixing_days<0:
            raise ValueError('Need finite nonnegative moisture_reservoir_mixing_days')
        if params.moisture_reservoir_rain_scheme not in ('layer','column-convection'):
            raise ValueError('Unknown moisture_reservoir_rain_scheme')
        if params.moisture_reservoir_rain_scheme!='layer' and not params.moisture_reservoirs:
            raise ValueError('Column-convection rain requires independent moisture reservoirs')
        if params.moisture_reservoir_temperature_profile not in ('moist','environmental'):
            raise ValueError('Unknown moisture_reservoir_temperature_profile')
        if (not np.isfinite(params.moisture_reservoir_lapse_k_km)
                or not 2 <= params.moisture_reservoir_lapse_k_km <= 9.8):
            raise ValueError('moisture_reservoir_lapse_k_km must be finite and in [2,9.8] K/km')
        if params.moisture_reservoir_temperature_profile=='environmental' and not params.moisture_reservoirs:
            raise ValueError('Environmental temperature partition requires independent moisture reservoirs')
        if not isinstance(params.moisture_ocean_hydrostatic,(bool,np.bool_)):
            raise ValueError('moisture_ocean_hydrostatic must be boolean')
        if not np.isfinite(params.moisture_ocean_rh_taper) or not 0<=params.moisture_ocean_rh_taper<=1:
            raise ValueError('Need finite moisture_ocean_rh_taper in[0,1]')
        if params.moisture_ocean_rh_taper!=0 and not params.moisture_ocean_hydrostatic:
            raise ValueError('Ocean RH taper requires moisture_ocean_hydrostatic')
        if params.moisture_ocean_hydrostatic:
            if not params.moisture_reservoirs:
                raise ValueError('Hydrostatic ocean target requires independent moisture reservoirs')
            if (not np.isfinite(params.ocean_rh) or not np.isfinite(params.ocean_rh_warm)
                    or not 0<params.ocean_rh<=1 or params.ocean_rh_warm<0
                    or params.ocean_rh+params.ocean_rh_warm>1):
                raise ValueError('Hydrostatic ocean target requires surface RH in(0,1], including warm increment')
        if params.moisture_reservoirs:
            if (not params.moisture_two_layer or not params.moisture_mass_tracer
                    or params.moisture_residual_tol<=0 or not params.moisture_require_convergence
                    or (params.eddy_rate>0 and params.eddy_moisture_scheme!='conservative')):
                raise ValueError('Independent moisture reservoirs require strict two-layer common-mass conservative transport')
        if params.orographic_scheme not in ('legacy', 'terrain-quadrature'):
            raise ValueError('Unknown orographic_scheme')
        if params.orographic_scheme == 'terrain-quadrature' and params.subgrid_orographic != 0:
            raise ValueError('Terrain quadrature replaces the subgrid relief proxy; set subgrid_orographic=0')
        self.p_in = params
        # e137: the circulation's latitudes follow the axial tilt. The seasonal swings (ITCZ, Hadley edge, the
        # plateau excursion) were fitted on Earth's 23.44 deg and scale with tilt; fixed bands, band edges and
        # ramp widths scale more weakly. Earth runs at 23.44 deg (factor exactly 1); only other planets change.
        tf = params.tilt / EARTH_TILT if params.tilt > 0 else 1.0
        self.f_swing = tf ** params.tilt_scaling
        self.f_band = tf ** (params.tilt_scaling * params.lat_band_tilt_exponent)
        if self.f_swing != 1.0 or self.f_band != 1.0:
            fs, fb = self.f_swing, self.f_band
            scaled = {k: getattr(params, k) * fs for k in SWING_FIELDS}
            scaled.update({k: getattr(params, k) * fb for k in BAND_FIELDS})
            for k, off in BAND_FIELDS_SENTINEL.items():       # fields whose sentinel means "off"
                v = getattr(params, k)
                scaled[k] = v if off(v) else v * (fs if k in SWING_FIELDS_SENTINEL else fb)
            params = params.replace(**scaled)
        self.p = params
        self.g = build_grid(params) if grid is None else grid   # grid: e.g. real geography (earth.py)
        self.z = ZonalClimate(params)
        # world: on a planet of another size with Earth's gravity, day and year
        # the Hadley cells reach radius^-1/2 as far in latitude (eddy-limited,
        # Held 2000) and weather systems keep their size in km, so storm-track,
        # subsidence and subtropical-high widths in degrees scale as 1 / radius
        self.hadley_scale = params.planet_radius ** -0.5
        self.synoptic_scale = 1.0 / params.planet_radius
        g = self.g
        self.solver = AdvectionSolver(g.ny, g.nx, g.dx_m, scheme=params.transport_scheme)
        self.solver.rtol = params.solver_rtol
        self.solver.max_iter = params.solver_max_iter
        self.solver.require_convergence = params.solver_require_convergence
        self.solver.recover = params.solver_recover
        self.moisture_solver=self.solver
        if params.moisture_transport_form == 'flux':
            if params.moisture_two_layer or params.moisture_mass_tracer:
                from .layer_transport import LayerFluxSolver
                self.moisture_solver=LayerFluxSolver(g.ny,g.nx,g.dx_m)
            else:
                self.moisture_solver=AdvectionSolver(g.ny,g.nx,g.dx_m,scheme=params.moisture_flux_scheme,form='flux')
            for attr in ['rtol','max_iter','require_convergence','recover']:
                setattr(self.moisture_solver,attr,getattr(self.solver,attr))
        self._static_fields()
        self.column_projector = None
        if params.moisture_mass_balance:
            from .column_mass import ColumnMassProjection
            self.column_projector = ColumnMassProjection(self.g.elev, self.g.dx_m)
            if params.moisture_mass_tracer:
                self.moisture_solver.column_mass=self.column_projector.mass

    # ------------------------------------------------------------------ static
    def _static_fields(self):
        g, p = self.g, self.p
        dx = g.dx_m
        land = g.land.astype(float)
        cells_per_100km = 100.0 / g.cell_km
        th = np.radians(p.north_bearing)

        def d_east(a):
            """Derivative per cell toward true east (the map's right when north is up)."""
            return np.cos(th) * np.gradient(a, axis=1) + np.sin(th) * np.gradient(a, axis=0)
        # which side of a landmass an ocean cell lies on: >0 => land to the east
        # (a continent's WEST coast), <0 => land to the west (EAST coast)
        # e12: current_scale_km sets how far away a coast is felt (the Kuroshio
        # warms the sea south of Japan with China 800 km to the west)
        Ls = ndi.gaussian_filter(land, p.current_scale_km / 100.0 * cells_per_100km)
        gx = d_east(Ls) * cells_per_100km
        self.side = np.clip(gx / (0.08 * 250.0 / p.current_scale_km), -1, 1) * (~g.land)
        self.side = ndi.gaussian_filter(self.side, 1.0 * cells_per_100km)
        self.tropical_open = None
        if p.tropical_storms > 0:
            # e47: tropical cyclones and monsoon depressions grow over open
            # warm ocean; narrow seas ringed by land (the Red Sea, the Persian
            # Gulf, the Mediterranean) breed none though they are as warm:
            # desert air, shear and too little warm water. Sea share within
            # ~800 km: none at 0.3 or less, all from 0.6.
            share = gauss((~g.land).astype(float), TROPICAL_OPEN_KM / g.cell_km)
            self.tropical_open = np.clip((share - TROPICAL_OPEN[0]) / (TROPICAL_OPEN[1] - TROPICAL_OPEN[0]), 0.0, 1.0)
        self.sea_deep = None
        if p.sea_winter_mixing > 0 and p.winter_mixing_deep:
            # e50: winter overturning draws on stored heat only where the sea
            # is deep: the Mediterranean (~1,500 m) is 13-15 C below 100 m
            # all year and 14-17 C at the surface in January, the Black Sea
            # 8.5 and 8.5; the Yellow Sea, the Bohai and the North Sea are
            # 30-55 m shelves that follow the air (Bohai 2 C in January).
            # Overturning every enclosed sea (e19) warmed the Yellow Sea's and
            # the Sea of Japan's coasts into Korea's too-wet winters.
            if g.sea_depth is not None:
                depth = g.sea_depth
            else:
                coast_km = ndi.distance_transform_edt(~g.land) * g.cell_km
                depth = DEEP_SEA_M[0] + (DEEP_SEA_M[1] - DEEP_SEA_M[0]) * np.clip(
                    (coast_km - SHELF_KM[0]) / (SHELF_KM[1] - SHELF_KM[0]), 0.0, 1.0)
            self.sea_deep = np.clip((depth - DEEP_SEA_M[0]) / (DEEP_SEA_M[1] - DEEP_SEA_M[0]), 0.0, 1.0)
        self.shelf_share = None
        self.sst_record = None          # diagnostics: {day: the sea surface each step uses} when set to a dict
        self.heat_record = None         # optional final-year surface relaxation inputs; never fed back
        if p.shelf_air_coupling > 0:
            # e64: the shelf share of each sea cell (e50's depth rule, inverted)
            if g.sea_depth is not None:
                depth = g.sea_depth
            else:
                coast_km = ndi.distance_transform_edt(~g.land) * g.cell_km
                depth = DEEP_SEA_M[0] + (DEEP_SEA_M[1] - DEEP_SEA_M[0]) * np.clip(
                    (coast_km - SHELF_KM[0]) / (SHELF_KM[1] - SHELF_KM[0]), 0.0, 1.0)
            self.shelf_share = np.where(g.land, 0.0, 1.0 - np.clip((depth - DEEP_SEA_M[0]) / (DEEP_SEA_M[1] - DEEP_SEA_M[0]), 0.0, 1.0))
        self.shelf_deep = None
        if p.shelf_warm_currents > 0:
            # e56: the deep-sea share of each cell (as e50 measures it), for the
            # warm boundary currents that run along the slope, not the shelf
            if g.sea_depth is not None:
                depth = g.sea_depth
            else:
                coast_km = ndi.distance_transform_edt(~g.land) * g.cell_km
                depth = DEEP_SEA_M[0] + (DEEP_SEA_M[1] - DEEP_SEA_M[0]) * np.clip(
                    (coast_km - SHELF_KM[0]) / (SHELF_KM[1] - SHELF_KM[0]), 0.0, 1.0)
            self.shelf_deep = np.clip((depth - DEEP_SEA_M[0]) / (DEEP_SEA_M[1] - DEEP_SEA_M[0]), 0.0, 1.0)
        self.gyre = None
        if p.current_gyre > 0:
            # e42: a cold west-coast current is the eastern limb of a
            # subtropical gyre and carries water down from the westerlies; a
            # sea shut off poleward before ~30 deg has none (the Arabian Sea
            # stops at 25 N, the Bay of Bengal at 22 N; the side measure gave
            # the sea off western India California's -6 C). Open to 40 deg or
            # beyond: the full current; smoothed over the current's scale.
            reach = g.sea_reach if g.sea_reach is not None else self._sea_reach()
            fed = np.clip((reach - GYRE_LAT[0] * self.f_band) / ((GYRE_LAT[1] - GYRE_LAT[0]) * self.f_band), 0.0, 1.0)
            sea = (~g.land).astype(float)
            sig = p.current_scale_km / g.cell_km
            self.gyre = gauss(fed * sea, sig) / np.maximum(gauss(sea, sig), 1e-6)
        # broad "which side of the ocean basin" field over land AND sea: >0 on
        # and off continents' west coasts, <0 on and off their east coasts
        Lb = ndi.gaussian_filter(land, 4.0 * cells_per_100km)
        gb = ndi.gaussian_filter(d_east(Lb) * cells_per_100km, 2.0 * cells_per_100km)
        self.basin_side = np.clip(gb / max(np.abs(gb).max(), 1e-9) * 2.0, -1, 1)
        # e23: land share the westerlies have crossed over ~5,000 km (Earth:
        # the real world's, WorldClim; other grids: their own land along the
        # westerlies' upwind direction, the off-grid share beyond the edge)
        self.deep_land = None
        self.sea_annual = None          # e28: built on first use (needs the sea-surface terms)
        if p.continental_depth > 0 or p.edge_continental_drying > 0:
            self.deep_land = g.chi_far_long if g.chi_far_long is not None else self._upwind_land(DEEP_FETCH_KM)
        # e31: poleward land that shallow cold air can reach (Earth: the real
        # world's, earth.pole_fetch; other grids: their own, with ridges as barriers)
        self.pole_land = None
        if p.continental_mean > 0:
            self.pole_land = g.chi_pole if g.chi_pole is not None else self._poleward_land(2000.0)
            if p.pole_frozen_sea > 0 and getattr(g, 'chi_pole_ice', None) is not None:
                # e129: a sea that freezes over in winter (Hudson Bay, Foxe Basin, the Kara Sea, Okhotsk)
                # feeds the cold pools like land: Hudson Bay makes eastern Canada colder than its land share
                self.pole_land = self.pole_land + p.pole_frozen_sea * g.chi_pole_ice
        # enclosure of seas (fraction of land within ~400 km)
        self.enclosure = np.clip((ndi.gaussian_filter(land, 4 * cells_per_100km) - 0.15) / 0.6, 0, 1)
        if p.sea_enclosure == "rays":
            # e3: a straight coast has land within 400 km on one side only and
            # is no inland sea (the disc measure warmed the cold-current waters
            # off Chile and California by up to 5 C); count the directions in
            # which land closes the sea within ~1,000 km instead
            self.enclosure = np.clip((enclosed_directions(g.land, 1000.0 / g.cell_km) - 0.55) / 0.35, 0, 1)
        elif p.sea_enclosure != "disc":
            raise ValueError(f"unknown sea_enclosure {p.sea_enclosure!r}")
        if self.shelf_share is not None and p.shelf_air_enclosed:
            # e64b: only shallow seas closed in by land (the Yellow Sea, the Bohai);
            # open shelves exchange their water with the ocean's currents
            self.shelf_share = self.shelf_share * self.enclosure
        # small water bodies (lakes, narrow bays): mostly land within ~120 km
        self.lakeness = np.clip((ndi.gaussian_filter(land, 1.2 * cells_per_100km) - 0.35) / 0.5, 0, 1) * (~g.land)
        # terrain slopes (m/m), east and north components, on a smoothed surface
        hs = ndi.gaussian_filter(g.elev, 0.5 * cells_per_100km)
        self.dhdx = np.gradient(hs, axis=1) / dx
        self.dhdy = -np.gradient(hs, axis=0) / dx
        if p.orographic_scheme == 'terrain-quadrature':
            from .orography import validate_terrain_samples
            samples = validate_terrain_samples(g.terrain_slopes, g.land.shape)
            # The resolved lee term uses the same fine terrain decomposition.
            self.dhdx = np.sum(samples[0]*samples[2], axis=0)
            self.dhdy = np.sum(samples[1]*samples[2], axis=0)
        # wind slow-down over high/rough ground
        # resolution-independent: highest ground within ~28 km (one calibration cell)
        emax = ndi.maximum_filter(g.elev_max, size=max(1, int(round(28.0 / g.cell_km))))
        self.drag = 1.0 / (1.0 + p.terrain_drag * (emax / 1000.0) ** 2)
        self.conv_sigma = 28.0 / g.cell_km
        # e34: sub-grid relief (km), the cell's highest minus its mean ground, on land
        self.subgrid_relief = np.where(g.land, np.maximum(g.elev_max - g.elev, 0.0), 0.0) / 1000.0
        self.lat = g.lat
        # e72: high plateaus upwind of each meridian (column): how much plateau, and the
        # latitudes of its equatorward and poleward edges, carried downwind with
        # e-folding storm_plateau_km (westerlies blow from lower columns; retrograde
        # spin reverses them)
        self.plateau_steer = None
        if self.p.storm_plateau > 0:
            hi = g.land & (ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), 150.0 / g.cell_km, mode="nearest") > self.p.storm_plateau_m)
            alat = np.abs(g.lat)
            n = hi.sum(axis=0).astype(float)
            lo_edge = np.array([np.percentile(alat[hi[:, j], j], 10) if n[j] else 0.0 for j in range(hi.shape[1])])
            hi_edge = np.array([np.percentile(alat[hi[:, j], j], 90) if n[j] else 0.0 for j in range(hi.shape[1])])
            decay = np.exp(-g.cell_km / self.p.storm_plateau_km)
            order = range(hi.shape[1] - 1, -1, -1) if self.p.retrograde else range(hi.shape[1])
            S = np.zeros(hi.shape[1]); E = np.zeros(hi.shape[1]); P = np.zeros(hi.shape[1]); s_, e_, p_ = 0.0, 0.0, 0.0
            for j in order:
                s_ = n[j] + decay * s_; e_ = n[j] * lo_edge[j] + decay * e_; p_ = n[j] * hi_edge[j] + decay * p_
                S[j], E[j], P[j] = s_, e_, p_
            area = S * g.cell_km ** 2
            prof = getattr(g, "plateau_profile", None)
            if self.p.storm_plateau_global and prof is not None and abs(prof["height"] - self.p.storm_plateau_m) < 1e-6:
                # e72c: carry the global 0.5-degree plateau ring downwind (twice round
                # for the wrap) at the region's mid-latitude spacing, then read it at
                # each column's longitude
                L = len(prof["lon"]); dx = 111.2 * 0.5 * max(np.cos(np.radians(float(np.mean(np.abs(g.lat))))), 0.1)
                dec = np.exp(-dx / self.p.storm_plateau_km)
                ring = range(2 * L - 1, -1, -1) if self.p.retrograde else range(2 * L)
                Sg = np.zeros(L); Eg = np.zeros(L); Pg = np.zeros(L); s_, e_, p_ = 0.0, 0.0, 0.0
                for k in ring:
                    q = k % L
                    s_ = prof["area"][q] + dec * s_; e_ = prof["area"][q] * prof["edge"][q] + dec * e_; p_ = prof["area"][q] * prof["top"][q] + dec * p_
                    Sg[q], Eg[q], Pg[q] = s_, e_, p_
                col = ((np.asarray(g.column_lon) - prof["lon"][0]) % 360.0) / 0.5
                lo = np.floor(col).astype(int) % L; hi_ = (lo + 1) % L; w = col - np.floor(col)
                pick = lambda a: a[lo] * (1 - w) + a[hi_] * w
                area, Ec, Pc = pick(Sg), pick(Eg), pick(Pg)
                S = area / g.cell_km ** 2; E = Ec / g.cell_km ** 2; P = Pc / g.cell_km ** 2
            with np.errstate(invalid="ignore", divide="ignore"):
                self.plateau_steer = dict(strength=1.0 - np.exp(-area / self.p.storm_plateau_area_km2),
                                          edge=np.where(S > 0, E / np.maximum(S, 1e-12), 0.0),
                                          top=np.where(S > 0, P / np.maximum(S, 1e-12), 0.0),
                                          sign=np.sign(np.where(np.abs(g.lat.mean(axis=0)) > 0, g.lat.mean(axis=0), 1.0)))
        # e85: the summer ITCZ reaches further poleward where a high plateau lies directly poleward (the Tibetan
        # plateau anchors the South Asian monsoon trough near 25 N; Africa, with none, keeps its rain belt near
        # 10-15 N). Anchor per column = 1 - exp(-A / itcz_plateau_area_km2), A = plateau area (land above
        # storm_plateau_m, smoothed ~150 km) within a Gaussian of itcz_plateau_lon_deg in longitude (no downwind carry).
        self.itcz_anchor = None
        if self.p.itcz_plateau_gain > 0:
            h_anchor = self.p.itcz_plateau_m if self.p.itcz_plateau_m > 0 else self.p.storm_plateau_m      # e87
            prof = getattr(g, "plateau_profile", None)
            if (prof is None or abs(prof["height"] - h_anchor) > 1e-6) and getattr(g, "plateau_profile_for", None) is not None:
                prof = g.plateau_profile_for(h_anchor)
            if prof is not None and getattr(g, "column_lon", None) is not None and abs(prof["height"] - h_anchor) < 1e-6:
                sig = self.p.itcz_plateau_lon_deg / 0.5
                A = ndi.gaussian_filter1d(np.asarray(prof["area"], float), sig, mode="wrap") * np.sqrt(2 * np.pi) * sig
                col = ((np.asarray(g.column_lon) - prof["lon"][0]) % 360.0) / 0.5; L = len(prof["lon"])
                lo = np.floor(col).astype(int) % L; w = col - np.floor(col); A = A[lo] * (1 - w) + A[(lo + 1) % L] * w
            else:
                hi = g.land & (ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), 150.0 / g.cell_km, mode="nearest") > h_anchor)
                lat_band = (np.abs(g.lat) >= 15 * self.f_band) & (np.abs(g.lat) <= 60 * self.f_band)
                per_col = (hi & lat_band).sum(axis=0) * g.cell_km ** 2
                sig = self.p.itcz_plateau_lon_deg * 111.2 * max(np.cos(np.radians(float(np.mean(np.abs(g.lat))))), 0.1) / g.cell_km
                A = ndi.gaussian_filter1d(per_col.astype(float), max(sig, 1e-6), mode="nearest") * np.sqrt(2 * np.pi) * sig
            self.itcz_anchor = 1.0 - np.exp(-np.maximum(A, 0.0) / self.p.itcz_plateau_area_km2)
        self.col_sigma = 300.0 / g.cell_km
        # coastal upwelling geometry (e1): the offshore direction (map frame,
        # x right / y up) of sea cells near land and how close they are
        Lc = ndi.gaussian_filter(land, 1.0 * cells_per_100km)
        cx, cy = np.gradient(Lc, axis=1), -np.gradient(Lc, axis=0)       # toward land
        norm = np.hypot(cx, cy)
        ok = norm > 1e-3 / max(cells_per_100km, 1e-9)
        self.offshore = (np.where(ok, -cx / np.maximum(norm, 1e-12), 0.0),
                         np.where(ok, -cy / np.maximum(norm, 1e-12), 0.0))
        sea_dist = ndi.distance_transform_edt(~g.land) * g.cell_km
        self.upwelling_weight = np.where(g.land, 0.0, np.exp(-sea_dist / UPWELLING_KM)) * ok
        # An all-land EDT has no sea source; its outside-grid indices must
        # never create marine relaxation or drying from a land temperature.
        self.inflow_enabled = p.inflow_gain > 0 and bool(np.any(~g.land))
        if self.inflow_enabled:
            # e91: distance inland, its direction and the nearest sea cell (for that sea's temperature)
            land_km, near = ndi.distance_transform_edt(g.land, return_indices=True)
            land_km = land_km * g.cell_km; smooth_km = ndi.gaussian_filter(land_km, 1.0)
            gy, gx = np.gradient(smooth_km); norm = np.maximum(np.hypot(gx, gy), 1e-9)
            self.inflow_dir = (gx / norm, -gy / norm)          # grid east, grid north (rows run south)
            self.inflow_reach = np.where(g.land, np.exp(-land_km / p.inflow_km), 0.0)
            self.inflow_near = (near[0], near[1])
        # e4: sub-grid marine air on coasts under a subtropical inversion
        # (Rahn & Garreaud 2010; Iacobellis & Cayan 2013): the share of each
        # land cell within sea-breeze reach of the sea (cell mean of
        # exp(-d / reach), the coast taken one cell width from the centre of
        # the first land row) on ground the marine layer can reach: below the
        # inversion and behind no crest above it (lowest crest on any path
        # from the sea; crests from the cells' mean and highest ground)
        self.trace_cells = None          # (rows, cols) at which run() records the rain step (diagnostics)
        self.marine_geom = None
        if p.marine_layer > 0:
            L, D = p.marine_reach_km, g.cell_km
            a = np.maximum(ndi.distance_transform_edt(g.land) * D - D, 0.0)
            reach = (L / D) * (np.exp(-a / L) - np.exp(-(a + D) / L))
            barrier = np.where(g.land, g.elev + 0.5 * (np.maximum(g.elev_max, g.elev) - g.elev), 0.0)
            crest = lowest_crest_from_sea(g.land, barrier)
            up = ndi.minimum_filter(np.where(np.isfinite(crest), crest, 1e9), size=3, mode="nearest")
            z_test = np.maximum(np.minimum(up, crest), g.elev)
            below = 1.0 / (1.0 + np.exp(-(p.marine_inversion_m - z_test) / MARINE_SOFTNESS_M))
            self.marine_geom = np.where(g.land, reach * below, 0.0)
        # e5: boundary-layer friction for the pressure-driven wind (smoothed
        # across coasts over ~100 km)
        self.bl_drag = ndi.gaussian_filter(np.where(g.land, p.bl_drag_land, p.bl_drag_ocean), cells_per_100km,
                                           mode="nearest")
        # e57: land share over the ~300 km a surface wind takes to adjust to
        # the rougher ground (internal boundary layer)
        self.land_friction = (ndi.gaussian_filter(land, LAND_FRICTION_KM / g.cell_km, mode="nearest")
                              if max(p.zonal_land_friction, p.heat_land_friction, p.water_land_friction) > 0 else None)
        # e4b: land fraction at the scale of continents (summer trade weakening)
        self.land_broad = ndi.gaussian_filter(land, 1500.0 / g.cell_km, mode="nearest") if p.trade_land > 0 else None
        # e3: ocean basins at the scale of the subtropical highs
        self._eddy_w = None   # e100
        self.ocean_basin = (ndi.gaussian_filter(1.0 - land, p.subtropical_high_scale_km / g.cell_km)
                            if p.subtropical_high > 0 else None)

    # ------------------------------------------------------------------ helpers
    def _subsidence(self, phi_h, s, phi_i=None):
        """Relative sinking under the subtropical highs (the band around the
        Hadley edge, asymmetric across ocean basins, stronger in summer)."""
        p, lat = self.p, self.lat
        sub = np.exp(-((lat - phi_h) / (p.subsidence_width * self.synoptic_scale)) ** 2)
        if p.subsidence_branch > 0 and phi_i is not None:
            # e70: the Hadley cell's air sinks along its whole descending
            # branch, from a few degrees poleward of the ITCZ to the cell's
            # edge (the 15-30 N dry belt: Sahara, Arabia, Thar), not only in a
            # band at the edge. A plateau of sinking ramps up over 5 deg from
            # ITCZ + gap and holds to the Hadley edge, where the band takes over.
            start = phi_i + p.subsidence_branch_gap
            plateau = np.clip((lat - start) / (5.0 * self.f_band), 0.0, 1.0) * (lat <= phi_h)
            sub = np.maximum(sub, p.subsidence_branch * plateau)
        # subtropical highs sink hardest over the eastern side of ocean
        # basins on a prograde planet (dry west coasts: California,
        # Sahara coast); the asymmetry flips for retrograde spin
        asym = (-1.0 if p.retrograde else 1.0) * p.subsidence_asym * self.basin_side
        sub = sub * np.clip(1.0 + asym, 0.0, 2.0)
        # v7: the summer highs are the strong ones (monsoon heating next
        # door drives their sinking: Rodwell & Hoskins 2001)
        if p.subsidence_summer > 0:
            sub = sub * (1.0 + p.subsidence_summer * s)
        return sub

    def _lat_mean(self, field):
        """Mean of a field over the grid's 1-degree latitude bands, mapped back
        onto the grid (the latitude's own mean in this domain)."""
        if not hasattr(self, "_lat_bins"):
            b = np.floor(self.lat).astype(int)
            b -= b.min()
            self._lat_bins = b
            self._lat_count = np.maximum(np.bincount(b.ravel()), 1)
        b = self._lat_bins
        return (np.bincount(b.ravel(), weights=field.ravel(), minlength=len(self._lat_count))
                / self._lat_count)[b]

    def _zonal_sea(self, lat, d):
        p = self.p
        T = self.z.sea(lat, d, p.sst_offset, p.sst_damping, p.sst_damping_lat, p.sst_tropical, p.sst_tropical_lat, p.sst_damping_ocean, p.sst_ocean_offset, p.sst_ocean_lat0, p.sst_ocean_lat1)
        if p.sst_zonal_obs > 0:
            # e138: the zonal energy balance's sea (with one global offset, -4.4 C) ran the Southern Ocean 4-6 C
            # too cold in winter (50 S: 1.2 C vs WOA18 5.5): the offset was fitted where large warm-current terms
            # (subpolar drift 9 C) hide it, and the south has no subpolar gyre. Take the observed zonal mean at
            # the real latitude and season instead (latitude scaled with the tilt, e137).
            from .earth import zonal_sst
            south = getattr(p, "ebm_land", "") == "earth_mirrored"
            lat_real = (-1.0 if south else 1.0) * np.asarray(lat, float) / self.f_band
            eday = 354.5 + (d - p.winter_solstice_day) / p.year_days * 365.25 + (365.25 / 2 if south else 0.0)
            obs = zonal_sst(lat_real, (eday / 365.25 * 12.0 - 0.5) % 12.0)
            if obs is not None:
                w = p.sst_zonal_obs
                if p.sst_zonal_obs_lat1 > p.sst_zonal_obs_lat0:
                    # e138b: only poleward, where the EBM sea is too cold (a uniform blend warmed the tropics)
                    w = w * np.clip((np.abs(lat_real) - p.sst_zonal_obs_lat0)
                                    / (p.sst_zonal_obs_lat1 - p.sst_zonal_obs_lat0), 0.0, 1.0)
                T = (1.0 - w) * T + w * obs
        return T

    def _sea_annual_field(self):
        """e28: annual-mean temperature of the nearby sea (its currents included,
        its land-driven seasonal pull excluded), spread onto land over ~400 km;
        NaN where there is too little sea within reach."""
        p, g = self.p, self.g
        days = np.linspace(0.0, p.year_days, 24, endpoint=False)
        sst = np.mean([self.sst(d, self._zonal_sea(self.lat, d), self._zonal_sea(self.lat, d))
                       for d in days], axis=0)
        sea = (~g.land).astype(float)
        sig = MARITIME_KM / g.cell_km
        num, den = gauss(np.where(g.land, 0.0, sst), sig), gauss(sea, sig)
        return np.where(den > 0.02, num / np.maximum(den, 1e-6), np.nan)

    def season_index(self, day, lag=30.0):
        """+1 at (lagged) mid-summer, -1 at mid-winter."""
        p = self.p
        return -np.cos(2 * np.pi * (day - p.winter_solstice_day - lag) / p.year_days)

    def _observed_fall(self, d):
        """e140: the observed poleward sea-level pressure fall on this grid at day d (None off Earth grids)."""
        f = getattr(self.g, "obs_slp_fall", None)
        if f is None:
            return None
        p = self.p
        mpos = ((d - p.winter_solstice_day) / p.year_days * 12.0 + 12.0 - 0.838) % 12.0   # 0 = mid-January (solstice + 25.5 d)
        m0 = int(np.floor(mpos)); a = mpos - m0
        return (1.0 - a) * f[m0 % 12] + a * f[(m0 + 1) % 12]

    def zonal_wind(self, s):
        p, lat = self.p, self.lat
        hr = self.hadley_scale
        if p.itcz_shift_ocean >= 0:
            # e55: the ITCZ follows the heating: over broad summer land the
            # monsoon trough runs far poleward (25 N over north India in July)
            # while over open ocean it stays near 5-10 N (the Atlantic and
            # eastern Pacific in July). One planet-wide latitude (20.6 N in
            # July) put the Caribbean under southern trades and left north
            # India's monsoon trough too far south.
            broad = self.land_broad if self.land_broad is not None else ndi.gaussian_filter(self.g.land.astype(float), 1500.0 / self.g.cell_km, mode="nearest")
            phi_i = (p.itcz_mean + (p.itcz_shift_ocean + (p.itcz_shift - p.itcz_shift_ocean) * broad) * s) * hr
        else:
            phi_i = (p.itcz_mean + p.itcz_shift * s) * hr
        if p.itcz_mean_land > -90:
            # e106: the ocean ITCZ sits near 5-7 N all year (the warm pool and
            # the cold tongues), but over land the rain belt's annual mean
            # follows the sun about the equator (Congo, Amazon ~0-3 S): one
            # planet-wide 7 N mean brought West Africa's rains a month early
            # and kept them a month late, and reached the southern Amazon and
            # southern Congo two months late (r51: 3-4 C too warm before the
            # rains, Sahel and Burkina 4-5 C too cold in May-June)
            broad = self.land_broad if self.land_broad is not None else ndi.gaussian_filter(self.g.land.astype(float), 1500.0 / self.g.cell_km, mode="nearest")
            phi_i = phi_i + (p.itcz_mean_land - p.itcz_mean) * broad * hr
        if getattr(self, '_s_land', None) is not None:
            # e134: over a broad continent the rain belt answers the land's heating within weeks (the West African
            # rains peak in August and are gone from the Sahel by October); the ocean's 6-week lag kept the belt
            # at 16 N in October and the Sahel raining into October once the Gulf of Guinea was warm (W20)
            broad = self.land_broad if self.land_broad is not None else ndi.gaussian_filter(self.g.land.astype(float), 1500.0 / self.g.cell_km, mode="nearest")
            s_l = self._s_land
            if p.itcz_land_sharp != 1.0 and s_l > 0:
                s_l = s_l ** p.itcz_land_sharp          # e136: hold south, then jump
            phi_i = phi_i + p.itcz_shift * (s_l - s) * broad * hr
        if self.itcz_anchor is not None and s > 0:
            phi_i = phi_i + p.itcz_plateau_gain * self.itcz_anchor * s * hr      # e85 (summer only)
        phi_h = (p.hadley_edge + p.hadley_shift * s) * hr
        # e185: in winter the westerlies reach further poleward (r69: 2.9 m/s at 55 N in January and polar easterlies
        # from 57.6 N, so the BC coast had offshore winter winds and a quarter of its winter rain)
        wid = p.westerly_winter_width * max(-s, 0.0)
        if p.westerly_winter_sea and wid > 0:
            # e185b: only over the oceans (Aleutian/Icelandic lows); the continents keep their winter northerlies
            # (e185 alone warmed Hudson Bay, N Ontario and East Greenland 17-24 %)
            lb = self.land_broad if self.land_broad is not None else ndi.gaussian_filter(self.g.land.astype(float), 1500.0 / self.g.cell_km, mode="nearest")
            if p.westerly_winter_ice > 0 and getattr(self, '_lb_ice', None) is not None:
                lb = self._lb_ice                              # e185f: frozen sea counts as land
            if p.westerly_winter_upwind_km > 0:
                # e185d: the land share upwind (west; east if retrograde), not just around the cell
                th = np.radians(p.north_bearing)
                L = (p.westerly_winter_upwind_km / self.g.cell_km) * (-1.0 if p.retrograde else 1.0)
                lb = np.maximum(lb, ndi.shift(lb, (L * np.sin(th), L * np.cos(th)), order=1, mode="nearest"))
            wid = wid * (1.0 - lb)
            if p.westerly_winter_land_max < 1.0:
                wid = wid * np.clip((p.westerly_winter_land_max - lb) / 0.15, 0.0, 1.0)   # e185f
        phi_p = phi_h + (30.0 + wid) * self.f_band
        if p.westerly_winter_max_lat < 90.0 and np.any(wid > 0):
            # e185c: the widening stops at the lows (e185b dried East Greenland at 69 N with offshore westerlies)
            phi_p0 = phi_h + 30.0 * self.f_band
            phi_p = np.maximum(phi_p0, np.minimum(phi_p, p.westerly_winter_max_lat * self.f_band))
        u = np.zeros_like(lat)
        v = np.zeros_like(lat)
        # northern trades (e4b: weaker over big land masses in summer, where
        # heat lows and monsoon inflow replace them)
        trade = p.trade_speed
        if p.trade_land > 0:
            trade = trade * (1.0 - p.trade_land * max(s, 0.0) * self.land_broad)
        m = (lat >= phi_i) & (lat < phi_h)
        xi = (lat - phi_i) / (phi_h - phi_i)
        u = np.where(m, -trade * np.sin(np.pi * xi), u)
        v = np.where(m, -0.35 * trade * np.sin(np.pi * xi), v)
        w = p.monsoon_westerly
        if w > 0 and p.monsoon_pressure_hpa > 0:
            # e55b: trades blow because pressure rises toward the subtropical
            # high poleward. Where the model's own pressure falls poleward
            # instead (a summer heat low beyond: the Arabian Sea and Bay of
            # Bengal in July, 2.8 hPa per 1,000 km, reanalysis 5.5) the flow
            # turns westerly; where it rises (the Coral Sea, the Caribbean)
            # the trades stay. Last step's pressure, smoothed over 500 km.
            last = getattr(self, "last_pres", None)
            if last is None:
                w = 0.0
            else:
                cell = self.g.cell_km
                fall = np.sign(lat) * np.gradient(ndi.gaussian_filter(last, 500.0 / cell, mode="nearest"), axis=0) * 10.0 / cell
                if p.monsoon_obs_pressure > 0 and getattr(self, "_obs_fall", None) is not None:
                    fall = (1.0 - p.monsoon_obs_pressure) * fall + p.monsoon_obs_pressure * self._obs_fall   # e140
                w = p.monsoon_westerly * np.clip(fall / p.monsoon_pressure_hpa, 0.0, 1.0)
                if p.monsoon_westerly_floor > 0:
                    # e109: the turning of cross-equatorial air is Coriolis, not
                    # the heat low; a 2,500 km region map that does not reach
                    # the low that draws the flow (Somalia: Arabia and India off
                    # the map, poleward fall ~0) kept the trades as easterlies
                    # onto the coast in July (8 m/s; 3,800 mm against 460)
                    w = np.maximum(w, p.monsoon_westerly * p.monsoon_westerly_floor)
        if p.trade_heat_low > 0 and p.monsoon_pressure_hpa > 0 and getattr(self, "last_pres", None) is not None:
            # e83: trades blow because pressure rises toward the subtropical high
            # poleward. Where the model's pressure falls poleward instead (a heat
            # low beyond: India and Bengal in April-May, the Sahara in summer)
            # the imposed north-east trades kept Bengal under dry northerlies until
            # June; weaken them so the pressure-driven inflow takes over.
            cell = self.g.cell_km
            fall_t = np.sign(lat) * np.gradient(ndi.gaussian_filter(self.last_pres, 500.0 / cell, mode="nearest"), axis=0) * 10.0 / cell
            if p.trade_obs_pressure > 0 and getattr(self, "_obs_fall", None) is not None:
                fall_t = (1.0 - p.trade_obs_pressure) * fall_t + p.trade_obs_pressure * self._obs_fall   # e140
            keep = 1.0 - p.trade_heat_low * np.clip(fall_t / p.monsoon_pressure_hpa, 0.0, 1.0)
            north_trades = (lat >= phi_i) & (lat < phi_h)
            u = np.where(north_trades, u * keep, u)
            v = np.where(north_trades, v * keep, v)
            self._trade_keep = keep
        tan_in = np.tan(np.radians(p.cross_isobar_deg))
        if p.monsoon_westerly > 0:
            # e55: trades that cross the equator toward an ITCZ in the other
            # hemisphere are turned by the reversed Coriolis force into
            # monsoon westerlies (the Somali jet and the south-west monsoon
            # over the Arabian Sea, 7 m/s in July against 2.6 in r39), still flowing
            # toward the trough across the isobars at the boundary layer's
            # angle, never slower than the trades' own inflow (5 m/s northward
            # against 2.3)
            cross = m & (lat < 0) & (phi_i < 0)
            turned = trade * np.sin(np.pi * np.clip(lat / np.minimum(phi_i, -1e-6), 0, 1))
            u = np.where(cross, (1 - w) * u + w * turned, u)
            v = np.where(cross, (1 - w) * v - w * np.maximum(-v, tan_in * turned), v)
        # southern trades (only reached if the padding goes that far south)
        phi_hs = -(p.hadley_edge - p.hadley_shift * s) * hr
        m = (lat < phi_i) & (lat > phi_hs)
        xi = (phi_i - lat) / (phi_i - phi_hs)
        u = np.where(m, -p.trade_speed * np.sin(np.pi * xi), u)
        v = np.where(m, 0.35 * p.trade_speed * np.sin(np.pi * xi), v)
        if p.trade_heat_low > 0 and getattr(self, "_trade_keep", None) is not None:
            u = np.where(m, u * self._trade_keep, u)          # e83, southern trades
            v = np.where(m, v * self._trade_keep, v)
        if p.monsoon_westerly > 0:
            cross = m & (lat > 0) & (phi_i > 0)
            turned = p.trade_speed * np.sin(np.pi * np.clip(lat / np.maximum(phi_i, 1e-6), 0, 1))
            u = np.where(cross, (1 - w) * u + w * turned, u)
            v = np.where(cross, (1 - w) * v + w * np.maximum(v, tan_in * turned), v)
        # westerlies (stronger in winter)
        m = (lat >= phi_h) & (lat < phi_p)
        xi = (lat - phi_h) / (phi_p - phi_h)
        if p.westerly_winter_core and np.any(wid > 0):
            # e185g: the unwidened profile to its peak, the widening stretches only the poleward half
            mid0 = phi_h + 15.0 * self.f_band
            xi = np.where(lat < mid0, (lat - phi_h) / (30.0 * self.f_band),
                          0.5 + 0.5 * (lat - mid0) / np.maximum(phi_p - mid0, 1e-6))
        uw = p.westerly_speed * (1 - 0.25 * s)
        u = np.where(m, uw * np.sin(np.pi * xi), u)
        v = np.where(m, 0.15 * uw * np.sin(np.pi * xi), v)
        # polar easterlies
        m = lat >= phi_p
        phi_pe = phi_h + 30.0 * self.f_band if p.westerly_winter_polar_fixed else phi_p    # e185e
        xi = np.clip((lat - phi_pe) / (30.0 * self.f_band), 0, 1)
        u = np.where(m, -p.polar_speed * np.sin(np.pi * xi), u)
        v = np.where(m, -0.3 * p.polar_speed * np.sin(np.pi * xi), v)
        if np.any(lat < np.minimum(phi_hs, 0.0)):
            # Padding can reach the southern extratropics. Its belts have
            # the opposite season and meridional direction to the north;
            # retain the original northern fields, including on mixed grids.
            phi_ps = phi_hs - 30.0 - p.westerly_winter_width * max(s, 0.0)
            m = (lat < 0.0) & (lat <= phi_hs) & (lat > phi_ps)
            xi = (phi_hs - lat) / (phi_hs - phi_ps)
            uw_s = p.westerly_speed * (1.0 + 0.25 * s)
            u = np.where(m, uw_s * np.sin(np.pi * xi), u)
            v = np.where(m, -0.15 * uw_s * np.sin(np.pi * xi), v)
            m = (lat < 0.0) & (lat <= phi_ps)
            xi = np.clip((phi_ps - lat) / 30.0, 0.0, 1.0)
            u = np.where(m, -p.polar_speed * np.sin(np.pi * xi), u)
            v = np.where(m, 0.3 * p.polar_speed * np.sin(np.pi * xi), v)
        if p.zonal_land_friction > 0:
            # e57: the belts are the sea's surface winds. Over land the rougher
            # ground slows them (NCEP January surface westerlies 1-2 m/s over
            # Iberia, central Europe and the US Midwest against 7-8 in r39,
            # which carried winter Atlantic water far into Iberia and the
            # Great Basin); the pressure-driven part already has its land drag
            f = 1.0 - p.zonal_land_friction * self.land_friction
            u, v = u * f, v * f
        if p.retrograde:
            u = -u
        if p.north_bearing % 360.0:     # true east/north -> map right/up
            th = np.radians(p.north_bearing)
            u, v = u * np.cos(th) + v * np.sin(th), -u * np.sin(th) + v * np.cos(th)
        return u, v, phi_i, phi_h

    def thermal_wind(self, T_anom):
        """Friction-turned geostrophic wind around thermal highs and lows."""
        p, g = self.p, self.g
        sig = p.monsoon_scale_km / g.cell_km
        Ta = gauss(T_anom, sig)
        gx = np.gradient(Ta, axis=1) / g.dx_m          # toward warm = toward low pressure
        gy = -np.gradient(Ta, axis=0) / g.dx_m
        k = p.monsoon_strength * 3.0e5
        a = np.deg2rad(90.0 - p.cross_isobar_deg) * np.clip(np.abs(self.lat) / 12.0, 0, 1)
        if p.retrograde:
            a = -a
        ca, sa = np.cos(a), np.sin(a)
        u = k * (gx * ca + gy * sa)                       # clockwise turn (NH prograde)
        v = k * (-gx * sa + gy * ca)
        return u, v

    def pressure_wind(self, T_anom):
        """e5: surface wind from a sea-level pressure diagnosed from the
        temperature anomaly (warm air, low pressure), as in CLIMBER-2/X:
        p = -(slp_large * G_L(T*) + slp_local * (G_l(T*) - G_L(T*))), a
        planetary-wave scale (~2 hPa/K, Blinova) and a boundary-layer scale
        (sea breezes, heat lows); then the mixed-layer momentum balance
        f k x U + eps U = -grad p / rho (Stevens et al. 2002; Back & Bretherton
        2009): cross-isobar angle atan(eps / f) from the surface friction (sea
        ~20 deg, land ~45 deg at 40 deg latitude), regular at the equator."""
        p, g = self.p, self.g
        if p.cold_dome_share > 0:
            # e179: a winter cold dome over land is shallow (1-2 km) and ends at the ranges that dam it: the BC
            # and Yukon interior high does not cross the Coast Mountains, so the coast lies in the Aleutian low
            # (r68 bc_coast +7.6 hPa in Dec-Feb, winter rain a quarter of observed). That share of the cold land
            # anomaly makes its pressure over cold_dome_km, not the planetary slp_scale_km.
            cold = np.where(g.land, np.minimum(T_anom, 0.0), 0.0) * p.cold_dome_share
            big = gauss(T_anom - cold, p.slp_scale_km / g.cell_km) + gauss(cold, p.cold_dome_km / g.cell_km)
        else:
            big = gauss(T_anom, p.slp_scale_km / g.cell_km)
        local = gauss(T_anom, p.slp_local_km / g.cell_km) - big
        pres = -100.0 * (p.slp_large * big + p.slp_local * local)              # Pa
        self.last_pres = pres                                                 # e10: highs dry the column
        px = np.gradient(pres, axis=1) / g.dx_m
        py = -np.gradient(pres, axis=0) / g.dx_m
        f = 2.0 * OMEGA * np.sin(np.radians(self.lat)) * (-1.0 if p.retrograde else 1.0)
        eps = self.bl_drag
        den = RHO_AIR * (eps ** 2 + f ** 2)
        return -(eps * px + f * py) / den, (f * px - eps * py) / den

    def subtropical_high_wind(self, s, phi_h):
        """e3: the subtropical highs are oceanic cells, not a zonal ridge
        (Rodwell & Hoskins 2001): pressure ~ ocean basin x a band around the
        Hadley edge. Their eastern flanks blow equatorward and onshore along
        west coasts (California, Chile, the Canaries, the Etesians), their
        western flanks poleward along east coasts (Gulf and East Asian summer
        southerlies). Friction-turned geostrophic wind as in thermal_wind;
        `subtropical_high` is about the peak speed in m/s."""
        p, g = self.p, self.g
        band = np.exp(-((self.lat - phi_h) / (p.subtropical_high_width * self.synoptic_scale)) ** 2)
        psi = band * self.ocean_basin * (1.0 + p.subtropical_high_seasonality * s)
        gx = -np.gradient(psi, axis=1) / g.dx_m            # toward low pressure
        gy = np.gradient(psi, axis=0) / g.dx_m
        k = p.subtropical_high * 2.5 * p.subtropical_high_scale_km * 1000.0
        a = np.deg2rad(90.0 - p.cross_isobar_deg) * np.clip(np.abs(self.lat) / 12.0, 0, 1)
        if p.retrograde:
            a = -a
        ca, sa = np.cos(a), np.sin(a)
        return k * (gx * ca + gy * sa), k * (-gx * sa + gy * ca)

    def _poleward_mean(self, field, fetch_km):
        """e119: field averaged toward the pole with an exponential memory of fetch_km (no barriers; beyond the
        grid the edge value). Sample coordinates and weights are cached per fetch."""
        g, p = self.g, self.p
        key = ('_pm', fetch_km)
        if getattr(self, '_pm_key', None) != key:
            th = np.radians(p.north_bearing)
            di, dj = -np.cos(th), np.sin(th)
            L = fetch_km / g.cell_km
            step = max(1.0, L / 30.0)
            ii, jj = np.mgrid[0:g.ny, 0:g.nx].astype(float)
            pts = []
            for k in range(1, int(4.0 * L / step) + 1):
                pts.append(([np.clip(ii + k * step * di, 0, g.ny - 1), np.clip(jj + k * step * dj, 0, g.nx - 1)],
                            np.exp(-k * step / L)))
            self._pm_key, self._pm_pts = key, pts
        acc = np.zeros((g.ny, g.nx)); wsum = 0.0
        for cc, w in self._pm_pts:
            acc += w * ndi.map_coordinates(field, cc, order=1); wsum += w
        return acc / wsum

    def _poleward_land(self, fetch_km):
        """Land share toward the pole (north on the map's bearing; the map is
        a northern-hemisphere one) that shallow cold air can reach: ground
        above 1,500 m passes exp(-excess / 1,000 m) per 50 km, as earth.pole_fetch;
        beyond the grid the edge's own land, or far_pole_land where set (the
        map's counterpart of the real globe's poleward land on Earth grids)."""
        g, p = self.g, self.p
        th = np.radians(p.north_bearing)
        di, dj = -np.cos(th), np.sin(th)                       # rows / columns per step toward the pole
        L = fetch_km / g.cell_km
        step = max(1.0, L / 60.0)
        ii, jj = np.mgrid[0:g.ny, 0:g.nx].astype(float)
        lf = g.land_frac.astype(float)
        trans_per_cell = np.exp(-np.maximum(np.where(g.land, g.elev, 0.0) - 1500.0, 0.0) / 1000.0 * (g.cell_km / 55.0))
        acc = np.zeros((g.ny, g.nx)); tr = np.ones((g.ny, g.nx)); wsum = 0.0
        for k in range(1, int(5.0 * L / step) + 1):
            ci, cj = ii + k * step * di, jj + k * step * dj
            cc = [np.clip(ci, 0, g.ny - 1), np.clip(cj, 0, g.nx - 1)]
            w = np.exp(-k * step / L)
            land_k = ndi.map_coordinates(lf, cc, order=1)
            if p.far_pole_land >= 0:
                inside = (ci >= 0) & (ci <= g.ny - 1) & (cj >= 0) & (cj <= g.nx - 1)
                land_k = np.where(inside, land_k, p.far_pole_land)
            acc += w * tr * land_k
            tr = tr * ndi.map_coordinates(trans_per_cell, cc, order=1) ** step
            wsum += w
        return acc / wsum

    def _descent(self, P):
        """e49 on a grid of its own: descent less ascent (descent_weight,
        ascent_weight) summed over this grid's land rain beyond DESCENT_RAIN0
        (mm/day), as earth.monsoon_descent."""
        g, p = self.g, self.p
        if getattr(self, "_descent_kernel", None) is None:
            L0, LX, Y0, LY = DESCENT_KM
            th = np.radians(p.north_bearing)
            r = int(np.ceil((L0 + 3.0 * LX) / g.cell_km))
            di, dj = np.mgrid[-r:r + 1, -r:r + 1].astype(float)          # source minus target, rows / columns
            east = (di * np.sin(th) + dj * np.cos(th)) * g.cell_km
            north = (-di * np.cos(th) + dj * np.sin(th)) * g.cell_km
            w = (descent_weight(east, -north, prograde=not p.retrograde) - ascent_weight(east, north)) * g.cell_km ** 2
            self._descent_kernel = w[::-1, ::-1]                         # correlation as a convolution
            self._descent_land = g.land & (np.abs(g.lat) <= DESCENT_LAT * self.f_band)
        from scipy.signal import fftconvolve
        heat = np.where(self._descent_land, np.maximum(P - DESCENT_RAIN0, 0.0), 0.0)
        return np.maximum(fftconvolve(heat, self._descent_kernel, mode="same"), 0.0)

    def _sea_reach(self):
        """e42 on a grid of its own: the latitude where the sea due poleward
        (north on the map's bearing) first meets land, as earth.sea_reach;
        past the grid's edge the sea is taken as open."""
        g, p = self.g, self.p
        th = np.radians(p.north_bearing)
        di, dj = -np.cos(th), np.sin(th)
        ii, jj = np.mgrid[0:g.ny, 0:g.nx].astype(float)
        lf = g.land_frac.astype(float)
        reach = np.full((g.ny, g.nx), 90.0)
        open_ = np.ones((g.ny, g.nx), bool)
        for k in range(1, int(np.hypot(g.ny, g.nx)) + 1):
            ci, cj = ii + k * di, jj + k * dj
            inside = (ci >= 0) & (ci <= g.ny - 1) & (cj >= 0) & (cj <= g.nx - 1)
            if not (inside & open_).any():
                break
            cc = [np.clip(ci, 0, g.ny - 1), np.clip(cj, 0, g.nx - 1)]
            hit = open_ & inside & (ndi.map_coordinates(lf, cc, order=1) >= 0.5)
            reach = np.where(hit, ndi.map_coordinates(g.lat, cc, order=1), reach)
            open_ &= ~hit
        return np.where(g.land, g.lat, reach)

    def _upwind_crest(self, fetch_km):
        """e52c: height (m) of the highest ground along the westerlies' upwind ray within fetch_km above each
        cell's own ground (0 where nothing upwind is higher). On-map ground only."""
        g, p = self.g, self.p
        th = np.radians(p.north_bearing)
        sgn = 1.0 if p.retrograde else -1.0
        dj, di = sgn * np.cos(th), sgn * np.sin(th)
        L = fetch_km / g.cell_km
        h = np.where(g.land, np.maximum(np.asarray(g.elev, float), 0.0), 0.0)
        ii, jj = np.mgrid[0:g.ny, 0:g.nx].astype(float)
        top = h.copy()
        for k in range(1, int(L) + 1):
            ci, cj = np.clip(ii + k * di, 0, g.ny - 1), np.clip(jj + k * dj, 0, g.nx - 1)
            top = np.maximum(top, ndi.map_coordinates(h, [ci, cj], order=1))
        return np.maximum(top - h, 0.0)

    def _upwind_land(self, fetch_km, field=None):
        """Land share along the westerlies' upwind direction (true west; east
        with reversed spin) with an exponential memory of fetch_km; beyond the
        grid the off-grid land share (chi_far) or the edge's own land."""
        g, p = self.g, self.p
        th = np.radians(p.north_bearing)
        sgn = 1.0 if p.retrograde else -1.0
        dj, di = sgn * np.cos(th), sgn * np.sin(th)            # columns / rows per step toward upwind
        L = fetch_km / g.cell_km
        step = max(1.0, L / 60.0)
        ii, jj = np.mgrid[0:g.ny, 0:g.nx].astype(float)
        beyond = g.chi_far if g.chi_far is not None else g.land_frac
        acc = np.zeros((g.ny, g.nx))
        wsum = 0.0
        for k in range(int(3.0 * L / step) + 1):
            ci, cj = ii + k * step * di, jj + k * step * dj
            inside = (ci >= 0) & (ci <= g.ny - 1) & (cj >= 0) & (cj <= g.nx - 1)
            cc = [np.clip(ci, 0, g.ny - 1), np.clip(cj, 0, g.nx - 1)]
            val = np.where(inside, ndi.map_coordinates((g.land_frac if field is None else field).astype(float), cc, order=1),
                           ndi.map_coordinates(np.asarray(beyond, float), cc, order=0))
            w = np.exp(-k * step / L)
            acc += w * val
            wsum += w
        return acc / wsum

    def _belt_poleward(self, lat, phi_i):
        """e86/e86b: degrees poleward of the rain belt (positive = on the dry, poleward side). Off: lat - phi_i (northern
        hemisphere only); e86b: measured on the cell's own side of the equator, |lat| - sign(lat) x phi_i."""
        if self.p.onset_hemisphere:
            s = np.where(np.asarray(lat) < 0, -1.0, 1.0)
            return s * (lat - phi_i)
        return lat - phi_i

    def _equatorward_sea(self, fetch_km):
        """e168: sea share along the meridian toward the equator, exponential memory of fetch_km; beyond the grid the
        off-grid land share (chi_far) or the edge's own land."""
        g = self.g
        lat = np.broadcast_to(np.asarray(g.lat, float), (g.ny, g.nx))
        dlat = float(np.mean(lat[-1] - lat[0])) / max(g.ny - 1, 1)          # degrees per row
        di = -np.sign(lat) * np.sign(dlat) if dlat != 0 else np.zeros_like(lat)   # rows per step toward the equator
        L = fetch_km / g.cell_km
        step = max(1.0, L / 60.0)
        ii, jj = np.mgrid[0:g.ny, 0:g.nx].astype(float)
        beyond = g.chi_far if g.chi_far is not None else g.land_frac
        acc = np.zeros((g.ny, g.nx)); wsum = 0.0
        for k in range(1, max(int(3.0 * L / step), 1) + 1):      # at least one step (fetch shorter than a cell: coarse world grids gave 0/0)
            ci = ii + k * step * di
            inside = (ci >= 0) & (ci <= g.ny - 1)
            cc = [np.clip(ci, 0, g.ny - 1), jj]
            val = np.where(inside, ndi.map_coordinates(g.land_frac.astype(float), cc, order=1),
                           ndi.map_coordinates(np.asarray(beyond, float), cc, order=0))
            w = np.exp(-k * step / L)
            acc += w * val; wsum += w
        return 1.0 - acc / wsum

    def _subpolar_weight(self):
        # e183 geometry: open subpolar sea of a pole-open basin, fading from its open-ocean entrance
        p = self.p
        lat = self.lat
        fb = self.f_band
        g = self.g
        sea_f = (~g.land).astype(float)
        r = p.gateway_km / g.cell_km
        share = ndi.gaussian_filter(sea_f, r / 2.0, mode="nearest")
        drow = np.sign(np.nanmean(np.gradient(np.asarray(g.lat, float), axis=0))) or 1.0
        north = ndi.shift(share, (-drow * r, 0.0), order=1, mode="nearest")
        south = ndi.shift(share, (drow * r, 0.0), order=1, mode="nearest")
        pole = np.where(lat >= 0, north, south)
        openp = np.clip((pole - p.gateway_share) / max(1.0 - p.gateway_share, 1e-6), 0.0, 1.0)
        al = np.abs(lat)
        bands = np.clip((al - p.subpolar_lat0 * fb) / (6.0 * fb), 0.0, 1.0) * np.clip((p.subpolar_lat1 * fb - al) / (6.0 * fb), 0.0, 1.0)
        big = g.land
        if p.subpolar_island_km2 > 0:
            # e183f: only large land masses (or ones the map edge cuts) hold a cold coastal current
            lab, nl = ndi.label(g.land)
            if nl:
                area = np.bincount(lab.ravel(), minlength=nl + 1) * float(g.cell_km) ** 2
                edge = np.zeros_like(g.land)
                edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
                inm = getattr(g, 'inmap', None)
                if inm is not None:
                    edge = edge | ndi.binary_dilation(~np.asarray(inm, bool))
                cut = np.zeros(nl + 1, bool); cut[np.unique(lab[edge & g.land])] = True
                keep = (area >= p.subpolar_island_km2) | cut; keep[0] = False
                big = keep[lab]
        off = np.clip(ndi.distance_transform_edt(~big) * g.cell_km / p.subpolar_offshore_km, 0.0, 1.0)
        w = np.where(g.land, 0.0, openp * bands * off)
        if p.subpolar_west:
            # e183b: western side of the basin only (land to the west: Greenland for the Irminger Sea)
            sd = -self.side if p.retrograde else self.side
            w = w * np.clip(-sd / p.gateway_side, 0.0, 1.0)
        if p.gateway_path_km > 0:
            es183 = p.subpolar_entry_share if p.subpolar_entry_share > 0 else p.gateway_entry_share
            entry = (~g.land) & (al < (p.subpolar_lat0 + 6.0) * fb) & (share >= es183)
            if p.gateway_entry_eq > 0:
                # e183c: the overturning heat enters from an open ocean equatorward (the Atlantic), not from a
                # shelf sea backed by land (the East Siberian Sea under e183b warmed the Kolyma coast)
                entry = entry & (self._equatorward_sea(1500.0) >= p.gateway_entry_eq)
            if entry.any():
                pk183 = p.subpolar_path_km if p.subpolar_path_km > 0 else p.gateway_path_km
                w = w * np.exp(-ndi.distance_transform_edt(~entry) * g.cell_km / pk183)
            else:
                w = w * 0.0
        return w

    def sst(self, day, To, Tl):
        p = self.p
        lat = self.lat
        # boundary currents: on a prograde planet the west coasts of continents
        # get cold currents in the subtropics and warm ones poleward of ~45 deg
        fb = self.f_band
        band = np.cos(np.pi * (np.clip(lat, 10 * fb, 75 * fb) - 15.0 * fb) / (60.0 * fb))
        sign = 1.0 if p.retrograde else -1.0
        cur = sign * p.current_strength * self.side * band
        if p.current_cold_lat0 > 0:
            # e132: the Canary and Benguela currents leave the coast at 10-20 deg and turn west into the
            # equatorial currents; the Gulf of Guinea is the warm, eastward Guinea Current. The band above is
            # clamped at 10 deg, so the full cold current ran to the equator: the Gulf of Guinea sat 4-7 C
            # colder than WOA18 in May and its monsoon air left the Nigerian coast 3 C too cold all year.
            fade = np.clip((np.abs(lat) - p.current_cold_lat0) / max(p.current_cold_lat1 - p.current_cold_lat0, 1e-6), 0.0, 1.0)
            cur = np.where(cur < 0, cur * fade, cur)
        if p.current_warm_lat0 > 0:
            # e132b: the western-boundary warm currents (Gulf Stream, Kuroshio, Brazil, Agulhas) form poleward of the
            # trade-wind belt; at the equator the western Indian Ocean upwells in the summer monsoon (the Somali
            # Current): the clamped band left the sea off Somalia 4-6 C warmer than WOA18 in July
            fade_w = np.clip((np.abs(lat) - p.current_warm_lat0) / max(p.current_warm_lat1 - p.current_warm_lat0, 1e-6), 0.0, 1.0)
            cur = np.where(cur > 0, cur * fade_w, cur)
        if self.gyre is not None:      # e42: no gyre, no cold current
            cur = np.where(cur < 0, cur * (1.0 - p.current_gyre * (1.0 - self.gyre)), cur)
        if self.shelf_deep is not None:
            # e56: the Kuroshio, the Gulf Stream and the East Australian
            # Current run along the continental slope; the broad shelves inside
            # them hold their own water, cooled by the winter monsoon (the
            # China Coastal Current, the Yellow Sea at 6 C in April). The
            # current's +3.9 C over the East China Sea shelf left it 3.7-4.3 C
            # warmer than WOA18 from winter to spring, and East China's coast
            # 4 C too warm in spring. The subpolar drift that floods the North
            # Sea is left alone.
            cur = np.where(cur > 0, cur * (1.0 - p.shelf_warm_currents * (1.0 - self.shelf_deep)), cur)
        if p.subpolar_current > 0:
            # e26: poleward of ~42 deg the subpolar gyre turns the other way:
            # the North Atlantic Drift and the Alaska Current warm the west
            # coasts of continents (north-west Europe 4-6 C above its
            # latitude), the Labrador and Oyashio cool the east coasts. The
            # band above only reaches its subpolar sign slowly (1-2 C at 50 N)
            # e171: the poleward end is a setting (was 72 deg, full by 64): the Norwegian Atlantic Current keeps the
            # Barents Sea open to ~75 N and the West Spitsbergen Current to ~80 N in winter (WOA18 +3..+6 C in
            # January), where the model froze the whole Barents at -1.8 C (r66, bk_68n_57e).
            sub = np.clip((np.abs(lat) - 42.0 * fb) / (10.0 * fb), 0.0, 1.0) * np.clip((p.subpolar_current_lat1 * fb - np.abs(lat)) / (p.subpolar_current_fade * fb), 0.0, 1.0)
            cur = cur - sign * p.subpolar_current * self.side * sub
        if p.warm_current_seasonality > 0:
            # e66: a warm current's heat reaches the surface through the winter
            # mixed layer, 100-500 m deep in the subpolar North Atlantic, and
            # is sealed under a 20-30 m summer layer the sun heats on its own:
            # the North Atlantic Drift holds the sea off Britain at 8-9 C in
            # March (the latitude's open ocean ~4) but adds little in August
            # (WOA18 15 C; the model's seas swung 4.0-17.3 C against
            # 8.2-15.0). Warm anomalies x (1 - k s), s = +1 at the lagged
            # mid-summer, -1 at mid-winter; cold currents unchanged
            s_cur = self.season_index(day, p.circulation_lag_days) * np.sign(lat)
            cur = np.where(cur > 0, cur * (1.0 - p.warm_current_seasonality * s_cur), cur)
        if p.basin_heat > 0:
            # e173: the overturning carries heat into broad, deep high-latitude basins (the Norwegian Sea at +5..+8 C in
            # January, the Gulf of Alaska), not into enclosed shelf seas (Kara, Hudson, Okhotsk at -1.6). The coast-side
            # e26 current is 3-5 C short there even doubled (r66, Nordic check). Weight: the open-sea share within
            # basin_heat_km above basin_heat_share (full 0.2 higher), between basin_heat_lat0 and basin_heat_lat1
            # (each faded over 6 deg). Model land and sea only.
            if getattr(self, '_basin_w', None) is None:
                sea_f = (~self.g.land).astype(float)
                sh = ndi.gaussian_filter(sea_f, p.basin_heat_km / self.g.cell_km, mode="nearest")
                al = np.abs(lat)
                bandb = np.clip((al - p.basin_heat_lat0 * fb) / (6.0 * fb), 0.0, 1.0) * np.clip((p.basin_heat_lat1 * fb - al) / (6.0 * fb), 0.0, 1.0)
                self._basin_w = np.where(self.g.land, 0.0, np.clip((sh - p.basin_heat_share) / 0.2, 0.0, 1.0) * bandb)
            cur = cur + p.basin_heat * self._basin_w
        if p.gateway_heat > 0:
            # e180: the eastern side of a high-latitude basin that opens to the pole carries the warm inflow north
            # (the Norwegian Atlantic Current, the West Spitsbergen and Barents inflow): r68 froze the sea off
            # northern Norway Jan-Apr (-1.8 against WOA +2 to +3, Aug 0.9 vs 7.8; base To -10 C, e26/e171 +2.4).
            # The western sides (East Greenland, Labrador) and basins closed poleward (Bering, Okhotsk, the Gulf
            # of Alaska) stay as they are. Model geography only: e12 side x sea share poleward x latitude band.
            if getattr(self, '_gateway_w', None) is None:
                g = self.g
                sea_f = (~g.land).astype(float)
                r = p.gateway_km / g.cell_km
                share = ndi.gaussian_filter(sea_f, r / 2.0, mode="nearest")
                drow = np.sign(np.nanmean(np.gradient(np.asarray(g.lat, float), axis=0))) or 1.0
                north = ndi.shift(share, (-drow * r, 0.0), order=1, mode="nearest")
                south = ndi.shift(share, (drow * r, 0.0), order=1, mode="nearest")
                pole = np.where(lat >= 0, north, south)
                east = np.clip((-self.side if p.retrograde else self.side) / p.gateway_side, 0.0, 1.0)
                al = np.abs(lat)
                bandg = np.clip((al - p.gateway_lat0 * fb) / (6.0 * fb), 0.0, 1.0) * np.clip((p.gateway_lat1 * fb - al) / (6.0 * fb), 0.0, 1.0)
                openp = np.clip((pole - p.gateway_share) / max(1.0 - p.gateway_share, 1e-6), 0.0, 1.0)
                self._gateway_w = np.where(g.land, 0.0, east * openp * bandg)
                if p.gateway_path_km > 0:
                    # e180b: heat fades from the basin entrance (open sea equatorward of gateway_lat0); with no
                    # entrance on the map nothing is added (conservative on small regional maps)
                    entry = (~g.land) & (al < p.gateway_lat0 * fb) & (share >= p.gateway_entry_share)
                    if p.gateway_entry_eq > 0:
                        # e189b: the entrance must open equatorward onto the ocean
                        entry = entry & (self._equatorward_sea(1500.0) >= p.gateway_entry_eq)
                    if entry.any():
                        if p.gateway_sea_path:
                            # e189: path through water only (land impassable)
                            from skimage.graph import MCP_Geometric
                            cost = np.where(g.land, 1e9, 1.0)
                            dist_c, _ = MCP_Geometric(cost).find_costs(np.argwhere(entry))
                            dist_km = np.where(dist_c >= 1e8, np.inf, dist_c) * g.cell_km
                        else:
                            dist_km = ndi.distance_transform_edt(~entry) * g.cell_km
                        self._gateway_w = self._gateway_w * np.exp(-dist_km / p.gateway_path_km)
                    else:
                        self._gateway_w = self._gateway_w * 0.0
            cur = cur + p.gateway_heat * self._gateway_w
        if p.subpolar_heat > 0:
            # e183: the overturning carries Atlantic heat across the whole open subpolar basin that connects to the
            # polar sea (the Irminger and Iceland seas run +5..+9 C; r69 froze the sea round Iceland at -1.5 and
            # Iceland and SE Greenland got a fifth of their rain). Open water only, beyond subpolar_offshore_km
            # from land, so the cold coastal currents (East Greenland, Labrador) stay; basins closed poleward
            # (Gulf of Alaska, Bering, Hudson) get none; fades from the basin entrance (Novaya Zemlya, sealed YY).
            if getattr(self, '_subpolar_w', None) is None:
                self._subpolar_w = self._subpolar_weight()
            cur = cur + p.subpolar_heat * self._subpolar_w
        pull = self.enclosure * p.inland_sea_warming * 0.1 * (Tl - To)
        if p.inland_sea_warm_lat > 0:
            # e196: low-latitude enclosed seas are not chilled by their winter land
            fb196 = getattr(self, 'f_band', 1.0)
            low = np.clip((p.inland_sea_warm_lat * fb196 - np.abs(self.g.lat)) / (5.0 * fb196), 0.0, 1.0)
            pull = np.where(Tl < To, (1.0 - low) * pull, pull)
        if p.inland_sea_polar_lat > 0:
            # e188: ice-choked polar seas do not take the land's summer heat
            fb = getattr(self, 'f_band', 1.0)
            pf = np.clip((np.abs(self.g.lat) - p.inland_sea_polar_lat * fb) / (10.0 * fb), 0.0, 1.0)
            pull = np.where(Tl > To, (1.0 - pf) * pull, pull)
        if p.sea_winter_mixing > 0:
            # e19: a sea cooled from above turns over: the dense cold surface
            # water sinks and mixes down 100-200 m, so the surface draws on
            # the summer's stored heat and stays warm (the winter Mediterranean
            # at 15-17 C, not the 7-9 C of a sea that follows the land), while
            # the shallow, stable summer layer heats with the land
            mix = p.sea_winter_mixing if self.sea_deep is None else p.sea_winter_mixing * self.sea_deep
            pull = np.where(Tl < To, (1.0 - mix) * pull, pull)
        sst = To + cur + pull
        if p.lake_coupling > 0:     # physics v4: lakes / small seas follow the land
            lake = p.lake_coupling * self.lakeness * (Tl - sst)
            if p.sea_winter_mixing > 0:
                lake = np.where(Tl < sst, (1.0 - mix) * lake, lake)
            sst = sst + lake
            sst = np.maximum(sst, -1.8)          # sea water freezes, ice insulates
        return sst

    # ------------------------------------------------------------------ run
    def run(self, steps: int | None = None, spinup: int = 8, progress=None,
            diagnose_moisture=False,temperature_retry=None) -> Result:
        p, g = self.p, self.g
        nt = steps or p.steps_per_year
        from .seasonal import integration_order,CycleMonitor
        dt_days = p.year_days / nt
        primer = max(spinup, int(round(117.0 / dt_days)))
        order,spinup = integration_order(nt,primer,p.seasonal_spinup_years)
        if p.seasonal_require_convergence and p.seasonal_spinup_years<1:
            raise ValueError('Annual-cycle convergence requires at least one extra spin-up year')
        cycle = CycleMonitor(nt,g.inmap & g.land) if p.seasonal_spinup_years else None
        days = (np.arange(nt) + 0.5) * p.year_days / nt
        shape = (nt, g.ny, g.nx)
        out = {k: np.zeros(shape, np.float32) for k in ("T", "Tsl", "P", "W", "u", "v", "E")}
        layer_water_out=np.zeros((nt,2,g.ny,g.nx),np.float32) if p.moisture_reservoirs else None
        budget = None
        if diagnose_moisture:
            if p.transport_scheme != 'upwind':
                raise ValueError('Moisture equation diagnostics currently require upwind transport')
            from .transport import moisture_terms
            cropped_shape = (nt,) + g.target[g.map_slice()].shape
            budget = {key: np.zeros(cropped_shape, np.float32) for key in
                      ('advection', 'diffusion', 'storm_exchange', 'residual', 'absolute_residual',
                       'evaporation', 'marine_exchange', 'column_drying', 'monsoon_drying', 'convergence_import')}
        land = g.land
        ocean = ~land
        lat = self.lat
        h_km = g.elev / 1000.0
        self.trace = []
        self.flux_budgets=[]
        self.column_mass_checks=[]
        self.layer_checks=[]
        self.column_thermo_checks=[]
        self.reservoir_checks=[]
        self.thermal_layer_checks=[]
        if p.moisture_reservoirs:self.moisture_solver.reservoir_water=None
        dx = g.dx_m

        tau = np.where(land, p.land_tau_days, p.ocean_tau_days) * DAY
        lamT = 1.0 / tau
        T_prev = T_prev2 = None
        P_last = None                    # e49: the last step's rain, for a grid's own monsoon descent
        W_prev = None
        uv_prev = chi = chi_dry = None
        Tl_sea = None                   # e63: the land equilibrium as the enclosed seas feel it
        air_shelf = None                # e64: the sea-level air over the shelf seas, lagged
        air_cont = None                 # e67: the air over the sea, lagged, for continental outbreaks
        ice_state = None                # e127: sea-ice cover, with melt memory
        ice_h = None                    # e165: winter ice store (K day) still to melt
        cloud_prev = None               # e4: last step's cloud cover and column water (land radiation)
        heating_prev = None             # e4b: last step's warm-season rain (monsoon inflow)
        rain_prev = None                # e71e: last step's rain, smoothed (rising air)
        soilP = np.full(lat.shape, 1.5)
        soil_w = np.where(land, p.soil_init_fraction * p.soil_bucket_mm, 0.0)    # e8: soil water (mm); e82 start share
        soil_ann = soil_w.copy()        # e54e: the soil water's running one-year mean
        self._pd_mon = None             # e119: poleward dry-land field is recomputed each model month
        cap = p.soil_bucket_mm          # e114: the bucket's capacity (an array once the root store is on)
        # e114c: wetness (evaporation efficiency, dry heating) is judged against the shallow bucket, so deep roots
        # keep the land evaporating at full rate for longer instead of diluting the same water over a deeper store.
        capb = p.soil_bucket_mm if p.root_abs_beta else cap
        rain_ann = None                 # e114: running one-year mean rain (mm/day)
        rain_yr = None                  # e181: running one-year mean rain (mm/day), always kept when e181 is on
        swe = np.zeros(lat.shape)       # e16: snow on the ground (mm of water)
        dinv = 0.0                      # e128: 2 m inversion offset (diagnostic: snowmelt sees the mixed air)
        ice_slots = ice_seen = None     # e169: last 12 model months of 2 m air (perennial land ice)
        T_ground = None                 # e175: 30-day running 2 m air (frozen ground)
        T_pf = None                     # e177: slow running 2 m air (active layer)
        self.t_iterations = []
        self.t_converged = []
        self.t_update_max = []
        self.t_update_inmap_max = []
        self.t_stages = []
        self.moisture_iterations = []
        self.moisture_converged = []
        self.moisture_scaled_residual = []
        self.storm_budgets = []
        soil_keep = np.exp(-dt_days / p.soil_memory_days) if p.soil_memory_days > 0 else 0.75
        for n, k in enumerate(order):
            d = days[k]
            s = self.season_index(d, p.circulation_lag_days)
            self._s_land = self.season_index(d, p.itcz_land_lag_days) if p.itcz_land_lag_days >= 0 else None   # e134
            self._obs_fall = self._observed_fall(d) if (p.monsoon_obs_pressure > 0 or p.trade_obs_pressure > 0) else None   # e140
            Tl = self.z.land(lat, d) + p.land_offset
            if p.land_amplitude != 1.0 or p.wet_cooling > 0 or p.continentality > 0:
                Tl_mean = self.z.land_annual(lat) + p.land_offset
            if self.tap is not None: self.tap('zonal', d, Tl)
            if p.land_amplitude != 1.0:      # v4: continental seasonality
                Tl = Tl_mean + p.land_amplitude * (Tl - Tl_mean)
            if p.continentality > 0:
                # e1: the energy-balance land column is an average land at its
                # latitude. Air that has crossed more land swings more (east
                # coasts: cold winters, hot summers), sea air less (west coasts).
                # chi = land fraction carried along the winds (last step's, the
                # zonal belts on the first) with a CONTINENTAL_FETCH_DAYS memory.
                if uv_prev is None:
                    uc, vc, _, _ = self.zonal_wind(s)
                    uc, vc = uc * self.drag, vc * self.drag
                else:
                    uc, vc = uv_prev
                lamC = np.full(lat.shape, 1.0 / (CONTINENTAL_FETCH_DAYS * DAY))
                # e6: air entering the grid has crossed the world beyond it; on
                # Earth that world is known (the westward land share with a
                # ~1,700 km memory, WorldClim), so the edge carries it instead
                # of the edge cell's own land
                edge = g.land_frac
                if p.far_fetch > 0 and g.chi_far is not None:
                    edge = g.land_frac + p.far_fetch * (g.chi_far - g.land_frac)
                src_l = g.land_frac
                if p.chi_ice > 0 and ice_state is not None:
                    # e187: winter ice is a land surface to the air crossing it (last step's cover)
                    src_l = g.land_frac + p.chi_ice * (1.0 - g.land_frac) * np.clip(ice_state, 0.0, 1.0)
                chi = self.solver.solve(uc, vc, p.heat_diffusion, lamC, lamC * src_l, edge,
                                        guess=edge if chi is None else chi)
                if p.convective_rh_chi_dry > 0 and p.soil_bucket_mm > 0:
                    # e103: the land the air crossed, weighted by how dry its soil runs over the year
                    dryland = g.land_frac * (1.0 - np.clip(soil_ann / (0.75 * capb), 0.0, 1.0))
                    chi_dry = self.solver.solve(uc, vc, p.heat_diffusion, lamC, lamC * dryland, edge,
                                                guess=edge if chi_dry is None else chi_dry)
                if p.land_phase_cont_days != 0.0:
                    # e151: one-sided e121. Deep-continental air (chi above 0.5) follows the sun with the land's
                    # own short memory, not the zonal column's ocean-damped one: the Volga, Kazakh steppe, E Europe
                    # and Siberia had April ~ October in the zonal column (real April 1-2 C warmer) and ran 3-5 C
                    # cold in April under r63. Earlier by land_phase_cont_days x clip(2 (chi - 0.5), 0, 1);
                    # maritime land (chi <= 0.5) unchanged.
                    dTc = (self.z.land(lat, d + 5.0) - self.z.land(lat, d - 5.0)) / 10.0
                    Tl = Tl + p.land_amplitude * dTc * p.land_phase_cont_days * np.clip(2.0 * (chi - 0.5), 0.0, 1.0)
                if p.land_phase_days != 0.0:
                    # e121: the land column's seasonal phase by the air's land share. Air off the sea
                    # peaked 20-43 days late over maritime temperate land (NZ, British Isles, Patagonia,
                    # W Europe), dry interiors 5-8 days early (calibration/land_lag_20261124). Shift the
                    # zonal land cycle by land_phase_days x (0.5 - chi) (> 0 = earlier), first order.
                    dTl = (self.z.land(lat, d + 5.0) - self.z.land(lat, d - 5.0)) / 10.0
                    Tl = Tl + p.land_amplitude * dTl * p.land_phase_days * (0.5 - np.clip(chi, 0.0, 1.0))
                amp = 1.0 + p.continentality * (chi - 0.5)
                if p.continentality_lat > 0:
                    # e33: as e32 for the advected continentality: land air
                    # swings harder than sea air mainly because the winter night
                    # over land is long; in the subtropics (the Levant, Anatolia's
                    # south, north India, Mexico) the continental widening is
                    # weaker. Ramp the widening (chi above 0.5) in from
                    # continentality_lat to +20 deg; the maritime damping
                    # (chi below 0.5) is unchanged.
                    ramp = np.clip((np.abs(lat) - p.continentality_lat) / (20.0 * self.f_band), 0.0, 1.0)
                    amp = 1.0 + p.continentality * (np.minimum(chi - 0.5, 0.0) + ramp * np.maximum(chi - 0.5, 0.0))
                if p.continentality_highland_m > 0:
                    # e190: highland basins already swing as wide as observed; fade the continental widening there
                    if getattr(self, '_e122_hs', None) is None:
                        self._e122_hs = ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), 150.0 / g.cell_km, mode="nearest")
                    hf = np.clip(1.0 - (self._e122_hs - p.continentality_highland_m) / 1000.0, 0.0, 1.0)
                    amp = 1.0 + np.minimum(amp - 1.0, 0.0) + hf * np.maximum(amp - 1.0, 0.0)
                if p.continentality_maritime != 1.0:
                    # e125: the maritime damping (chi below 0.5) on its own slope; maritime mid-latitude
                    # land swung too little (range -1.0..-1.7 C in W Europe, Britain, NZ, Patagonia, Japan)
                    # and too late (calibration/range_20261124)
                    amp = amp + p.continentality * (p.continentality_maritime - 1.0) * np.minimum(chi - 0.5, 0.0)
                if p.continental_depth > 0:
                    # e23: the ~1,700 km memory calls central Spain and
                    # Manchuria equally continental, but Siberian air has
                    # crossed ~5,000 km of land and is far colder (Manchuria
                    # 5-8 C too warm in January without it). Where the
                    # westerlies have crossed land for that long (static
                    # share, self.deep_land) the seasons swing more: nothing
                    # at half land or less, all of continental_depth at all
                    # land. A symmetric term damped the maritime seasons of
                    # Iberia and the Cape; an advected one called the
                    # stagnant air over Mexico's plateau a continent's worth.
                    depth = p.continental_depth * np.clip(2.0 * (self.deep_land - 0.5), 0.0, 1.0)
                    if p.continental_depth_lat > 0:
                        # e32: the deep continent's harsher seasons come from its
                        # long winter night; air that crossed the Sahara and
                        # Arabia in winter is mild, not Siberian (the Levant,
                        # Iran and north India were 3-8 C too cold in January
                        # and the Levant too hot in summer). Ramp the
                        # amplification in from continental_depth_lat to +20 deg.
                        depth = depth * np.clip((np.abs(lat) - p.continental_depth_lat) / (20.0 * self.f_band), 0.0, 1.0)
                    if p.continental_depth_highland_m > 0:
                        # e122: fade the deep-continent widening out over high ground (Tibet, Mongolia,
                        # the Altiplano already swing as wide as observed; calibration/boreal_20261124):
                        # full below continental_depth_highland_m (150 km smoothed), none 1,000 m above it
                        if getattr(self, '_e122_hs', None) is None:
                            self._e122_hs = ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), 150.0 / g.cell_km, mode="nearest")
                        depth = depth * np.clip(1.0 - (self._e122_hs - p.continental_depth_highland_m) / 1000.0, 0.0, 1.0)
                    amp = amp + depth
                centre = Tl_mean
                if p.maritime_mean > 0:
                    # e28: the latitude-mean land swings around its latitude's
                    # continental annual mean (Siberia and Canada at 49 N), so
                    # maritime land was damped around a cold mean: western
                    # Europe's land equilibrium peaked at 13.7 C in July,
                    # colder than the sea air, and the air followed the sea's
                    # late season (35 days late). A maritime land's annual mean
                    # is set by the sea air it lives in, its swing by its own
                    # sunshine: the centre moves toward the nearby sea's annual
                    # mean by maritime_mean x (1 - chi).
                    if self.sea_annual is None:
                        self.sea_annual = self._sea_annual_field()
                    w = p.maritime_mean * np.clip(1.0 - chi, 0.0, 1.0)
                    if p.maritime_mean_lat > 0:
                        # e123: mid-latitude only; tropical coasts (Gabon, NW Australia) sit by a sea whose
                        # mean is colder than their land (calibration/maritime_20261124). Ramp in from
                        # maritime_mean_lat to +15 deg.
                        w = w * np.clip((np.abs(lat) - p.maritime_mean_lat) / (15.0 * self.f_band), 0.0, 1.0)
                    if p.maritime_mean_clip:
                        # e131: a maritime land's annual mean moves at most onto the sea's, never past it
                        w = np.minimum(w, 1.0)
                    gap = np.nan_to_num(self.sea_annual) - Tl_mean
                    if p.maritime_mean_warm_only:
                        # e124: only toward a warmer sea: beside cold currents (California, NZ) the cold
                        # sea mean cooled and over-damped the land (calibration/maritime_20261124)
                        gap = np.maximum(gap, 0.0)
                    centre = np.where(np.isfinite(self.sea_annual), Tl_mean + w * gap, Tl_mean)
                if p.continental_mean > 0:
                    # e31: the long winter night over high-latitude land makes
                    # shallow pools of very cold air (clear skies, snow,
                    # inversions) that drain equatorward wherever no mountains
                    # stand in the way, on the east sides of the northern
                    # continents above all: Seoul 12.5 C against Lisbon 17 C,
                    # New York 12.9 C against Naples 16 C. Summer heating is
                    # capped by convection and evaporation, so the land's annual
                    # mean falls. Shift the centre by continental_mean x the
                    # poleward land the cold air can reach (self.pole_land)
                    # x the continental share of the air (chi) x a ramp from 25
                    # to 45 deg, where the winter sun weakens.
                    dark = np.clip((np.abs(lat) - 25.0 * self.f_swing) / (20.0 * self.f_swing), 0.0, 1.0)
                    if p.continental_mean_season > 0:
                        # e130: the poleward cold pools exist in the cold season only; by April the snow
                        # under them is going and the air off them is mild (western Eurasia, western Canada
                        # 3-7 C too cold in spring). Same annual mean shift, weighted toward the dark months.
                        s_c = -np.cos(2 * np.pi * (d - p.winter_solstice_day - p.continental_mean_season_lag) / p.year_days)
                        a_c = p.continental_mean_season
                        if p.continental_mean_season_lat > 0:
                            # e159: the seasonal cold-pool timing (negative lag: less in spring, more in autumn) belongs
                            # to the high-latitude snow interiors (Krasnoyarsk spring -6 C, Okhotsk Oct-Dec +4-8 C under
                            # r64c; observed winds remove neither); at 33-43 N it hurt Anatolia, SE US, Hokkaido.
                            # Ramp in from continental_mean_season_lat over 8 deg.
                            a_c = a_c * np.clip((np.abs(lat) - p.continental_mean_season_lat) / (8.0 * self.f_band), 0.0, 1.0)
                        if p.continental_mean_season_inland_km > 0:
                            # e159b: deep interiors only (Krasnoyarsk, Kazakh steppe, Amur); land beside a long-frozen sea
                            # (Ungava, NW Ontario by Hudson Bay) keeps a late, cold spring. Ramp in over 400 km from the
                            # given distance to the nearest sea cell on the map.
                            if getattr(self, '_e159_inland', None) is None:
                                sea = ~g.land
                                self._e159_inland = (ndi.distance_transform_edt(g.land) * g.cell_km if sea.any()
                                                     else np.full(lat.shape, 1.0e4))
                            a_c = a_c * np.clip((self._e159_inland - p.continental_mean_season_inland_km) / 400.0, 0.0, 1.0)
                        dark = dark * np.maximum(1.0 - a_c * s_c, 0.0)
                    if p.continental_mean_sea > 0:
                        # e203: the cold pools are stirred away where ocean air still arrives along the westerlies:
                        # Atlantic air reaches West Siberia aloft (NCEP DJF 850 hPa -11..-14 C, model mixed air
                        # -18..-21) but not Yakutia (-24, model right). Fade by the upwind sea share within
                        # continental_mean_sea_km (West Siberia 0.09-0.23, Yakutia 0.02-0.07)
                        if p.continental_mean_sea_sst_full > 0 and getattr(self, '_sst_last', None) is not None:
                            # e203e: only sea the model keeps warm through the winter sends mild air (the Norwegian
                            # Sea, not Hudson Bay at freezing): running minimum of the model's own SST, forgetting
                            # over a year (1 K per month), refreshed monthly
                            sm = getattr(self, '_e203_smin', None)
                            self._e203_smin = (np.array(self._sst_last, copy=True) if sm is None
                                               else np.minimum(self._sst_last, sm + dt_days / 30.0))
                            self._e203_sage = getattr(self, '_e203_sage', 1e9) + dt_days
                            if self._e203_sage >= 30.0:
                                self._e203_w = None; self._e203_sage = 0.0
                        if p.continental_mean_sea_ice and ice_state is not None:
                            # e203c: a sea the model freezes in winter (Hudson Bay, the Baltic's north) sends no ocean
                            # air: count it as land, from the model's own winter ice (running maximum, forgetting
                            # over a year); refreshed monthly
                            im = getattr(self, '_e203_imax', None)
                            self._e203_imax = np.clip(ice_state, 0.0, 1.0) if im is None else np.maximum(np.clip(ice_state, 0.0, 1.0), im - dt_days / p.year_days)
                            self._e203_age = getattr(self, '_e203_age', 1e9) + dt_days
                            if self._e203_age >= 30.0:
                                self._e203_w = None; self._e203_age = 0.0
                        if getattr(self, '_e203_w', None) is None:
                            fld = None
                            if p.continental_mean_sea_lake_km2 > 0:
                                # e203d: lakes (enclosed water off the map edge, smaller than this) send no ocean air
                                if getattr(self, '_e203_lake', None) is None:
                                    lab, nl = ndi.label(~g.land)
                                    lk = np.zeros(g.land.shape, bool)
                                    if nl:
                                        area = np.bincount(lab.ravel(), minlength=nl + 1) * float(g.cell_km) ** 2
                                        edge = np.zeros(g.land.shape, bool); edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
                                        cut = np.zeros(nl + 1, bool); cut[np.unique(lab[edge & ~g.land])] = True
                                        small = (area < p.continental_mean_sea_lake_km2) & ~cut; small[0] = False
                                        lk = small[lab]
                                    self._e203_lake = lk
                                fld = np.where(self._e203_lake, 1.0, g.land_frac)
                            if p.continental_mean_sea_ice and getattr(self, '_e203_imax', None) is not None:
                                base = g.land_frac if fld is None else fld
                                fld = base + (1.0 - base) * np.clip(self._e203_imax / p.continental_mean_sea_ice_full, 0.0, 1.0)
                            if p.continental_mean_sea_sst_full > 0 and getattr(self, '_e203_smin', None) is not None:
                                base = g.land_frac if fld is None else fld
                                warm = np.clip((self._e203_smin + 1.8) / p.continental_mean_sea_sst_full, 0.0, 1.0)
                                fld = base + (1.0 - base) * (1.0 - warm)
                            sea_up = 1.0 - self._upwind_land(p.continental_mean_sea_km, fld)
                            if p.continental_mean_sea_crest_m > 0:
                                # e203b: a high range upwind stops the ocean air (the Rockies before the Midwest and the
                                # Mackenzie; the low Urals let the Atlantic air into West Siberia)
                                sea_up = sea_up * np.exp(-self._upwind_crest(p.continental_mean_sea_km) / p.continental_mean_sea_crest_m)
                            self._e203_w = np.clip(1.0 - p.continental_mean_sea * sea_up, 0.0, 1.0)
                        dark = dark * self._e203_w
                    centre = centre - p.continental_mean * dark * self.pole_land * np.clip(chi, 0.0, 1.0)
                    if p.cold_pool_ice > 0 and ice_state is not None:
                        # e162: a sea the model itself has frozen over, far south of its latitude's ice edge (Hudson
                        # Bay, Okhotsk, Bohai), is a cold-air source the zonal land column does not hold: Ungava and
                        # Manitoba ran 2-3 C warm under r64d. The Arctic pack (Kara Sea) is in the zonal column already;
                        # WOA's frozen-sea field (e129) counted it too and chilled Krasnoyarsk and the Kazakh steppe.
                        # Ice share within ~cold_pool_ice_km, from ice equatorward of cold_pool_ice_lat only.
                        if getattr(self, '_e162_sig', None) is None:
                            self._e162_sig = p.cold_pool_ice_km / g.cell_km
                            self._e162_gate = np.clip((p.cold_pool_ice_lat * self.f_band - np.abs(lat)) / (4.0 * self.f_band), 0.0, 1.0)
                        ice_near = gauss(np.where(land, 0.0, ice_state * self._e162_gate), self._e162_sig)
                        centre = centre - p.continental_mean * dark * p.cold_pool_ice * ice_near
                    if (p.cold_pool_pack > 0 or p.cold_pool_pack_surface > 0) and ice_state is not None:
                        # e193: the Arctic pack itself, felt only on the coasts that face it (short radius)
                        gate_p = np.clip((p.cold_pool_ice_lat * self.f_band - np.abs(lat)) / (4.0 * self.f_band), 0.0, 1.0)
                        ice_p = ice_state
                        if p.cold_pool_pack_perennial:
                            # e193b: ice that has lasted through the summer minimum
                            per = getattr(self, '_e193_per', None)
                            self._e193_per = ice_state.copy() if per is None else np.minimum(ice_state, per + dt_days / p.year_days)
                            ice_p = self._e193_per
                        pack = gauss(np.where(land, 0.0, ice_p * (1.0 - gate_p)), p.cold_pool_pack_km / g.cell_km)
                        self._e193_pack = pack
                        if p.cold_pool_pack > 0:
                            centre = centre - p.continental_mean * dark * p.cold_pool_pack * pack
                if p.island_maritime > 0:
                    # e197: small islands swing with their sea (land share within island_km)
                    if getattr(self, '_e197_w', None) is None:
                        ls = gauss(g.land.astype(float), p.island_km / g.cell_km)
                        self._e197_w = np.clip((0.6 - ls) / 0.3, 0.0, 1.0)
                        if p.island_lat0 > 0:
                            self._e197_w = self._e197_w * np.clip((np.abs(lat) - p.island_lat0 * self.f_band) / (5.0 * self.f_band), 0.0, 1.0)
                        if p.island_sea_c > -90:
                            # e197c: open-water coasts only (the nearby sea's annual mean)
                            if self.sea_annual is None:
                                self.sea_annual = self._sea_annual_field()
                            self._e197_w = self._e197_w * np.clip((np.nan_to_num(self.sea_annual, nan=-2.0) - p.island_sea_c) / 2.0, 0.0, 1.0)
                    amp = amp * (1.0 - p.island_maritime * self._e197_w)
                Tl = centre + (Tl - Tl_mean) * np.clip(amp, 0.2, 3.0)
                annual_eq = centre                  # e54d: the cell's annual-mean land equilibrium
            if self.tap is not None: self.tap('continental', d, Tl)
            if p.subsidence_warming > 0:
                # e71: air sinking along the Hadley cell's descending branch
                # warms by compression; the 15-30 N dry belt's deserts and dry
                # seasons ran 2.5-5 C too cold (Sahara, Najd, Sahel, Deccan,
                # north India, Iran) with summers too mild, while subsidence
                # only dried the column. Warm the land by this many K across
                # the branch (the e70 plateau, from ITCZ + gap to the Hadley
                # edge), x (1 + subsidence_summer x season).
                _, _, phi_i_w, phi_h_w = self.zonal_wind(s)
                start = phi_i_w + p.subsidence_branch_gap
                if p.subsidence_warming_gap_land >= 0:
                    # e107: over broad land the ITCZ here is the summer heat
                    # low, and the rain runs ~4 deg equatorward of it; the
                    # desert under and just poleward of the heat low is the
                    # hottest place on Earth (Najd 35 C in August). With the
                    # sea's gap the warming began at ~24 N over Arabia in
                    # July-August and fell to +0.5 K there (r51 Najd 5-6 C too
                    # cold, Jul-Sep). Rain still turns it off (e71e).
                    broad_w = self.land_broad if self.land_broad is not None else ndi.gaussian_filter(g.land.astype(float), 1500.0 / g.cell_km, mode="nearest")
                    start_land = phi_i_w + p.subsidence_warming_gap_land
                    if p.subsidence_warming_land_minlat > 0:
                        # e107b: the dry season of the southern Amazon and
                        # Congo (7-10 S) sits under the trades, not the
                        # descending branch: e107 warmed them on a bias already
                        # +1.4-1.7 C. The land start stays poleward of this.
                        start_land = np.maximum(start_land, p.subsidence_warming_land_minlat)
                    if p.subsidence_warming_land_maxlat > 0:
                        # e161: under the summer heat low the land ITCZ runs to 22-25 N (Arabia, Iran, Thar) and the
                        # branch's 5-degree ramp left Najd, the hottest desert on Earth (35 C in July-August), at
                        # +1.6 K against +3.5 K in June: the model peaked in June. Rain still turns it off (e71e),
                        # so the wet monsoon lands stay cool; the start stays equatorward of this.
                        start_land = np.minimum(start_land, p.subsidence_warming_land_maxlat)
                    start = start + (start_land - start) * broad_w
                branch = np.clip((lat - start) / (5.0 * self.f_band), 0.0, 1.0) * (lat <= phi_h_w)
                if p.subsidence_warming_taper > 0:
                    # e71b: the deepest sinking is in the 15-30 deg core of the
                    # branch; it fades over the last taper degrees to the edge
                    # (which reaches ~40 deg in summer: SW Australia, Victoria,
                    # Chile and South Brazil were warmed 20-80 % too far)
                    branch = branch * np.clip((phi_h_w - lat) / p.subsidence_warming_taper, 0.0, 1.0)
                warm = p.subsidence_warming * branch * (1.0 + p.subsidence_summer * s)
                if p.subsidence_warming_wet > 0 and p.soil_bucket_mm > 0:
                    # e71c: where it rains the air rises (monsoon East China,
                    # the North China Plain in summer): no compression warming
                    # on wet ground
                    warm = warm * (1.0 - p.subsidence_warming_wet * np.clip(soil_w / (0.75 * capb), 0.0, 1.0))
                if p.subsidence_warming_rain > 0 and rain_prev is not None:
                    # e71e: where the recent (smoothed) rain is heavy the air
                    # rises: the monsoon (East China, north China's summer, the
                    # Sahel's wet season); no compression warming there
                    warm = warm * np.exp(-rain_prev / p.subsidence_warming_rain)
                if p.subsidence_warming_top_m > 0:
                    # e71f: high plateaus heat the air above them in summer and
                    # draw it up (Tibet: sealed set c warmed a plateau already
                    # too warm); none above top, full 1,000 m below it
                    warm = warm * np.clip((p.subsidence_warming_top_m - g.elev) / 1000.0, 0.0, 1.0)
                if p.subsidence_warming_chi0 > 0 and chi is not None:
                    # e71d: on coasts a marine layer under the subsidence
                    # inversion keeps the ground cool (Chile, California, SW
                    # Australia); only air that has crossed land (the advected
                    # land share chi) carries the sinking air's warmth down
                    warm = warm * np.clip((chi - p.subsidence_warming_chi0) / (1.0 - p.subsidence_warming_chi0), 0.0, 1.0)
                Tl = Tl + np.where(land, warm, 0.0)
            if p.descent_warming > 0:
                # e131: the air the monsoons drive down to their west and poleward (e49's descent; Rodwell-Hoskins)
                # warms by compression as well as drying: Najd ran 5.9 C too cold in August, Iran, the Sahel,
                # Sudan and north India 2-3 C too cold under r58, all beneath that descent
                if g.descent is not None:
                    mpos_w = (d / p.year_days * 12.0 - 0.5) % 12.0
                    m0_w = int(np.floor(mpos_w)); fr_w = mpos_w - m0_w
                    dsc = (1.0 - fr_w) * g.descent[m0_w] + fr_w * g.descent[(m0_w + 1) % 12]
                else:
                    dsc = self._descent(P_last) if P_last is not None else 0.0
                Tl = Tl + np.where(land, np.minimum(p.descent_warming * dsc, p.descent_warming_cap), 0.0)
            if self.tap is not None: self.tap('subsidence', d, Tl)
            if p.wet_cooling > 0:            # v8: wet ground spends summer sunshine
                # on evaporation instead of heating the air (why humid summers
                # on Earth rarely pass 30 C); wetness = recent rain against a
                # rough potential evaporation (~6.5 mm/day at 30 C)
                pet = 0.5 + 0.2 * np.maximum(Tl, 0.0)
                wet = np.clip(soilP / pet, 0.0, 1.0)
                if p.soil_wet_cooling and p.soil_bucket_mm > 0:
                    # e8b: wetness is the bucket's own soil water (a wet spring
                    # after a rainy winter evaporates instead of heating; a soil
                    # dried by a rainless summer heats)
                    wet = np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                if p.snow_wet > 0 and p.snow_albedo > 0:
                    # e175b: snow on the ground spends sunshine on melting as wet soil spends it on evaporation:
                    # with e175 holding the winter's snow out of the bucket, the Greenland ice slope (perennial
                    # snow, empty bucket) lost its wet cooling and ran 2-4 C warm in May-August.
                    wet = np.maximum(wet, p.snow_wet * np.where(land, 1.0 - np.exp(-swe / SNOW_COVER_MM), 0.0))
                if p.permafrost_evap > 0 and T_pf is not None:
                    # e177: over ground still frozen beneath a thin thawed layer (the early summer of the permafrost
                    # basins: Verkhoyansk, Yakutsk, Kolyma), snowmelt runs off or ponds over ice and the shallow
                    # active layer evaporates little; the sun heats the air (r68: June 4-7 C cold, wet_cooling took
                    # 4-5 C off June-July at 180-250 mm/yr). Frozen share of a slow (permafrost_lag_days) running air.
                    wet = wet * (1.0 - p.permafrost_evap * np.clip(-T_pf / p.permafrost_c, 0.0, 1.0))
                cool = p.wet_cooling * wet * np.maximum(Tl - Tl_mean, 0.0)
                if p.wet_cooling_cap > 0:
                    # e156: evaporation is energy-limited: the cooling cannot exceed what the day's sunshine can
                    # evaporate (wet_cooling_cap K x wetness per 480 W m-2). The anomaly form took 5-7 C off the
                    # continental interiors' summers (Middle Volga, Okhotsk, Yukon, prairies: July 2-4 C cold, r64b).
                    S_w = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days), p.solar_flux)
                    cool = np.minimum(cool, p.wet_cooling_cap * wet * S_w / LAND_COUPLING_SREF)
                Tl = Tl - cool
            if self.tap is not None: self.tap('wet_cooling', d, Tl)
            if p.wet_sun > 0:
                # e69: the latitude-mean land column evaporates like an average
                # land whatever the season; ground wetter than that spends more
                # of its sunshine on evaporation, drier ground less (the Bowen
                # ratio). wet_cooling acts only above the latitude's annual
                # mean, which a wet spring never reaches: East China, Korea and
                # Japan, among the wettest springs of the mid-latitudes, stayed
                # 3-4 C too warm with the sea, the winds and the storms right.
                # Tl -= wet_sun x (soil wetness - wet_sun_ref) x sunshine / 480 W m-2.
                S_w = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                       p.solar_flux * distance_factor(d, p.eccentricity,
                                                       p.winter_solstice_day + p.perihelion_after_solstice,
                                                       p.year_days))
                wet_s = np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                Tl = Tl - np.where(land, p.wet_sun * (wet_s - p.wet_sun_ref) * S_w / LAND_COUPLING_SREF, 0.0)
            if self.tap is not None: self.tap('wet_sun', d, Tl)
            if p.rain_shading > 0 and rain_prev is not None:
                # e105: deep rain cloud shades the ground. The humid tropics
                # (Amazon, Congo, East African coast: 1.2-1.7 C too warm in
                # r51) and the summer-monsoon lands (East China, Korea,
                # Manchuria ~1.5 C too warm) sit under thick convective cloud
                # for months; the wet_sun term only spends sunshine on
                # evaporation, the cloud never lets it reach the ground.
                # Tl -= rain_shading x (1 - exp(-rain / rain_shading_mm)) x sunshine / 480 W m-2.
                S_r = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                       p.solar_flux * distance_factor(d, p.eccentricity,
                                                       p.winter_solstice_day + p.perihelion_after_solstice,
                                                       p.year_days))
                shade = p.rain_shading * (1.0 - np.exp(-rain_prev / p.rain_shading_mm))
                if p.rain_shading_wet_pow > 0 and p.soil_bucket_mm > 0:
                    # e105b: the Sahel, Burkina and north India rain for three
                    # months and are already 1.4-2.5 C too cold; shading them
                    # in the wet season made them colder. Only ground wet all
                    # year (the one-year mean soil water) keeps the full shade.
                    shade = shade * np.clip(soil_ann / (0.75 * capb), 0.0, 1.0) ** p.rain_shading_wet_pow
                Tl = Tl - np.where(land, shade * S_r / LAND_COUPLING_SREF, 0.0)
            if p.dry_heating > 0:
                # e54: the latitude-mean land column evaporates like an average
                # land. Dry ground puts its sunshine into heating the air
                # instead (Bowen ratio): the Thar and the Indus plain in May,
                # Iran's plateau and the Maghreb in late summer are 3-6 C above
                # their latitude's land mean (north India in April 30.6 C at
                # sea level against 24.3 for all land at 27.5 N), and the
                # model's dry interiors sat at that mean (Iran -3.1 C, north
                # India -3.3 C before the monsoon). wet_cooling only cools wet
                # ground and dry_coupling only ties the air faster to the same
                # mean. Warm the land by dry_heating x dryness of the bucket x
                # sunshine (TOA, against the 480 W/m2 coupling reference).
                S_dry = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                         p.solar_flux * distance_factor(d, p.eccentricity,
                                                         p.winter_solstice_day + p.perihelion_after_solstice,
                                                         p.year_days))
                dry = 1.0 - np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                if p.dry_heating_chi0 > 0:
                    # e54b: on a coast the sea air keeps replacing the heated
                    # layer (Chile, SW Australia, California stayed mild); only
                    # air that has crossed land (the advected share chi) keeps
                    # the dry ground's heat
                    dry = dry * np.clip((chi - p.dry_heating_chi0) / (1.0 - p.dry_heating_chi0), 0.0, 1.0)
                if p.dry_heating_warm_c != -99.0:
                    # e54c: dry ground heats the air through the day's sensible
                    # heat, which a low winter sun and long clear nights cancel:
                    # the dry winter plains of North China and Manchuria are
                    # cold, not warm (e54 warmed them 0.5-0.9 C on winters and
                    # springs already too warm), while North India's and Iran's
                    # warm dry seasons keep it. Full above this equilibrium
                    # temperature plus 8 K, none below it.
                    dry = dry * np.clip((Tl - p.dry_heating_warm_c) / 8.0, 0.0, 1.0)
                if p.dry_heating_mean_c != -99.0:
                    # e54d: sun on dry ground heats the deserts' and the dry
                    # subtropics' air, not the cold steppes': the Kazakh steppe
                    # and Mongolia already reach their summer heat through the
                    # continental column, and e54 warmed the Kazakh summer
                    # (+0.9 to +1.3 C on a summer 1.5-2.2 C too warm). Full
                    # where the cell's annual-mean equilibrium is 8 K above
                    # this, none below it.
                    dry = dry * np.clip((annual_eq - p.dry_heating_mean_c) / 8.0, 0.0, 1.0)
                if p.dry_heating_arid >= 0.0:
                    # e54e: deserts are dry all year; East China and Manchuria
                    # only before the monsoon, when the spring there was already
                    # 3-4 C too warm and e54 warmed it further (the dev31 holdout
                    # and mid-latitude groups failed on Manchuria, East China and
                    # the North China Plain). Gate on the soil's one-year mean
                    # dryness instead of the month's: full where it is dry all
                    # year, none where the mean dryness is below this.
                    dry_ann = 1.0 - np.clip(soil_ann / (0.75 * capb), 0.0, 1.0)
                    dry = dry * np.clip((dry_ann - p.dry_heating_arid) / (1.0 - p.dry_heating_arid), 0.0, 1.0)
                if p.dry_heating_cold_sst > -90 and getattr(self, '_sst_last', None) is not None:
                    # e113: deserts on a cold-current coast (the Namib, the Atacama, Baja) sit under a marine layer
                    # of upwelled-water air that the sun on dry ground does not heat: e54 warmed Namibia and Chile,
                    # already 0.8-1.7 C too warm, by as much as it warmed Najd and Iran (W3). Exempt land near a sea
                    # colder than dry_heating_cold_sst (3 K ramp), fading inland over dry_heating_cold_km.
                    if getattr(self, '_dh_near', None) is None:
                        dk, near = ndi.distance_transform_edt(g.land, return_indices=True)
                        self._dh_near = (near[0], near[1])
                        self._dh_prox = np.exp(-dk * g.cell_km / p.dry_heating_cold_km)
                    cold = np.clip((p.dry_heating_cold_sst - self._sst_last[self._dh_near]) / 3.0, 0.0, 1.0)
                    dry = dry * (1.0 - self._dh_prox * cold)
                Tl = Tl + np.where(land, p.dry_heating * dry * S_dry / LAND_COUPLING_SREF, 0.0)
                if p.dry_heating_hot > 0 and annual_eq is not None:
                    # e153: extra sunshine heating of dry ground in warm climates only (annual-mean land equilibrium
                    # ramping in over 8 K above dry_heating_hot_c). The hot plains run 2-4 C cold all year (Ganges
                    # -3.5, Sahel May -4, Najd -2.6) while a stronger dry_heating everywhere warmed the cold steppes
                    # (Kazakh steppe, Hokkaido: the r40 dry-heat refit failed its sealed set).
                    hot153 = np.clip((annual_eq - p.dry_heating_hot_c) / 8.0, 0.0, 1.0)
                    if p.dry_heating_hot_highland_m > 0:
                        # e153b: lowlands only (the warm plateaus are not the cold hot-dry plains)
                        if getattr(self, '_e122_hs', None) is None:
                            self._e122_hs = ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), 150.0 / g.cell_km, mode="nearest")
                        hot153 = hot153 * np.clip(1.0 - (self._e122_hs - p.dry_heating_hot_highland_m) / 500.0, 0.0, 1.0)
                    Tl = Tl + np.where(land, p.dry_heating_hot * dry * S_dry / LAND_COUPLING_SREF * hot153, 0.0)
                if p.desert_albedo > 0 and getattr(self, '_e194_rain', None) is not None:
                    # e194: bright bare sand where the model itself hardly rains (one-year memory)
                    bright = np.clip((p.desert_albedo_mm - self._e194_rain * p.year_days) / p.desert_albedo_mm, 0.0, 1.0)
                    Tl = Tl - np.where(land, p.desert_albedo * bright * S_dry / LAND_COUPLING_SREF, 0.0)
            if self.tap is not None: self.tap('dry_heating', d, Tl)
            if (p.cloud_radiation > 0 or p.cloud_longwave > 0) and cloud_prev is not None:
                # e4: the latitude-mean land column carries its latitude's mean
                # cloudiness. Where this step's sky is clearer than that mean,
                # more sunshine reaches the ground (dry interiors: Ghausi et
                # al. 2023) and, with dry air, more heat escapes to space
                # (clear-sky emissivity, Prata 1996: winter cold pools, the
                # Siberian High); cloudier and moister places the reverse.
                # Cloud cover from last step's humidity and rain (SPEEDY).
                fc, Wc = cloud_prev
                fbar = self._lat_mean(fc)
                dT = np.zeros_like(Tl)
                if p.cloud_radiation > 0:
                    fref = fbar
                    if p.cloud_reference == "earth" and g.cloud_ref is not None:
                        # e43: the latitude-mean land column carries the whole
                        # globe's land cloudiness at its latitude, not this
                        # domain's: in May at 27 N clear north India (Delhi 6.5 C
                        # above the latitude's land mean) and cloudy south China
                        # (Changsha 5 C below) share one domain mean, which
                        # left India 5 C too cold and China 4 C too warm
                        mpos = (d / p.year_days * 12.0 - 0.5) % 12.0
                        m0 = int(np.floor(mpos)); fr = mpos - m0
                        fref = (1.0 - fr) * g.cloud_ref[m0] + fr * g.cloud_ref[(m0 + 1) % 12]
                    elif p.cloud_reference not in ("domain", "earth"):
                        raise ValueError(f"unknown cloud_reference {p.cloud_reference!r}")
                    S = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                         p.solar_flux * distance_factor(d, p.eccentricity,
                                                         p.winter_solstice_day + p.perihelion_after_solstice,
                                                         p.year_days))
                    dT -= p.cloud_radiation * (fc - fref) * S / LAND_COUPLING_SREF
                if p.cloud_longwave > 0:
                    def clear_loss(f, w):
                        x = np.maximum(w, 0.0) / 10.0                  # column water in cm
                        eps = 1.0 - (1.0 + x) * np.exp(-np.sqrt(1.2 + 3.0 * x))
                        return (1.0 - f) * (1.0 - eps)
                    sigT4 = 5.67e-8 * (np.maximum(Tl, -60.0) + 273.15) ** 4
                    W_ref = self._lat_mean(Wc)
                    if p.lw_ref_rh > 0:
                        # e120: the reference column is the one the latitude-mean land temperature stands for (the
                        # EBM's land at this latitude and season at a fixed column RH), not this map's own mean: a map
                        # whose whole interior is too dry (the southern tropics fed from a sea off the map) or too wet
                        # (observed edges, e116) was its own reference and felt no water-vapour greenhouse change.
                        W_ref = p.lw_ref_rh * w_sat(self.z.land(lat, d) + p.land_offset)
                    W_lw = Wc
                    if p.lw_obs_pw > 0 and getattr(g, 'obs_pw', None) is not None:
                        # e148: on Earth grids the greenhouse sees the observed column (NCEP PW) blended in: the model's
                        # dry-season columns over South Asia's plains are 30-40 % short (10-18 vs 13-26 mm) and the
                        # cloud/longwave step cooled the cloudless pre-monsoon plain by 0.7-1.4 C (r63 land budget).
                        mpl = (d / p.year_days * 12.0 - 0.5) % 12.0
                        m0l = int(np.floor(mpl)); fl = mpl - m0l
                        pwl = (1.0 - fl) * g.obs_pw[m0l] + fl * g.obs_pw[(m0l + 1) % 12]
                        W_lw = np.where(land & np.isfinite(pwl), (1.0 - p.lw_obs_pw) * Wc + p.lw_obs_pw * np.nan_to_num(pwl), Wc)
                    dT -= p.cloud_longwave * sigT4 * (clear_loss(fc, W_lw) - clear_loss(fbar, W_ref)) / 10.0
                Tl = Tl + np.clip(dT, -15.0, 10.0)
            if self.tap is not None: self.tap('cloud', d, Tl)
            if p.snow_albedo > 0:
                # e16: the latitude-mean land column has no snow of its own.
                # Snow on the ground reflects most of the sunshine, so snowy
                # interiors stay colder through winter and warm late in spring
                # (Mongolia and Manchuria, which feed East Asia's winter
                # monsoon; the Kazakh steppe). Cover from last step's snow.
                S = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                     p.solar_flux * distance_factor(d, p.eccentricity,
                                                     p.winter_solstice_day + p.perihelion_after_solstice,
                                                     p.year_days))
                cover = np.where(land, 1.0 - np.exp(-swe / SNOW_COVER_MM), 0.0)
                Tl = Tl - p.snow_albedo * cover * S / LAND_COUPLING_SREF
            if p.land_albedo > 0 and getattr(g, 'obs_albedo', None) is not None:
                # e150: the land's own brightness (none before: every snow-free surface absorbed alike). Bright sand
                # (Sahara, Arabia ~0.32) runs cooler and dark forest (Amazon ~0.16) warmer than the reference surface,
                # in proportion to the day's sunshine. Earth grids only (NCEP surface shortwave up/down).
                S_a = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                       p.solar_flux * distance_factor(d, p.eccentricity,
                                                       p.winter_solstice_day + p.perihelion_after_solstice, p.year_days))
                Tl = Tl - np.where(land, p.land_albedo * (g.obs_albedo - p.land_albedo_ref) * S_a / LAND_COUPLING_SREF, 0.0)
            if self.tap is not None: self.tap('land_eq', d, Tl)
            if p.land_coupling_insolation > 0:
                # physics e2: the land surface ties the air to its temperature
                # through sunshine-driven mixing, strongly in summer and weakly
                # in winter (radiative cooling alone, ~30 days), so winter air
                # masses keep where they came from (Held & Suarez 1994)
                S = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                     p.solar_flux * distance_factor(d, p.eccentricity,
                                                     p.winter_solstice_day + p.perihelion_after_solstice,
                                                     p.year_days))
                sun = (S / LAND_COUPLING_SREF) ** p.land_coupling_insolation / (p.land_tau_days * DAY)
                if p.dry_coupling > 0:
                    # e36: sunshine on wet ground goes into evaporation, on dry
                    # ground into sensible heat that mixes a deep boundary
                    # layer within hours (Bowen ratio): sea air blowing over
                    # Iberia, Morocco or SW Australia in summer takes the
                    # land's heat within ~100 km, where the fitted ~1.2-day
                    # coupling carried the cool Atlantic and Indian Ocean air
                    # 500 km inland (summers 3 C too cool with the land's own
                    # equilibrium right). Dryness from the bucket's soil
                    # water, as wet_cooling uses it, or recent rain.
                    if p.soil_wet_cooling and p.soil_bucket_mm > 0:
                        wet_c = np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                    else:
                        wet_c = np.clip(soilP / (0.5 + 0.2 * np.maximum(Tl, 0.0)), 0.0, 1.0)
                    sun = sun * (1.0 + p.dry_coupling * (1.0 - wet_c))
                lam_land = sun + 1.0 / (p.land_radiative_days * DAY)
                lamT = np.where(land, lam_land, 1.0 / (p.ocean_tau_days * DAY))
            To = self._zonal_sea(lat, d)
            Tz = self.z.zonal(lat, d)
            if p.inland_sea_lag_days > 0:
                # e63: an enclosed sea or a lake is a mixed layer of its own,
                # 30-50 m of water warmed and cooled by the air over the
                # surrounding land (~25 W/m2/K): it follows the land with a
                # lag of one to two months. Taking the land's equilibrium at
                # once warmed the Yellow Sea, the Bohai and the inner East
                # China Sea 5-7 C above WOA18 in April and May and East
                # China's and Korea's springs with them.
                keep = np.exp(-dt_days / p.inland_sea_lag_days)
                Tl_sea = Tl if Tl_sea is None else keep * Tl_sea + (1.0 - keep) * Tl
                SST = self.sst(d, To, Tl_sea)
            else:
                SST = self.sst(d, To, Tl)
            if p.upwelling > 0:
                # e1: wind drives surface water right for positive Coriolis,
                # left for negative (hemisphere AND spin); offshore flow brings cold
                # water wells up - strongest in summer under the subtropical
                # highs' equatorward winds on west coasts (California, Iberia,
                # NW Africa, Chile). Last step's winds; the zonal belts at first.
                if uv_prev is None:
                    ue, ve, _, _ = self.zonal_wind(s)
                else:
                    ue, ve = uv_prev
                from .winds import ekman_turn
                ek_x, ek_y = ekman_turn(ue, ve, self.lat, retrograde=p.retrograde)
                index = gauss(ek_x * self.offshore[0] + ek_y * self.offshore[1], 100.0 / g.cell_km)
                SST = SST - p.upwelling * np.clip(index / 5.0, 0.0, 2.0) * self.upwelling_weight
            if p.shelf_air_coupling > 0 and T_prev is not None:
                # e64: a shelf sea is a 30-60 m water column that the air over it
                # warms and cools (the Bohai at 2 C and the Yellow Sea at 6 C in
                # January under the winter monsoon, 25 C in August), not the
                # land equilibrium's share an enclosed sea takes; the model's
                # shelf seas ran 2 C too warm in winter and 5-7 C too warm in
                # April and May, and East Asia's coasts with them. The water
                # follows the air with shelf_air_lag_days of memory.
                keep = np.exp(-dt_days / p.shelf_air_lag_days)
                air_shelf = T_prev if air_shelf is None else keep * air_shelf + (1.0 - keep) * T_prev
                SST = SST + p.shelf_air_coupling * self.shelf_share * (np.maximum(air_shelf, -1.8) - SST)
            if p.continental_sea_air > 0 and T_prev is not None and chi is not None:
                # e67: air that has crossed a continent and blows out over the
                # sea takes its heat (the winter monsoon over the Yellow, Japan
                # and East China Seas, cold-air outbreaks off New England: the
                # largest ocean heat losses on Earth), while sea air over a west
                # coast is already in balance with the water. The zonal ocean
                # column exchanges only with its latitude's mean air, so East
                # Asia's seas swung 13-24 C against WOA18's 10-26 and ran 3-5 C
                # warm in spring. The sea's mixed layer (~50 m, ~30 W m-2 K-1)
                # follows the air over it with continental_sea_lag_days of
                # memory, in proportion to the continental share of that air.
                keep = np.exp(-dt_days / p.continental_sea_lag_days)
                air_cont = T_prev if air_cont is None else keep * air_cont + (1.0 - keep) * T_prev
                w_c = p.continental_sea_air * np.where(ocean, np.clip(chi, 0.0, 1.0), 0.0)
                SST = SST + w_c * (np.maximum(air_cont, -1.8) - SST)
            if p.sst_source == "observed":
                # Earth diagnostics: the observed monthly sea surface (WOA18)
                # in place of the model's, to measure how much of the land
                # climate's error comes from the sea (upwelling included)
                if g.obs_sst is None:
                    raise ValueError('sst_source="observed" needs an Earth grid with obs_sst')
                mpos = (d / p.year_days * 12.0 - 0.5) % 12.0
                m0 = int(np.floor(mpos)); fr = mpos - m0
                SST = (1.0 - fr) * g.obs_sst[m0] + fr * g.obs_sst[(m0 + 1) % 12]
            if self.sst_record is not None:
                self.sst_record[round(float(d), 6)] = np.array(SST, copy=True)
            if self.tap is not None: self.tap('sst', d, SST)
            T_sea_eq = SST
            if p.sea_ice > 0:
                # e127: a sea at freezing point grows ice, and the air over ice relaxes to the ice's own
                # surface (as cold as the land beside it in the polar night), not to -1.8 C water: Hudson Bay,
                # Ungava, Okhotsk and the Baltic's north held the boreal coasts 5-10 C too warm in winter
                # (r54 u2_59n_76w January -14 C against -24). Cover = 0 at -1.0 C, full at -1.8 C; it
                # lingers sea_ice_melt_days after the water warms (bay ice melts in June-July); the ice
                # surface is the land equilibrium, capped at 0 C. Moisture keeps the water's temperature.
                SST_i = SST
                if p.sea_ice_broad_km > 0:
                    # e155: a cell freezes only if the broad sea around it is at freezing as well: the model's SE
                    # Alaska fjords sit at -1.8 C (WOA18 +4) and froze once the e127b gate was opened, cooling the
                    # BC coast 0.4 C; Hudson Bay, Okhotsk and the East Siberian Sea are broad cold seas (r64b
                    # Kolyma coast January -9 C vs -34 with the air held over half-open -1.8 C water).
                    sig_i = p.sea_ice_broad_km / g.cell_km
                    SST_b = gauss(np.where(ocean, SST, 0.0), sig_i) / np.maximum(gauss(ocean.astype(float), sig_i), 1e-6)
                    SST_i = np.maximum(SST, SST_b)
                f_ice = np.clip((-1.0 - SST_i) / 0.8, 0.0, 1.0) * ocean
                if p.sea_ice_air_c > -90 and T_prev is not None:
                    # e127b: the open subpolar ocean (Norwegian Sea, the Southern Ocean off Chile) overturns
                    # and never freezes; ice grows where land-chilled air keeps drawing heat out (Hudson
                    # Bay air -20 C). None with the air over the sea above sea_ice_air_c, all 10 K below it.
                    T_gate = T_prev
                    if p.sea_ice_land_gate > 0:
                        # e139: an enclosed sea freezes on the cold air poured off the land around it (Hudson Bay,
                        # Ungava, the Gulf of Bothnia), not on the air over its own water, which that water warms:
                        # the gate fed back on itself and held r57's Hudson Bay lowland 3-6 C warm in winter. Move
                        # the gate temperature toward the air over land within ~400 km by this x that land share.
                        if getattr(self, '_ice_land_share', None) is None:
                            self._ice_sig = 400.0 / g.cell_km
                            self._ice_land_share = gauss(land.astype(float), self._ice_sig)
                        near_land = gauss(np.where(land, T_prev, 0.0), self._ice_sig) / np.maximum(self._ice_land_share, 1e-6)
                        wg = np.clip(p.sea_ice_land_gate * self._ice_land_share, 0.0, 1.0)
                        T_gate = T_prev + wg * np.minimum(near_land - T_prev, 0.0)
                    f_ice_raw = f_ice
                    f_ice = f_ice * np.clip((p.sea_ice_air_c - T_gate) / 10.0, 0.0, 1.0)
                    if p.sea_ice_dark_s > 0:
                        # e167: in the polar night a sea at freezing point freezes whatever the air over it: with no sun
                        # the water only loses heat. The e127b gate (freeze only under air below sea_ice_air_c) locked the
                        # East Siberian Sea open (ice 0.09 in January, air -2..-4 C over it; Kolyma -9.6 C against -33.8).
                        # Full below sea_ice_dark_s W m-2 of daily sunshine, none above twice that (never reaches Hudson Bay).
                        S_i = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days), p.solar_flux)
                        dark = np.clip((2.0 * p.sea_ice_dark_s - S_i) / p.sea_ice_dark_s, 0.0, 1.0)
                        if p.sea_ice_open_km > 0:
                            # e168: a polar sea that opens equatorward onto a wide ocean is fed warm water from it (the
                            # Nordic and Irminger Seas by the Atlantic, the Bering Sea by the Pacific) and stays open in
                            # the polar night; one with land on its equatorward side (the East Siberian Sea, Hudson Bay,
                            # the Antarctic coast) is not. The model's Nordic Seas sit at -2 C (WOA18 +5..+7) and froze
                            # under e167, chilling East Greenland 18 C (bk_69n_26w -33 vs -15). No polar-night freezing where
                            # the sea share within sea_ice_open_km equatorward exceeds sea_ice_open_share (0.2 fade below).
                            if getattr(self, '_open_eq', None) is None:
                                self._open_eq = self._equatorward_sea(p.sea_ice_open_km)
                                # only in basins walled by continents (warm boundary currents need meridional coasts):
                                # the band ~10 deg equatorward must be >= 20 % land; the Southern Ocean (50-60 S, 2 %
                                # land) flows round the globe and its Antarctic coast still freezes
                                lat_e = np.abs(np.asarray(lat, float)) - 10.0
                                band_land = np.interp(np.sign(np.asarray(lat, float)) * lat_e, self.z.lat, self.z.fl)
                                self._open_eq = self._open_eq * np.clip((band_land - 0.1) / 0.1, 0.0, 1.0)
                            dark = dark * np.clip((p.sea_ice_open_share - self._open_eq) / 0.2, 0.0, 1.0)
                        f_ice = np.maximum(f_ice, f_ice_raw * dark)
                if p.sea_ice_melt_days > 0:
                    keep_i = np.exp(-dt_days / p.sea_ice_melt_days)
                    ice_state = f_ice if ice_state is None else np.maximum(f_ice, keep_i * ice_state)
                else:
                    ice_state = f_ice
                SST_h = SST
                if p.sea_ice_hold > 0:
                    # e165: the winter's ice must melt before the water warms (latent heat ~334 MJ m-3): the model sea
                    # warmed on the open ocean's spring curve, so James Bay and southern Hudson Bay ran 6-13 C warm in
                    # mid-June (r64e, ice-covered and near 0 C observed) and warmed Ungava, Manitoba and NW Ontario.
                    # Store sea_ice_hold x the freezing degree-days of the air over the ice; the sea's warmth above
                    # -1.8 C melts it; while ice is left the cover stays and the water is held at -1.8 C.
                    if ice_h is None:
                        ice_h = np.zeros_like(SST)
                    T_air_i = T_prev if T_prev is not None else np.minimum(Tl, 0.0)
                    grow = p.sea_ice_hold * ice_state * np.maximum(-T_air_i, 0.0)
                    if p.sea_ice_hold_enclosed > 0:
                        # e165b: only enclosed seas keep their ice into summer (Hudson / James Bay, Okhotsk, the Bering
                        # coasts, Bothnia); the open subpolar ocean overturns, and the model's too-cold Labrador Sea froze
                        # and held SW Greenland 2.5 C cold (sealed PP). Grow the store x a ramp of the land share within
                        # 400 km, none at sea_ice_hold_enclosed, full 0.2 above.
                        if getattr(self, '_hold_land', None) is None:
                            self._hold_land = gauss(land.astype(float), 400.0 / g.cell_km)
                        grow = grow * np.clip((self._hold_land - p.sea_ice_hold_enclosed) / 0.2, 0.0, 1.0)
                    melt = np.maximum(SST + 1.8, 0.0) * (1.0 - f_ice)
                    ice_h = np.where(ocean, np.maximum(ice_h + (grow - melt) * dt_days, 0.0), 0.0)
                    hold = np.clip(ice_h / 30.0, 0.0, 1.0)
                    ice_state = np.maximum(ice_state, hold)
                    SST_h = SST + hold * (-1.8 - SST)
                Tl_ice = Tl
                if p.ice_air_land > 0:
                    # e191: air over the ice takes the cold of the surrounding land (land-weighted mean, only colder)
                    if getattr(self, '_e191_lw', None) is None:
                        self._e191_lw = gauss(land.astype(float), p.ice_air_land_km / g.cell_km)
                    Tn = gauss(np.where(land, Tl, 0.0), p.ice_air_land_km / g.cell_km) / np.maximum(self._e191_lw, 1e-6)
                    wl = p.ice_air_land * np.clip(self._e191_lw / 0.2, 0.0, 1.0)
                    Tl_ice = np.where(land, Tl, Tl + wl * np.minimum(Tn - Tl, 0.0))
                T_sea_eq = SST_h + p.sea_ice * ice_state * (np.minimum(Tl_ice, 0.0) - SST_h)
                if p.westerly_winter_ice > 0:
                    # e185f: land share with winter sea ice as land, for the next step's westerly widening
                    lf = g.land.astype(float)
                    self._lb_ice = gauss(lf + p.westerly_winter_ice * (1.0 - lf) * np.clip(np.where(ocean, ice_state, 0.0), 0.0, 1.0), 1500.0 / g.cell_km)
                if self.tap is not None: self.tap('ice', d, ice_state)
            T_eq = np.where(land, Tl, T_sea_eq)
            self._sst_last = SST       # e113: the nearest sea's temperature for the next step's dry heating
            if p.sst_source == "model" and p.sst_damping_heat_only and p.sst_damping > 0:
                # e126: the damped swing sets only the heat the sea gives the air (T_eq above); the moisture,
                # convection and inflow below keep the undamped sea the rain settings were fitted around
                # (calibration/range_20261124: damping alone fixed the maritime lag but wetted every west coast)
                # A prescribed observed sea supplies both uses directly; it has
                # no modeled damping anomaly to undo.
                SST = SST + (self.z.sea(lat, d, p.sst_offset, 0.0, p.sst_damping_lat, p.sst_tropical, p.sst_tropical_lat, 0.0, p.sst_ocean_offset, p.sst_ocean_lat0, p.sst_ocean_lat1) - To)

            # ---- parts of the winds and storms that do not depend on temperature
            u0, v0, phi_i, phi_h = self.zonal_wind(s)
            split = p.heat_land_friction > 0 or p.water_land_friction > 0
            if split:
                # e62: one wind was both the surface wind that carries heat
                # and the ~850 hPa wind that carries water. NCEP's January
                # surface westerlies over Iberia, central Europe and the US
                # Midwest are 1-2 m/s, the 850 hPa flow above them 6-10, and
                # slowing the model's belts over land for both (e57) mended
                # the Midwest's and Europe's heat but starved Central Asia,
                # Anatolia and the Levant of westerly water. Slow the belts
                # over land separately in the two winds.
                fh = 1.0 - p.heat_land_friction * self.land_friction
                fw = 1.0 - p.water_land_friction * self.land_friction
                u0h, v0h = u0 * fh, v0 * fh
                u0, v0 = u0 * fw, v0 * fw
            if p.subtropical_high > 0:
                us, vs = self.subtropical_high_wind(s, phi_h)
                u0, v0 = u0 + us, v0 + vs
                if split:
                    u0h, v0h = u0h + us, v0h + vs
            uM = vM = None
            if p.monsoon_heating > 0 and heating_prev is not None:
                # e4b: latent heating aloft drives low-level flow toward it by
                # the Sverdrup balance, beta*v = f*dw/dz (Rodwell & Hoskins
                # 2001): poleward inflow under heavy warm-season rain (the
                # East Asian south-westerlies), equatorward flow under dry
                # skies (Etesians, Portuguese and Californian northerlies).
                # ~1 m/s * tan(lat) per mm/day of rain beyond monsoon_rain0;
                # it carries heat and moisture but does not feed the
                # convergence that makes rain (no runaway).
                vN = p.monsoon_heating * np.tan(np.radians(np.clip(np.abs(lat), 0.0, 60.0))) \
                    * (heating_prev - p.monsoon_rain0)
                vN = np.clip(vN, -MONSOON_MAX_MS, MONSOON_MAX_MS) * np.sign(lat)
                th = np.radians(p.north_bearing)
                uM, vM = vN * np.sin(th), vN * np.cos(th)
                u0, v0 = u0 + uM, v0 + vM
                if split:
                    u0h, v0h = u0h + uM, v0h + vM
            # transient eddies (storms) mix heat and moisture between land and
            # sea regardless of the mean wind; modelled as exchange with the
            # surroundings (Gaussian of radius eddy_scale_km) at a rate that
            # peaks in the storm track
            sw, so = p.storm_width * self.synoptic_scale, 13.0 * self.f_band * self.synoptic_scale
            centre = phi_h + so
            if p.storm_baroclinic > 0 and T_prev is not None:
                # e68: storms grow where the north-south temperature contrast is
                # sharpest, and that is not one latitude round the planet: over
                # East Asia in spring the cold continent against the warming
                # subtropics holds the jet and its fronts at 30-35 N until the
                # Meiyu ends in July, while over the oceans and in summer they
                # run far poleward. The planet-wide band put April's storms at
                # 45 N, leaving East China and Japan's springs dry, sunny and
                # 3-4 C too warm. Centre the band, by storm_baroclinic, on the
                # baroclinicity-weighted latitude of each meridian (last step's
                # sea-level air smoothed over ~2,000 km along the latitude and
                # ~300 km across it; weight = poleward cooling squared, 20-70 deg),
                # smoothed along the latitude again.
                sx, sy = BAROCLINIC_SMOOTH_KM / g.cell_km, 300.0 / g.cell_km
                Ts = ndi.gaussian_filter(T_prev, (sy, sx), mode="nearest")
                dTdlat = np.gradient(Ts, axis=0) / np.where(np.abs(np.gradient(lat, axis=0)) > 1e-9, np.gradient(lat, axis=0), 1e-9)
                cool = np.clip(-dTdlat * np.sign(lat), 0.0, None) * ((np.abs(lat) >= 20.0 * self.f_band) & (np.abs(lat) <= 70.0 * self.f_band))
                if p.storm_baroclinic_cold_c != -99.0:
                    # storms feed on the polar air mass: count the contrast only
                    # where the air is cool (full 10 K below this, none above),
                    # not the shallow hot edges of summer deserts (Mexico, the
                    # Maghreb, Iran, the Cape went 12-50 % worse without it)
                    cool = cool * np.clip((p.storm_baroclinic_cold_c - Ts) / 10.0, 0.0, 1.0)
                if p.storm_baroclinic_humid_rh > 0 and W_prev is not None:
                    # e68h: fronts that grow and rain are where moist air meets
                    # the contrast: the Meiyu-Baiu front is a sharp moisture
                    # front with a weak temperature step, while a summer
                    # desert's hot edge is a dry contrast that steers no storms
                    # (count the contrast only under a humid column, full 0.2
                    # above the threshold relative humidity)
                    rh_s = ndi.gaussian_filter(W_prev, (sy, sx), mode="nearest") / np.maximum(w_sat(Ts), 1e-6)
                    cool = cool * np.clip((rh_s - p.storm_baroclinic_humid_rh) / 0.2, 0.0, 1.0)
                wgt = cool ** 2
                tot = wgt.sum(axis=0)
                phi_b = np.where(tot > 1e-12, (wgt * lat).sum(axis=0) / np.maximum(tot, 1e-12), np.nan)
                plan = np.nanmean(centre) if np.ndim(centre) else float(centre)
                phi_b = np.where(np.isfinite(phi_b), phi_b, plan)
                phi_b = ndi.gaussian_filter1d(phi_b, sx, mode="nearest")
                if p.storm_baroclinic_max_deg > 0:
                    # the subtropical deserts' hot edges are shallow contrasts
                    # that steer no storms: let the band move at most this far
                    # from the planet's storm latitude
                    phi_b = np.clip(phi_b, plan - p.storm_baroclinic_max_deg, plan + p.storm_baroclinic_max_deg)
                centre = (1.0 - p.storm_baroclinic) * centre + p.storm_baroclinic * phi_b[None, :]
            if self.plateau_steer is not None:
                # e72: downwind of a high plateau the cold-season jet splits around it
                # and its storms run along the plateau's equatorward edge (the Meiyu-
                # Baiu front holds at 30-35 N east of Tibet until the jet jumps north
                # of the plateau in July); a zonal band put April's storms at 45 N.
                # Pull the band to edge + offset while it would run into the plateau
                # (band equatorward of the plateau's poleward edge + 2 deg, full 2 deg
                # inside), scaled by how much plateau lies upwind.
                ps = self.plateau_steer
                ccol = np.abs(np.mean(np.broadcast_to(centre, lat.shape), axis=0))
                target = ps["edge"] + p.storm_plateau_offset_deg
                if p.storm_plateau_season <= 1.0:
                    # e72b: the model's band runs 40-53 N east of Tibet all year, always
                    # poleward of the plateau, so the blocking trigger never fires; the
                    # real jet sits south of the plateau from autumn to late spring and
                    # jumps north of it in early summer: gate by the season instead
                    gate = float(np.clip((p.storm_plateau_season + 0.25 - s) / 0.5, 0.0, 1.0))
                    act = gate * np.clip((ccol - target) / 2.0, 0.0, 1.0)
                else:
                    act = np.clip((ps["top"] + 2.0 - ccol) / 2.0, 0.0, 1.0) * np.clip((ccol - target) / 2.0, 0.0, 1.0)
                pull = p.storm_plateau * ps["strength"] * act
                shift = (pull * (ccol - target) * ps["sign"])[None, :]
                if p.storm_plateau_reach_deg > 0:
                    # e72d: the plateau splits the jet: it steers the subtropical branch,
                    # while storms far poleward of it keep the planet's band (on sealed set f
                    # the whole-column pull starved eastern Siberia's storms at 60+ N)
                    shift = shift * np.clip((ps["top"][None, :] + p.storm_plateau_reach_deg - np.abs(lat)) / 5.0, 0.0, 1.0)
                centre = np.broadcast_to(centre, lat.shape) - shift
            storm = np.exp(-((lat - centre) / sw) ** 2) * (1 - p.storm_seasonality * s)
            if p.storm_asym > 0:     # v5: storms breed off the warm-current coasts
                side = (1.0 if p.retrograde else -1.0) * self.basin_side
                storm = storm * np.clip(1.0 + p.storm_asym * side, 0.15, 2.0)
                # ... and reach further equatorward there
                shift = p.storm_reach * self.synoptic_scale * np.clip(side, 0, 1)
                storm = np.maximum(storm, np.exp(-((lat - (phi_h + so - shift)) / sw) ** 2)
                                   * (1 - p.storm_seasonality * s) * np.clip(side, 0, 1) * p.storm_asym)
            if p.subpolar_storm > 0:
                # e198: the ocean storm track runs north-east with the warm water into the pole-open subpolar basin
                # (the Icelandic Low: Iceland 1,190 mm, SE Greenland 1,160 mm, the model 240 / 180 with its zonal band
                # at 45-50 N in winter); same basin geometry as e183, spread a synoptic radius onto the coasts
                if getattr(self, '_subpolar_storm_w', None) is None:
                    wsp = getattr(self, '_subpolar_w', None)
                    if wsp is None:
                        wsp = self._subpolar_weight()
                    self._subpolar_storm_w = gauss(wsp, p.subpolar_storm_km / g.cell_km)
                storm = storm + p.subpolar_storm * self._subpolar_storm_w * (1 - p.storm_seasonality * s)
            if p.cold_high_storms > 0 and getattr(self, "last_pres", None) is not None and T_prev is not None:
                # e48: depressions travel around a cold anticyclone, not through
                # it: the Siberian High keeps the winter storm track off
                # Manchuria and Korea (Harbin 3 mm in January, the model 38 and
                # 5 C too warm: the storm field put the full Pacific track over
                # the frozen plain and mixed in the seas' heat and water). The
                # storm field (lift and eddy exchange of heat and water) falls
                # by exp(-k x hPa) under the highs the pressure winds build
                # (last temperature pass) where their air is below freezing
                # (sea-level equivalent; all of k from -10 C): the mild highs
                # over Texas or the autumn continent keep their storms
                cold = np.clip(-T_prev / COLD_HIGH_C, 0.0, 1.0)
                storm = storm * np.exp(-p.cold_high_storms * cold * np.maximum(self.last_pres, 0.0) / 100.0)
            if p.westerly_storm > 0:
                # e200: the ocean's cyclones keep running downwind over land and fade with the land fetch: Atlantic lows
                # reach the Urals and West Siberia in winter (Yekaterinburg ~20 mm in January; the model 3 mm and no
                # storms Nov-Mar), but not Yakutia, 6,000 km of land downwind. A floor on the storm field from the
                # upwind sea share (memory westerly_storm_km), |lat| westerly_storm_lat0..lat1, applied after e48: the
                # depressions bring their own track under a cold high
                if getattr(self, '_westerly_storm_w', None) is None:
                    al_ = np.abs(lat)
                    band_ = np.clip((al_ - p.westerly_storm_lat0) / 6.0, 0.0, 1.0) * np.clip((p.westerly_storm_lat1 - al_) / 6.0, 0.0, 1.0)
                    self._westerly_storm_w = (1.0 - self._upwind_land(p.westerly_storm_km)) * band_
                storm = np.maximum(storm, p.westerly_storm * self._westerly_storm_w * (1 - p.storm_seasonality * s))
            eddy = eddy_exchange_rate(p.eddy_rate, storm, s, p.eddy_seasonality)
            tropical = None
            if p.tropical_storms > 0:
                # e47: monsoon depressions and tropical cyclones form over seas
                # warmer than ~26.5 C (Gray 1968) and carry the warm sea's
                # water hundreds of kilometres inland: half the monsoon rain of
                # central India (Hunt & Fletcher 2019), the Baiu and typhoon
                # rain of southern Japan, the Gulf coast's summer storms. The
                # storm track lives in the westerlies only, so the sub-tropical
                # coasts got their summer rain from the mean wind alone.
                # Storm-track equivalent: lift and moisture exchange as the
                # mid-latitude storms', not heat.
                warm = np.where(ocean, np.clip((SST - TROPICAL_SST[0]) / (TROPICAL_SST[1] - TROPICAL_SST[0]), 0.0, 1.0)
                                * self.tropical_open, 0.0)
                tropical = p.tropical_storms * gauss(warm, p.tropical_storm_km / g.cell_km)
            sigE = p.eddy_scale_km / g.cell_km
            # e38: water travels a shorter way than heat: an eddy that carries
            # moist air poleward or inland lifts and cools it and rains much of
            # the water out on the way, while its heat arrives. Manchuria's
            # winter drew Pacific water 850 km inland against the westerlies
            # and snowed it out of supersaturated cold air (42 mm a month in
            # January against 5).
            sigW = (p.eddy_moisture_scale_km or p.eddy_scale_km) / g.cell_km

            # winds and temperature depend on temperature: iterate within the
            # step (t_iters > 1) instead of lagging one step behind
            # start from the previous step carried along its seasonal trend
            # (same converged answer, fewer passes)
            if T_prev is None:
                T_ref = T_eq
            elif T_prev2 is not None and p.t_iters > 1:
                T_ref = T_prev + (T_prev - T_prev2)
            else:
                T_ref = T_prev
            u=v=uh=vh=None
            heat_inputs = None
            def solve_temperature(T_state, first_iteration):
                nonlocal u,v,uh,vh,heat_inputs
                # ---- winds
                T_anom = T_state - Tz
                if p.slp_large > 0 or p.slp_local > 0:
                    ut, vt = self.pressure_wind(T_anom)      # physics e5
                else:
                    ut, vt = self.thermal_wind(T_anom)
                if p.wind_cap > 0:
                    # e6: surface winds are friction-limited; without a ceiling,
                    # strong small-scale heat lows feed back on themselves
                    # (wind -> sharper contrast -> more wind) and the
                    # temperature-wind iteration runs away on some coastlines.
                    # Unchanged below half the cap, saturating at the cap.
                    sp = np.hypot(ut, vt)
                    knee = 0.5 * p.wind_cap
                    over = (sp - knee) / (p.wind_cap - knee)
                    f_cap = np.where(sp > knee, (knee + (p.wind_cap - knee) * np.tanh(np.maximum(over, 0.0)))
                                     / np.maximum(sp, 1e-9), 1.0)
                    ut, vt = ut * f_cap, vt * f_cap
                u = (u0 + ut) * self.drag
                v = (v0 + vt) * self.drag
                if p.wind_source == "observed":
                    # Earth diagnostics: observed monthly surface winds in place
                    # of the model's, for heat and water alike, to measure how
                    # much of a region's error the circulation causes
                    mpos = (d / p.year_days * 12.0 - 0.5) % 12.0
                    m0 = int(np.floor(mpos)); fr = mpos - m0
                    u = (1.0 - fr) * g.obs_wind[m0, 0] + fr * g.obs_wind[(m0 + 1) % 12, 0]
                    v = (1.0 - fr) * g.obs_wind[m0, 1] + fr * g.obs_wind[(m0 + 1) % 12, 1]
                # e62: the heat solver and the air's land fetch take the heat wind
                uh, vh = ((u0h + ut) * self.drag, (v0h + vt) * self.drag) if split else (u, v)
                lam = lamT
                if p.ocean_tau_stable > 0:
                    # e3: air warmer than the sea under it is stable: a shallow
                    # surface layer takes the sea's temperature within hours
                    # (desert air blowing over a cold current stays aloft,
                    # above the marine inversion); cold air over warm sea
                    # keeps the slower convective adjustment
                    warm = np.clip((T_state - T_eq) / 2.0, 0.0, 1.0) * ocean
                    lam = lamT + warm * (1.0 / (p.ocean_tau_stable * DAY) - lamT)
                if p.ocean_tau_unstable > 0:
                    # e51: air colder than the sea under it is unstable: a
                    # convective layer of 1-2 km takes up ~20 W/m2 per K of
                    # contrast and the sea's warmth in about a day (Japan's
                    # winter monsoon crosses the Sea of Japan in half a day and
                    # arrives at +5 C, not the -1 C a 2.7-day relaxation left
                    # it: the islands' Pacific side then sat at 130 % humidity
                    # and rained as much as the snow coast). Warm air over a
                    # cold sea keeps its own rate (ocean_tau_stable).
                    cold = np.clip((T_eq - T_state) / 2.0, 0.0, 1.0) * ocean
                    rate = 1.0 / (p.ocean_tau_unstable * DAY)
                    if p.ocean_unstable_cap > 0:
                        # e51b: the convective layer deepens with the contrast, so a
                        # cold outbreak over a warm sea (Sea of Japan, Yellow Sea in
                        # December) warms only so many degrees a day; mild autumn
                        # contrasts keep the fast rate. Never slower than lamT.
                        contrast = np.maximum(T_eq - T_state, 1e-6)
                        rate = np.maximum(np.minimum(rate, p.ocean_unstable_cap / DAY / contrast), lamT)
                    lam = lam + cold * (rate - lamT)
                if p.land_stable_rate > 0:
                    # e52: air warmer than the ground under it is stable: mild
                    # sea air over winter land forms a shallow layer (~300 m)
                    # that loses ~40 W/m2 to the ground and to space and cools
                    # by several degrees a day, so the Atlantic's 10 C air is
                    # below freezing a few hundred kilometres inland. The
                    # land's own coupling (sunshine, or 15 days in the dark)
                    # let marine air keep its warmth thousands of kilometres
                    # inland, so the land settings were fitted to a sea 3-9 C
                    # too cold in winter (the Black Sea at 0 C, the western
                    # Mediterranean at 6): with the real sea the British
                    # Isles' winter was 4.5 C too warm. Air colder than the
                    # ground (daytime heating, convective) keeps the land rate.
                    warm = np.clip((T_state - T_eq) / 2.0, 0.0, 1.0) * land
                    rate_s = p.land_stable_rate
                    if p.land_stable_inland_rate > 0:
                        # e52b: the stable layer deepens and cools along a long trajectory over
                        # winter land; on a coast fresh sea air keeps renewing it. Air reaching the
                        # prairies across 1,000+ km of land stayed 5-8 C too mild in January (more so
                        # with the Pacific on the map: -9 C at pad 1,100, -1 C at 2,200, observed -14)
                        # while one stronger rate everywhere chilled BC's and Britain's coasts. Add
                        # this rate in proportion to the land share upwind (land_stable_fetch_km).
                        if getattr(self, '_stable_up', None) is None:
                            self._stable_up = self._upwind_land(p.land_stable_fetch_km)
                        rate_s = rate_s + p.land_stable_inland_rate * self._stable_up
                    if p.land_stable_barrier_rate > 0:
                        # e52c: what keeps a winter interior's cold pool is a range upwind that low marine
                        # air cannot cross (the prairies behind the Rockies), not the land share: Atlantic air
                        # reaches eastern Europe and the Volga freely (r52 already 0.7-1.6 C too cold there,
                        # and e52b's land-share weighting chilled them further). Add this rate in proportion
                        # to the upwind crest's height above the cell, full at land_stable_barrier_km.
                        if getattr(self, '_stable_bar', None) is None:
                            self._stable_bar = np.clip(self._upwind_crest(p.land_stable_barrier_fetch_km) / 1000.0
                                                       / p.land_stable_barrier_km, 0.0, 1.0)
                        rate_s = rate_s + p.land_stable_barrier_rate * self._stable_bar
                    lam = lam + warm * np.maximum(rate_s / DAY - lamT, 0.0)

                if p.cold_stagnation > 0 or p.cold_stagnation_wind > 0:
                    # e158: the winter cold pole (Yakutia, Kolyma, the Mackenzie and Yukon basins) sits under a
                    # stagnant anticyclone: the air over the coldest land neither moves nor mixes and takes the
                    # ground's temperature (r65 Okhotsk inland: land_eq matches the observed winter, the air
                    # runs 3.5-4.4 C warmer Oct-Jan). Over land whose equilibrium is below cold_stagnation_c
                    # (full 10 K colder) the air couples to it at cold_stagnation per day and the heat wind
                    # slows by cold_stagnation_wind. The milder cold west (Volga) stays below the threshold.
                    c158 = np.where(land, np.clip((p.cold_stagnation_c - Tl) / 10.0, 0.0, 1.0), 0.0)
                    if p.cold_stagnation > 0:
                        lam = lam + c158 * p.cold_stagnation / DAY
                    if p.cold_stagnation_wind > 0:
                        damp = 1.0 - np.clip(p.cold_stagnation_wind, 0.0, 1.0) * c158
                        uh, vh = uh * damp, vh * damp
                if self.heat_record is not None:
                    heat_inputs = (T_state, lam, uh, vh)
                # ---- temperature (sea-level equivalent), then lapse rate
                if p.eddy_rate > 0:
                    if p.eddy_heat_terrain_km > 0 and p.eddy_heat_terrain_relative > 0:
                        # e100b: as e100, but relative to the receiving cell: ground above the cell blocks the
                        # exchange (the Ganges plain does not take the Tibetan side's air: north India 3 C too
                        # cold all year), ground at or below it does not (the plateau still mixes along its own
                        # level; absolute e100 warmed Tibet 2-4 C). Weighted eddy means at reference heights
                        # 0, 0.5, ... km with weight exp(-max(h_j - H, 0) / scale), interpolated at each cell.
                        # e100c: only ground more than eddy_heat_terrain_offset_km above the cell blocks: the
                        # Mongolian ramp (1-1.5 km above the North China plain) still sends its winter cold
                        # down (e100b warmed Korea/Japan/north China 1.5-3 C), the Himalayan wall (4-5 km) not.
                        if self._eddy_w is None:
                            hk = np.maximum(np.where(g.land, g.elev, 0.0), 0.0) / 1000.0
                            levels = np.arange(0.0, max(float(hk.max()), 0.0) + 0.5001, 0.5)
                            ws = [np.exp(-np.maximum(hk - H - p.eddy_heat_terrain_offset_km, 0.0) / p.eddy_heat_terrain_km) for H in levels]
                            self._eddy_w = (hk, levels, ws, [np.maximum(gauss(w, sigE), 1e-9) for w in ws])
                        hk, levels, ws, wns = self._eddy_w
                        means = [gauss(w * T_state, sigE) / wn for w, wn in zip(ws, wns)]
                        pos = np.clip(hk / 0.5, 0.0, len(levels) - 1.0)
                        i0 = np.minimum(np.floor(pos).astype(int), len(levels) - 2) if len(levels) > 1 else np.zeros_like(pos, int)
                        fr = pos - i0
                        stack = np.stack(means)
                        Tmix = np.take_along_axis(stack, i0[None], 0)[0] * (1.0 - fr) + \
                            np.take_along_axis(stack, np.minimum(i0 + 1, len(levels) - 1)[None], 0)[0] * fr
                    elif p.eddy_heat_terrain_km > 0:
                        # e100: a storm moves air along level surfaces; a mountain wall stops the low-level
                        # exchange. The interior's winter cold pool (BC's plateau, ~1 km) reached the fjord
                        # coast behind the Coast Mountains as freely as the Pacific air: BC's coast sat at
                        # -7 C in February against +1. Weight each cell in the eddy mean by
                        # exp(-elevation / eddy_heat_terrain_km) (sea and lowlands 1).
                        if self._eddy_w is None:
                            self._eddy_w = np.exp(-np.maximum(np.where(g.land, g.elev, 0.0), 0.0) / (1000.0 * p.eddy_heat_terrain_km))
                            self._eddy_wn = np.maximum(gauss(self._eddy_w, sigE), 1e-9)
                        Tmix = gauss(self._eddy_w * T_state, sigE) / self._eddy_wn
                    else:
                        Tmix = gauss(T_state, sigE)
                    eh = eddy if p.eddy_heat == 1.0 else eddy * p.eddy_heat
                    return self.solver.solve(uh, vh, p.heat_diffusion, lam + eh,
                                            lam * T_eq + eh * Tmix, T_eq, guess=T_prev if first_iteration else T_state,
                                            face=self.heat_face())
                else:
                    return self.solver.solve(uh, vh, p.heat_diffusion, lam, lam * T_eq, T_eq, guess=T_prev if first_iteration else T_state,
                                             face=self.heat_face())
            retry_callback=(lambda info:temperature_retry(dict(seasonal_step=n+1,day=float(d),**info))) if temperature_retry else None
            temperature=iterate_temperature(solve_temperature,T_ref,p.t_iters,p.t_relaxation,p.t_adaptive_retries,
                                            on_retry=retry_callback, acceleration=p.t_anderson)
            Tsl,update=temperature.temperature,temperature.update
            update_max=float(update.max())
            self.t_iterations.append(temperature.iterations)
            self.t_stages.append(temperature.stages)
            # Observe the existing stopping test without changing the solve.
            # Reaching the last allowed iteration is not necessarily failure:
            # it can satisfy the tolerance on that same iteration.
            self.t_converged.append(temperature.converged)
            self.t_update_max.append(update_max)
            self.t_update_inmap_max.append(float(update[g.inmap].max()))
            if not temperature.converged and p.t_require_convergence:
                raise TemperatureConvergenceError(n+1,d,temperature,update[g.inmap].max())
            if self.heat_record is not None and n >= spinup:
                state, rate, heat_u, heat_v = heat_inputs
                # The last linear solve's coefficients act on its solved air
                # temperature. Keep the rate-evaluation state separate: they
                # agree only within the fixed-point convergence tolerance.
                self.heat_record[round(float(d), 6)] = dict(
                    surface_c=SST.copy(), air_c=Tsl.copy(), rate_state_c=state.copy(),
                    lambda_s=np.broadcast_to(rate, Tsl.shape).copy(),
                    u_ms=heat_u.copy(), v_ms=heat_v.copy())
            lapse = p.lapse_rate
            if p.lapse_seasonal != 0:
                # e25: summer sunshine mixes the lowest kilometres nearly dry-
                # adiabatically (6.5-8 K/km), while winter nights pool cold air
                # in valleys and basins under inversions (3-4 K/km), so high
                # ground is colder in summer and milder in winter than one
                # year-round rate gives (Chile's Andes 9-11 C too warm in
                # summer at the fitted 4.4 K/km)
                lapse = p.lapse_rate * (1.0 + p.lapse_seasonal * s)
            if p.lapse_tropical != 0:
                # e146: the tropical near-surface lapse is close to moist-adiabatic all year (no winter inversions);
                # with one fitted 4.35 K/km, tropical uplands ran warm against their own lowlands (r63, within-region:
                # +1.44 K/km at 0-12 deg, +0.57 at 12-24, +0.07 at 48-70): East African and Zambian plateaus too warm,
                # West African and Amazon lowlands too cold. Extra K/km, full to lat0 and gone by lat1.
                lapse = lapse + p.lapse_tropical * np.clip((p.lapse_tropical_lat1 - np.abs(lat))
                                                          / max(p.lapse_tropical_lat1 - p.lapse_tropical_lat0, 1e-6), 0.0, 1.0)
            T = Tsl - lapse * h_km
            if p.relief_lapse != 0:
                # e147: ground above its broad surroundings (ridges, escarpments, the plateau rims) is ventilated by
                # free air and follows a steeper lapse than the broad plateau, which heats its own air (r63
                # within-region bias vs height: +1.44 K/km at 0-12 deg, +0.57 at 12-24, +0.07 at 48-70; a
                # uniform steeper tropical lapse, e146, cooled the Andes and whole basins instead). Extra K/km on
                # the height above the ~relief_sigma_km-smoothed land, faded by latitude.
                if getattr(self, '_relief_w', None) is None:
                    hs = ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), p.relief_sigma_km / g.cell_km, mode='nearest')
                    ls = ndi.gaussian_filter(g.land.astype(float), p.relief_sigma_km / g.cell_km, mode='nearest')
                    rel = np.where(g.land, h_km - hs / np.maximum(ls, 1e-6) / 1000.0, 0.0)
                    fade = np.clip((p.relief_lapse_lat1 - np.abs(lat)) / max(p.relief_lapse_lat1 - p.relief_lapse_lat0, 1e-6), 0.0, 1.0)
                    if p.relief_positive_only:
                        rel = np.maximum(rel, 0.0)   # e147b: lowlands beside mountains are not warmed
                    self._relief_w = rel * fade
                T = T - p.relief_lapse * self._relief_w
            if p.plateau_heating != 0:
                # e134: a broad high plateau is an elevated heat source in summer and an elevated cold surface in
                # winter: its air is the plateau's own boundary layer, not free air reduced along a lapse rate
                # (Tibet r56: winter +2 to +4 C, summer -3 to -4 C at 4.7 km; seasonal range 5 C too small). Add
                # plateau_heating x season index x a weight from the ground ~300 km around rising over 1.5-3.5 km.
                if getattr(self, '_plateau_w', None) is None:
                    sm = ndi.gaussian_filter(np.where(g.land, g.elev, 0.0), 300.0 / g.cell_km, mode="nearest") / 1000.0
                    self._plateau_w = np.clip((sm - p.plateau_heating_km) / 2.0, 0.0, 1.0)
                    # extratropical plateaus only: the Altiplano's season is weak and its range already too large
                    self._plateau_w = self._plateau_w * np.clip((np.abs(lat) - 20.0 * self.f_band) / (15.0 * self.f_band), 0.0, 1.0)
                    if p.plateau_heating_cell:
                        # e134b: on the plateau itself, not in the basins beside it (the Tarim / Hexi corridor took
                        # the smoothed weight and got a range 1-2 C too large)
                        self._plateau_w = self._plateau_w * np.clip((h_km - p.plateau_heating_km) / 2.0, 0.0, 1.0)
                T = T + p.plateau_heating * self._plateau_w * s
            if p.snow_inversion > 0:
                # e128: over snow in the dark half of the year the ground radiates
                # to space and the lowest tens of metres decouple from the mixed
                # air above (Yakutia, the Yukon, Hudson Bay lowlands: 2 m air
                # 5-10 K below 850 hPa). Station air sits in that inversion;
                # the mixed air the heat solve carries does not.
                S_i = daily_insolation(lat, declination(d - p.snow_inversion_lag_days, p.tilt, p.winter_solstice_day, p.year_days), p.solar_flux)   # e192 lag
                dark = np.clip(1.0 - S_i / p.snow_inversion_s, 0.0, 1.0)
                cover_i = np.where(land, 1.0 - np.exp(-swe / SNOW_COVER_MM), 0.0)
                dinv = p.snow_inversion * cover_i * dark
                if p.snow_inversion_cloud > 0 and cloud_prev is not None:
                    # e157: the inversion forms under clear skies (the Siberian and Canadian winter highs); cloud
                    # returns longwave to the snow and keeps the 2 m air mixed (the Atlantic-fed Volga, Kazakh and
                    # Krasnoyarsk winters, which e128 cooled though already cold). Last step's cloud cover.
                    dinv = dinv * np.clip(1.0 - p.snow_inversion_cloud * cloud_prev[0], 0.0, 1.0)
                if p.snow_inversion_open > 0:
                    # e170: open water nearby keeps the ground layer mixed: the North Atlantic-fed coasts (Lapland,
                    # Iceland, East Greenland's ice edge) never decouple like Yakutia or the Yukon (r66 screen:
                    # e128 gained 16-25 % on the tundra but cooled bk_69n_20e, bk_69n_26w 10-40 %). Share of
                    # unfrozen sea within snow_inversion_open_km (model sea and model ice); none at that share.
                    open_sea = np.where(ocean, 1.0 - (ice_state if ice_state is not None else 0.0), 0.0)
                    open_sh = gauss(open_sea, p.snow_inversion_open_km / g.cell_km)
                    dinv = dinv * np.clip(1.0 - open_sh / p.snow_inversion_open, 0.0, 1.0)
                if p.snow_inversion_basin_m > 0:
                    # e176: the deepest winter inversions pool in valleys ringed by ridges (Verkhoyansk, Oymyakon,
                    # the Kolyma and Yukon basins: -45 to -50 C), where drained cold air cannot be mixed away; on
                    # open plains (West Siberia, r67 screen: e128 cooled bk_60n_70e 3-4 C too cold) the wind keeps
                    # the ground layer shallower. Depth below the smoothed highest land within snow_inversion_basin_km.
                    if getattr(self, "_valley_w", None) is None:
                        r = max(1, int(round(p.snow_inversion_basin_km / g.cell_km)))
                        el = np.where(g.land, g.elev, 0.0)
                        rim = ndi.gaussian_filter(ndi.maximum_filter(el, size=2 * r + 1, mode="nearest"), r / 2.0, mode="nearest")
                        depth = np.clip(rim - el, 0.0, None)
                        self._valley_w = p.snow_inversion_flat + (1.0 - p.snow_inversion_flat) * np.clip(depth / p.snow_inversion_basin_m, 0.0, 1.0)
                    wv = self._valley_w
                    if p.snow_inversion_calm > 0 and u is not None:
                        # e202: on calm ground the inversion deepens on the plains too: the Central Yakutian lowland
                        # (NCEP DJF wind 1.4 m/s, 850 hPa - surface +7..+12 C) against the windier West Siberian plain
                        # (2.1-3.1 m/s, +2 C); the model's own surface wind, so world-legal
                        calm = np.clip(1.0 - np.hypot(u, v) / p.snow_inversion_calm_ms, 0.0, 1.0)
                        wv = np.maximum(wv, p.snow_inversion_calm * calm)
                    dinv = dinv * wv
                if p.snow_inversion_cold > 0:
                    # e205: the deep inversion of the tropospheric cold pole: under very cold mixed air the clear,
                    # dry column returns little longwave and the ground layer decouples further (Yakutia's mixed air
                    # -24 C, 2 m -36: station - 850 hPa +7..+12 C) than under the milder air of the West Siberian or
                    # Mackenzie plains (mixed ~ -18 C, +2..+5 C). Gain ramps in over 10 K below snow_inversion_cold_c,
                    # from the mixed air before this term (model air only, world-legal).
                    dinv = dinv * (1.0 + p.snow_inversion_cold * np.clip((p.snow_inversion_cold_c - T) / 10.0, 0.0, 1.0))
                T = T - dinv
            if p.cold_pool_pack_surface > 0 and getattr(self, '_e193_pack', None) is not None:
                # e193c: the pack's shallow cold layer, at the surface only (not transported)
                T = T - p.cold_pool_pack_surface * np.where(land, self._e193_pack, 0.0)
            if p.ice_sheet_albedo > 0 or p.ice_sheet_dark > 0 or p.ice_sheet_cap > 0:
                # e169: perennial land ice. Where even the warmest of the last twelve months stays below
                # ice_sheet_c (the 2 m air before this term), the ground is ice, not seasonal snow: it reflects
                # most of the sunshine (e16 snow_albedo is a seasonal-snow 2 K), radiates into the polar night
                # without the snowpack the run never had time to build, and a melting surface holds the air near
                # 0 C. The East Antarctic slope ran 20-26 C warm in both seasons (r66). Needs a complete year
                # of model months (seasonal_spinup_years >= 1); inactive until then. Model air and insolation only.
                m_i = int((d / p.year_days * 12.0) % 12.0)
                if ice_slots is None:
                    ice_slots = np.zeros((12,) + np.shape(T)); ice_seen = np.zeros(12, bool)
                ice_slots[m_i] = T if not ice_seen[m_i] else ice_slots[m_i] + (T - ice_slots[m_i]) * min(dt_days / 10.0, 1.0)
                ice_seen[m_i] = True
                if ice_seen.all():
                    wi = np.where(land, np.clip((p.ice_sheet_c - ice_slots.max(0)) / p.ice_sheet_w, 0.0, 1.0), 0.0)
                    S_ic = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days), p.solar_flux)
                    dark_ic = np.clip(1.0 - S_ic / p.ice_sheet_dark_s, 0.0, 1.0)
                    T = T - wi * (p.ice_sheet_albedo * S_ic / LAND_COUPLING_SREF + p.ice_sheet_dark * dark_ic)
                    if p.ice_sheet_cap > 0:
                        T = T - p.ice_sheet_cap * wi * np.maximum(T, 0.0)
            T_rep, Tsl_rep = T, Tsl
            if self.marine_geom is not None:
                # e4: a two-tile coast: marine air under the inversion (the
                # nearby sea's temperature) and continental air (the solved
                # T, which keeps driving winds, humidity and rain). The marine
                # share grows with how much warmer the land air is than the
                # sea (none in winter)
                sea = ocean.astype(float)
                sig = MARINE_SST_KM / g.cell_km
                sst_c = gauss(np.where(ocean, SST, 0.0), sig) / np.maximum(gauss(sea, sig), 1e-6)
                inv = np.clip((Tsl - sst_c) / p.marine_contrast, 0.0, 1.0)
                F = p.marine_layer * inv * self.marine_geom
                T_m = sst_c - lapse * h_km
                T_rep = T - F * np.maximum(T - T_m, 0.0)
                Tsl_rep = T_rep + lapse * h_km

            # ---- moisture
            # saturation is set by the temperature of the whole air column,
            # which is smoother than the surface (boundary-layer) temperature
            T_col = (0.4 * np.where(land, Tsl, SST)
                     + 0.6 * gauss(Tsl, self.col_sigma))
            if p.column_upwind > 0:
                # e184: the column is the air the wind brought in, not an all-round average: in winter the BC coast
                # column is Pacific air (r69: saturated at 4.4 mm vs NCEP 7.0, a quarter of the winter rain) and in
                # summer it is cooler sea air (20.5 vs 16.7 mm). Sea-level air column_upwind_km up the smoothed wind.
                sw = 300.0 / g.cell_km
                us, vs_ = gauss(u, sw), gauss(v, sw)
                spd = np.maximum(np.hypot(us, vs_), 0.5)
                L = p.column_upwind_km / g.cell_km
                drow = np.sign(np.nanmean(np.gradient(np.asarray(lat, float), axis=0))) or 1.0
                th = np.radians(p.north_bearing)
                ue_, vn_ = us / spd, vs_ / spd          # map-right / north components (u, v already map-rotated)
                jj, ii = np.meshgrid(np.arange(g.nx), np.arange(g.ny))
                src_i = ii - drow * L * vn_
                src_j = jj - L * ue_
                T_up = ndi.map_coordinates(Tsl, [src_i, src_j], order=1, mode="nearest")
                T_col = (1.0 - p.column_upwind) * T_col + p.column_upwind * T_up
            # Keep historical fits reproducible. The optional consistent
            # column profile must be tested against Earth before promotion.
            column_lapse = lapse if p.seasonal_column_lapse else p.lapse_rate
            pressure_saturation=None
            if p.column_saturation_scheme!='legacy':
                from .column_thermodynamics import saturation_column
                pressure=101325.*np.exp(-h_km/8.)
                # Surface air in the smoothed column, at actual terrain height.
                # The same pressure profile sets rain capacity, sea equilibrium
                # and storm crest capacity; no extra vapor scale-height factor.
                thermal_profile=p.column_saturation_scheme.removeprefix('pressure-')
                thermal_column=saturation_column(T_col-column_lapse*h_km,pressure,
                    profile=thermal_profile,lapse_k_km=column_lapse)
                pressure_saturation=thermal_column.total_mm
                Ws=pressure_saturation
                ocean_column=saturation_column(SST,pressure,
                    profile=thermal_profile,lapse_k_km=column_lapse)
                ocean_saturation=ocean_column.total_mm
                self.column_thermo_checks.append(dict(day=float(d),
                    minimum_column_capacity_mm=float(Ws.min()),maximum_column_capacity_mm=float(Ws.max()),
                    minimum_surface_pressure_pa=float(pressure.min()),maximum_surface_pressure_pa=float(pressure.max()),
                    minimum_profile_temperature_k=float(thermal_column.interface_temperature_k.min()),
                    maximum_profile_temperature_k=float(thermal_column.interface_temperature_k.max()),
                    minimum_upper_lower_saturation_q_ratio=float(thermal_column.upper_lower_q_ratio.min()),
                    maximum_upper_lower_saturation_q_ratio=float(thermal_column.upper_lower_q_ratio.max())))
            elif p.eddy_rate > 0:      # physics v3
                # the column over high ground is colder (lapse rate) but the
                # low-level moisture that cannot climb is diverted around the
                # mountain rather than squeezed out: compare like with like
                # e149: the share of the ground's height the column capacity feels (0.5 historical); a plateau's
                # column starts at its own surface (Kalahari 1.1 km: capacity 64 mm vs ~50 real, RH under the gate)
                hfrac = 0.5 * h_km
                if p.ws_height_frac != 0.5:
                    xh = (p.ws_height_frac - 0.5) * (np.minimum(h_km, p.ws_height_cap_km) if p.ws_height_cap_km > 0 else h_km)
                    if p.ws_height_lat1 > p.ws_height_lat0:   # e149b: tropical plateaus only, first km only
                        xh = xh * np.clip((p.ws_height_lat1 - np.abs(lat)) / (p.ws_height_lat1 - p.ws_height_lat0), 0.0, 1.0)
                    if p.ws_height_dry_only and W_prev is not None and getattr(g, 'obs_pw', None) is not None:
                        # e149c: only where the column is drier than observed (sealed HH: already-wet tropical boxes
                        # got wetter under e149b); full when 20 % below NCEP PW, none at or above it
                        mpq = (d / p.year_days * 12.0 - 0.5) % 12.0
                        m0q = int(np.floor(mpq)); fq = mpq - m0q
                        pwq = np.nan_to_num((1.0 - fq) * g.obs_pw[m0q] + fq * g.obs_pw[(m0q + 1) % 12])
                        xh = xh * np.clip((pwq - W_prev) / np.maximum(0.2 * pwq, 1e-6), 0.0, 1.0)
                    elif p.ws_height_dry_only:
                        xh = xh * 0.0
                    hfrac = hfrac + xh
                Ws = w_sat(T_col - column_lapse * hfrac)
            else:
                Ws = w_sat(T_col - column_lapse * h_km) * np.exp(-h_km / 6.0)
            if p.cold_column_pw > 0:
                # e174: over cold winter land the air above the ground is warmer than the 2 m air (the inversion
                # under the Siberian and Canadian highs), so the column holds more vapour than a 2.2 km scale
                # height above the surface temperature gives: W Siberia's January column 1-2 mm against NCEP 4,
                # its winter snow 2-3 mm a month against 22-25. Ws x (1 + cold_column_pw x ramp), the ramp over
                # 15 K below cold_column_c of the sea-level column air (cold air, not high ground). Land only.
                cold_r = np.clip((p.cold_column_c - T_col) / 15.0, 0.0, 1.0)
                Ws = Ws * (1.0 + p.cold_column_pw * np.where(land, cold_r, 0.0))
            if p.column_saturation_scheme=='legacy':ocean_saturation=w_sat(SST)
            if p.ocean_column_air > 0:
                # e58: the sea saturates its boundary layer, not the column above
                # it. Cold continental air over a warm sea (the Yellow Sea and
                # the Sea of Japan in January, SST 8-14 C under -5 C air) holds
                # far less than 80 % of a column at the SST (NCEP 6 mm over
                # Korea, r39 11), and the surplus rained or mixed onto the
                # coasts (Korea 290 mm in winter against 94). Saturate at the
                # column temperature that sets the rain capacity (T_col) where
                # it is colder than the sea; warm air over a cold sea (upwelling
                # coasts) is stable and gains no more than the sea can give.
                ocean_saturation = w_sat(SST + p.ocean_column_air * np.minimum(T_col - SST, 0.0))
            if p.sea_ice_evap > 0 and ice_state is not None:
                # e166: sea ice shuts the sea's moisture supply: its surface sits near the air, not at the -1.8 C water
                # below. The column over frozen Hudson Bay took up water as if the sea were open at ~-6 C under -25 C
                # air (3x the saturation), and Ungava rained 59 mm in January against 18 (summer 26 against 52).
                ice_e = p.sea_ice_evap * np.where(ocean, ice_state, 0.0)
                ocean_saturation = ocean_saturation + ice_e * (w_sat(np.minimum(T_col, SST)) - ocean_saturation)
            if p.ocean_column_warm > 0:
                # e59: summer air over a cooler sea (the Yellow Sea, the Sea of
                # Japan, the North Sea) keeps a column that its own warmth can
                # hold: NCEP 42-44 mm over the seas by Japan and Korea in July
                # (0.9 of saturation at the SST), r40 33-36 at 0.755. Under
                # the subtropical highs' sinking (the eastern sides of ocean
                # basins: off Iberia, Morocco, California) the warm air above
                # the marine layer is dry desert air and adds nothing
                # (already 1.08x NCEP off Iberia).
                calm = np.exp(-self._subsidence(phi_h, s))
                warm = p.ocean_column_warm * calm * np.maximum(T_col - SST, 0.0)
                ocean_saturation = ocean_saturation * w_sat(SST + warm) / w_sat(SST)
            if p.moisture_reservoirs:
                from .column_thermodynamics import saturation_column
                if p.moisture_reservoir_temperature_profile=='environmental':
                    # This environmental profile supplies only normalized layer
                    # capacity and ocean water fractions. Keep the actual surface
                    # anchors and the separately declared total capacity scheme.
                    pressure=101325.*np.exp(-h_km/8.)
                    capacity_profile=saturation_column(T_col-column_lapse*h_km,pressure,
                        profile='lapse',lapse_k_km=p.moisture_reservoir_lapse_k_km)
                    sea_profile=saturation_column(SST,pressure,
                        profile='lapse',lapse_k_km=p.moisture_reservoir_lapse_k_km)
                elif p.column_saturation_scheme=='pressure-moist':
                    capacity_profile=thermal_column;sea_profile=ocean_column
                else:
                    pressure=101325.*np.exp(-h_km/8.)
                    capacity_profile=saturation_column(T_col-column_lapse*h_km,pressure,profile='moist')
                    sea_profile=saturation_column(SST,pressure,profile='moist')
                ocean_target_profile=sea_profile
                if p.moisture_ocean_hydrostatic:
                    from .column_thermodynamics import humidity_column
                    ocean_target_profile=humidity_column(SST,pressure,
                        profile='lapse' if p.moisture_reservoir_temperature_profile=='environmental' else 'moist',
                        lapse_k_km=p.moisture_reservoir_lapse_k_km,rh_taper=p.moisture_ocean_rh_taper)
            if p.ocean_rh_warm > 0:
                # e40: over seas warmer than ~25 C deep convection moistens the
                # whole column, and its water rises steeply with the sea's
                # temperature (Stephens 1990: ~45 mm at 27 C, ~55 at 29 C, or
                # 0.80-0.87 of this model's saturated column, against 0.71-0.73
                # at 15-24 C). One humidity for every sea left the Bay of
                # Bengal at 45 mm and the monsoon short of water.
                W_ocean = (p.ocean_rh + p.ocean_rh_warm * np.clip((SST - 25.0) / 4.0, 0.0, 1.0)) * ocean_saturation
            else:
                W_ocean = p.ocean_rh * ocean_saturation
            ocean_target_certificate={}
            if p.moisture_ocean_hydrostatic:
                # Hold the declared surface RH, not the empirical legacy total.
                # The same weighted profile defines total water and layer supply;
                # actual interior lower/upper water remains independently solved.
                surface_rh=p.ocean_rh+p.ocean_rh_warm*np.clip((SST-25.)/4.,0.,1.)
                W_ocean=surface_rh*ocean_target_profile.total_mm
                ocean_target_certificate=dict(ocean_target_scheme='hydrostatic-rh',
                    ocean_target_cells=int(ocean.sum()),
                    ocean_rh_taper=float(p.moisture_ocean_rh_taper),
                    ocean_target_thermal_profile=p.moisture_reservoir_temperature_profile,
                    ocean_target_lapse_k_km=(p.moisture_reservoir_lapse_k_km
                        if p.moisture_reservoir_temperature_profile=='environmental' else None),
                    minimum_ocean_surface_rh=float(surface_rh[ocean].min()) if ocean.any() else None,
                    maximum_ocean_surface_rh=float(surface_rh[ocean].max()) if ocean.any() else None,
                    minimum_ocean_target_water_mm=float(W_ocean[ocean].min()) if ocean.any() else None,
                    maximum_ocean_target_water_mm=float(W_ocean[ocean].max()) if ocean.any() else None)
            # Opt-in moisture-column shear: reduce the effective Rayleigh
            # drag in the existing pressure balance, retaining its rotation,
            # pressure forcing, background winds and terrain drag. Surface
            # energy transport and terrain lift still use the surface flow.
            uq, vq = (u, v) if p.moisture_wind_factor == 1.0 else (p.moisture_wind_factor*u, p.moisture_wind_factor*v)
            if p.moisture_pressure_drag_ratio != 1:
                from .winds import pressure_shear
                coriolis = 2.0*OMEGA*np.sin(np.radians(self.lat))*(-1.0 if p.retrograde else 1.0)
                du, dv = pressure_shear(self.last_pres, dx, coriolis, self.bl_drag, p.moisture_pressure_drag_ratio)
                uq, vq = u+self.drag*du, v+self.drag*dv
            if p.moisture_thermal_height_km > 0:
                from .winds import thermal_shear
                coriolis = 2.0*OMEGA*np.sin(np.radians(self.lat))*(-1.0 if p.retrograde else 1.0)
                # Synoptic smoothing removes unbalanced small-scale thermal
                # gradients. Uniform-lapse common-height approximation avoids
                # falsely treating terrain surface cooling as a thermal front.
                layer = gauss(Tsl, 500.0/g.cell_km)-.5*column_lapse*p.moisture_thermal_height_km
                du, dv = thermal_shear(layer, dx, coriolis, p.moisture_thermal_height_km)
                # Geostrophic shear is aloft: do not apply the empirical
                # surface terrain slowdown a second time to this increment.
                uq, vq = u+du, v+dv
            # Legacy convergence remains exact. The shear experiment uses
            # the column flow for its moisture import, with the same existing
            # exclusion of heating-driven inflow from convergence feedback.
            layers=None
            tracer_mass=self.column_projector.mass if p.moisture_mass_tracer else None
            if self.column_projector is not None:
                lower_u,lower_v=uq,vq
                thermal_branches=None
                if p.moisture_thermal_layer_winds:
                    from .thermal_layer_winds import hydrostatic_thermal_shear,project_thermal_branches
                    coriolis=2.0*OMEGA*np.sin(np.radians(self.lat))*(-1.0 if p.retrograde else 1.0)
                    # Tsl is the modeled common-height thermal reference. This
                    # opt-in profile interprets it at101325Pa, smooths on that
                    # common reference, then differentiates at fixed pressure.
                    reference_temperature=gauss(Tsl+273.15,500.0/g.cell_km)
                    if p.moisture_thermal_anomaly_decay:
                        from .separated_thermal_profile import separated_thermal_shear
                        background_temperature=gauss(Tz+273.15,500.0/g.cell_km)
                        shear,thermal=separated_thermal_shear(reference_temperature,background_temperature,
                            101325.*self.column_projector.mass,dx,coriolis,
                            lapse_k_km=p.moisture_reservoir_lapse_k_km)
                    else:
                        shear,thermal=hydrostatic_thermal_shear(reference_temperature,
                            101325.*self.column_projector.mass,dx,coriolis,
                            lapse_k_km=p.moisture_reservoir_lapse_k_km)
                    if p.moisture_thermal_divergent_return:
                        from .divergent_thermal_winds import divergent_thermal_branches
                        thermal_branches=divergent_thermal_branches(self.column_projector,(lower_u,lower_v),shear)
                    else:
                        thermal_branches=project_thermal_branches(self.column_projector,(lower_u,lower_v),shear)
                    uq=.25*thermal_branches.lower[0]+.75*thermal_branches.upper[0]
                    vq=.25*thermal_branches.lower[1]+.75*thermal_branches.upper[1]
                    mass_info=dict(thermal_branches.certificate['projection'])
                    self.thermal_layer_checks.append(dict(thermal_branches.certificate,**thermal,day=float(d),
                        maximum_branch_speed_ms=max(float(np.hypot(*thermal_branches.lower).max()),float(np.hypot(*thermal_branches.upper).max())),
                        maximum_thermal_shear_ms=float(np.hypot(*shear).max()),reference_smoothing_km=500.))
                else:
                    uq, vq, mass_info = self.column_projector.project(uq, vq)
                mass_info['day'] = float(d)
                self.column_mass_checks.append(mass_info)
                if p.moisture_two_layer:
                    from .layer_transport import return_branches
                    layers,uq,vq=return_branches(lower_u,lower_v,uq,vq,p.moisture_upper_q_ratio)
                    if thermal_branches is not None:
                        # Retain the inherited provisional water weights for
                        # pre-solve rain/drying diagnostics. The reservoir solve
                        # replaces them with actual independent water fractions.
                        layers=((layers[0][0],*thermal_branches.lower),(layers[1][0],*thermal_branches.upper))
                        lower_u,lower_v=thermal_branches.lower
                        uq=sum(weight*a for weight,a,b in layers);vq=sum(weight*b for weight,a,b in layers)
                    self.moisture_solver.set_layers(layers)
                    upper_u,upper_v=layers[1][1:]
                    dry_u=.25*lower_u+.75*upper_u
                    dry_v=.25*lower_v+.75*upper_v
                    dry_residual=self.column_projector.divergence@np.r_[dry_u.ravel(),dry_v.ravel()]
                    speeds=np.stack([np.hypot(a,b) for _,a,b in layers])
                    scaled=float(np.max(np.abs(dry_residual)))/max(float(speeds.max()),1.)
                    if not np.isfinite(scaled) or scaled>1e-10:
                        raise RuntimeError('Two-layer dry mass cancellation failed')
                    self.layer_checks.append(dict(day=float(d),max_scaled_dry_mass_divergence=scaled,
                        maximum_branch_speed_ms=float(speeds.max()),p95_branch_speed_ms=float(np.percentile(speeds,95))))
                elif p.moisture_mass_tracer:
                    layers=((1.,uq,vq),)
                    self.moisture_solver.set_layers(layers)
            column_shear = (p.moisture_pressure_drag_ratio != 1 or p.moisture_thermal_height_km > 0
                            or p.moisture_mass_balance)
            ud, vd = (uq, vq) if column_shear else (u, v)
            if uM is None:
                div = (np.gradient(ud, axis=1) - np.gradient(vd, axis=0)) / dx
            else:
                ur, vr = ud - uM * self.drag, vd - vM * self.drag
                div = (np.gradient(ur, axis=1) - np.gradient(vr, axis=0)) / dx
            surface_div = div
            if column_shear:
                us, vs = (u, v) if uM is None else (u-uM*self.drag, v-vM*self.drag)
                surface_div = (np.gradient(us, axis=1)-np.gradient(vs, axis=0))/dx
            conv = np.clip(-ndi.gaussian_filter(surface_div, self.conv_sigma) / 2e-6, 0, 3)
            # e39: the lift on a slope comes from the flow arriving at it; the
            # terrain drag slows the air over high ground (down to 3 % over the
            # Himalaya), so the dragged wind left the monsoon almost no ascent
            # on the Himalayan front (Dehradun and Haldwani 40-75 mm a year
            # against 1,500-2,000) and carried its water on to Tibet.
            # upslope_free_wind = the share of the drag removed for the lift.
            if p.upslope_free_wind > 0:
                free = self.drag ** -p.upslope_free_wind
                u_up, v_up = u * free, v * free
            else:
                u_up, v_up = u, v
            up = np.clip((u_up * self.dhdx + v_up * self.dhdy) / 0.05, 0, 4)
            if p.orographic_scheme == 'terrain-quadrature':
                from .orography import terrain_uplift
                up = terrain_uplift(g.terrain_slopes, u_up, v_up,
                                    p.orographic_gust_ms*np.sqrt(np.maximum(storm, 0))) / .05
            elif p.orographic_gust_ms > 0:
                # Seasonal mean winds omit transient upslope episodes. Average
                # the existing capped uplift over isotropic Gaussian weather
                # wind variations. This changes the rain coefficient only:
                # all resulting rain remains a sink of the solved vapor field.
                from .orography import expected_uplift
                vertical_rms = (p.orographic_gust_ms * np.sqrt(np.maximum(storm, 0))
                                * np.hypot(self.dhdx, self.dhdy))
                up = expected_uplift(u*self.dhdx + v*self.dhdy, vertical_rms) / .05
            sub = self._subsidence(phi_h, s, phi_i)
            A_dyn = (p.background_ascent + p.storm_track * storm + p.convective * conv + p.orographic * up)
            if tropical is not None:
                A_dyn = A_dyn + p.storm_track * tropical
            if p.subgrid_orographic > 0:
                # e34: hills smaller than the grid force air up whatever way it
                # blows, and their crests wring out rain the smoothed terrain
                # cannot (within each region the rain error falls by -0.27 in
                # log10 per km of sub-grid relief: Patagonia, SW Australia,
                # north India, Mexico). Extra ascent ~ the cell's highest minus
                # mean ground x the wind speed; the rain stays a sink of the
                # solved vapour, so the lee side dries.
                A_dyn = A_dyn + p.subgrid_orographic * self.subgrid_relief * np.clip(np.hypot(u_up, v_up) / 5.0, 0.0, 3.0)
            A_dyn = A_dyn * np.clip(1 - p.subsidence * sub, 0.03, 1)
            if p.lee_drying > 0:
                # e35: air descending the lee of a range warms and dries (foehn)
                # and keeps the basin behind it in a rain shadow: the Columbia
                # basin behind the Cascades, the Patagonian steppe, the Great
                # Basin. The upslope term above raises rain on the windward
                # side; damp the rain ascent where the mean wind blows
                # downslope, measured as the upslope term is.
                down = np.clip(-(u * self.dhdx + v * self.dhdy) / 0.05, 0, 4)
                A_dyn = A_dyn * np.exp(-p.lee_drying * down)
            if p.high_drying > 0 and getattr(self, "last_pres", None) is not None:
                # e10: under the highs the pressure winds build (cold continents
                # in winter) air sinks and dries the column: the winter dryness
                # of subtropical continental interiors (Mexico, inland Australia)
                A_dyn = A_dyn * np.exp(-p.high_drying * np.maximum(self.last_pres, 0.0) / 100.0)
            if p.divergence_drying > 0:
                # e5: diverging low-level air sinks and dries the column, the
                # counterpart of the convergence term
                dvg = np.clip(ndi.gaussian_filter(surface_div, self.conv_sigma) / 2e-6, 0, 3)
                A_dyn = A_dyn * np.exp(-p.divergence_drying * dvg)
            if p.sverdrup > 0:       # physics e1: poleward flow rises, equatorward flow sinks
                th = np.radians(p.north_bearing)
                v_pole = gauss(u * np.sin(th) + v * np.cos(th), self.col_sigma)   # true northward, large scale
                A_dyn = A_dyn * np.clip(1 + p.sverdrup * v_pole / 5.0, 0.05, 3.0)
            if p.dyn_omega > 0 and getattr(g, "obs_omega", None) is not None:
                # e144 (Earth cases only): large-scale ascent weakens where the observed (NCEP) monthly 500 hPa air
                # sinks harder than dyn_omega0 (Pa/s), by up to dyn_omega at dyn_omega1: southern Somalia sinks at
                # 0.03-0.04 Pa/s in its dry seasons and 0.018-0.022 in its rains, where e141's cap is already full.
                mpd = ((d - p.winter_solstice_day) / p.year_days * 12.0 + 12.0 - 0.838) % 12.0
                m0d = int(np.floor(mpd)); fd = mpd - m0d
                omd = (1.0 - fd) * g.obs_omega[m0d % 12] + fd * g.obs_omega[(m0d + 1) % 12]
                ramp = np.clip((omd - p.dyn_omega0) / max(p.dyn_omega1 - p.dyn_omega0, 1e-6), 0.0, 1.0)
                if p.dyn_omega_lat1 > p.dyn_omega_lat0:
                    # e144b: poleward the monthly-mean sinking coexists with frontal storms (Korea, Japan, Victoria)
                    ramp = ramp * np.clip((p.dyn_omega_lat1 - np.abs(lat)) / (p.dyn_omega_lat1 - p.dyn_omega_lat0), 0.0, 1.0)
                if p.dyn_omega_rh0 > 0 and W_prev is not None:
                    # e144c: only columns near raining; damping a dry-season column only removes its cloud (Zambia warms)
                    ramp = ramp * np.clip((W_prev / np.maximum(Ws, 1e-6) - p.dyn_omega_rh0) / 0.1, 0.0, 1.0)
                A_dyn = A_dyn * (1.0 - p.dyn_omega * ramp)
            lamE = np.where(ocean, 1.0 / (p.evap_tau_days * DAY), 0.0)
            if self.inflow_enabled:
                # e91: warm-sea inflow. Summer monsoons draw marine air inland: r49 holds Mexico's July column at
                # 30 mm (RH 0.60; ~0.25 of the observed peak rain) and Bengal's at 37 mm (RH 0.69) with temperatures
                # right (calibration/monsoon_inflow_20261121). Land within reach of a sea warmer than inflow_sst relaxes
                # toward marine humidity where the low-level wind blows onshore (winter offshore monsoons stay dry).
                sst_near = SST[self.inflow_near]
                warm = np.clip((sst_near - p.inflow_sst) / 3.0, 0.0, 1.0)
                onshore = np.clip((uq * self.inflow_dir[0] + vq * self.inflow_dir[1]) / 3.0, 0.0, 1.0)
                land_rate = p.inflow_gain / (p.evap_tau_days * DAY) * self.inflow_reach * warm * onshore
                lamE = lamE + np.where(ocean, 0.0, land_rate)
                W_ocean = np.where(ocean, W_ocean, (p.inflow_rh or p.ocean_rh) * Ws)
            edge_rh = p.land_edge_rh
            if p.edge_continental_drying > 0:
                # e24: air entering over land has lost water on its way across:
                # air off the Australian interior, Inner Asia or the Kazakh
                # steppe is far drier than air off a coastal strip. Its
                # humidity falls with the land the westerlies crossed over
                # ~5,000 km (e23's share): by this fraction at all land, not
                # at half land or less.
                edge_rh = p.land_edge_rh * (1.0 - p.edge_continental_drying
                                            * np.clip(2.0 * (self.deep_land - 0.5), 0.0, 1.0))
            if p.edge_itcz_rh > 0:
                # e133: air entering over land inside the rain belt is moist whatever lies beyond: the Amazon's and
                # Congo's interiors 1,000-1,500 km from the sea got 36-47 % of their rain under r56 with a fixed 0.5 edge
                # RH, while raising the edge RH everywhere (0.7) parched nothing but flooded the deserts and steppes.
                # Raise it toward edge_itcz_rh_max by a Gaussian in distance from the model's own seasonal ITCZ.
                wid = max(p.edge_itcz_width, 1.0)
                if p.edge_itcz_poleward_width > 0:
                    # e133b: the belt's poleward flank is dry aloft (the Sahara under a 20 N July ITCZ): a narrower
                    # width on the side of the ITCZ away from the equator
                    pole_side = (lat - phi_i) * np.sign(lat) > 0
                    wid = np.where(pole_side, p.edge_itcz_poleward_width, wid)
                belt = np.exp(-((lat - phi_i) / wid) ** 2)
                edge_rh = edge_rh + (p.edge_itcz_rh_max - edge_rh) * np.clip(p.edge_itcz_rh, 0.0, 1.0) * belt
            if p.edge_carry > 0:
                # e79: air carries its water, not its relative humidity. Atlantic
                # air entering a -16 C interior in January cools on the way, so
                # its RH rises; pinning RH to the cold edge column (0.375 of a
                # 3.6 mm saturation, just the rain threshold) left the Kazakh and
                # Volga winters with 2 mm columns and 1-6 mm a month of snow.
                # One-sided: the fitted edge RH stays the floor (warm-season inflow,
                # where a two-sided carry collapsed the Kazakh summer, 1.75 -> 0.63 mm/day).
                T_src = T_col + p.edge_carry * np.maximum(Tz - T_col, 0.0)
                carried = edge_rh * Ws * w_sat(T_src) / np.maximum(w_sat(T_col), 1e-6)
                bnd = np.where(ocean, W_ocean, np.minimum(carried, Ws))
            else:
                bnd = np.where(ocean, W_ocean, edge_rh * Ws)
            if p.edge_inner > 0 and W_prev is not None:
                # e81: a fixed edge RH (0.5) pinned land-locked tropical domains
                # (Congo, western Amazon) at ~45 % RH and 3-25 % of their rain:
                # the edge now carries the humidity of the model's own nearest
                # interior column (zero-gradient), so the region's water comes
                # from its oceans, recycling and transport, not a constant.
                if not hasattr(self, '_inner_idx'):
                    brd = np.asarray(self.solver.border, bool)
                    self._inner_idx = ndi.distance_transform_edt(brd, return_distances=False, return_indices=True)
                ii, jj = self._inner_idx
                rh_in = np.clip(W_prev[ii, jj] / np.maximum(Ws[ii, jj], 1e-6), 0.0, 1.0)
                w_in = p.edge_inner
                if p.edge_inner_warm_c > -90 and p.soil_bucket_mm > 0:
                    # e115: the zero-gradient edge wetted the Amazon and Congo interiors (rain loss -0.1 to -0.3)
                    # but also the steppes and deserts, where the air beyond the map is dry continental air
                    # (Kazakh steppe x2.6, Mongolia x2.0 at full weight). Only edges whose inner ground is warm
                    # (5 K ramp above edge_inner_warm_c) and wet over the year (one-year soil water) carry it.
                    warm_in = np.clip((T[ii, jj] - p.edge_inner_warm_c) / 5.0, 0.0, 1.0)
                    wet_in = np.clip(soil_ann[ii, jj] / (0.75 * (cap if np.ndim(cap) == 0 else cap[ii, jj])), 0.0, 1.0)
                    w_in = p.edge_inner * warm_in * wet_in
                land_bnd = (1.0 - w_in) * bnd + w_in * rh_in * Ws
                bnd = np.where(ocean, bnd, land_bnd)
            if p.edge_obs_pw > 0:
                # e116: a regional model takes its lateral boundaries from observations (reanalysis): the
                # Amazon's and Congo's seas lie beyond the 1,100 km pad, and a fixed or interior-copied edge
                # humidity either starved them or flooded the steppes (calibration/edge_moisture_20261124).
                if p.edge_pw_source == "zonal":
                    # e116z: the latitude's land-mean column water (no longitude information), so the same rule
                    # serves an invented world on an Earth-like planet
                    if g.zonal_pw is None:
                        from .earth import zonal_land_pw
                        g.zonal_pw = zonal_land_pw(g.lat)
                    src = g.zonal_pw
                elif p.edge_pw_source == "observed":
                    src = g.obs_pw
                else:
                    raise ValueError(f"unknown edge_pw_source {p.edge_pw_source!r}")
                if src is None:
                    raise ValueError('edge_obs_pw needs an Earth grid with obs_pw (scripts/build_ncep_pw.py)')
                mpos = (d / p.year_days * 12.0 - 0.5) % 12.0
                m0 = int(np.floor(mpos)); fr = mpos - m0
                pw = (1.0 - fr) * src[m0] + fr * src[(m0 + 1) % 12]
                bnd = np.where(ocean, bnd, (1.0 - p.edge_obs_pw) * bnd + p.edge_obs_pw * np.minimum(pw, Ws))
            W = W_prev if W_prev is not None else bnd
            energy = np.clip((T + 5.0) / 20.0, 0, 1)
            if p.soil_bucket_mm > 0:
                # e8: land evaporates what the sun can evaporate while the soil
                # holds water (Priestley & Taylor 1972 with net radiation ~ half
                # the sunshine at the top of the air less 25 W/m2), slowing as
                # the soil dries below 75 % of what it holds (Manabe 1969);
                # winter rain stored in the soil feeds the summer air
                S_toa = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days),
                                         p.solar_flux * distance_factor(d, p.eccentricity,
                                                         p.winter_solstice_day + p.perihelion_after_solstice,
                                                         p.year_days))
                Ts = np.clip(T, -40.0, 50.0)
                es = 0.6108 * np.exp(17.27 * Ts / (Ts + 237.3))
                slope = 4098.0 * es / (Ts + 237.3) ** 2
                pet = 1.26 * slope / (slope + 0.066) * np.maximum(0.5 * S_toa - 25.0, 0.0) / 28.4       # mm/day
                beta = np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                recyc = p.land_recycling
                if p.soil_feedback > 0:
                    # e90: a wet monsoon land re-evaporates more of its rain (soil moisture - rain feedback)
                    recyc = p.land_recycling * (1.0 + p.soil_feedback * np.clip((soil_w / p.soil_bucket_mm - 0.5) / 0.5, 0.0, 1.0))
                if p.sparse_evap > 0 and getattr(self, '_e194_rain', None) is not None:
                    # e195: sparse dry-land plants and crusted soil evaporate less of the stored water
                    recyc = recyc * (1.0 - p.sparse_evap * np.clip((p.sparse_evap_mm - self._e194_rain * p.year_days) / p.sparse_evap_mm, 0.0, 1.0))
                E_land = np.where(land, np.minimum(recyc * pet * beta, soil_w / dt_days), 0.0) / DAY
            else:
                E_land = np.where(land, p.land_recycling * soilP * energy, 0.0) / DAY
            # v6: hot, moist low-level air is convectively unstable, so it rains
            # more efficiently than relative humidity alone suggests (gated by
            # moisture, so hot deserts stay dry)
            if p.instability > 0:
                moist = np.clip((W / np.maximum(Ws, 1e-6) - 0.3) / 0.3, 0, 1) if W_prev is not None else 0.0
                instab = 1.0 + p.instability * np.clip((T - p.instability_t0) / 8.0, 0, 1.5) * moist
                if p.instability_cap > 0 and chi is not None:
                    # e84: moist low-level air under a warm dry layer of desert air
                    # does not convect (the Saharan air layer; Arabia): the boost made
                    # Najd and the Sahara rain 12-25 mm a month in summer (1-5
                    # observed) and opened the Sahel's rains in May (127 mm, 19 obs).
                    # Air off the sea (North India in July) keeps it.
                    capf = np.clip((chi - p.instability_cap_chi0) / (1.0 - p.instability_cap_chi0), 0.0, 1.0)
                    instab = 1.0 + (instab - 1.0) * (1.0 - p.instability_cap * capf)
                if p.onset_suppression > 0:
                    # e86: deep convection over land only equatorward of the monsoon belt: poleward of
                    # (ITCZ - onset_gap_deg) dry air aloft overrides the shallow moist layer (the Sahel's
                    # rains fired in May-June, before the belt, with obs July-August peaks)
                    ramp = np.clip((self._belt_poleward(lat, phi_i) + p.onset_gap_deg) / (5.0 * self.f_band), 0.0, 1.0)
                    instab = np.where(land, 1.0 + (instab - 1.0) * (1.0 - p.onset_suppression * ramp), instab)
                    if p.onset_base > 0:
                        # e135: before the rain belt arrives the Saharan air layer caps the shallow monsoon air,
                        # which is humid but does not rain (Sahel dew points of 20 C in May, 40 mm of rain):
                        # with the Gulf of Guinea at its observed warmth (e132) the Sahel rained 120 mm in May
                        trop = np.clip((p.onset_base_lat - np.abs(lat)) / (5.0 * self.f_band), 0.0, 1.0)
                        if p.onset_base_dry >= 0 and chi_dry is not None:
                            trop = trop * np.clip((chi_dry - p.onset_base_dry) / 0.2, 0.0, 1.0)   # e135b
                        if p.onset_base_descent > 0:
                            # e135c: the cap only under the monsoon descent (the Saharan/Arabian dry layer aloft)
                            if g.descent is not None:
                                mpos_c = (d / p.year_days * 12.0 - 0.5) % 12.0
                                m0_c = int(np.floor(mpos_c)); fr_c = mpos_c - m0_c
                                dsc_c = (1.0 - fr_c) * g.descent[m0_c] + fr_c * g.descent[(m0_c + 1) % 12]
                            else:
                                dsc_c = self._descent(P_last) if P_last is not None else 0.0
                            trop = trop * np.clip(dsc_c / p.onset_base_descent, 0.0, 1.0)
                        instab = np.where(land, instab * (1.0 - p.onset_base * ramp * trop), instab)
            else:
                instab = 1.0
            if p.slope_convection > 0 and W_prev is not None:
                # e88: afternoon storms triggered over sun-heated mountain slopes (the Sierra Madre
                # Occidental carries most of the North American monsoon's rain; Jos, Air and Darfur
                # seed the Sahel's): warm, moist air over high subgrid relief convects
                moist88 = np.clip((W / np.maximum(Ws, 1e-6) - 0.3) / 0.3, 0, 1)
                slope = np.clip(self.subgrid_relief / p.slope_convection_km, 0.0, 1.0)
                instab = instab + p.slope_convection * slope * np.clip((T - 18.0) / 8.0, 0, 1) * moist88
            if p.storm_convection > 0 and W_prev is not None:
                # e77: mid-latitude summer showers come from cold air aloft under
                # troughs and fronts (the storm index), not from surface heat alone:
                # lowering the v6 onset wetted the subtropical east coasts and the
                # deserts (East Australia +43 %, Tripolitania +38 %).
                moist77 = np.clip((W / np.maximum(Ws, 1e-6) - 0.3) / 0.3, 0, 1)
                instab = instab + p.storm_convection * storm * np.clip((T - 15.0) / 8.0, 0, 1) * moist77
            from .moisture import ocean_rate, solve_moisture
            eddy_w = eddy if tropical is None else eddy + p.eddy_rate * tropical / DAY
            exchange = eddy_w * np.exp(-h_km / 2.5) if p.eddy_rate > 0 else 0.0
            # physics e1: under the highs, dry air sinking from aloft replaces
            # moist low-level air (the column dries without raining)
            sink = p.subsidence_drying * sub / DAY if p.subsidence_drying > 0 else None
            if sink is not None and p.heat_low_drying > 0 and getattr(self, "last_pres", None) is not None:
                # e80: over a heated continent in spring the subtropical sinking
                # gives way to a heat low with inflow (pre-monsoon Bengal: the
                # band's drying took 3.5-4.9 mm/day in April-May, more than the
                # storms brought, and the land ran 4 C too hot); the cold-high
                # storm damping (e48) is the winter mirror of this
                sink = sink * np.exp(-p.heat_low_drying * np.maximum(-self.last_pres, 0.0) / 100.0)
            if p.subsidence_branch_drying > 0:
                # e70b: the descending branch brings down dry air from aloft:
                # the deserts' rain was a recycling loop (Najd: rain ~ evaporation
                # ~ 1 mm/day all year under a column at RH 0.5-0.75). Dry the
                # column along the branch core only, fading over the last 10 deg
                # to the Hadley edge (raising subsidence_drying instead dried the
                # mid-latitudes, which the summer edge band reaches)
                core = (np.clip((lat - (phi_i + p.subsidence_branch_gap)) / (5.0 * self.f_band), 0.0, 1.0)
                        * np.clip((phi_h - lat) / 10.0, 0.0, 1.0))
                if p.subsidence_branch_dry_rain > 0 and rain_prev is not None:
                    # e70c: where it rains the air rises (summer monsoon East
                    # China, the US south): no dry-air descent there
                    gate = np.exp(-rain_prev / p.subsidence_branch_dry_rain)
                    if p.subsidence_branch_gate_winter > 0:
                        # e110: the rain gate locked false dry-season rain in place on winter-hemisphere tropical land
                        # (Zambia 50-106 mm a month Dec-Apr, obs 2-11; southern Tanzania 155-180, obs 5-9): once it
                        # rained the descent stopped, so it kept raining. Rising monsoon air is a summer-hemisphere
                        # feature; with the ITCZ across the equator the descent applies whatever the recent rain.
                        wint = np.clip(-phi_i / p.subsidence_branch_gate_winter_deg, 0.0, 1.0)
                        if p.subsidence_branch_gate_lat > 0:
                            # e110b: ... and on the tropical side of the branch at any season (gate kept poleward,
                            # where the summer monsoons of East China, the US south and south Brazil need it)
                            wint = np.maximum(wint, np.clip((p.subsidence_branch_gate_lat - np.abs(lat)) / (5.0 * self.f_band), 0.0, 1.0))
                        gate = gate + (1.0 - gate) * p.subsidence_branch_gate_winter * wint
                    core = core * gate
                if p.heat_low_branch and p.heat_low_drying > 0 and getattr(self, "last_pres", None) is not None:
                    # e80b: the same heat-low damping for the branch's dry descent,
                    # whose rain gate (e70c) locks a dry pre-monsoon land in place
                    core = core * np.exp(-p.heat_low_drying * np.maximum(-self.last_pres, 0.0) / 100.0)
                if p.subsidence_branch_rh500_hi > p.subsidence_branch_rh500_lo and getattr(g, 'obs_rh500', None) is not None:
                    # e152e (Earth cases only): the branch brings down dry air from aloft, so judge it by the observed
                    # air aloft: where NCEP 500 hPa RH is moist (summer over the Kalahari, inland Australia: 30-35 %)
                    # nothing dry comes down; the dry-season descent (10-17 %) keeps its drying. Full below rh500_lo,
                    # none above rh500_hi, over land only.
                    m152e = (d / p.year_days * 12.0 - 0.5) % 12.0
                    i152e = int(np.floor(m152e)); f152e = m152e - i152e
                    rh152e = (1.0 - f152e) * g.obs_rh500[i152e] + f152e * g.obs_rh500[(i152e + 1) % 12]
                    core = core * np.where(land, np.clip((p.subsidence_branch_rh500_hi - rh152e)
                                                         / (p.subsidence_branch_rh500_hi - p.subsidence_branch_rh500_lo), 0.0, 1.0), 1.0)
                extra = p.subsidence_branch_drying * core / DAY
                sink = extra if sink is None else sink + extra
            if p.monsoon_descent > 0:
                # e49: the monsoons' latent heating drives air down ~4,000 km
                # to their west and a little poleward (Rodwell & Hoskins 1996):
                # the summer deserts of Iran, Arabia and the eastern
                # Mediterranean lie in the descent of the Indian monsoon, the
                # Atacama coast in the Amazon's. The latitude band of the
                # subtropical highs cannot place it: drying strong enough for
                # Iran's summer (10 mm observed, the model 148 from rain
                # recycled off its own wet soil) emptied Central Asia's and
                # Anatolia's. The descent dries the column as subsidence does.
                if g.descent is not None:
                    mpos = (d / p.year_days * 12.0 - 0.5) % 12.0
                    m0 = int(np.floor(mpos)); fr = mpos - m0
                    descent = (1.0 - fr) * g.descent[m0] + fr * g.descent[(m0 + 1) % 12]
                else:
                    descent = self._descent(P_last) if P_last is not None else 0.0
                sink = (0.0 if sink is None else sink) + p.monsoon_descent * descent / DAY
                if p.monsoon_descent_tropics > 0:
                    # e142: the monsoon descent dries the column more in the tropics, where it caps the shallow monsoon
                    # inflow at its poleward end (Tibesti/Libyan desert 49 mm of column water in July vs NCEP 17); a global
                    # increase dried Central Asia, the Kazakh steppe, Iran and North India (S97 neutral)
                    trop142 = np.clip((p.monsoon_descent_tropics_lat1 - np.abs(lat)) / max(p.monsoon_descent_tropics_lat1 - p.monsoon_descent_tropics_lat0, 1e-6), 0.0, 1.0)
                    sink = sink + p.monsoon_descent_tropics * trop142 * descent / DAY
                if p.convective_descent > 0:
                    # e94: the monsoon descent also caps convection, not only the column water: r49 rained a false
                    # 245-259 mm Jul-Aug monsoon on the Oman coast (obs 6-10) and Najd in summer under the Indian monsoon's
                    # descent (calibration/monsoon_convection_20261121/plan_e94.json)
                    descent_cap = np.clip(descent / p.convective_descent_ref, 0.0, 1.0)
                    instab = 1.0 + (instab - 1.0) * (1.0 - p.convective_descent * descent_cap)
            omega_cap = None
            om_wtg = None
            if p.convective_omega > 0 and (p.convective_omega_source == "wtg" or getattr(g, "obs_omega", None) is None) \
                    and p.omega_wtg_max > 0 and P_last is not None:
                # e154 (world-legal stand-in for e141's observed omega): weak-temperature-gradient balance - in the
                # tropics the 500 hPa air sinks where the column's latent heating (rain) falls short of its radiative
                # cooling (~omega_wtg_p0 mm/day of rain). Sinking = omega_wtg_max x clip(1 - smoothed own rain / p0).
                P_s = gauss(np.maximum(P_last, 0.0), p.omega_wtg_km / g.cell_km)
                om_wtg = p.omega_wtg_max * np.clip(1.0 - P_s / p.omega_wtg_p0, 0.0, 1.0)
            om_model = getattr(g, "model_omega", None) if p.convective_omega_source == "model" else None
            om_div = None
            if p.convective_omega_source == "div":
                # T10b (world-legal): mass continuity - air spreading out near the surface is fed by sinking air above,
                # omega_500 ~ low-level divergence x the depth of the diverging layer (omega_div_dp Pa), smoothed over
                # omega_div_km. Reads the model's circulation (pressure-driven winds), not its rain.
                om_div = p.omega_div_dp * gauss(surface_div, p.omega_div_km / g.cell_km)
            if p.convective_omega > 0 and (getattr(g, "obs_omega", None) is not None or om_wtg is not None or om_model is not None
                                           or om_div is not None):
                # e141: deep convection needs large-scale ascent. Southern Somalia's column is as moist as NCEP's
                # (36-39 mm) and hot, so the instability boost (x2.5) rained 10 mm/day all summer (obs <1) under
                # steady 500 hPa sinking (+0.02-0.035 Pa/s, as over the Sahara) that the e49 kernel (descent west and
                # poleward of monsoon heating) does not place there. Earth grids read the observed omega.
                mpo = ((d - p.winter_solstice_day) / p.year_days * 12.0 + 12.0 - 0.838) % 12.0
                m0o = int(np.floor(mpo)); fo = mpo - m0o
                if om_div is not None:
                    om = om_div                                                     # T10b
                elif om_model is not None:
                    # T10: the fixed two-pass field from a global model rain climatology (world-legal)
                    om = (1.0 - fo) * om_model[m0o % 12] + fo * om_model[(m0o + 1) % 12]
                elif om_wtg is not None:
                    om = om_wtg                                                     # e154
                else:
                    om = (1.0 - fo) * g.obs_omega[m0o % 12] + fo * g.obs_omega[(m0o + 1) % 12]
                omega_cap = p.convective_omega * np.clip(om / p.convective_omega_ref, 0.0, 1.0)
                if p.convective_omega_lat1 > p.convective_omega_lat0:
                    # e141b: only in the deep tropics; subtropical coasts (east Australia, south Brazil) get their
                    # cool-season rain from onshore flow under the subtropical descent, which the cap removed
                    fade = np.clip((p.convective_omega_lat1 - np.abs(lat))
                                   / (p.convective_omega_lat1 - p.convective_omega_lat0), 0.0, 1.0)
                    if p.convective_omega_sea_chi > 0 and chi is not None:
                        # e141c: ... and only where the air comes off the sea; the plains inland (North China, Mongolia,
                        # Texas) gained from the cap and keep it
                        sea = np.clip(1.0 - chi / p.convective_omega_sea_chi, 0.0, 1.0)
                        fade = 1.0 - (1.0 - fade) * sea
                    omega_cap = omega_cap * fade
                instab = 1.0 + (instab - 1.0) * (1.0 - omega_cap)
            gain = None
            if p.flux_convergence > 0:
                # e17: moisture moves with u.grad(W), which leaves out -W div(u):
                # air converging at low levels brings its water with it. The
                # convergence ascent let converging air rise but import no
                # water, so a monsoon (Mexico in July, the Yangtze in June)
                # could rain only what its column held. Where the column is
                # warm enough for deep convection the imported water rises and
                # rains out; flux_convergence = share of the column water
                # moving with the low-level flow, on its ~300 km scale. The
                # export half is left out: it drained south Brazil and Japan,
                # whose winter water comes with passing storms that the mean
                # wind does not carry, and subsidence drying already removes
                # water under the highs.
                # e44: flux_scale_km sets the scale (300 km in e17); on that
                # scale the drag step at every coast (onshore wind slowing over
                # land) counts as convergence, which flooded eastern Australia's
                # and Mexico's summers, while the monsoon trough's inflow (the
                # Ganges plain in July) converges over 1,000 km and more
                cv = np.clip(-ndi.gaussian_filter(div, p.flux_scale_km / g.cell_km), 0.0, FLUX_DIV_MAX)
                gain = p.flux_convergence * cv * np.clip((T_col - 15.0) / 10.0, 0.0, 1.0)
            if p.desert_vent > 0 and rain_yr is not None:
                # e182: over a hot desert the afternoon mixed layer reaches 4-5 km and hands the column's water to the
                # easterly flow aloft (the Saharan Air Layer leaves for the Atlantic): it is exported, not rained.
                # The Saharan rain is supply-limited (e181: a 90 % rain-rate cut removed only 25 %), so the moisture
                # itself must go. Desert = the model's own one-year rain below arid_rain_mm, in hot air.
                arid182 = np.clip((p.arid_rain_mm - rain_yr * p.year_days) / p.arid_rain_mm, 0.0, 1.0)
                if p.arid_rain_hot_c > -90:
                    arid182 = arid182 * np.clip((T - p.arid_rain_hot_c) / 8.0, 0.0, 1.0)
                if p.desert_vent_share > 0:
                    # e182b: only inside a hot desert thousands of km wide (the Sahara, Arabia) does the mixed layer
                    # reach the easterly export aloft; e182 alone dried the W Australian desert, the Gobi and the
                    # Algerian margin, whose hot-season rain is real
                    wide = gauss(np.where(g.land, arid182, 0.0), p.desert_vent_km / g.cell_km)
                    arid182 = arid182 * np.clip((wide - p.desert_vent_share) / max(1.0 - p.desert_vent_share, 1e-6), 0.0, 1.0)
                vent = np.where(g.land, p.desert_vent * arid182 / DAY, 0.0)
                sink = vent if sink is None else sink + vent
            closure = None
            if p.convective_rain > 0 or p.subcloud_evaporation > 0:     # physics e2 rain closure
                closure = dict(conv=p.convective_rain, r0=p.convective_rh, evap=p.subcloud_evaporation, T=T,
                               fT=np.clip((T_col - 15.0) / 10.0, 0.0, 1.0))
                if p.arid_rain_cut > 0 and rain_yr is not None:
                    # e181: over deserts the heat low's ascent is shallow and capped by the dry layer above; it
                    # carries no large-scale rain (r68: 13-33 mm/month at 21-22 N in the Sahara Jul-Sep, Sahel May
                    # onset). Desert = the model's own one-year rain below arid_rain_mm: a savanna's dry season
                    # (e178's soil gate harmed Zambia, the S Amazon, N Australia) is not a desert.
                    arid = np.clip((p.arid_rain_mm - rain_yr * p.year_days) / p.arid_rain_mm, 0.0, 1.0)
                    if p.arid_rain_hot_c > -90:
                        # e181b: hot deserts only: the frontal rain of the cold dry lands (Mongolia, Yakutia, the
                        # Iranian plateau in winter) is large-scale and real (e181 alone: bk_46n_93e 1.5-3.2)
                        arid = arid * np.clip((T - p.arid_rain_hot_c) / 8.0, 0.0, 1.0)
                    closure['arid'] = np.where(g.land, 1.0 - p.arid_rain_cut * arid, 1.0)
                if p.subcloud_dry_bl_m > 0 and p.soil_bucket_mm > 0:
                    # e178: over hot dry ground the afternoon mixed layer reaches 4-5 km (Sahara, Arabia, Thar): rain
                    # from the shallow heat-low ascent falls through it and evaporates (virga). The column-RH cloud
                    # base alone put it near 1.4 km, and r68 rained 13-33 mm/month at 21-22 N in the Sahara in Jul-Sep
                    # (observed 0-6), and the Sahel monsoon started in May. Dry share of the soil bucket x heat.
                    dry_s = 1.0 - np.clip((soil_ann if p.subcloud_dry_annual else soil_w) / (0.75 * capb), 0.0, 1.0)
                    closure['z_extra'] = np.where(g.land, p.subcloud_dry_bl_m * dry_s * np.clip((T - 20.0) / 10.0, 0.0, 1.0), 0.0)
                if p.convective_descent > 0 and p.monsoon_descent > 0:
                    closure['conv'] = p.convective_rain * (1.0 - p.convective_descent * descent_cap)      # e94
                if omega_cap is not None:
                    closure['conv'] = closure['conv'] * (1.0 - omega_cap)                                 # e141
                if p.convective_rh_heat > 0:
                    # e92: the Bretherton closure (fitted over tropical seas) ties convection to column RH alone. Over land
                    # surface heating supplies the instability, so convection starts at a lower column RH: r49 rains
                    # 0.8 mm/day from Mexico's July column (30 mm, RH 0.60, temperature right) against ~3 observed, and
                    # readily from cold saturated winter columns (calibration/monsoon_inflow_20261121/findings.md).
                    heat = np.clip((T - 18.0) / 8.0, 0.0, 1.0)
                    keep152 = None
                    if p.convective_rh_gate > 0:
                        # e93: the Saharan/Arabian air layer caps heated-land convection poleward of the rain belt (e86's ramp)
                        ramp93 = np.clip((self._belt_poleward(lat, phi_i) + p.onset_gap_deg) / (5.0 * self.f_band), 0.0, 1.0)
                        if p.convective_rh_gate_dry > 0 and chi_dry is not None:
                            # e117: the dry layer aloft comes off dry land (Sahara, Arabia, the Australian interior);
                            # spring air over the southern Amazon and Brazil rises from wet forest and convects before
                            # the rain belt arrives (r53: real Sep-Oct 0-8 mm vs 84-139 observed, +3-5 C). The cap
                            # scales with the advected share of dry land, full at convective_rh_gate_dry.
                            f117 = np.clip(chi_dry / p.convective_rh_gate_dry, 0.0, 1.0)
                            if p.convective_rh_gate_pole <= 0:
                                ramp93 = ramp93 * f117
                        if p.convective_rh_gate_vwind > 0:
                            # e118: the dry layer aloft rides air coming off the subtropical land toward the equator
                            # (the Harmattan over the Sahel, the south-east trades over the Australian interior).
                            # Where the large-scale low-level flow runs poleward (the southern Amazon's spring: trade air
                            # turning south from the Atlantic) the column is moist to depth and convects early. The cap
                            # fades from full (still or equatorward flow) to none at poleward speed convective_rh_gate_vwind.
                            v_pol = gauss(vh * np.where(lat < 0, -1.0, 1.0), 500.0 / g.cell_km)
                            ramp93 = ramp93 * np.clip(1.0 - v_pol / p.convective_rh_gate_vwind, 0.0, 1.0)
                        if p.convective_rh_gate_pole > 0 and p.soil_bucket_mm > 0:
                            # e119: the dry layer aloft is made over a desert poleward of the rain belt (the Sahara
                            # north of the Sahel, the Australian interior). Poleward of the southern Amazon lies the
                            # Chaco and southern Brazil, which are not deserts, and its spring storms start before the
                            # belt arrives. The cap scales with the dry land (one-year soil water) averaged 1,500 km
                            # poleward, full at convective_rh_gate_pole; recomputed once a model month.
                            mon = int(d / p.year_days * 12.0)
                            if getattr(self, '_pd_mon', None) != mon:
                                dryl = g.land_frac * (1.0 - np.clip(soil_ann / (0.75 * capb), 0.0, 1.0))
                                self._pd, self._pd_mon = self._poleward_mean(dryl, 1500.0), mon
                            f119 = np.clip(self._pd / p.convective_rh_gate_pole, 0.0, 1.0)
                            if p.convective_rh_gate_dry > 0 and chi_dry is not None:
                                # either source of desert air keeps the cap: the Sahara poleward of the Sahel, the
                                # interior west of eastern Australia (air that crossed dry land, e117)
                                f119 = np.maximum(f119, f117)
                            ramp93 = ramp93 * f119
                        if p.convective_rh_gate_rh500_hi > p.convective_rh_gate_rh500_lo and getattr(g, 'obs_rh500', None) is not None:
                            # e152 (Earth cases only): the cap is the dry layer aloft, so judge it by the observed one.
                            # NCEP 500 hPa RH in the transition months: Sahel, 11 N West Africa, Sahara, Australia,
                            # Zambia 15-25 % (cap right), southern Amazon / Brazil 33-65 % (the forest-moistened column
                            # that convects before the belt; r63 Sep-Nov 0-18 vs 108-237 mm, +3-8 C). Full cap below
                            # rh500_lo, none above rh500_hi.
                            m152 = (d / p.year_days * 12.0 - 0.5) % 12.0
                            i152 = int(np.floor(m152)); f152 = m152 - i152
                            rh152 = (1.0 - f152) * g.obs_rh500[i152] + f152 * g.obs_rh500[(i152 + 1) % 12]
                            keep152 = np.clip((p.convective_rh_gate_rh500_hi - rh152)
                                              / (p.convective_rh_gate_rh500_hi - p.convective_rh_gate_rh500_lo), 0.0, 1.0)
                            if p.convective_rh_gate_rh500_lat1 > p.convective_rh_gate_rh500_lat0:
                                # e152b: rain-belt margins only; the always-moist equatorial belt (PNG, Borneo, central
                                # Amazon) kept its cap (sealed JJ: lifting it there wetted them 9-19 %)
                                w152 = np.clip((np.abs(lat) - p.convective_rh_gate_rh500_lat0)
                                               / (p.convective_rh_gate_rh500_lat1 - p.convective_rh_gate_rh500_lat0), 0.0, 1.0)
                                keep152 = 1.0 - w152 * (1.0 - keep152)
                            if p.convective_rh_gate_rh500_soil > 0 and p.soil_bucket_mm > 0:
                                # e152c: before the rains only. Once the soil is wet the belt has arrived and the r63 cap
                                # set the wet-season rain right (Zimbabwe: the release added 40-60 mm/month Nov-Mar).
                                # Release x clip(1 - wetness / this, 0, 1), wetness = soil water / (0.75 x bucket).
                                wet152 = np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                                keep152 = 1.0 - (1.0 - keep152) * np.clip(1.0 - wet152 / p.convective_rh_gate_rh500_soil, 0.0, 1.0)
                            ramp93 = ramp93 * keep152
                        heat = heat * (1.0 - p.convective_rh_gate * ramp93)
                    rel152 = 1.0
                    if p.convective_rh_gate_rh500_chi and keep152 is not None:
                        # e152d: share of the remaining caps kept (1 = all). Release = the e152c release x an own, stricter
                        # 500 hPa RH ramp (chi_lo -> chi_hi; the Sahara's summer column sits at 24-26 %)
                        rel152 = keep152
                        if p.convective_rh_gate_chi_hi > p.convective_rh_gate_chi_lo:
                            rel152 = 1.0 - (1.0 - keep152) * np.clip((rh152 - p.convective_rh_gate_chi_lo)
                                                                     / (p.convective_rh_gate_chi_hi - p.convective_rh_gate_chi_lo), 0.0, 1.0)
                    if p.convective_rh_gate_rh500_chi and keep152 is not None and p.convective_om700_hi > p.convective_om700_lo \
                            and getattr(g, 'obs_om700', None) is not None:
                        # e152f: ... only where the observed air at 700 hPa rises (Kalahari, inland Australia in summer:
                        # -0.02..-0.04 Pa/s); the Sahara's capped air sinks all year (+0.04..+0.08). Full release at
                        # or below om700_lo, none at or above om700_hi.
                        om152 = (1.0 - f152) * g.obs_om700[i152] + f152 * g.obs_om700[(i152 + 1) % 12]
                        rel152 = 1.0 - (1.0 - rel152) * np.clip((p.convective_om700_hi - om152)
                                                                / (p.convective_om700_hi - p.convective_om700_lo), 0.0, 1.0)
                    if p.convective_rh_gate_rh500_chi and keep152 is not None and p.convective_om500_hi > p.convective_om500_lo \
                            and getattr(g, 'obs_omega', None) is not None:
                        # e152f: ... and not under sinking air at 500 hPa (the Saharan heat low rises at 700 hPa under a
                        # subsiding layer: Algeria +0.01..+0.04 Pa/s at 500 in summer, Kalahari -0.01..0)
                        om5 = (1.0 - f152) * g.obs_omega[i152] + f152 * g.obs_omega[(i152 + 1) % 12]
                        rel152 = 1.0 - (1.0 - rel152) * np.clip((p.convective_om500_hi - om5)
                                                                / (p.convective_om500_hi - p.convective_om500_lo), 0.0, 1.0)
                    if p.convective_rh_chi0 > 0 and chi is not None:
                        # e93: ... and in air that has crossed land (desert air aloft; Najd), as e84; sea air (Bengal) keeps it
                        chi93 = chi if chi_dry is None else chi - p.convective_rh_chi_dry * (chi - chi_dry)     # e103
                        cut93 = np.clip((chi93 - p.convective_rh_chi0) / (1.0 - p.convective_rh_chi0), 0.0, 1.0)
                        if p.convective_rh_gate_rh500_chi and keep152 is not None:
                            # (cut by rel152 below; e152d) the land-air share is the same dry layer aloft by proxy; where NCEP 500 hPa RH says the
                            # layer is moist, before the rains, release it as e152c (inland Australia: column water at
                            # NCEP's, rain a tenth of observed)
                            cut93 = cut93 * rel152
                        heat = heat * (1.0 - cut93)
                    if p.convective_descent > 0 and p.monsoon_descent > 0:
                        heat = heat * (1.0 - descent_cap * rel152)              # e94 (e152d: released where aloft is moist)
                    if omega_cap is not None:
                        heat = heat * (1.0 - omega_cap * rel152)                # e141 (e152d)
                    closure['r0'] = p.convective_rh - np.where(land, p.convective_rh_heat * heat, 0.0)
                    if p.convective_rh_gate_rh500_chi and keep152 is not None:
                        # e152d: ... and the same release of the descent / omega scaling of the convective rate itself
                        c152 = p.convective_rain * np.ones_like(lat)
                        if p.convective_descent > 0 and p.monsoon_descent > 0:
                            c152 = c152 * (1.0 - p.convective_descent * descent_cap * rel152)
                        if omega_cap is not None:
                            c152 = c152 * (1.0 - omega_cap * rel152)
                        closure['conv'] = np.where(land, c152, closure['conv'])
                if p.convective_cap_land > 0:
                    closure['cap'] = np.where(land, p.convective_cap_land, 0.0)          # e104
            mix = (lambda water: gauss(water, sigW)) if p.eddy_rate > 0 else None
            if p.eddy_rate > 0 and p.eddy_upwind_days > 0:
                # e61: the eddies' water comes from where the air comes from.
                # Isotropic mixing drew the warm seas' water onto Korea, Japan
                # and Manchuria in January (winter rain 2.4-3.4x observed)
                # against the winter monsoon's offshore flow, which carries dry
                # continental air out over the sea; where storms blow onshore
                # (the north-east US) the sea stays the source. Centre each
                # cell's mixing source upwind along the eddy-scale mean wind,
                # by eddy_upwind_days of travel, at most one kernel width.
                ub, vb = gauss(u, 0.5 * sigW), gauss(v, 0.5 * sigW)
                cells_per_ms = p.eddy_upwind_days * DAY / (g.cell_km * 1000.0)
                dr, dc = vb * cells_per_ms, -ub * cells_per_ms          # rows run south: northward wind -> source south
                reach = np.hypot(dr, dc)
                scale = np.minimum(1.0, sigW / np.maximum(reach, 1e-9))
                rows, cols = np.indices(lat.shape, dtype=float)
                source = np.stack([rows + dr * scale, cols + dc * scale])
                isotropic = mix
                mix = lambda water, isotropic=isotropic, source=source: ndi.map_coordinates(
                    isotropic(water), source, order=1, mode="nearest")
            if p.eddy_rate > 0 and p.eddy_rh_cap > 0:
                # e38b: an eddy moves air, and air moved onto colder ground keeps
                # at most its relative humidity: the rest condenses on the way
                # (warm air gliding up over cold air). Moved onto warmer ground
                # it keeps its water and its humidity falls. Mixing column water
                # alone carried Pacific water into Manchuria's frozen columns,
                # which snowed out the excess (42 mm in January against 5).
                # target = min(G(W), Ws * G(W / Ws)), blended by eddy_rh_cap.
                ws_safe = np.maximum(Ws, 1e-3)
                plain_mix, c_rh = mix, p.eddy_rh_cap
                if p.eddy_cap_contrast_k > 0:
                    # e60: the cap was meant for sea air pushed onto cold land
                    # (the winter monsoon coasts), but a column also holds less
                    # than its surroundings on high ground and at the cold edge
                    # of any grid, so it dried the mountain interiors in every
                    # season (the Alps, Anatolia, the Levant, Central Asia) and
                    # the eddy water of eastern North America. Cap only where
                    # the column's sea-level-equivalent air is colder than the
                    # eddies' surroundings, fully at eddy_cap_contrast_k.
                    contrast = gauss(Tsl, sigW) - Tsl
                    c_rh = p.eddy_rh_cap * np.clip(contrast / p.eddy_cap_contrast_k, 0.0, 1.0)
                mix = lambda water, ws_safe=ws_safe, plain_mix=plain_mix, c_rh=c_rh: (
                    (1.0 - c_rh) * plain_mix(water)
                    + c_rh * np.minimum(plain_mix(water), ws_safe * plain_mix(water / ws_safe)))
            if p.eddy_rate > 0 and p.eddy_moisture_height_km > 0:
                # e4: eddies mix specific humidity above the ground, not column
                # water: mix the sea-level equivalent and convert back, so a
                # basin behind a range does not receive sea-level columns at
                # inflated humidity (CLIMBER-X; UVic's undepleted vapour over
                # high land)
                # The neighbours' humidity is averaged by the air they hold
                # above their ground (mass-weighted), so a mountain column adds
                # little: target = c * G(W) / G(c), c = exp(-z / H). Mixing the
                # bare sea-level equivalents flooded the Turan lowlands with
                # Pamir moisture (the model's mountain columns hold more than
                # physical ones).
                col = np.exp(-h_km / p.eddy_moisture_height_km)
                gcol = np.maximum(gauss(col, sigW), 1e-6)
                mix = lambda water, col=col, gcol=gcol: col * gauss(water, sigW) / gcol
            condensate = None
            if p.eddy_rate > 0 and p.eddy_rainout > 0 and p.eddy_moisture_scheme == 'legacy':
                # e3: storm eddies carry water vapour by many short steps, not
                # one jump: a step over a ridge can hold no more than the
                # crest's saturation, the rest rains out on the windward side.
                # The single Gaussian let moisture tunnel through the Sierra
                # Nevada (Reno 416 mm a year against 241 observed).
                crest = (w_sat(T_col-column_lapse*h_km) if pressure_saturation is None else pressure_saturation) / p.eddy_rainout
                if p.eddy_rainout_relief_km > 0:
                    # e74: only a step that climbs meets a crest. On flat land the
                    # cap at local saturation removed real humid-air transport
                    # (US Midwest, Nova Scotia) while drying the lee of ranges.
                    relief = h_km - gauss(h_km, sigW)
                    crest = crest / np.clip(relief / p.eddy_rainout_relief_km, 1e-6, 1.0)
                n_steps = EDDY_RAINOUT_STEPS

                def mix(water, crest=crest, n_steps=n_steps):
                    for _ in range(n_steps):
                        water = np.minimum(gauss(water, sigW / np.sqrt(n_steps)), crest)
                    return water
                if p.eddy_rainout_padded:
                    # e74b: six separately edge-padded steps are not one kernel near
                    # the regional grid's edges (sigma ~15 cells on ~70-cell grids),
                    # which changed flat regions' rain with the cap never binding.
                    pad = int(4.0 * sigW + 0.5)
                    crest_pad = np.pad(crest, pad, mode='edge')

                    def mix(water, crest_pad=crest_pad, n_steps=n_steps, pad=pad):
                        w = np.pad(np.asarray(water, float), pad, mode='edge')
                        for _ in range(n_steps):
                            w = np.minimum(gauss(w, sigW / np.sqrt(n_steps)), crest_pad)
                        return w[pad:-pad, pad:-pad]
                    if p.eddy_rainout_accounted:
                        # e74c: the clipped water condenses at the crest it could
                        # not cross and falls there (windward rain), as in the
                        # conservative-rainout scheme; before, it simply vanished,
                        # which dried the ranges themselves (Tien Shan, Tibet).
                        cache = {}

                        def partition(water, crest_pad=crest_pad, n_steps=n_steps, pad=pad, cache=cache):
                            water = np.asarray(water, float)
                            if 'w' in cache and np.array_equal(cache['w'], water):
                                return cache['out']
                            w = np.pad(water, pad, mode='edge'); wet = np.zeros_like(w)
                            for _ in range(n_steps):
                                w = gauss(w, sigW / np.sqrt(n_steps))
                                wet += np.maximum(w - crest_pad, 0.0); w = np.minimum(w, crest_pad)
                            cache['w'] = water.copy(); cache['out'] = (w[pad:-pad, pad:-pad], wet[pad:-pad, pad:-pad])
                            return cache['out']
                        mix = lambda water, partition=partition: partition(water)[0]
                        condensate = lambda water, partition=partition: partition(water)[1]
            if p.eddy_rate > 0 and p.eddy_barrier_km > 0 and p.eddy_moisture_scheme == 'legacy':
                # e75: storm air reaching a basin behind a range has crossed the
                # range: it holds at most the crest's saturation. Unlike the e3
                # cap, crest and windward cells are never capped (their upwind
                # barrier is not above them), so the ranges keep their rain and
                # only the lee loses the water that could not cross (Nevada,
                # the Columbia Basin, the Ebro).
                ub, vb = gauss(u, 0.5 * sigW), gauss(v, 0.5 * sigW)
                speed = np.maximum(np.hypot(ub, vb), 0.5)
                er, ec = vb / speed, -ub / speed                       # one cell upwind (rows run south)
                rows, cols = np.indices(lat.shape, dtype=float)
                h_bar = h_km + p.eddy_barrier_crest * np.maximum(np.asarray(g.elev_max, float) / 1000.0 - h_km, 0.0) if p.eddy_barrier_crest > 0 else h_km
                barrier = h_km.copy()
                for k_step in range(1, int(round(p.eddy_barrier_km / g.cell_km)) + 1):
                    barrier = np.maximum(barrier, ndi.map_coordinates(h_bar, [rows + er * k_step, cols + ec * k_step], order=1, mode='nearest'))
                rise = np.clip((barrier - h_km) / p.eddy_barrier_dz_km, 0.0, 1.0)
                crest_b = (w_sat(T_col - column_lapse * barrier) if pressure_saturation is None else pressure_saturation * w_sat(T_col - column_lapse * barrier) / np.maximum(w_sat(T_col - column_lapse * h_km), 1e-9))
                cap_b = crest_b / np.maximum(rise, 1e-6)
                plain = mix
                mix = lambda water, plain=plain, cap_b=cap_b: np.minimum(plain(water), cap_b)
                if condensate is not None:
                    raise ValueError('e75 eddy barrier is not combined with accounted crest condensate')
            if p.eddy_rate > 0 and p.eddy_moisture_scheme == 'conservative':
                from .storms import conservative_exchange
                mass = np.exp(-h_km / p.eddy_moisture_height_km) if p.eddy_moisture_height_km > 0 else None
                if p.moisture_mass_tracer:mass=tracer_mass
                exchange, mix = conservative_exchange(exchange, lambda a: gauss(a, sigW, mode='reflect'), mass)
            if p.eddy_rate > 0 and p.eddy_moisture_scheme == 'conservative-rainout':
                from .storms import RainoutExchange
                mass = np.exp(-h_km / p.eddy_moisture_height_km) if p.eddy_moisture_height_km > 0 else None
                if p.moisture_mass_tracer:mass=tracer_mass
                crest = (w_sat(T_col-column_lapse*h_km) if pressure_saturation is None else pressure_saturation) / p.eddy_rainout
                mix = RainoutExchange(exchange,
                    lambda a: gauss(a, sigW / np.sqrt(EDDY_RAINOUT_STEPS), mode='reflect'),
                    crest, mass, steps=EDDY_RAINOUT_STEPS)
                exchange, condensate = mix.frequency, mix.condensate
            # e41: column water moves with the wind of the lowest ~3 km, which
            # the surface friction that slows the 10 m wind does not hold back
            # (the 850 hPa wind is ~1.5-2x the surface wind over land). The
            # surface wind left the water near where it evaporated: Iran,
            # Mexico's dry season and inland eastern Australia rained their
            # own evaporation back out, and the monsoon carried little inland.
            E_surf143 = None
            if (p.obs_pw_nudge > 0 or p.obs_pw_nudge_wet > 0) and getattr(g, "obs_pw", None) is not None:
                # e143 (Earth cases only): land columns relax toward the observed (NCEP) monthly precipitable
                # water, a reanalysis-style moisture nudge at rate obs_pw_nudge per day; with obs_pw_nudge_dry_only
                # it acts only where the previous day's column was wetter than observed (Tibesti, S Somalia).
                mpw = (d / p.year_days * 12.0 - 0.5) % 12.0
                m0w = int(np.floor(mpw)); fw = mpw - m0w
                pwo = (1.0 - fw) * g.obs_pw[m0w] + fw * g.obs_pw[(m0w + 1) % 12]
                kn = np.where(land, p.obs_pw_nudge / DAY, 0.0)
                if p.obs_pw_nudge_dry_only > 0:
                    if W_prev is None:
                        kn = kn * 0.0
                    else:
                        kn = kn * np.clip((W_prev - (1.0 + p.obs_pw_nudge_excess) * pwo) / np.maximum(p.obs_pw_nudge_dry_only * pwo, 1e-6), 0.0, 1.0)
                if p.obs_pw_nudge_rh0 > 0 and W_prev is not None:
                    # e143b: only columns near raining (a dry-season column that does not rain gains nothing but heat)
                    kn = kn * np.clip((W_prev / np.maximum(Ws, 1e-6) - p.obs_pw_nudge_rh0) / 0.1, 0.0, 1.0)
                if p.obs_pw_nudge_h1 > p.obs_pw_nudge_h0:
                    # e143b: the 2.5-degree reanalysis mixes plateaus with their lowlands; fade out on high ground
                    kn = kn * np.clip((p.obs_pw_nudge_h1 - h_km) / (p.obs_pw_nudge_h1 - p.obs_pw_nudge_h0), 0.0, 1.0)
                if p.obs_pw_nudge_wet > 0 and W_prev is not None:
                    # e145 (Earth cases only): the wet-side twin: land columns drier than (1 - wet_excess) x the observed
                    # PW gain toward it (the Kalahari and inland Australia hold 13-19 mm in their rains against 17-25
                    # observed and rain a fifteenth of the observed; the southern Amazon column holds half)
                    kw = np.where(land, p.obs_pw_nudge_wet / DAY, 0.0) * np.clip(
                        ((1.0 - p.obs_pw_nudge_wet_excess) * pwo - W_prev) / np.maximum(0.2 * pwo, 1e-6), 0.0, 1.0)
                    if p.obs_pw_nudge_h1 > p.obs_pw_nudge_h0:
                        kw = kw * np.clip((p.obs_pw_nudge_h1 - h_km) / (p.obs_pw_nudge_h1 - p.obs_pw_nudge_h0), 0.0, 1.0)
                    if p.obs_pw_nudge_wet_lat1 > p.obs_pw_nudge_wet_lat0:
                        # e145b: tropics only (the Kazakh steppe and middle Volga flood under it)
                        f145 = np.clip((p.obs_pw_nudge_wet_lat1 - np.abs(lat)) / (p.obs_pw_nudge_wet_lat1 - p.obs_pw_nudge_wet_lat0), 0.0, 1.0)
                        if p.obs_pw_nudge_wet_dry_lat > 0 and p.soil_bucket_mm > 0:
                            # e145c: poleward of the tropics too, but only over dry soil: the Kalahari and inland Australia
                            # never get their rains (r64: 28 / 58 mm vs 237 / 240, column 14-20 vs 21-25 mm), while the
                            # Volga / Kazakh steppe / Sahel that flooded under a wider e145b have wet soil in their rains.
                            # Full to obs_pw_nudge_wet_dry_lat, none 5 deg beyond; x clip(1 - wetness / _dry_soil, 0, 1).
                            wet145 = np.clip(soil_w / (0.75 * capb), 0.0, 1.0)
                            f145c = np.clip((p.obs_pw_nudge_wet_dry_lat + 5.0 - np.abs(lat)) / 5.0, 0.0, 1.0) \
                                * np.clip(1.0 - wet145 / max(p.obs_pw_nudge_wet_dry_soil, 1e-6), 0.0, 1.0)
                            f145 = np.maximum(f145, f145c)
                        kw = kw * f145
                    kn = kn + kw
                sink = (0.0 if sink is None else sink) + kn
                E_surf143 = E_land
                E_land = E_land + kn * pwo
            if p.moisture_reservoirs:
                from .reservoir_moisture import solve_reservoir_moisture
                solution=solve_reservoir_moisture(self.moisture_solver,p,uq,vq,lamE,W_ocean,E_land,Ws,
                    A_dyn,instab,bnd,W,exchange,mix,sink=sink,closure=closure,gain=gain,condensate=condensate,
                    lower_capacity_fraction=capacity_profile.lower_water_fraction,
                    ocean_lower_fraction=ocean_target_profile.lower_water_fraction)
                layers=self.moisture_solver.layers
                uq=sum(f*a for f,a,b in layers);vq=sum(f*b for f,a,b in layers)
                self.reservoir_checks.append(dict(solution.certificate,day=float(d),
                    partition_temperature_profile=p.moisture_reservoir_temperature_profile,
                    partition_lapse_k_km=(p.moisture_reservoir_lapse_k_km
                        if p.moisture_reservoir_temperature_profile=='environmental' else None),
                    minimum_lower_capacity_fraction=float(capacity_profile.lower_water_fraction.min()),
                    maximum_lower_capacity_fraction=float(capacity_profile.lower_water_fraction.max()),
                    minimum_ocean_lower_fraction=float(ocean_target_profile.lower_water_fraction.min()),
                    maximum_ocean_lower_fraction=float(ocean_target_profile.lower_water_fraction.max()),
                    minimum_partition_temperature_k=float(capacity_profile.interface_temperature_k.min()),
                    maximum_partition_temperature_k=float(capacity_profile.interface_temperature_k.max()),
                    **ocean_target_certificate))
            else:
                Ws_rain = Ws
                if p.ice_saturation > 0 and not p.moisture_reservoirs:
                    # e78: snow grows on ice crystals at saturation over ice, which
                    # at -15 C is 0.86 of that over water (Wegener-Bergeron-Findeisen):
                    # cold winter columns at 56 % RH over water (the Kazakh steppe,
                    # 1-2 mm a month against 13-20) are near ice saturation.
                    Tc = np.minimum(T_col - 0.5 * column_lapse * h_km, 0.0)
                    ratio = np.exp(22.46 * Tc / (Tc + 272.62) - 17.67 * Tc / (Tc + 243.5))
                    Ws_rain = Ws * ratio ** p.ice_saturation
                solution = solve_moisture(getattr(self,'moisture_solver',self.solver), p, uq, vq, lamE, W_ocean, E_land, Ws_rain,
                                          A_dyn, instab, bnd, W, exchange, mix, sink=sink, closure=closure, gain=gain,
                                          condensate=condensate)
            W, P = solution.water, solution.rain
            P_last = P
            if p.eddy_rate > 0 and (p.eddy_moisture_scheme != 'legacy' or diagnose_moisture):
                from .storms import exchange_budget
                self.storm_budgets.append(exchange_budget(W, exchange, mix, condensate))
            self.moisture_iterations.append(solution.iterations)
            self.moisture_converged.append(solution.converged)
            self.moisture_scaled_residual.append(solution.scaled_residual)
            if solution.converged is False and p.moisture_require_convergence:
                raise RuntimeError(f'Moisture equation failed at seasonal step {n+1}: '
                                   f'{solution.iterations} iterations, scaled residual '
                                   f'{solution.scaled_residual:.6g} > {p.moisture_residual_tol:g}')
            E = (solution.evaporation if p.moisture_reservoirs else
                 np.where(ocean, ocean_rate(p, lamE, W, W_ocean) * (W_ocean - W) * DAY, (E_land if E_surf143 is None else E_surf143) * DAY))
            if budget is not None or p.moisture_transport_form == 'flux':
                # Surface E omits single-column land humidity relaxation.
                # Independent reservoirs already include it in their E.
                marine_exchange = (np.zeros_like(W) if p.moisture_reservoirs else
                    np.where(land, ocean_rate(p, lamE, W, W_ocean) * (W_ocean - W) * DAY, 0.0))
            if p.moisture_transport_form == 'flux':
                from .transport import flux_budget
                target=mix(W) if mix is not None else W
                if condensate is not None:
                    target=target+condensate(W)
                net=E+marine_exchange
                if sink is not None:net=net-sink*W*DAY
                self.flux_budgets.append(flux_budget(W,uq,vq,dx,p.moisture_diffusion,net,P,exchange,target,layers=layers,mass=tracer_mass,
                                                   scheme=p.moisture_flux_scheme))
            if self.trace_cells is not None and n >= spinup:
                # diagnostics only: the rain step's inputs at a few cells
                ti, tj = self.trace_cells
                raw = p.background_ascent + p.storm_track * storm + p.convective * conv + p.orographic * up
                if p.subgrid_orographic > 0:
                    raw = raw + p.subgrid_orographic * self.subgrid_relief * np.clip(np.hypot(u_up, v_up) / 5.0, 0.0, 3.0)
                cell = lambda a: np.broadcast_to(np.asarray(a, float), lat.shape)[ti, tj].copy()
                self.trace.append(dict(
                    day=float(d), T=cell(T), W=cell(W), Ws=cell(Ws), P=cell(P), E=cell(E), soil=cell(soilP), bucket=cell(soil_w),
                    u=cell(u), v=cell(v), moisture_u=cell(uq), moisture_v=cell(vq),
                    background=cell(p.background_ascent), storm=cell(p.storm_track * storm),
                    conv=cell(p.convective * conv), orog=cell(p.orographic * up),
                    damp=cell(A_dyn / np.maximum(raw, 1e-9)), instab=cell(instab),
                    Teq=cell(T_eq), Tsl=cell(Tsl), SST=cell(SST), chi=cell(0.0 if chi is None else chi),
                    A=cell(A_dyn), gain=cell(0.0 if gain is None else gain * DAY), sinkd=cell(0.0 if sink is None else sink * DAY), conv_rate=cell(0.0 if closure is None else closure['conv'] * np.exp(11.4 * (np.minimum(W / np.maximum(Ws, 1e-6), 1.5) - closure['r0'])) * closure['fT'])))
            soilP = soil_keep * soilP + (1 - soil_keep) * P
            if p.arid_rain_cut > 0 or p.desert_vent > 0:
                rain_yr = P.copy() if rain_yr is None else rain_yr + (P - rain_yr) * min(dt_days / p.year_days, 1.0)
            if p.desert_albedo > 0 or p.sparse_evap > 0:
                r194 = getattr(self, '_e194_rain', None)
                self._e194_rain = P.copy() if r194 is None else r194 + (P - r194) * min(dt_days / p.year_days, 1.0)
            if p.permafrost_evap > 0:
                T_pf = T_rep if T_pf is None else T_pf + (T_rep - T_pf) * min(dt_days / p.permafrost_lag_days, 1.0)
            if p.soil_bucket_mm > 0:
                if p.snow_soil > 0 and p.snow_albedo > 0:
                    # e175: snow lies on the ground until it melts; the soil takes rain at once and snowmelt when it
                    # comes, and melt on still-frozen ground (30-day air below 0 C) partly runs off (the spring floods
                    # of the Ob, Volga and Mackenzie). Adding all snowfall to the bucket in winter left the spring soil
                    # full and wet_cooling took 2-7 C off May-July in the snowy interiors (Middle Volga May -5.9,
                    # Yukon, Alaska, Alberta -4 to -8 C in Apr-Jun, r66). Same snowfall and melt as the e16 pack below.
                    snowf = np.clip((1.5 - T_rep) / 3.0, 0.0, 1.0) * p.snow_soil
                    melt_s = 3.5 * np.maximum(T_rep + dinv, 0.0)
                    if p.snow_melt_sun > 0:
                        S_ms = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days), p.solar_flux)
                        melt_s = melt_s + p.snow_melt_sun * (S_ms / LAND_COUPLING_SREF) * np.clip((T_rep + dinv - p.snow_melt_sun_c) / 3.0, 0.0, 1.0)
                    melted = np.minimum(swe + snowf * P * dt_days, melt_s * dt_days)
                    T_ground = T_rep if T_ground is None else T_ground + (T_rep - T_ground) * min(dt_days / 30.0, 1.0)
                    frozen = np.clip(-T_ground / 2.0, 0.0, 1.0)
                    inflow = (1.0 - snowf) * P * dt_days + melted * (1.0 - p.frozen_runoff * frozen)
                    soil_w = np.where(land, np.clip(soil_w + inflow - E * dt_days, 0.0, cap), 0.0)
                else:
                    soil_w = np.where(land, np.clip(soil_w + (P - E) * dt_days, 0.0, cap), 0.0)
                soil_ann = soil_ann + (soil_w - soil_ann) * min(dt_days / p.year_days, 1.0)
                if p.root_gain > 0:
                    # e114: rain-forest roots reach several metres (Amazon root zones 300-1,000 mm of water;
                    # Nepstad 1994): the forest keeps evaporating through a dry season of 3-4 months, where the
                    # one shallow bucket emptied and the southern Amazon, Congo and Zambezi dry seasons ran
                    # 1-2 C too warm (r53: +1.26 C mean at 5-20 S). The bucket deepens with the land's
                    # one-year mean rain, by root_gain x its size over root_p0 -> root_p0 + root_p1 mm/yr.
                    rain_ann = P.copy() if rain_ann is None else rain_ann + (P - rain_ann) * min(dt_days / p.year_days, 1.0)
                    gain114 = p.root_gain * np.clip((rain_ann * p.year_days - p.root_p0) / p.root_p1, 0.0, 1.0)
                    if p.root_lat1 > p.root_lat0:
                        # e114b: the deep store is the tropical woodland's (miombo, cerrado, Sahel trees); the shallow
                        # mid-latitude bucket stays, as deeper there cooled the already cold wet lands (24 Nov screen).
                        gain114 = gain114 * np.clip((p.root_lat1 - np.abs(lat)) / (p.root_lat1 - p.root_lat0), 0.0, 1.0)
                    cap = p.soil_bucket_mm * (1.0 + gain114)
                    if not p.root_abs_beta: capb = cap

            if p.snow_albedo > 0:     # e16: degree-day snowpack, as snowpack() below
                swe = swe + np.clip((1.5 - T_rep) / 3.0, 0.0, 1.0) * P * dt_days
                melt = 3.5 * np.maximum((T_rep + dinv), 0.0)
                if p.snow_melt_sun > 0:
                    # e138: spring sunshine melts snow with the air near freezing (radiation melt; the steppe's snow
                    # goes in March-April under a high sun): r57 ran the Volga, Kazakh steppe, prairies and BC
                    # 3.5-4.6 C cold in April under lingering snow. Add this x (sunshine / 480 W m-2) mm/day, from
                    # snow_melt_sun_c below freezing (ramp over 3 K).
                    S_m = daily_insolation(lat, declination(d, p.tilt, p.winter_solstice_day, p.year_days), p.solar_flux)
                    melt = melt + p.snow_melt_sun * (S_m / LAND_COUPLING_SREF) * np.clip((T_rep + dinv - p.snow_melt_sun_c) / 3.0, 0.0, 1.0)
                swe = np.where(land, np.minimum(swe - np.minimum(swe, melt * dt_days), 3000.0), 0.0)
            if cycle is not None and n>=primer:
                cycle.update(k,dict(temperature=T_rep,rain=P,water=W,soil_water=soil_w,
                                    recycled_rain=soilP,snow_water=swe))
            if self.tap is not None: self.tap('air', d, Tsl)
            if self.tap is not None and cloud_prev is not None: self.tap('cloud_frac', d, cloud_prev[0])
            T_prev2, T_prev, W_prev = T_prev, Tsl, W
            if p.monsoon_heating > 0:
                warm = np.clip((Tsl - 20.0) / 5.0, 0.0, 1.0)
                heating_prev = gauss(P * warm, MONSOON_SMOOTH_KM / g.cell_km)
            if (p.subsidence_warming > 0 and p.subsidence_warming_rain > 0) or (p.subsidence_branch_drying > 0 and p.subsidence_branch_dry_rain > 0) or p.rain_shading > 0:
                rain_prev = gauss(P, 300.0 / g.cell_km)
            if p.cloud_radiation > 0 or p.cloud_longwave > 0:
                rh = np.clip(W / np.maximum(Ws, 1e-6), 0.0, 1.0)
                cloud_prev = (np.clip(0.2 * np.sqrt(np.clip(P, 0.0, 10.0)) + np.clip((rh - 0.3) / 0.7, 0.0, 1.0) ** 2,
                                      0.0, 1.0), W)
            uv_prev = (uh, vh)
            if n >= spinup:
                if layer_water_out is not None:layer_water_out[k]=solution.layer_water
                for key, val in (("T", T_rep), ("Tsl", Tsl_rep), ("P", P), ("W", W), ("u", u), ("v", v), ("E", E)):
                    out[key][k] = val
                if budget is not None:
                    mixed = mix(W) if mix is not None else W
                    if condensate is not None:
                        mixed = mixed + condensate(W)
                    E_net = E + marine_exchange
                    if sink is not None:E_net = E_net - sink * W * DAY  # subsidence drying as negative evaporation
                    if gain is not None:
                        E_net = E_net + gain * W * DAY                    # e17 convergence import
                    terms = moisture_terms(W, uq, vq, dx, p.moisture_diffusion, E_net, P, exchange, mixed,
                                           form=p.moisture_transport_form,layers=layers,mass=tracer_mass,
                                           scheme=p.moisture_flux_scheme)
                    # Expose the source/sink pieces already used above. These
                    # are observations of the local equation, not new physics.
                    terms['evaporation'] = E
                    terms['marine_exchange'] = marine_exchange
                    terms['column_drying'] = np.zeros_like(W) if sink is None else -sink * W * DAY
                    terms['monsoon_drying'] = (np.zeros_like(W) if p.monsoon_descent <= 0 else
                                               -(p.monsoon_descent * descent / DAY) * W * DAY)
                    terms['convergence_import'] = np.zeros_like(W) if gain is None else gain * W * DAY
                    for key, values in terms.items():
                        budget[key][k] = values[g.map_slice()]
            if progress:
                progress(n + 1, len(order))

        snow = snowpack(out["T"], out["P"], p.year_days / nt)
        solvers=[self.solver]
        if p.moisture_transport_form == 'flux':
            solvers.append(self.moisture_solver)
        linear_converged=[v for solver in solvers for v in solver.converged]
        methods=[m for solver in solvers for m in getattr(solver,'methods',[])]
        numerics=dict(linear_solves=len(linear_converged),
                      linear_unconverged=sum(not v for v in linear_converged),
                      linear_methods={m:methods.count(m) for m in sorted(set(methods))},
                      temperature_steps=len(self.t_converged),
                      temperature_unconverged=sum(not v for v in self.t_converged),
                      temperature_max_update_c=max(self.t_update_max),
                      accelerated_stages=sum(s.get('method')=='anderson' for stages in self.t_stages for s in stages),
                      moisture_checked=all(v is not None for v in self.moisture_converged),
                      moisture_unconverged=sum(v is False for v in self.moisture_converged))
        numerics['all_checks_passed']=(numerics['linear_unconverged']==0 and
                                      numerics['temperature_unconverged']==0 and numerics['moisture_checked'] and
                                      numerics['moisture_unconverged']==0)
        if self.column_mass_checks:
            numerics['column_mass_balance'] = dict(
                scope='Stationary equivalent-barotropic dry-column kinematic projection, open borders',
                max_scaled_mass_divergence=max(r['max_scaled_mass_divergence'] for r in self.column_mass_checks),
                max_velocity_correction_ms=max(r['velocity_correction_max_ms'] for r in self.column_mass_checks),
                steps=self.column_mass_checks)
            numerics['all_checks_passed'] &= numerics['column_mass_balance']['max_scaled_mass_divergence'] <= 1e-10
        if self.layer_checks:
            numerics['two_layer_transport']=dict(lower_mass_fraction=.25,upper_q_ratio=p.moisture_upper_q_ratio,
                lower_water_fraction=.25/(.25+.75*p.moisture_upper_q_ratio),
                max_scaled_dry_mass_divergence=max(r['max_scaled_dry_mass_divergence'] for r in self.layer_checks),
                maximum_branch_speed_ms=max(r['maximum_branch_speed_ms'] for r in self.layer_checks),
                p95_branch_speed_ms=max(r['p95_branch_speed_ms'] for r in self.layer_checks),steps=self.layer_checks)
            numerics['all_checks_passed'] &= numerics['two_layer_transport']['max_scaled_dry_mass_divergence']<=1e-10
            if p.moisture_reservoirs:
                numerics['two_layer_transport'].update(upper_q_ratio=None,lower_water_fraction=None,
                    humidity_profile='independently solved layer water; old fixed ratio inactive')
        if self.thermal_layer_checks:
            numerics['thermal_layer_winds']=dict(steps=self.thermal_layer_checks,
                max_scaled_dry_column_residual=max(c['max_scaled_dry_column_residual'] for c in self.thermal_layer_checks),
                maximum_shear_error_ms=max(c['maximum_shear_error_ms'] for c in self.thermal_layer_checks),
                maximum_branch_speed_ms=max(c['maximum_branch_speed_ms'] for c in self.thermal_layer_checks),
                scope=('Historical divergent return plus mass-balanced thermal rotation; full raw thermal shear not imposed; no new momentum/energy solution'
                    if p.moisture_thermal_divergent_return else 'Prescribed hydrostatic thermal shear and common dry-mass projection; no vertical momentum/energy solution'))
            numerics['all_checks_passed'] &= numerics['thermal_layer_winds']['max_scaled_dry_column_residual']<=1e-10
        if self.reservoir_checks:
            numerics['moisture_reservoirs']=dict(
                all_layer_checks_passed=all(c['all_layer_checks_passed'] for c in self.reservoir_checks),
                max_scaled_layer_residual=max(c['max_scaled_layer_residual'] for c in self.reservoir_checks),
                max_scaled_column_residual=max(c['max_scaled_column_residual'] for c in self.reservoir_checks),
                mixing_days=p.moisture_reservoir_mixing_days,
                rain_scheme=p.moisture_reservoir_rain_scheme,
                partition_temperature_profile=p.moisture_reservoir_temperature_profile,
                partition_lapse_k_km=(p.moisture_reservoir_lapse_k_km
                    if p.moisture_reservoir_temperature_profile=='environmental' else None),
                rain_definition=('Local dynamic gate and overflow; empirical convection uses whole-column humidity; '
                    'shared lower-capacity RH evaporation routes upper precipitation into lower vapor'
                    if p.moisture_reservoir_rain_scheme=='column-convection' else
                    'Historical independent layer empirical convection and layer RH rain evaporation'),
                capacity_partition=('normalized hydrostatic '+p.moisture_reservoir_temperature_profile+
                    ' profile; total capacity scheme separately declared'),
                scope='Independent steady lower/upper water; no independent vertical energy/momentum',steps=self.reservoir_checks)
            numerics['all_checks_passed'] &= numerics['moisture_reservoirs']['all_layer_checks_passed']
        if p.column_saturation_scheme!='legacy':
            numerics['column_thermodynamics']=dict(scheme=p.column_saturation_scheme,
                quadrature='64 RK4 steps in log pressure per layer',top_pressure_pa=10000,
                prescribed_tropopause_k=200,pressure_mass_scale_height_m=8000,
                steps=self.column_thermo_checks,
                scope='Diagnostic saturation profile; no prognostic vertical temperature or latent heating')
        if p.moisture_mass_tracer:
            numerics['mass_tracer_transport']=dict(mass_aware_advection_diffusion_storms=True,
                mass_scale_height_m=8000,scope='Fixed relative air mass, donor W/M and common-face mass; sources/rain unchanged')
        if cycle is not None:
            numerics['annual_cycle']=cycle.report()
            numerics['annual_cycle']['extra_spinup_years']=p.seasonal_spinup_years
            numerics['annual_cycle']['primer_steps']=primer
            numerics['annual_cycle']['required']=p.seasonal_require_convergence
            if p.seasonal_require_convergence and not numerics['annual_cycle']['domain_repeats']:
                raise RuntimeError('Annual climate cycle failed repeatability limits after '+str(p.seasonal_spinup_years)+' extra spin-up years')
        if self.storm_budgets:
            numerics['storm_exchange'] = dict(scheme=p.eddy_moisture_scheme,
                max_relative_closure=max(b['relative_closure'] for b in self.storm_budgets),
                steps=self.storm_budgets)
            if p.eddy_moisture_scheme != 'legacy':
                numerics['all_checks_passed'] &= numerics['storm_exchange']['max_relative_closure'] <= 1e-10
        if self.flux_budgets:
            ledger=dict(form='flux',scheme=p.moisture_flux_scheme,
                scope='Steady flat-grid regional vapor equation, including fixed-border exchange',
                horizontal_transport_conservative=p.eddy_rate==0 or p.eddy_moisture_scheme!='legacy',
                max_relative_transport_cancellation=max(b['transport_relative_cancellation'] for b in self.flux_budgets),
                max_scaled_equation_residual=max(b['scaled_equation_residual'] for b in self.flux_budgets),
                moisture_linear_solves=len(self.moisture_solver.converged),steps=self.flux_budgets)
            numerics['vapor_flux_budget']=ledger
            numerics['all_checks_passed'] &= (ledger['max_relative_transport_cancellation']<=1e-10 and
                                             ledger['max_scaled_equation_residual']<=p.moisture_residual_tol+1e-12)
        return Result(params=self.p_in, grid=g, days=days, snow=snow, moisture_budget=budget, numerics=numerics, layer_water=layer_water_out, **out)


def _run_one(params):
    return ClimateModel(params).run()


def run_ensemble(params: Params, seeds, workers: int = 1) -> Result:
    """The mean climate over several random layouts of the unknown
    surroundings (beyond_seed): the climate to expect when nothing is known
    about the world beyond the map, rather than that of one invented coastline.
    The grid (identical inside the map) is the first layout's; outside the map
    the averaged fields mix different geographies and are not meaningful."""
    plist = [params.replace(beyond_seed=int(s)) for s in seeds]
    if workers > 1 and len(plist) > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(min(workers, len(plist))) as pool:
            runs = pool.map(_run_one, plist)
    else:
        runs = [_run_one(q) for q in plist]
    return ensemble_mean(runs)


def ensemble_mean(runs) -> Result:
    """The exact equal-weight field average used by both atlas and calibration.

    Only surroundings layouts may differ; geography inside the painted map,
    calendar and physical parameters must match. Outside that map the average
    mixes different coastlines and has no physical interpretation.
    """
    if not runs:
        raise ValueError('Need at least one climate ensemble member')
    first = runs[0]
    reference = asdict(first.params)
    reference.pop('beyond_seed')
    for run in runs[1:]:
        candidate = asdict(run.params)
        candidate.pop('beyond_seed')
        if candidate != reference or not np.array_equal(run.days, first.days):
            raise ValueError('Ensemble members must share physical parameters and calendar')
        if not np.array_equal(run.grid.inmap, first.grid.inmap):
            raise ValueError('Ensemble members must share the mapped domain')
        for name in ('land', 'land_frac', 'elev', 'target', 'lat'):
            if not np.array_equal(getattr(run.grid, name)[first.grid.inmap],
                                  getattr(first.grid, name)[first.grid.inmap]):
                raise ValueError('Ensemble members differ inside the mapped geography: ' + name)
    keys = ("T", "Tsl", "P", "W", "u", "v", "E", "snow")
    mean = {k: np.mean([getattr(r, k) for r in runs], axis=0).astype(np.float32) for k in keys}
    members=[r.numerics for r in runs]
    numerics=dict(members=members,all_checks_passed=all(m and m['all_checks_passed'] for m in members))
    layers=None
    if any(r.layer_water is not None for r in runs):
        if not all(r.layer_water is not None for r in runs):raise ValueError('Missing ensemble layer-water state')
        layers=np.mean([r.layer_water for r in runs],axis=0).astype(np.float32)
    return Result(params=first.params, grid=first.grid, days=first.days, numerics=numerics,layer_water=layers, **mean)


def snowpack(T, P, step_days, years=3):
    """Degree-day snow model run to a periodic state."""
    nt = T.shape[0]
    swe = np.zeros(T.shape[1:], np.float32)
    out = np.zeros_like(T)
    for _ in range(years):
        for k in range(nt):
            frac = np.clip((1.5 - T[k]) / 3.0, 0, 1)
            swe += frac * P[k] * step_days
            swe -= np.minimum(swe, 3.5 * np.maximum(T[k], 0) * step_days)
            swe = np.minimum(swe, 3000.0)
            out[k] = swe
    return out

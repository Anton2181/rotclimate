"""Separate shared climate laws from an invented planet and numerical settings.

This is the input boundary for new constrained joint experiments, not a new
optimizer or a claim that the parameterized physics is a complete Earth GCM.
Historical earth.earth_params semantics remain untouched for reproducibility.
"""
from dataclasses import asdict, fields

from .config import Params

WORLD_FIELDS = frozenset("""
beyond_continuity_km beyond_east beyond_east_gap_km beyond_east_land beyond_north
beyond_north_gap_km beyond_north_land beyond_northeast_land beyond_relief_m beyond_seed
beyond_south beyond_south_gap_km beyond_south_land beyond_southeast_land beyond_style
beyond_west beyond_west_gap_km beyond_west_land ebm_land eccentricity far_pole_land
greenhouse_wm2 ebm_land_scale lat_center map_height_mi map_width_mi north_bearing pad_km
perihelion_after_solstice planet_radius retrograde solar_flux terrain_file tier_tops tilt winter_solstice_day
year_days edge_pw_source
""".split())

NUMERICAL_FIELDS = frozenset("""
downsample moisture_relaxation moisture_require_convergence moisture_residual_tol picard_iters
seasonal_require_convergence seasonal_spinup_years solver_max_iter solver_recover
solver_require_convergence solver_rtol steps_per_year t_adaptive_retries t_anderson t_iters
t_relaxation t_require_convergence transport_scheme
""".split())

SHARED_FIELDS = frozenset("""
sst_zonal_obs sst_zonal_obs_lat0 sst_zonal_obs_lat1 monsoon_obs_pressure trade_obs_pressure convective_omega convective_omega_ref convective_omega_lat0 convective_omega_lat1 convective_omega_sea_chi monsoon_descent_tropics monsoon_descent_tropics_lat0 monsoon_descent_tropics_lat1
current_cold_lat0 current_cold_lat1 current_warm_lat0 current_warm_lat1 descent_warming descent_warming_cap itcz_land_lag_days itcz_land_sharp onset_base onset_base_lat tilt_scaling lat_band_tilt_exponent
itcz_plateau_gain itcz_plateau_area_km2 itcz_plateau_lon_deg itcz_plateau_m onset_suppression onset_gap_deg slope_convection slope_convection_km soil_feedback inflow_gain inflow_km inflow_sst inflow_rh convective_rh_heat convective_rh_gate convective_rh_chi0 convective_rh_chi_dry convective_rh_gate_dry convective_rh_gate_vwind convective_rh_gate_pole convective_cap_land eddy_heat_terrain_km ocean_capacity_polar sst_damping sst_damping_lat sst_damping_ocean sst_ocean_offset sst_ocean_lat0 sst_ocean_lat1 sst_tropical sst_tropical_lat convective_descent convective_descent_ref
background_ascent bl_drag_land bl_drag_ocean circulation_lag_days cloud_longwave cloud_radiation column_saturation_scheme
cloud_reference lw_ref_rh land_phase_days continental_depth_highland_m maritime_mean_lat maritime_mean_warm_only continentality_maritime sst_damping_heat_only sea_ice sea_ice_melt_days sea_ice_air_c cold_high_storms continental_depth continental_depth_lat continental_mean
continentality continentality_lat convective convective_rain convective_rh
cross_equatorial_transport cross_isobar_deg cross_transport_ocean current_gyre current_scale_km
current_strength shelf_warm_currents zonal_land_friction heat_land_friction water_land_friction inland_sea_lag_days shelf_air_coupling shelf_air_lag_days shelf_air_enclosed ebm_land_ice warm_current_seasonality continental_sea_air continental_sea_lag_days storm_baroclinic storm_baroclinic_max_deg storm_baroclinic_cold_c storm_baroclinic_humid_rh wet_sun wet_sun_ref rain_shading rain_shading_mm rain_shading_wet_pow subsidence_branch subsidence_branch_gap subsidence_branch_drying subsidence_branch_dry_rain subsidence_branch_gate_winter subsidence_branch_gate_winter_deg subsidence_branch_gate_lat itcz_mirror_south subsidence_warming subsidence_warming_gap_land subsidence_warming_land_minlat subsidence_warming_land_maxlat heat_barrier_km land_stable_inland_rate land_stable_fetch_km land_stable_barrier_rate land_stable_barrier_km land_stable_barrier_fetch_km monsoon_westerly_floor eddy_heat_terrain_relative eddy_heat_terrain_offset_km subsidence_warming_taper subsidence_warming_wet subsidence_warming_chi0 subsidence_warming_rain subsidence_warming_top_m ocean_column_air ocean_column_warm eddy_cap_contrast_k eddy_upwind_days divergence_drying dry_coupling dry_heating dry_heating_chi0 dry_heating_warm_c dry_heating_mean_c dry_heating_cold_sst dry_heating_cold_km root_gain land_phase_cont_days convective_rh_gate_rh500_lo convective_rh_gate_rh500_hi convective_rh_gate_rh500_lat0 convective_rh_gate_rh500_lat1 convective_rh_gate_rh500_soil obs_pw_nudge_wet_dry_lat obs_pw_nudge_wet_dry_soil convective_rh_gate_rh500_chi convective_rh_gate_chi_lo convective_rh_gate_chi_hi convective_om700_lo convective_om700_hi convective_om500_lo convective_om500_hi dry_heating_hot dry_heating_hot_c omega_wtg_max omega_wtg_p0 omega_wtg_km omega_div_dp omega_div_km subsidence_branch_rh500_lo subsidence_branch_rh500_hi root_p0 root_p1 root_lat0 root_lat1 root_abs_beta lapse_tropical lapse_tropical_lat0 lapse_tropical_lat1 relief_lapse relief_sigma_km relief_lapse_lat0 relief_lapse_lat1 relief_positive_only lw_obs_pw ws_height_frac ws_height_cap_km ws_height_lat0 ws_height_lat1 ws_height_dry_only land_albedo land_albedo_ref dry_heating_arid eddy_heat eddy_moisture_height_km
eddy_barrier_crest eddy_barrier_km eddy_barrier_dz_km eddy_moisture_scale_km eddy_moisture_scheme eddy_rainout eddy_rainout_accounted eddy_rainout_padded eddy_rainout_relief_km eddy_rate eddy_rh_cap eddy_scale_km
eddy_seasonality edge_continental_drying evap_tau_days far_fetch flux_convergence flux_scale_km
hadley_edge hadley_shift heat_diffusion high_drying inland_sea_warming instability instability_cap instability_cap_chi0 instability_t0 storm_convection ice_saturation edge_carry edge_inner edge_inner_warm_c edge_obs_pw obs_pw_nudge dyn_omega dyn_omega0 dyn_omega1 dyn_omega_lat0 dyn_omega_lat1 dyn_omega_rh0 obs_pw_nudge_dry_only obs_pw_nudge_rh0 obs_pw_nudge_wet obs_pw_nudge_wet_excess obs_pw_nudge_wet_lat0 obs_pw_nudge_wet_lat1 obs_pw_nudge_excess obs_pw_nudge_h0 obs_pw_nudge_h1 trade_heat_low soil_init_fraction heat_low_drying heat_low_branch itcz_mean itcz_mean_land
itcz_shift itcz_shift_ocean monsoon_westerly monsoon_pressure_hpa lake_coupling land_amplitude land_coupling_insolation land_edge_rh sea_ice_land_gate sea_ice_broad_km wet_cooling_cap snow_inversion_cloud cold_stagnation cold_stagnation_wind cold_stagnation_c snow_melt_sun snow_melt_sun_c plateau_heating plateau_heating_km plateau_heating_cell edge_itcz_rh edge_itcz_rh_max edge_itcz_width edge_itcz_poleward_width land_heat_capacity
land_offset land_radiative_days land_recycling land_stable_rate land_tau_days lapse_rate
lapse_seasonal lee_drying marine_contrast marine_inversion_m marine_layer marine_reach_km
maritime_mean moisture_diffusion moisture_mass_balance moisture_thermal_layer_winds moisture_thermal_anomaly_decay moisture_thermal_divergent_return moisture_two_layer moisture_upper_q_ratio moisture_mass_tracer moisture_reservoirs moisture_reservoir_mixing_days moisture_reservoir_rain_scheme moisture_reservoir_temperature_profile moisture_reservoir_lapse_k_km moisture_ocean_hydrostatic moisture_ocean_rh_taper moisture_wind_factor moisture_pressure_drag_ratio moisture_thermal_height_km moisture_transport_form moisture_flux_scheme monsoon_descent monsoon_heating
monsoon_rain0 monsoon_scale_km monsoon_strength ocean_heat_capacity ocean_mixed_seasonality
ocean_rh ocean_rh_warm ocean_sink ocean_tau_days ocean_tau_stable ocean_tau_unstable ocean_unstable_cap
ocean_transport orographic orographic_gust_ms orographic_scheme polar_speed precip_tau_days
rh_spread rh_threshold sea_enclosure sea_winter_mixing seasonal_column_lapse slp_large slp_local
slp_local_km slp_scale_km snow_albedo cold_column_pw cold_column_c snow_inversion snow_inversion_s snow_inversion_open snow_inversion_open_km pole_frozen_sea cold_pool_ice cold_pool_ice_km cold_pool_ice_lat sea_ice_hold sea_ice_hold_enclosed sea_ice_evap ice_sheet_albedo ice_sheet_dark ice_sheet_dark_s ice_sheet_cap ice_sheet_c ice_sheet_w sea_ice_dark_s sea_ice_open_km sea_ice_open_share maritime_mean_clip continental_mean_season continental_mean_season_lag continental_mean_season_lat continental_mean_season_inland_km snow_soil snow_wet frozen_runoff soil_bucket_mm soil_memory_days soil_wet_cooling
sst_offset sst_source wind_source storm_asym storm_reach storm_seasonality storm_track storm_width
subcloud_evaporation subgrid_orographic subpolar_current basin_heat basin_heat_km basin_heat_share basin_heat_lat0 basin_heat_lat1 subpolar_current_lat1 subpolar_current_fade subsidence subsidence_asym
subsidence_drying subsidence_summer subsidence_width subtropical_high subtropical_high_scale_km
subtropical_high_seasonality subtropical_high_width sverdrup terrain_drag trade_land trade_speed
tropical_storm_km tropical_storms upslope_free_wind upwelling westerly_speed wet_cooling
wind_cap winter_mixing_deep
storm_plateau storm_plateau_m storm_plateau_km storm_plateau_offset_deg storm_plateau_area_km2
storm_plateau_season storm_plateau_global storm_plateau_reach_deg
""".split())

# The height-map file selects invented geography, never an Earth input. Plateau
# steering thresholds/response are shared physical hypotheses, including the
# switch that supplies Earth's observed far-upwind terrain to regional windows.

# Fixed reference for the WorldClim-era Earth benchmark, not an assertion
# about 200 AD CO2. greenhouse_wm2 is an anomaly relative to this model baseline.
EARTH_FORCING = dict(tilt=23.44, retrograde=False, eccentricity=0.0167,
                     perihelion_after_solstice=13.0, year_days=365,
                     winter_solstice_day=354.5, solar_flux=1.0,
                     greenhouse_wm2=0.0, planet_radius=1.0,
                     north_bearing=0.0, ebm_land="earth")


def validate_partition():
    groups = [WORLD_FIELDS, NUMERICAL_FIELDS, SHARED_FIELDS]
    known = {field.name for field in fields(Params)}
    if any(a & b for i, a in enumerate(groups) for b in groups[i+1:]):
        raise ValueError("Joint parameter blocks overlap")
    classified = set().union(*groups)
    if classified != known:
        raise ValueError("Classify new joint parameters explicitly: " +
                         str(sorted(classified ^ known)))


def require_strict(params):
    if not (params.t_require_convergence and params.moisture_require_convergence
            and params.solver_require_convergence and params.moisture_residual_tol > 0):
        raise ValueError("Joint experiments require the verified numerical profile")
    if params.sst_source != "model":
        raise ValueError("Joint experiments require modelled SST; observed SST is diagnostic")
    if params.wind_source != "model":
        raise ValueError("Joint experiments require modelled winds; observed winds are diagnostic")
    if params.cloud_radiation > 0 and params.cloud_reference != "domain":
        raise ValueError("Joint cloud radiation requires the shared domain reference")


def earth_profile(physics):
    """Shared theta + numerical profile + fixed Earth forcing/geography.

    Pass this through earth.earth_params for the actual region/hemisphere.
    No invented-world geometry or forcing can enter the Earth benchmark.
    Regional remote-monsoon descent still uses observed global rain; this
    boundary does not turn conditional regional skill into coupled validation.
    """
    validate_partition()
    require_strict(physics)
    values = asdict(physics)
    overrides = {name: values[name] for name in SHARED_FIELDS | NUMERICAL_FIELDS}
    return Params().replace(**overrides).replace(**EARTH_FORCING)


def world_profile(physics, world):
    """Shared theta and numerics from physics; only declared world fields from world.

    The full world profile's stale physics and relaxed solver settings are
    deliberately excluded. Resolution changes must be explicit after composition.
    """
    validate_partition()
    require_strict(physics)
    values = asdict(world)
    return physics.replace(**{name: values[name] for name in WORLD_FIELDS})


def update_block(profile, block, changes):
    """Reject optimizer coordinates assigned to the wrong parameter object."""
    validate_partition()
    groups = dict(physics=SHARED_FIELDS, world=WORLD_FIELDS, numerics=NUMERICAL_FIELDS)
    if block not in groups:
        raise ValueError("Unknown joint parameter block: " + block)
    invalid = set(changes) - groups[block]
    if invalid:
        raise ValueError("Parameters outside " + block + " block: " + str(sorted(invalid)))
    return profile.replace(**changes)


def describe(physics, world):
    earth = earth_profile(physics)
    invented = world_profile(physics, world)
    p, w = asdict(physics), asdict(world)
    return dict(
        shared_physics={name: p[name] for name in sorted(SHARED_FIELDS)},
        world={name: w[name] for name in sorted(WORLD_FIELDS)},
        numerics={name: p[name] for name in sorted(NUMERICAL_FIELDS)},
        earth_profile=asdict(earth), world_profile=asdict(invented),
        ignored_world_profile_values={name: w[name] for name in sorted(SHARED_FIELDS | NUMERICAL_FIELDS)
                                      if w[name] != p[name]},
        earth_forcing=EARTH_FORCING.copy(),
        interpretation="Input separation only. Hard Earth skill, SST, numerical and world transfer gates "
                       "must still be declared and passed before adopting a joint fit. Earth remote "
                       "monsoon descent is observed-rain-forced; fantasy descent is generated.")

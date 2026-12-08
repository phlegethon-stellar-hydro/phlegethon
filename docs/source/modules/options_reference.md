(options-reference)=
# Compile-Time Flags and Options

Most Phlegethon configuration is done at compile time through `OPTS += ...` entries in each test `Makefile`.

`Makefile` options are passed as:

```make
OPTS += USE_MHD
OPTS += nx1_make=64
OPTS += cfl_make=0.8_rp
```

These are forwarded as preprocessor definitions when compiling `source/source.F90`.

## List of options in Phlegethon

Some of the options refer to sections, equations, or tables of the [instrument paper](https://arxiv.org/abs/2604.12672).

### 1. Paths
| Option | Meaning |
| --- | --- |
| `SRC = ../../source`  | Path to source directory. |
| `DATA = ../../data`   | Path to `data` directory (containing the EoS tables and nuclear data). |

### 2. Grid variables
| Option | Meaning |
| --- | --- |
| `sdims_make=3` | Number of spatial dimensions (allowed values are `2` or `3`). |
| `nx1_make=64`  | Global number of grid cells in the `x1` direction. |
| `nx2_make=64`  | Global number of grid cells in the `x2` direction. |
| `nx3_make=64`  | Global number of grid cells in the `x3` direction. |
| `ddx1_make=2`  | Number of local domains in the `x1` direction. |
| `ddx2_make=2`  | Number of local domains in the `x2` direction. |
| `ddx3_make=1`  | Number of local domains in the `x3` direction. The number of MPI ranks must equal `ddx1_make*ddx2_make*ddx3_make` and each `nx*_make` must be divisible by the corresponding `ddx*_make` (checked at start-up; `ddx3_make=1` in 2D). Restart files can only be read back with the same decomposition. |
| `ngc_make=2`  | Number of ghost cells (see Sect. 2.1). |
| `nas_make=15`  | Number of active/passive scalars. |
| `nspecies_make=12`  | Number of species participating in a nuclear reaction network (`nspecies_make<=nas_make`). |
| `nreacs_make=38`  | Number of reactions in the nuclear network. |

### 2. Grid geometry
To set a grid geometry, you need to define one of the following options:

| Option | Meaning |
| --- | --- |
| `GEOMETRY_CARTESIAN_UNIFORM` | Cartesian geometry (uniform). |
| `GEOMETRY_CARTESIAN_NONUNIFORM` | Cartesian geometry (nonuniform). |
| `GEOMETRY_2D_POLAR` | 2D polar geometry (requires `sdims_make=2`). |
| `GEOMETRY_2D_CYLINDRICAL` | 2D cylindrical geometry (requires `sdims_make=2`) |
| `GEOMETRY_2D_SPHERICAL` | 2D spherical geometry (requires `sdims_make=2`). |
| `GEOMETRY_3D_SPHERICAL` | 3D spherical geometry (requires `sdims_make=3`). |
| `GEOMETRY_CUBED_SPHERE` | 2D/3D cubed-sphere geometry of [Calhoun+08](https://ui.adsabs.harvard.edu/abs/2008SIAMR..50..723C/abstract). Only the hydrodynamics (`HLLC_FLUX`/`LHLLC_FLUX`), reflective boundaries and monopole gravity have cubed-sphere discretisations: `USE_MHD`, thermal diffusion, `DNS_EXPLICIT`/`DNS_STS`, `USE_GRAVITY_SOLVER` and outflow/diode boundaries are rejected by `Make.checks`. |

For polar, cylindrical, or spherical grids, the user can enable arbitrarily nonuniform radial grid spacing with `NONUNIFORM_RADIAL_NODES`.
In this case, the subroutine `create_geometry` must be defined by the user in `app.F90` (see, e.g., `tests/logarithmic_grid/app.F90`)
The same applies when non-uniform Cartesian grids are enabled with `GEOMETRY_CARTESIAN_NONUNIFORM`.

For `GEOMETRY_2D_CYLINDRICAL`, `NONUNIFORM_RADIAL_NODES` will also enable non-uniform vertical spacing. 

For `GEOMETRY_CUBED_SPHERE`, the following parameters must be defined at compile time:

| Option | Meaning |
| --- | --- |
|`cs_r1_make=1.0_rp` | Maximum radius of the grid. |
|`cs_gridexp_make=0.0_rp` | Regulates the sphericity of the grid. |
|`cs_alpha_make=1.0_rp` | Regulates the radial stretching of the grid. |

### 3. Physics modules
| Option | Meaning |
| --- | --- |
| `COROTATING_FRAME` | Solves the governing equations in the co-rotating frame defined by the angular frequency vector `lgrid%omega_rot(1:3)` specified by the user in `app.F90`. |
| `ONLY_CORIOLIS` | Excludes centrifugal acceleration source terms from the governing equations in the co-rotating reference frame. |
| `USE_CONSTANT_ACCELERATION` | Applies a constant-acceleration body force to the system. In `app.F90`, the grid components of the acceleration vector must be defined in `lgrid%acc(1:sdims_make)`. |
| `USE_MHD` | Enables ideal magnetohydrodynamics (solved with the CT-contact algorithm of [Gardiner+05](https://ui.adsabs.harvard.edu/abs/2005JCoPh.205..509G/abstract)). In `app.F90`, the face-centered magnetic field components must be filled, e.g., `lgrid%b_x1(i,j,k)` etc. |
| `Mach_ct_make=1e-6_rp` | Minimum local Mach number to enable the (upwind) contact version of constrained transport. The Mach number of the mass flux at each face is computed as $\rho v_n/(\bar\rho \bar c)$ with $\bar c^2=\Gamma_1 \bar p/\bar\rho$ (face-averaged states; $\Gamma_1$ from `USE_FASTEOS` if enabled, otherwise the adiabatic index). Note: before this was fixed the switch was normalised by $\bar\rho\,s_\mathrm{max}$ and therefore had units of length, so values tuned for older versions may need to be revised. |
| `ADVECT_YE_IABAR` | Advects `ye` and the inverse of `abar` as active scalars. In the code, the mean molecular weight is then computed from these two quantities assuming a fully ionized medium. If this option is chosen , `nas` must be at least `2` to accomodate the two additional variables in `lgrid%prim`. In `app.F90`, they can be accessed with the indixes `i_ye` and `i_iabar`. Other active scalars can be defined starting from the index `i_iabar+1`. |
|`ADVECT_SPECIES` | If declared, advects `nspecies` chemical species as active scalars. In the code, the mean molecular weight is then computed from the mass fractional abundances of the species assuming a fully ionized mixture. If this option is chosen , `nas_make` must be at least `nspecies_make` to accomodate the species in `lgrid%prim`. The species index goes from `i_as1` to `i_as1+nspecies`. In `app.F90`, before calling the `initialize_simulation` subroutine, `lgrid%A(:)` and `lgrid%Z(1:nspecies_make)` must be filled for each element (starting from index `1` to index `nspecies_make`) by providing the mass number and the charge number of the element, respectively. Make sure that the sum of the mass fractional abundances of the species is 1, otherwise the mean molecular weight of the gas will be wrong. Do not use this option in combination with `ADVECT_YE_IABAR`. |
| `USE_GRAVITY` | Enables space dependent gravity (Newtonian gravity only). The cell-centered components of gravity must be filled in `app.F90` in `lgrid%grav(:,i,j,k)`. |
| `CONST_GRAV_UNITY` | Sets `G=1` in the code (otherwise CGS constants from CODATA 2018/2022 are used, e.g. $G=6.67430\times10^{-8}$). |
| `EVOLVE_ETOT` | Evolves the total energy per unit volume, i.e., $e \rightarrow e +  \phi$. In `app.F90`, the cell-centered and face-centered gravitational potential must be filled as, e.g., `lgrid%phi_cc(i,j,k)`, `lgrid%phi_x1(i,j,k)`, etc.  |
| `USE_NUCLEAR_NETWORK` | Couples a time-dependent nuclear network to the system of conservation laws, in Godunov-split fashion by default (see Sect. 2.13). The network solver is time-implicit. The network has to be used in combination with the option `ADVECT_SPECIES`. The number of reactions (`nreacs_make`) must be defined in the Makefile. Exactly one integrator (`NUCLEAR_NETWORK_BE` or `NUCLEAR_NETWORK_TRBDF2`) and one coupling scheme (`NUCLEAR_NETWORK_GODUNOV` or `NUCLEAR_NETWORK_STRANG`) must be selected. Furthermore, the network solver needs the routines `extract_network_information`, `compute_jina_rates`, `compute_network_residuals` and, depending on the options, `compute_weak_rates`, `compute_weak_neuloss`, `use_partition_functions` and `screen_rates`, all of which must be defined in `app.F90` (see `tests/nuclear-network` for an example of the usage of the nuclear network solver). A python script (`./miscellaneous/create_network/create_network.py`) is provided to automatically generate the Fortran code based on the array of input isotopes, density and temperature conditions, and the timescale of interest. |
| `THERMAL_DIFFUSION_EXPLICIT` | Enables thermal diffusion solved explicitly in time-unsplit fashion (unstable if the time step is longer than the parabolic CFL criterion, see Sect. 2.10). The cell-centered opacity must be filled in `app.F90` as `lgrid%kappa(i,j,k)`. |
| `THERMAL_DIFFUSION_STS` | Enables radiative diffusion solved with the RKL2 super time stepper of [Meyer+14](https://ui.adsabs.harvard.edu/abs/2014JCoPh.257..594M/abstract) (see, Sect. 2.10). The cell-centered opacity must be filled in `app.F90` as `lgrid%kappa(i,j,k)`. |
| `USE_EDOT` | Enables time independent heating. The heating rate per unit volume (`lgrid%edot(i,j,k)`) must be provided in `app.F90` at every cell center. |
| `USERDEF_EDOT` | Allows the user to prescribe an analytical form of the energy source. The array `lgrid%edot(:,:,:)` must be filled over the whole local grid in `subroutine compute_userdef_edot(mgrid,lgrid,tau)`. Here,`tau` specifies the time at which the energy source is evaluated and can be used when the source has an explicit time dependence. This subroutine must be provided by the user in `app.F90`. |
| `VARIABLE_EDOT` | Makes `USE_EDOT` time-dependent by applying `lgrid%edot` only for `t >= t_start_edot_make`. |
| `t_start_edot_make=1.0_rp` | Time after which the heating source is activated. |
| `USE_NEULOSS` | Enables nonnuclear neutrino cooling, computed according to [Itoh+1996](https://ui.adsabs.harvard.edu/abs/1996ApJS..102..411I/abstract) (adapted from Frank Timmes' [cococubed](https://cococubed.com/code_pages/nuloss.shtml)). |
| `DNS_EXPLICIT` | Enables explicit viscosity and, when `USE_MHD` is enabled, resistivity. The corresponding terms in the governing equations are integrated fully explicitly without time splitting. The viscous coefficient array `lgrid%nus(:,:,:)` (and, for MHD, the resistive coefficient array `lgrid%eta(:,:,:)`) must be filled in `app.F90`. This option is supported only on Cartesian grids (and 2D cylindrical grids for pure hydrodynamics), both uniform and nonuniform. |
| `DNS_STS` | Enables explicit viscosity and, when `USE_MHD` is enabled, resistivity. The parabolic terms are coupled to the gas-dynamics/MHD equations using Strang splitting and integrated with the RKL2 super-time-stepping scheme. The viscous coefficient array `lgrid%nus(:,:,:)` (and, for MHD, the resistive coefficient array `lgrid%eta(:,:,:)`) must be filled in `app.F90`. This option is supported only on Cartesian grids, both uniform and nonuniform. | 
|`rgas_make=1.0_rp` | Allows the user to specify a custom value for the gas constant. |

### 4. Boundary conditions (see Table 1)

| Option | Meaning |
| --- | --- |
| `X1_PERIODIC` | Periodic boundary conditions on the x1 axis. |
| `X2_PERIODIC` | Periodic boundary conditions on the x2 axis. |
| `X3_PERIODIC` | Periodic boundary conditions on the x3 axis. |
| `X1L_REFLECTIVE` | Reflecting boundary conditions at the lower x1 boundary. |
| `X1U_REFLECTIVE` | Reflecting boundary conditions at the upper x1 boundary. |
| `X2L_REFLECTIVE` | Reflecting boundary conditions at the lower x2 boundary. |
| `X2U_REFLECTIVE` | Reflecting boundary conditions at the upper x2 boundary. |
| `X3L_REFLECTIVE` | Reflecting boundary conditions at the lower x3 boundary. |
| `X3U_REFLECTIVE` | Reflecting boundary conditions at the upper x3 boundary. |
| `X1L_OUTFLOW` | Outflow boundary conditions at the lower x1 boundary. All variables are copied into the ghost cells as a mirror image of the interior (ghost cell $-k$ takes the value of interior cell $k$), i.e. with zero normal gradient at the boundary face; this is not the zero-order extrapolation (copy of the last cell) used in some other codes. The same applies to the other `OUTFLOW` options. |
| `X1U_OUTFLOW` | Outflow boundary conditions at the upper x1 boundary. |
| `X2L_OUTFLOW` | Outflow boundary conditions at the lower x2 boundary. |
| `X2U_OUTFLOW` | Outflow boundary conditions at the upper x2 boundary. |
| `X3L_OUTFLOW` | Outflow boundary conditions at the lower x3 boundary. |
| `X3U_OUTFLOW` | Outflow boundary conditions at the upper x3 boundary. |
| `X1L_DIODE` | Diode boundary conditions at the lower x1 boundary. |
| `X1U_DIODE` | Diode boundary conditions at the upper x1 boundary. |
| `X2L_DIODE` | Diode boundary conditions at the lower x2 boundary. |
| `X2U_DIODE` | Diode boundary conditions at the upper x2 boundary. |
| `X3L_DIODE` | Diode boundary conditions at the lower x3 boundary. |
| `X3U_DIODE` | Diode boundary conditions at the upper x3 boundary. |
| `X1L_BFIELD_PMC` | For reflective MHD boundaries, applies pseudo-magnetic-conductor treatment at the lower x1 boundary. |
| `X1U_BFIELD_PMC` | For reflective MHD boundaries, applies pseudo-magnetic-conductor treatment at the upper x1 boundary. |
| `X2L_BFIELD_PMC` | For reflective MHD boundaries, applies pseudo-magnetic-conductor treatment at the lower x2 boundary. |
| `X2U_BFIELD_PMC` | For reflective MHD boundaries, applies pseudo-magnetic-conductor treatment at the upper x2 boundary. |
| `X3L_BFIELD_PMC` | For reflective MHD boundaries, applies pseudo-magnetic-conductor treatment at the lower x3 boundary. |
| `X3U_BFIELD_PMC` | For reflective MHD boundaries, applies pseudo-magnetic-conductor treatment at the upper x3 boundary. |
| `FIX_TEMPERATURE_AT_X1L` | Fixes the temperature (in this example) at the lower x1 boundary only for the thermal diffusion step. If `USE_WB` is enabled, the temperature at the boundaries is fixed using the equilibrium state, otherwise the temperature must be provided at each lower and upper domain boundary by filling the 3-element arrays (1 element per spatial dimension) `lgrid%Tl(:)` and `lgrid%Tu(:)`, respectively. The ghost-cell temperature is extrapolated linearly through the wall value; if this would give less than 10% of the wall temperature (very steep gradients), a geometric extrapolation $T_w^2/T_\mathrm{in}$ is used instead so that the ghost temperature stays positive. Requires a thermal-diffusion method (`DNS_EXPLICIT` or `DNS_STS`). |
| `FIX_TEMPERATURE_AT_X1U` | Same as `FIX_TEMPERATURE_AT_X1L`, but for the upper x1 boundary. |
| `FIX_TEMPERATURE_AT_X2L` | Same as `FIX_TEMPERATURE_AT_X1L`, but for the lower x2 boundary. |
| `FIX_TEMPERATURE_AT_X2U` | Same as `FIX_TEMPERATURE_AT_X1L`, but for the upper x2 boundary. |
| `FIX_TEMPERATURE_AT_X3L` | Same as `FIX_TEMPERATURE_AT_X1L`, but for the lower x3 boundary. |
| `FIX_TEMPERATURE_AT_X3U` | Same as `FIX_TEMPERATURE_AT_X1L`, but for the upper x3 boundary. |
|`USE_INTERNAL_BOUNDARIES` | Imposes reflecting boundary conditions at solid interfaces embedded in the numerical domain. This option only works for Cartesian grids (2D cylindrical grids compile but are untested) and requires `lgrid%is_solid(i,j,k)` to be filled at every cell center in `app.F90`, including the ghost cells (`is_solid=1` for solid cells, `is_solid=0` otherwise). Before each directional sweep, the two layers of solid cells next to the fluid are filled with mirror images of the fluid cells (normal velocity and normal magnetic field reversed); where a solid region is thinner than four cells along a direction, the cell is filled from the fluid side that comes last in index order. The filled cells are then exchanged between MPI ranks, so results do not depend on the domain decomposition. |
| `HSE_BCS` | Extrapolates the value of the pressure from the last layer of cells in the computational domain to ghost-cell locations assuming hydrostatic equilibrium. Gas density, temperature, and the gammae/c coefficients (when used) are extrapolated to the ghost cells with 2nd-order accuracy. This option works only in combination with `USE_INTERNAL_BOUNDARIES` and `USE_GRAVITY`. The pressure offset uses the actual distance between cell centres, so it also works on `GEOMETRY_CARTESIAN_NONUNIFORM` grids. |

With reflecting boundary conditions, the option, e.g., `X1L_BFIELD_PMC` imposes zero gradient for the normal component and zero for the transverse component of the field.

### 6. Equation of state (see Sect. 2.2)

- `OPTION A`:

By default, Phlegethon uses the EoS of a classical ideal gas with fixed mean molecular weight and adiabatic index, which need to be specified in `app.F90`.

The option `USE_PRAD`, adds thermal radiation to the mixture. In `app.F90`, `lgrid%temp(i,j,k)` must be filled at every cell center to provide an initial estimate of the temperature for the `rhoP->T` and `rhoe->T` transformations appearing in the source code which are based on a Newton--Raphson root finding algorithm.

If `ADVECT_SPECIES` is enabled, the mean molecular weight is computed from the mass fractions of the species assuming full ionization.

- `OPTION B`:

Alternatively, one can use the `Helmholtz` EoS (see [Timmes+2000](https://ui.adsabs.harvard.edu/abs/2000ApJS..126..501T/abstract)):

| Option | Meaning |
| --- | --- |
| `HELMHOLTZ_EOS` | Uses biquintic interpolation of the free energy to compute the electron-positron EoS contribution (tabulated). In this EoS, electrons/positrons are modeled as a non interacting mixture in an arbitrarily degenerate and relativistic Fermi gas. Additional, ions are assumed to behave like as a classical ideal gas and radiation is in thermal equilibrium. As in the mode `USE_PRAD`, `lgrid%temp(i,j,k)` must be filled in `app.F90`. The EoS also needs the `ADVECT_YE_IABAR` option or the `ADVECT_SPECIES` option. |
| `path_to_helm_table=\"$(DATA)/helm_table_timmes_x1.dat\"` | This variable contains the path to the Helmholtz table and needs to be defined every time `HELMHOLTZ_EOS` is used. Note: in `$(DATA)` you find the nominal-resolution table (`helm_table_timmes_x1.dat`, `helm_nTxhelm_nrho=101x271`) and a double-resolution table (`helm_table_timmes_x2.dat`, `helm_nTxhelm_nrho=201x541`) downloaded from Frank Timmes' [cococubed](https://cococubed.com/code_pages/eos.shtml). |
| `helm_nT_make=101` | Number of nodes in the temperature axis in the Helmholtz table. |
| `helm_nrho_make=271` | Number of nodes in the density axis in the Helmholtz table. |
| `helm_ltlo_make=3.0_rp` | Minimum of $\mathrm{log}_{10}(T)$ in the Helmholtz table. |
| `helm_lthi_make=13.0_rp` | Maximum of $\mathrm{log}_{10}(T)$ in the Helmholtz table. |
| `helm_ldlo_make=-12.0_rp` | Minimum of $\mathrm{log}_{10}(\rho Y_e)$ in the Helmholtz table. |
| `helm_ldhi_make=15.0_rp` | Maximum of $\mathrm{log}_{10}(\rho Y_e)$ in the Helmholtz table. |
| `USE_COULOMB_CORRECTIONS` | Switches on coulomb corrections in the Helmholtz EoS according to [Yakovlev+89](https://ui.adsabs.harvard.edu/abs/1990SvAL...16...86Y/abstract)'s prescription. |

- `OPTION C`:

Alternatively, one can use the `PIG` Eos of Vetter et al. 2026, in prep.

| Option | Meaning |
| --- | --- |
| `PIG_EOS` | Computes a partially-ionized-gas EoS using biquintic interpolation of the free energy (PIG, tabulated) + thermal radiation for a fixed-composition medium. All ionization states of a bunch of elements and the electron number density are computed using Maxwell--Boltzmann statistics, and radiation is in thermal equilibrium with the gas. As in the mode `USE_PRAD`, `lgrid%temp(i,j,k)` must be filled in `app.F90`. |
| `path_to_pig_table=\"$(DATA)/pig_table.dat\"` | This variable contains the path to the PIG EoS table and needs to be defined every time `PIG_EOS` is used. |
|`pig_nT_make=401` | Number of nodes in the temperature axis in the PIG table. |
|`pig_nrho_make=401` | Number of nodes in the density axis in the PIG table. |
|`pig_ltlo_make=1.0_rp` | Minimum of $\mathrm{log}_{10}(T)$ in the PIG table. |
|`pig_lthi_make=8.0_rp` | Maximum of $\mathrm{log}_{10}(T)$ in the PIG table. |
|`pig_ldlo_make=-20.0_rp` | Minimum of $\mathrm{log}_{10}(\rho)$ in the PIG table. |
|`pig_ldhi_make=0.0_rp` | Maximum of $\mathrm{log}_{10}(\rho)$ in the PIG table. |

- `OPTION D`:

Alternatively, one can use the `PIG_XVAR` Eos of Vetter et al. 2026, in prep.

| Option | Meaning |
| --- | --- |
| `PIG_XVAR_EOS` | Computes a partially-ionized-gas EoS using biquintic interpolation of the free energy (PIG, tabulated) + thermal radiation. The method supports varying hydrogen and helium mass fractions at fixed metallicity. It linearly interpolates between tables in hydrogen mass fraction to construct an intermediate table, which is then interpolated in density and temperature. All ionization states of a bunch of elements and the electron number density are computed using Maxwell--Boltzmann statistics, and radiation is in thermal equilibrium with the gas. As in the mode `USE_PRAD`, `lgrid%temp(i,j,k)` must be filled in `app.F90`. |
| `path_to_pig_table=\"$(DATA)/pig_table.dat\"` | This variable contains the path to the PIG EoS table and needs to be defined every time `PIG_XVAR_EOS` is used. |
|`pig_nT_make=401` | Number of nodes in the temperature axis in the PIG table. |
|`pig_nrho_make=401` | Number of nodes in the density axis in the PIG table. |
|`pig_nX_make=11` | Number of nodes in the hydrogren mass fraction axis in the PIG table. |
|`pig_ltlo_make=1.0_rp` | Minimum of $\mathrm{log}_{10}(T)$ in the PIG table. |
|`pig_lthi_make=8.0_rp` | Maximum of $\mathrm{log}_{10}(T)$ in the PIG table. |
|`pig_ldlo_make=-20.0_rp` | Minimum of $\mathrm{log}_{10}(\rho)$ in the PIG table. |
|`pig_ldhi_make=0.0_rp` | Maximum of $\mathrm{log}_{10}(\rho)$ in the PIG table. |
|`pig_Xlo_make=0.0_rp` | Minimum of the hydrogen mass fraction in the PIG table. |
|`pig_Xhi_make=0.723_rp` | Maximum of the hydrogen mass fraction in the PIG table. |

With `PIG_XVAR_EOS`, the hydrogen mass fraction abundance must be provided at cell centers in `lgrid%prim(i_as1,:,:,:)` in `app.F90`.

With `USE_PRAD`, `HELMHOLTZ_EOS`, `PIG_EOS`, or `PIG_XVAR_EOS`, the option `USE_FASTEOS` reconstructs a pair of states for sound speed and internal energy at every grid cell interface to avoid calling the Helmholtz EoS within the Riemann solver subroutine (see Sect. 2.6). If this option is used in combination with `USE_WB`, the equilibrium state for the thermodynamic variable `gammae` must be provided at cell centers and cell faces (i.e., `lgrid%eq_gammae_cc(i,j,k)`, `lgrid%eq_gammae_x1(i,j,k)`, etc., see `./tests/hotbubble-helmholtz`).

### 7. Time Integration (see Sect. 2.9)

| Option | Meaning |
| --- | --- |
| `VARIABLE_TIMESTEP` | CFL-based adaptive timestep (Eq. 64). If not used, the code will estimate the time step from `t=0` and hold it fixed throughout the simulation. |

Choose one of the following time-marching schemes for solving the hyperbolic equations:

| Option | Meaning |
| --- | --- |
| `RK2_STEPPER` | Second-order RK time stepper of [Shu+88](https://ui.adsabs.harvard.edu/abs/1988JCoPh..77..439S/abstract). |
| `RK3_STEPPER` | Third-order RK time stepper of [Shu+88](https://ui.adsabs.harvard.edu/abs/1988JCoPh..77..439S/abstract). |
| `RK4_STEPPER` | 14-stage 4th-order RK time stepper of [Niegemann+12](https://ui.adsabs.harvard.edu/abs/2012JCoPh.231..364N/abstract). |

| Option | Meaning |
| --- | --- |
| `cfl_make=0.8_rp` | CFL factor |

The option `SKIP_HYDRO` will skip the hyperbolic update during the simulation.

### 8. Godunov algorithm

Choose one of the following spatial reconstruction methods (see Sect. 2.5)

| Option | Meaning |
| --- | --- |
| `LIM2ND_REC`| Second-order linear reconstruction with [van Leer](https://ui.adsabs.harvard.edu/abs/1997JCoPh.135..229V/abstract) slope limiting. |
| `PPH_REC`| Unlimited parabolic reconstruction for all variables except active scalars, for which limited parabolic reconstruction is used, based on [Leidi+24](https://ui.adsabs.harvard.edu/abs/2024A%26A...686A..34L/abstract). |
| `LIM5TH_REC`| Limited fifth-order reconstruction, based on [Leidi+24](https://ui.adsabs.harvard.edu/abs/2024A%26A...686A..34L/abstract). |

The option `USE_SHOCK_FLATTENING` will enable the shock-flattening procedure described in Sect. 2.7 (i.e., switch to a two-wave HLL Riemann solver and minmod slope-limited reconstruction in the presence of a shock). For this option to be used, the shock-flattening parameter needs to be defined by the user, e.g., `eps_sf_make=0.1`) as well as at least 3 ghost cells. (e.g. `ngc_make=3`). This is such that the shock flattener will be activated if the relative jump in pressure at a certain cell location is larger than `eps_sf_make`.

The option `USE_USERDEF_SHOCK_FLATTENING` calls the user routine `userdef_shock_flattening(mgrid,lgrid)` defined in `app.F90`, letting the application decide which cells are marked through `is_flattened`. Cells with `is_flattened = 1` apply the shock-flattening procedure during the whole simulation. It can be used on its own, or together with `USE_SHOCK_FLATTENING` if you also want shock detection in other parts of the domain. The user should use at least 3 ghost cells with this option to be safe (e.g. `ngc_make=3`). This option only applies to cells selected by the application routine. See the `kh_userdef_flattening` test for an example of how the routine should be constructed.

Riemann solvers (see Sect. 2.6). For hydrodynamic simulations, choose one of the following options:

| Option | Meaning |
| --- | --- |
| `HLLC_FLUX`| Three-wave HLLC solver of [Toro+94](https://ui.adsabs.harvard.edu/abs/1994ShWav...4...25T/abstract). |
| `LHLLC_FLUX`| Three-wave low-Mach HLLC solver of [Minoshima+21](https://ui.adsabs.harvard.edu/abs/2021JCoPh.44610639M/abstract). |

For MHD simulations, choose one of the following

| Option | Meaning |
| --- | --- |
| `HLLD_FLUX`| Five-wave HLLD solver of [Miyoshi+05](https://ui.adsabs.harvard.edu/abs/2005JCoPh.208..315M/abstract). |
| `LHLLD_FLUX`| Five-wave low-Mach HLLD solver of [Minoshima+21](https://ui.adsabs.harvard.edu/abs/2021JCoPh.44610639M/abstract). |

For `LHLL-type` solvers, a cut-off Mach number must be specified to avoid introducing too-little dissipation in quasi-static flows, e.g., `Mach_cutoff_make=1e-4_rp`.

For `LHLL-type` solvers, if both low-Mach and supersonic flows need to be captured on the same grid, the option `FLUX_IS_ALL_MACH` will switch to a `HLL-type` solver when `Mach>0.6`.

### 9. Gravity options

| Option | Meaning |
| --- | --- |
| `USE_WB` | uses the Deviation method of [Berberich+19](https://ui.adsabs.harvard.edu/abs/2019arXiv190305154B/abstract). In `app.F90`, the cell-centered and face-centered components of $\rho$ and $P$ must be filled as, e.g., `lgrid%eq_prim_cc(i_rho:i_p:i_T,i,j,k)` and `lgrid%eq_prim_x1(i_rho:i_p:i_T,,i,j,k)` etc. |
| `USE_GRAVITY_SOLVER` | Enables time-dependent gravity by solving Poisson's equation (see Sect. 2.12), in Godunov-splitting fashion unless `GRAVITY_SOLVER_RK` is enabled. Boundary conditions are imposed on the gravitational potential by computing the monopole expansion of the mass distribution on the grid. This option only works for uniform or nonuniform Cartesian grids and can be used in combination with internal boundaries. The source of Poisson's equation is $4\pi G(\rho-\rho_\mathrm{bg})$, where the background density `lgrid%gs_rho_bg` is initialised to `0` by `initialize_simulation` and may be set in `app.F90` afterwards. |
| `GMG_PRECONDITIONER` | Uses geometric multigrid as preconditioning for the gravity solver. This option is not supported if internal boundaries are used and only works for 3D grids. When this option is enabled, the user must provide the subroutine `fill_gmg_grids` in app.F90 (see e.g., tests/gravity-solver). |
| `gmg_max_level_make=7` | Maximum number of grids used by the GMG preconditioner.|
| `gmg_niter_coarse_make=5` | Number of weighted Jacobi iterations on the coarsest grid. |
| `gmg_niter_presmooth_make=5` | Number of weighted Jacobi iterations during the pre-smoothing step. |
| `gmg_niter_postsmooth_make=5` | Number of weighted Jacobi iterations during the post-smoothing step. |
| `gmg_omega_make=0.85_rp` | Damping coefficient in weighted Jacobi. |
| `GRAVITY_SOLVER_RK` | Solves Poisson's equation for the gravitational potential in every substage of the Runge--Kutta time stepper. |
| `GS_QUADRUPOLE_BCS` | Adds the quadrupole expansion term of the mass distribution to compute boundary conditions for the gravitational potential. |
| `GS_OCTUPOLE_BCS` | Adds the octupole expansion term of the mass distribution to compute boundary conditions for the gravitational potential (must be used in combination with `GS_QUADRUPOLE_BCS`). |
| `gs_tol_make=1e-4_rp` | Minimum tolerance for the iterative gravity solver, measured in L2 mean error norm (see Eq. 104). |
| `USE_MONOPOLE_GRAVITY` | Employs a monopole gravity solver. This option needs the radius array `lgrid%r`, i.e. internal boundaries or a polar/spherical/cubed-sphere grid (both 2D and 3D). |

### 10a. Thermal diffusion options

| Option | Meaning |
| --- | --- |
| `STS_EVOLVE_TEMP` | Solves the temperature equation rather than the internal energy equation during the radiative diffusion step (see Sect. 2.10). To increase performance, the heat capacity $c_v$ is held fixed during the time step, so that the EoS does not have to be evaluated in every substep of the super time stepper. |
| `EVALUATE_PARABOLIC_TIMESTEP` | Adaptively changes the number of substeps in the super time stepper when `THERMAL_DIFFUSION_STS` is used. |
| `BALANCE_THERMAL_DIFFUSION` | Balances the thermal diffusion operator using the equilibrium states from the well-balancing method (needs `USE_WB`). |
| `USE_TIMMES_KAPPA` | Enables the computation of radiative+conductive opacities as a function of density, composition and temperature according to [Timmes+2000](https://ui.adsabs.harvard.edu/abs/2000ApJ...528..913T/abstract) (implementation based on [cococubed](https://cococubed.com/code_pages/kap.shtml)). Requires `HELMHOLTZ_EOS` and `ADVECT_SPECIES` and double precision. Densities outside the Helmholtz table are clamped to the table range. |
| `USERDEF_KAPPA` | Allows the user to prescribe an analytical form of the opacity. The array `lgrid%kappa(:,:,:)` must be filled over the whole local grid (including halo cells) in `subroutine compute_userdef_kappa(mgrid,lgrid,tau)`. Here, `tau` specifies the time at which the opacity is evaluated and can be used when the opacity has an explicit time dependence. This subroutine must be provided by the user in `app.F90`. |
| `CONSTANT_THERMAL_CONDUCTIVITY` | Keeps the thermal conductivity at each cell center, stored in `lgrid%kappa(i,j,k)`, constant in time. |

#### 10b. DNS options

| Option | Meaning |
| --- | --- |
| `EVALUATE_DNS_TIMESTEP` | Adaptively changes the number of substeps in the super time stepper when `DNS_STS` is used. |
| `CONSTANT_DYNAMIC_VISCOSITY` | Keeps the dynamic viscosity at each cell center, stored in `lgrid%nus(i,j,k)`, constant in time. |

### 11. Nuclear network options

| Option | Meaning |
| --- | --- |
| `PARTITION_FUNCTIONS_FOR_REVERSE_RATES` | Corrects the reverse rates from reaclib by including the temperature-dependent part of the partition functions of the products and reactants following [Rauscher+2000](https://ui.adsabs.harvard.edu/abs/2000ADNDT..75....1R/abstract). |
| `USE_LMP_WEAK_RATES` | Uses the Oda-Langarke-Martinez-Pinedo tabulated weak rates for the nuclear reaction network. |
| `NUCLEAR_NETWORK_GODUNOV` | Uses Godunov splitting (1st-order) to couple hydrodynamics to the nuclear network. |
| `NUCLEAR_NETWORK_STRANG` | Uses Strang splitting (2nd-order) to couple hydrodynamics to the nuclear network. |
| `NUCLEAR_NETWORK_BE` | Uses the backward Euler method (1st-order) to solve the nuclear network. |
| `NUCLEAR_NETWORK_TRBDF2` | Uses the esdirk23 method (3 stages, 2nd-order) to solve the nuclear network. |
| `NUCLEAR_NETWORK_LU` | Solves the linear systems of the Newton iterations of the nuclear network with a direct LU factorization with partial pivoting (default). |
| `NUCLEAR_NETWORK_BICGSTAB` | Solves the linear systems of the Newton iterations of the nuclear network with an unpreconditioned BiCGSTAB method, with tolerance `nn_ltol` and at most `nn_max_lin_iter` iterations. |
| `nn_nltol_make=1e-13_rp` | Tolerance of the nonlinear solver used in the nuclear network calculation. |
| `nn_ltol_make=1e-13_rp` | Tolerance of the iterative linear solver (bicgstab) used in the nuclear network calculation. |
| `nn_Tmin_make=1e6_rp` | Minimum temperature to activate the network. Note that the network clamps $T_9$ to 10. |
| `nn_max_iter_make=100` | Maximum number of Newton iterations of the network solver per cell and stage (a warning is printed if it is reached). |
| `nn_max_lin_iter_make=1000` | Maximum number of BiCGSTAB iterations of the network's linear solver (a warning is printed if it is reached). |
| `USE_ELECTRON_SCREENING` | Uses electron screening corrections for reaction rates (2-body reactions only for now), based on [Wallace+1982](https://ui.adsabs.harvard.edu/abs/1982ApJ...258..696W/abstract). |
| `BOOST_NUCLEAR_REACTIONS` | Activates boosting of nuclear reactions rates (note: both the rate of change of the abundances and the nuclear energy generation will be boosted). |
| `boost_reacs_make=100.0_rp` | Boost factor for the nuclear reactions rates. |
| `BOOST_NEULOSS` | Activates boosting of non-nuclear neutrino losses. |
| `boost_neuloss_make=10.0_rp` | Boost factor for non-nuclear neutrino losses. |
| `SAVE_SPECIES_FLUXES` | Saves rate of change of each species due to each reaction (only for `SAVE_RPROFS`). |

### 12. Velocity damping

| Option | Meaning |
| --- | --- |
| `USE_VDAMPING` | Enables velocity damping. All momentum components are damped thanks to a rhs source term of the form $-\nu f(r_\mathrm{min},r_\mathrm{max}) \rho \mathbf{u}$, where $\nu$ (`nu_damp`) is the maximum damping frequency, $r_\mathrm{min}$ (`rmin_damp_make`) is the radius at which damping starts, $r_\mathrm{max}$ (`rmax_damp_make`) is the radius beyond which the damping is set to the maximum, $f(r_\mathrm{min},r_\mathrm{max})$ is a smooth function of the form $0.5(1-\mathrm{cos}(\pi(r-r_\mathrm{min})/(r_\mathrm{max}-r_\mathrm{min})))$. For all grids, the cell-centered radius is taked from `lgrid%r(i,j,k)`, except for Cartesian grids that do not use internal boundarues, for which the radius is assumed to be the vertical spatial coordinate `y`. |
| `nu_damp_make=0.01_rp` | Maximum damping frequency in $\mathrm{s}^-1$ |
| `rmin_damp_make=1.0e10_rp` | Radius at which damping starts. |
| `rmax_damp_make=1.5e10_rp` | Radius beyond which the damping is set to its maximum value. |
| `USE_VARIABLE_VDAMPING` | Enables a time-dependent velocity damping. Only works with `USE_VDAMPING`. Until `tmax_damp_make` the maximum damping `nu_damp_make` frequency is used. For the time between `tmax_damp_make` and `tend_damp_make`, the maximum damping frequency is modulated by a function of the form $\cos(\pi(t-t_\mathrm{max})/(2(t_\mathrm{end}-t_\mathrm{max})))$, which decreases smoothly from 1 to 0. After `tend_damp_make`, the maximum damping frequency `nu_damp_make` is set to `0`. |
| `tmax_damp_make=1000.0_rp` | Time in $\mathrm{s}$ of simulation time for which to apply the full maximum damping frequency. |
| `tend_damp_make=1500.0_rp` | Time in $\mathrm{s}$ of simulation time when velocity damping is set to `0`. |

### 13. Simulation stopping criteria

| Option | Meaning |
| --- | --- |
|`tmax_make=30.0_rp` | The maximum simulation time. |
|`stepmax_make=100000` | The maximum number of integration steps. |
|`wctmax_make=85000.0_rp` | Maximum wall clock time of the job (in seconds). |
|`CHECK_MAX_TEMP` | If enabled, the simulation will be interrupted if the maximum temperature on the grid exceeds the value provided in the `stop_at_temp_max_make` flag |
| `stop_at_temp_max_make=1.0e10_rp` | Maximum temperature beyond which the simulation will be interrupted. |

### 14. Output options

| Option | Meaning |
| --- | --- |
|`OUTPUT_NSTEPS` | Enables output dumping every `nsteps_dump` integration steps. Grid snapshots are saved in the `grids` directory, which is automatically created at compile time. |
|`nsteps_dump_make=10` | Dumping frequency (only if `OUTPUT_NSTEPS` is declared). |
| `OUTPUT_DT` | Enables output dumping every (approximately) `dt_dump` of simulation time (in seconds). Grid snapshots are saved in the `grids` directory, which is automatically created at compile time. |
| `dt_dump_make=1.5_rp` | Dumping frequency (only if `OUTPUT_DT` is declared). |
| `info_terminal_rate_make=100000` | Frequency at which the simulation time, cycle, and time step are written to terminal. Further information on the gravity solver or the thermal diffusion step (if used) is also shown. |
| `dt_restart_make=100.0_rp` | Dumps a restart file every `dt_restart_make` of wall clock time (in seconds). |
| `RESTART_LAST` | Restarts the simulation from the restart file indicated in the last line of `restart_info.txt` (by default, the last restart). The restart files are saved in the `restarts` directory, which is automatically created at compile time. |
| `SAVE_RPROFS` | Dumps horizontal Reynolds averages as functions of radius to a separate hdf5 output channel (for all grids except `GEOMETRY_2D_CYLINDRICAL`). |
| `rprofs_dt_dump_make=1.0_rp` | Output cadence of the horizontal averages in units of simulation time. The cadence is converted once into a number of steps using the time step at step 0 (at least 1 step), so with `VARIABLE_TIMESTEP` the actual interval in simulation time follows the time step. The same holds for `planes_dt_dump_make`, `rays_dt_dump_make` and `spj_dt_dump_make`. |
| `SAVE_PLANES` | Dumps 2D slices (planes) to a separate hdf5 output channel (only if `sdims_make=3`). In `app.F90`, the indices of the slices must be provided as `lgrid%planes_x1_index(<plane index>) = <x1 index>` and analogously for slices in the other directions. Planes are saved in the `planes` directory, which is automatically created at compile time. |
| `nplanes_x1_make=2` | Number of `(x2,x3)` planes to be saved to output. |
| `nplanes_x2_make=4` | Number of `(x1,x3)` planes to be saved to output. |
| `nplanes_x3_make=1` | Number of `(x1,x2)` planes to be saved to output. With `SAVE_PLANES`, at least one of `nplanes_x1_make`, `nplanes_x2_make`, `nplanes_x3_make` must be given (planes in a direction are only written if its `nplanes_x*_make` is defined). |
| `planes_dt_dump_make=1.0_rp` | Output cadence of the planes in units of simulation time. |
| `SAVE_SPHERICAL_PROJECTIONS` | Dumps spherical projections onto given radii (only if `sdims_make=3` and if `USE_INTERNAL_BOUNDARIES` is declared). Spherical projections are saved in the `spj` directory, which is automatically created at compile time. |
| `nspj_make=5` | number of spherical projections |
| `spj_dt_dump_make=1.5_rp` | Output cadence of the spherical projections in units of simulation time. In `app.F90`, the radii of the projections must be provided as `lgrid%spj_r(<projection index>) = <radius of projection>`. |
| `USE_POINT_PROBES` | This option allows the value of state variables in certain cells to be saved to file at very timestep. The number of probes (`nprobes_make`) alongside their coordinates must be provided by the user. The coordinates are the indexes of the probe on the computational grid and must be specified in `app.F90` as `lgrid%pp_index(<probe index>,1)=<index along the x1 axis>` etc. The point probes are saved in the `pps` directory, which is automatically created at compile time. |
| `nprobes_make=2` | The number of point probes used in the run. |
|`compression_factor_make=4` | If >1, the code performs rebinning to save a grid snapshot to the output at reduced resolution according to the provided compression factor (CF), without modifying the restart files (only for `sdims_make=3`). The reduced output is computed via volume-weighted averaging of neighboring blocks of CFxCFxCF cells. |
| `USERDEF_OUTPUT` | Allows the user to store the value of `nudvars_make` scalar quantities at every time step, along the lines of the `USE_POINT_PROBES` option. These scalar quantities must be computed by the user in the provided `extract_userdef_quantities` subroutine in `app.F90`, and stored into `lgrid%ud_state` (see `tests/kh` for an example). The output is available in the repository `/udos`. |
| `nudvars_make=6` | Number of scalar quantities to be recorded at every time step. |
| `SAVE_RAYS` | Available only for polar and spherical grids. Stores radial rays of the primitive variables, temperature, magnetic field, and Cartesian coordinates in the `/rays` output directory. The rays are generated by subsampling the grid using the radial and angular compression factors described below. Additionally, this option stores a second set of subsampled variables (which includes the original variables except for the spatial coordinates) which is obtained by performing a convolution with the triangular kernel `[0.25,0.5,0.25],sdims]` at the original grid resolution.  |
| `rays_dt_dump_make=1.3_rp` | Time interval between successive ray outputs. Expressed in code time units. |
| `rays_nx1_comp_make=8` | Radial compression factor. In this example, every 8th cell in the radial `x1` direction is included in the ray output. |
| `rays_nx2_comp_make=2` | Angular compression factor in the `x2` direction (azimuthal for polar grids, and meridional for spherical grids). In this example, every 2nd angular cell is included in the ray output. | 
| `rays_nx3_comp_make=4` | Angular compression factor in the `x3` direction (necessarily azimuthal and only for 3D spherical grids). In this example, every 4th angular cell is included in the ray output. | 

### 13. Specs

| Option| Meaning |
| --- | --- |
| `USE_SINGLE_PRECISION` / `USE_DOUBLE_PRECISION` | Floating-point precision mode. Single precision cannot be combined with `HELMHOLTZ_EOS` or `USE_TIMMES_KAPPA`. |
| `LITTLE_ENDIAN`  / `BIG_ENDIAN`| Endianness setting for binary I/O paths. |
| `ENFORCE_BARRIERS` | Enforces mpi-barrier calls before communication calls. |
| `EMF_MPI_AWARE` | Averages the emf on cell edges shared between neighboring MPI subdomains, so that all processes use an identical value. This keeps the constrained transport update consistent across domain boundaries, at the cost of extra communication each step. | 

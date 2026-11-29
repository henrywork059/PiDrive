# PiSD V17 M06 — physical measurement and acceptance protocol (draft)

Status: PROPOSED / NOT AUTHORIZED TO EXECUTE. Experimental software only. No measured data, physical accuracy acceptance or production cutover. Owner must approve the protocol, operating envelope, measurement tolerances and stop conditions before any field acquisition. Follow docs/stabilization_acceptance.md P0 and existing PiSD authority, rearm and emergency stop procedures. Do not use the overlay as a collision avoidance or navigation safety system.

## 1. Preregister measurement contract
Record vehicle identity, exact Git/runtime tree, camera module/lens, sensor mode, resolution, actual crop/ROI, flip/rotation, focus, illumination, ground surface, wheel/tyre state, battery/load, motor configuration, software settings, calibration version and timestamps. Record measurement equipment identity, resolution, traceability and uncertainty. Freeze an approved operating envelope; do not extrapolate beyond it. Owner approves sample counts, repetitions, independent test split, acceptable errors and resource budget **before** examining held-out results. Leave thresholds unset until approved; do not use illustrative prototype defaults as evidence.

## 2. Static camera calibration (motor disabled)
Secure stationary vehicle, disconnect or inhibit motor output. Establish flat reference plane, rear axle midpoint origin, +x right, +z forward, height measured from ground to optical centre. Measure camera forward offset, height, pitch, roll/yaw and track/vehicle width with uncertainty. Calibrate intrinsics and distortion using a dimensionally verified target at diverse positions and orientations; retain raw frames, target coordinates, fitted fx/fy/cx/cy, distortion coefficients, residuals, pose transforms, resolution and crop. Verify on separate static ground targets distributed across image and distance; do not fit to those held-out targets. Current V1 supports only centred square-pixel pinhole approximation, effective horizontal FOV, no flip/crop, negligible roll/yaw and distortion; if unsupported conditions are material, mark unsupported and keep legacy. Do not silently pass measured intrinsics through an incompatible model.

## 3. Wheel-speed calibration (separate approval)
Begin with wheels raised/disconnected and established emergency disconnect and independent supervisor. Verify physical STOP, channel direction and command sign before supervised ground tests. Record synchronized logical and electrical commands, measured left/right wheel velocities, chassis pose, timestamps, battery and load; record uncertainty and any slip. Use independently measured wheel speed/pose reference (e.g. encoders and calibrated overhead tracking) rather than PWM as velocity. Exercise approved low-speed operating envelope, straight/left/right, both modes, reverse, stationary/pivot and asymmetric tuning only when individually safe and authorized. Fit command-to-wheel-velocity relationship on development data only; inspect residuals, dead zone, asymmetry and direction. Current linear estimate and turn correction remain illustrative until measured calibration is implemented and qualified.

## 4. Held-out comparison
Freeze calibration, geometry code, legacy parameters, comparison definitions and acceptance thresholds before evaluation. Split by independent sessions/trajectories, not adjacent frames. Use paired identical frame/command/time/pose input to both engines; don't actuate based on either overlay. Independently track actual trajectories on a clear controlled test area with supervisor and emergency disconnect; synchronize frame exposure, command receipt, measured wheel speeds and pose. Use predeclared ground distances and prediction times; compare projected ground control points, centreline and corridor boundaries where meaningful. Explicitly report non-visible, near-plane, clipped, reverse/pivot, tight/unsupported and failed samples, not as zero error or omitted successes. Corridor is constant geometric width, not a validated swept footprint. The first-90-degree display restriction is provisional; evaluate its usefulness and exclusions separately, do not treat as physical safety bound.

## 5. Report and acceptance
Report sample/independent-session counts, paired pixel and ground errors (signed lateral/longitudinal, absolute, median, RMSE, upper percentiles and maximum), uncertainty, coverage and excluded/failure reasons by distance, mode, lighting, speed, camera configuration. Preserve raw measurements, calibration and held-out manifests, hashes, timestamps, original predictions, exact revisions and repeatable analysis. Measure matched browser/backend latency, CPU/memory, frame rate and polling/stream counts versus legacy on same hardware/configuration; report variability and negative results. Owner must review criteria before evaluation and approve physical results and any cutover separately. If evidence is missing, unsupported, failed or uncertain: no promotion; retain default legacy, experimental preview and all existing safety protections.

### Approval fields (all unset)
| Decision | Status |
|---|---|
| Hardware/session authorization and supervisor | NOT APPROVED |
| Measurement equipment and uncertainty | TBD |
| Operating envelope and stop rules | TBD |
| Development/held-out split and counts | TBD |
| Pixel and ground error tolerances | TBD |
| Coverage and unsupported-case policy | TBD |
| Latency/resource acceptance | TBD |
| Physical accuracy acceptance / production cutover | NOT APPROVED |

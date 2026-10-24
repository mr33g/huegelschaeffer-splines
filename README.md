# Hügelschäffer Splines for Autodesk Fusion

Fusion add-in for creating editable frame sections from top, bottom, and
middle sketch rails. Each regular section uses four cubic control-point
splines, with G2 continuity at maximum width and a mirrored opposite side.

## Load the add-in

1. In Fusion, open **Utilities → Add-Ins → Scripts and Add-Ins**.
2. On the **Add-Ins** tab, use **+** to select this project folder (the folder
   containing `HuegelschaefferSplines.py` and `HuegelschaefferSplines.manifest`).
3. Select **HuegelschaefferSplines**, click **Run**, and enable **Run on Startup**
   if desired.
4. In a Fusion design, open **Solid → Insert** or **Surface → Insert** and
   choose **Hügelschäffer Splines**. You can pin the command to the toolbar.

Starting the add-in registers the command without opening its dialog.
Stopping it removes its toolbar controls and command definition. Closing or
completing a command leaves the add-in available for the next invocation.
No third-party Python dependencies are needed.

## Use

1. Select sketch curves for **Top line**, **Max width**, and **Bottom line**, plus a reference plane in
   the same compact dialog. Straight lines and splines are both supported. Focus advances to the next empty selector. The
   root and active component origins are made visible when supported.
2. The section-plane table appears beneath the selectors once these inputs
   are complete. It shows a plane label and signed distance in document units.
3. The first plane row is added automatically at zero distance, with the distance
   arrow and geometry picking already active. Click **+** to add further rows. Drag the arrow, edit the distance in the table row, or click
   geometry to use its normal distance from the reference plane.
   Further clicks update that same row; the last click wins. Click **+** again
   to add another plane. New rows start at zero, or the next unused centimetre
   offset when zero is already occupied.
4. Select a table row to edit its distance. The selected plane moves to the
   first row, where the native distance editor and arrow remain fixed; the other
   planes appear below it. **-** removes the selected plane.
   The rail and reference-plane selectors remain visible throughout. During
   placement, the reference-plane selector also receives geometry picks while
   preserving the reference. Clear that selector first to change the reference.
5. Click **Create sections** to commit the planes and sketches. **Cancel**
   clears previews without creating geometry. Switching commands cancels
   this workflow. Existing-plane reuse is currently unavailable.

Translucent amber plane previews remain temporary until creation. Distances are always relative
to the reference plane, including zero and negative offsets. Duplicate
distances are rejected.

No plane is inferred from rail directions. Each rail must intersect each
section plane exactly once, and upper/lower intersections must align with a
section sketch axis (the existing geometry restriction). If a section cannot
be created, the command reports the affected section and rolls back the attempt
instead of silently skipping it. The numerical fitting algorithm is unchanged.

The toolbar icons show a gently asymmetric egg-shaped section with a teal control cage. Generated sketches are editable;
this version does not add custom timeline features for automatic regeneration.

## Project structure

- `HuegelschaefferSplines.py`: add-in startup, toolbar registration, and shutdown.
- `HuegelschaefferSplines.manifest`: Fusion add-in metadata.
- `huegelschaeffer/command.py`: combined dialog and event handlers.
- `huegelschaeffer/plan.py`: section list, plane validation, and atomic creation.
- `huegelschaeffer/preview.py`: temporary plane outlines and manipulator placement.
- `huegelschaeffer/geometry.py`: prototype fitting and editable spline construction.
- `resources/HuegelschaefferSplinesCommand/`: egg-shaped spline command icons.
- `tests/`: lifecycle, planning, rollback, and wizard tests using Fusion API stubs.

Run local checks with `python -m unittest discover -s tests -v`.
These checks do not replace a smoke test inside Fusion. Restart the add-in
before testing changes, then check:

1. Confirm the initial dialog fits the four selectors and focus advances.
2. Select rails and reference in either order; confirm the table extends the
   dialog and all selectors retain their selections.
3. Add a row, drag or enter signed distances, and click several geometry
   locations. Confirm one row remains and its distance follows the last pick.
4. Add, select, edit, and remove rows. Confirm document units and previews.
5. Cancel and confirm no new model geometry remains. Repeat and create;
   confirm one sketch per listed plane and one Undo operation.
6. Try an out-of-range section and confirm failed creation leaves no partial
   output.

## Attribution

The manifest and Solid/Surface Insert-panel lifecycle scaffolding are adapted
from Michael Reeg's `airfoil-splines-for-fusion` (MIT; see `LICENSE`). The
prototype credits `bluenote79/eggshaped_spans_for_fusion360` (MIT, 2024) for
its command UI and rail/offset workflow; that attribution remains in the source.

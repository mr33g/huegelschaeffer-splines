"""Create editable Huegelschaffer frame sections in Autodesk Fusion.

The command UI and rail/offset workflow are based on
bluenote79/eggshaped_spans_for_fusion360 (MIT, 2024).  The geometry core is
different: each section consists of four editable cubic control-point splines.
The two independently fitted splines on one side meet with Fusion's G2 Smooth
constraint; the opposite side is made with Fusion's sketch Mirror command.
"""

import adsk.core
import adsk.fusion
import math


class NoRailIntersectionError(RuntimeError):
    """Raised when a requested station lies outside one of the rails."""


def _point3(x, y, z=0.0):
    return adsk.core.Point3D.create(float(x), float(y), float(z))


def _bezier_point(control_points, t):
    u = 1.0 - t
    coefficients = (
        u * u * u,
        3.0 * u * u * t,
        3.0 * u * t * t,
        t * t * t,
    )
    x = sum(coefficients[i] * control_points[i][0] for i in range(4))
    y = sum(coefficients[i] * control_points[i][1] for i in range(4))
    return x, y


def _implicit_normal_error_squared(x, y, a, b, split_y):
    """First-order squared normal distance to the implicit egg curve."""
    denominator_term = a * a - 2.0 * split_y * y + split_y * split_y
    residual = (
        b * b * y * y
        + denominator_term * x * x
        - a * a * b * b
    )
    gradient_x = 2.0 * denominator_term * x
    gradient_y = 2.0 * b * b * y - 2.0 * split_y * x * x
    gradient_squared = gradient_x * gradient_x + gradient_y * gradient_y
    return residual * residual / max(gradient_squared, 1.0e-30)


def _control_points_from_handles(a, b, split_y, handles):
    h_tip_top, h_split_top, h_split_bottom = handles
    h_tip_bottom = b - (
        h_split_bottom * h_split_bottom
        * (b - h_tip_top)
        / (h_split_top * h_split_top)
    )

    upper = (
        (0.0, a),
        (h_tip_top, a),
        (b, split_y + h_split_top),
        (b, split_y),
    )
    lower = (
        (b, split_y),
        (b, split_y - h_split_bottom),
        (h_tip_bottom, -a),
        (0.0, -a),
    )
    return upper, lower, h_tip_bottom


def _fit_objective(a, b, split_y, handles, samples=60):
    h_tip_top, h_split_top, h_split_bottom = handles
    if not (0.01 * b < h_tip_top < 0.99 * b):
        return 1.0e100
    if not (0.01 * a < h_split_top < 2.0 * a):
        return 1.0e100
    if not (0.01 * a < h_split_bottom < 2.0 * a):
        return 1.0e100

    upper, lower, h_tip_bottom = _control_points_from_handles(
        a, b, split_y, handles
    )
    if not (0.01 * b < h_tip_bottom < 0.99 * b):
        return 1.0e100

    error_sum = 0.0
    point_count = 0
    for control_points in (upper, lower):
        for index in range(1, samples):
            t = index / samples
            x, y = _bezier_point(control_points, t)
            error_sum += _implicit_normal_error_squared(
                x, y, a, b, split_y
            )
            point_count += 1
    return error_sum / point_count


def fit_cubic_quarters(a, b, split_y):
    """Fit two cubic quarters while satisfying their G2 join analytically.

    The fourth handle is derived from curvature equality at maximum width:

        (b-h_top) / h_upper² = (b-h_bottom) / h_lower²

    A small derivative-free Nelder-Mead search keeps this script dependency-free.
    """
    if a <= 0.0 or b <= 0.0:
        raise ValueError("The section dimensions must be positive.")
    if abs(split_y) >= 0.98 * a:
        raise ValueError(
            "The maximum-width location must remain between the two tips."
        )

    kappa = 0.5522847498307936
    start = [kappa * b, kappa * a, kappa * a]
    scales = [0.10 * b, 0.10 * a, 0.10 * a]
    simplex = [start]
    for variable in range(3):
        point = list(start)
        point[variable] += scales[variable]
        simplex.append(point)

    values = [
        _fit_objective(a, b, split_y, point) for point in simplex
    ]
    for _ in range(260):
        ordered = sorted(zip(values, simplex), key=lambda item: item[0])
        values = [item[0] for item in ordered]
        simplex = [item[1] for item in ordered]

        diameter = max(
            abs(simplex[index][variable] - simplex[0][variable])
            for index in range(1, 4)
            for variable in range(3)
        )
        if diameter < 1.0e-9 * max(a, b):
            break

        centroid = [
            sum(simplex[index][variable] for index in range(3)) / 3.0
            for variable in range(3)
        ]
        worst = simplex[3]
        reflected = [
            centroid[i] + (centroid[i] - worst[i]) for i in range(3)
        ]
        reflected_value = _fit_objective(
            a, b, split_y, reflected
        )

        if reflected_value < values[0]:
            expanded = [
                centroid[i] + 2.0 * (reflected[i] - centroid[i])
                for i in range(3)
            ]
            expanded_value = _fit_objective(
                a, b, split_y, expanded
            )
            if expanded_value < reflected_value:
                simplex[3], values[3] = expanded, expanded_value
            else:
                simplex[3], values[3] = reflected, reflected_value
        elif reflected_value < values[2]:
            simplex[3], values[3] = reflected, reflected_value
        else:
            if reflected_value < values[3]:
                contracted = [
                    centroid[i] + 0.5 * (reflected[i] - centroid[i])
                    for i in range(3)
                ]
            else:
                contracted = [
                    centroid[i] + 0.5 * (worst[i] - centroid[i])
                    for i in range(3)
                ]
            contracted_value = _fit_objective(
                a, b, split_y, contracted
            )
            if contracted_value < min(values[3], reflected_value):
                simplex[3], values[3] = contracted, contracted_value
            else:
                best_point = simplex[0]
                for index in range(1, 4):
                    simplex[index] = [
                        best_point[i]
                        + 0.5 * (simplex[index][i] - best_point[i])
                        for i in range(3)
                    ]
                    values[index] = _fit_objective(
                        a, b, split_y, simplex[index]
                    )

    ordered = sorted(zip(values, simplex), key=lambda item: item[0])
    best, handles = ordered[0]

    upper, lower, h_tip_bottom = _control_points_from_handles(
        a, b, split_y, handles
    )
    if not math.isfinite(best) or best >= 1.0e90:
        raise RuntimeError("The cubic fit did not converge to a valid shape.")

    return upper, lower, (
        handles[0], handles[1], handles[2], h_tip_bottom
    )


def estimate_fit_error(a, b, split_y, upper, lower, samples=1200):
    squared_sum = 0.0
    maximum = 0.0
    count = 0
    for control_points in (upper, lower):
        for index in range(samples + 1):
            t = index / samples
            x, y = _bezier_point(control_points, t)
            squared = _implicit_normal_error_squared(x, y, a, b, split_y)
            squared_sum += squared
            maximum = max(maximum, math.sqrt(squared))
            count += 1
    return maximum, math.sqrt(squared_sum / count)


def _intersection_sketch_point(sketch, curve, label):
    intersections = sketch.intersectWithSketchPlane([curve])
    points = [
        entity for entity in intersections
        if entity.objectType == adsk.fusion.SketchPoint.classType()
    ]
    if not points:
        raise NoRailIntersectionError(
            "{} rail does not intersect this station.".format(label)
        )
    if len(points) != 1:
        raise RuntimeError(
            "{} rail produced {} intersections; exactly one is required."
            .format(label, len(points))
        )
    return points[0]


def _make_offset_plane(root_component, base_plane, offset, value=None):
    if abs(offset) <= 1.0e-10:
        return base_plane, False

    plane_input = root_component.constructionPlanes.createInput()
    if not plane_input.setByOffset(
        base_plane, value if value is not None else adsk.core.ValueInput.createByReal(offset)
    ):
        raise RuntimeError("Could not define the offset construction plane.")
    plane = root_component.constructionPlanes.add(plane_input)
    if not plane:
        raise RuntimeError("Could not create the offset construction plane.")
    plane.name = "Hügelschäffer plane {:+.3f} mm".format(offset * 10.0)
    return plane, True


def _axis_aligned_frame(top, bottom, middle):
    center_x = 0.5 * (top.x + bottom.x)
    center_y = 0.5 * (top.y + bottom.y)
    delta_x = top.x - bottom.x
    delta_y = top.y - bottom.y
    tip_distance = math.hypot(delta_x, delta_y)
    if tip_distance <= 1.0e-9:
        raise ValueError("Top and bottom rail intersections coincide.")

    # The original workflow assumes an origin-plane orientation, so snap the
    # longitudinal and width directions to the corresponding sketch axes.
    if abs(delta_y) >= abs(delta_x):
        longitudinal = (0.0, 1.0 if delta_y >= 0.0 else -1.0)
        transverse_delta = middle.x - center_x
        if abs(transverse_delta) <= 1.0e-9:
            raise ValueError("The middle rail does not define a half-width.")
        width = (1.0 if transverse_delta >= 0.0 else -1.0, 0.0)
        off_axis = abs(delta_x)
    else:
        longitudinal = (1.0 if delta_x >= 0.0 else -1.0, 0.0)
        transverse_delta = middle.y - center_y
        if abs(transverse_delta) <= 1.0e-9:
            raise ValueError("The middle rail does not define a half-width.")
        width = (0.0, 1.0 if transverse_delta >= 0.0 else -1.0)
        off_axis = abs(delta_y)

    if off_axis > 1.0e-4 * tip_distance:
        raise ValueError(
            "Top and bottom intersections must be aligned with a sketch axis."
        )

    a = 0.5 * tip_distance
    middle_dx = middle.x - center_x
    middle_dy = middle.y - center_y
    b = abs(middle_dx * width[0] + middle_dy * width[1])
    split_y = middle_dx * longitudinal[0] + middle_dy * longitudinal[1]

    return (center_x, center_y), longitudinal, width, a, b, split_y


def _local_point(center, longitudinal, width, x, y):
    return _point3(
        center[0] + x * width[0] + y * longitudinal[0],
        center[1] + x * width[1] + y * longitudinal[1],
        0.0,
    )


def _add_direction_constraint(constraints, first, second, direction):
    if abs(direction[0]) >= abs(direction[1]):
        return constraints.addHorizontalPoints(first, second)
    return constraints.addVerticalPoints(first, second)


def _create_editable_section(
    root_component,
    plane,
    offset,
    top_rail,
    bottom_rail,
    middle_rail,
):
    sketch = root_component.sketches.add(plane)
    try:
        return _populate_section(sketch, offset, top_rail, bottom_rail, middle_rail)
    except Exception:
        if sketch.isValid:
            sketch.deleteMe()
        raise


def _populate_section(sketch, offset, top_rail, bottom_rail, middle_rail):
    # Keep rail intersections as editable/reference anchors in the final sketch.
    sketch.name = "Hügelschäffer span {:+.3f} mm".format(offset * 10.0)
    try:
        top_intersection = _intersection_sketch_point(
            sketch, top_rail, "Top"
        )
        bottom_intersection = _intersection_sketch_point(
            sketch, bottom_rail, "Bottom"
        )
        middle_intersection = _intersection_sketch_point(
            sketch, middle_rail, "Middle"
        )
    except Exception:
        sketch.deleteMe()
        raise

    top = top_intersection.geometry
    bottom = bottom_intersection.geometry
    middle = middle_intersection.geometry

    # At a shared rail endpoint (usually the nose or tail), the section has
    # zero height and width. The Hügelschäffer equation is singular there,
    # but its geometrically correct limiting section is the common point.
    # Accept that station so it does not abort a batch of regular spans.
    tip_x = 0.5 * (top.x + bottom.x)
    tip_y = 0.5 * (top.y + bottom.y)
    tip_distance = math.hypot(top.x - bottom.x, top.y - bottom.y)
    if tip_distance <= 1.0e-6:
        middle_distance = math.hypot(middle.x - tip_x, middle.y - tip_y)
        if middle_distance > 1.0e-5:
            sketch.deleteMe()
            raise ValueError(
                "Top and bottom rails coincide at this station, but the "
                "middle rail does not. A zero-height, nonzero-width "
                "Hügelschäffer section is undefined."
            )

        sketch.name = "Hügelschäffer endpoint {:+.3f} mm".format(
            offset * 10.0
        )
        return {
            "sketch": sketch,
            "a": 0.0,
            "b": 0.0,
            "split_y": 0.0,
            "handles": (),
            "maximum_error": 0.0,
            "rms_error": 0.0,
            "is_degenerate": True,
        }

    center, longitudinal, width, a, b, split_y = _axis_aligned_frame(
        top, bottom, middle
    )

    upper, lower, handles = fit_cubic_quarters(a, b, split_y)

    sketch.isComputeDeferred = True
    try:
        splines = sketch.sketchCurves.sketchControlPointSplines
        degree = adsk.fusion.SplineDegrees.SplineDegreeThree

        upper_points = [
            _local_point(center, longitudinal, width, x, y)
            for x, y in upper
        ]
        upper_spline = splines.add(upper_points, degree)
        if not upper_spline:
            raise RuntimeError("Could not create the upper control-point spline.")

        lower_points = [upper_spline.endSketchPoint]
        lower_points.extend(
            _local_point(center, longitudinal, width, x, y)
            for x, y in lower[1:]
        )
        lower_spline = splines.add(lower_points, degree)
        if not lower_spline:
            raise RuntimeError("Could not create the lower control-point spline.")

        axis = sketch.sketchCurves.sketchLines.addByTwoPoints(
            bottom_intersection,
            top_intersection,
        )
        axis.isConstruction = True

        constraints = sketch.geometricConstraints
        upper_control = upper_spline.controlPoints
        lower_control = lower_spline.controlPoints
        constraints.addCoincident(
            upper_spline.startSketchPoint, top_intersection
        )
        constraints.addCoincident(
            upper_spline.endSketchPoint, middle_intersection
        )
        constraints.addCoincident(
            lower_spline.endSketchPoint, bottom_intersection
        )

        constraints.addHorizontalPoints(
            upper_control[0], upper_control[1]
        )
        _add_direction_constraint(
            constraints, upper_control[2], upper_control[3], longitudinal
        )
        _add_direction_constraint(
            constraints, lower_control[0], lower_control[1], longitudinal
        )
        constraints.addHorizontalPoints(
            lower_control[2], lower_control[3]
        )

        smooth = constraints.addSmooth(upper_spline, lower_spline)
        if not smooth:
            raise RuntimeError("Fusion rejected the G2 Smooth constraint.")

        mirrored = sketch.mirror([upper_spline, lower_spline], axis)
        mirrored_splines = [
            entity for entity in mirrored
            if entity.objectType
            == adsk.fusion.SketchControlPointSpline.classType()
        ]
        if len(mirrored_splines) != 2:
            raise RuntimeError("Fusion did not create both mirrored splines.")

    finally:
        sketch.isComputeDeferred = False

    return {
        "sketch": sketch,
        "a": a,
        "b": b,
        "split_y": split_y,
        "handles": handles,
        "is_degenerate": False,
    }



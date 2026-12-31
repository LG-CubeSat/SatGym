"""The physics of one spacecraft as a Warp kernel, which a GPU runs for thousands at once.

The equations, constants and the order of events follow Basilisk 2.12 as :mod:`spacecraft_sim` sets
it up, so both give the same motion. ``satgym validate`` compares them.

Graphics cards do 64-bit arithmetic many times slower than 32-bit. So the state, its integration and
the main pull of the Earth use 64 bits, and everything small next to them uses 32.
"""

from __future__ import annotations

import warp as wp

wp.set_module_options({"enable_backward": False})

real = wp.float64
small = wp.float32
vec3 = wp.vec3d
vec4 = wp.vec4d
mat33 = wp.mat33d
UNITS = 8  # most coils or wheels
units = wp.types.vector(length=UNITS, dtype=wp.float64)
DEGREE = 12  # highest degree of a harmonic field
ORDERS = DEGREE + 3

MU_EARTH = 3.98600436e14
MU = wp.constant(wp.float64(MU_EARTH))
R_GRAVITY = wp.constant(wp.float32(6378136.6))
R_FIELD = wp.constant(wp.float32(6371200.0))
R_SUN = wp.constant(wp.float32(695000e3))
SPIN = wp.constant(wp.float32(7.292115e-5))  # rad/s, of the air
PRESSURE = wp.constant(wp.float32(1361.0 / 299792458.0))  # N/m^2, of sunlight at 1 AU
AU = wp.constant(wp.float32(149597870693.0))
PI = wp.constant(wp.float32(3.141592653589793))
CREEP = wp.constant(wp.float64(1e-4))  # rad/s, below which a wheel's friction fades to zero


@wp.struct
class Craft:
    """Constants. First index: spacecraft. Second, if any: facet, coil or wheel."""

    epoch: wp.array(dtype=real)  # s since 2025-01-01 UTC
    mass: wp.array(dtype=real)
    com: wp.array(dtype=vec3)
    inertia: wp.array(dtype=mat33)  # about the centre of mass
    turn: wp.array(dtype=mat33)  # inverse of the inertia without the wheels' spin axes
    switches: wp.array2d(dtype=wp.int32)  # degree, only J2, third bodies, drag, sunlight, gradient
    residual: wp.array(dtype=wp.vec3f)
    sensor_power: wp.array(dtype=real)
    drag_coefficient: wp.array(dtype=small)
    facet_area: wp.array2d(dtype=small)  # zero: no facet
    facet_normal: wp.array2d(dtype=wp.vec3f)
    facet_position: wp.array2d(dtype=wp.vec3f)
    facet_specular: wp.array2d(dtype=small)
    facet_diffuse: wp.array2d(dtype=small)
    field_g: wp.array2d(dtype=small)  # nT, unnormalised, at the epoch
    field_h: wp.array2d(dtype=small)
    coil_axis: wp.array2d(dtype=vec3)  # dipole per unit command
    coil: wp.array2d(dtype=real)  # top dipole, time constant, dead band, on/off, power, remanence
    wheel_axis: wp.array2d(dtype=vec3)
    wheel_gain: wp.array2d(dtype=real)
    wheel: wp.array2d(dtype=real)  # inertia, largest torque, top speed, Coulomb, viscous, idle W


@wp.struct
class World:
    """Shared by all spacecraft."""

    dt: real
    env_ticks: wp.int32
    n_coils: wp.int32
    n_wheels: wp.int32
    n_facets: wp.int32
    gravity_c: wp.array(dtype=small)  # unnormalised, at degree * ORDERS + order
    gravity_s: wp.array(dtype=small)
    node_s: real  # time between ephemeris nodes
    mu_sun: small
    mu_moon: small
    sun: wp.array2d(dtype=vec3)  # node; position and velocity
    moon: wp.array2d(dtype=vec3)
    earth_angle: vec3  # radians at 2025-01-01, rad/s, and centuries since J2000 at 2025-01-01


@wp.struct
class State:
    tick: wp.array(dtype=wp.int32)
    r: wp.array(dtype=vec3)
    v: wp.array(dtype=vec3)
    q: wp.array(dtype=vec4)
    w: wp.array(dtype=vec3)
    speed: wp.array2d(dtype=real)  # wheels, rad/s
    dipole: wp.array2d(dtype=real)  # coils: what the current alone makes
    core: wp.array2d(dtype=real)  # coils: how each core was last driven, -1 to 1
    field: wp.array(dtype=wp.vec3f)  # the environment, renewed every env_ticks
    sun: wp.array(dtype=vec3)
    sun_velocity: wp.array(dtype=vec3)
    moon: wp.array(dtype=vec3)
    light: wp.array(dtype=small)
    density: wp.array(dtype=small)
    air: wp.array(dtype=vec3)  # time, log density then, and its slope
    basis: wp.array(dtype=mat33)  # Earth's axes before its daily turn; the last row is the pole


@wp.struct
class Rates:
    a: vec3
    push: vec3  # the part of a that is not gravity
    q: vec4
    w: vec3
    speed: units


@wp.func
def to_body(q: vec4, v: vec3) -> vec3:
    u = vec3(q[1], q[2], q[3])
    t = real(2.0) * wp.cross(v, u)
    return v + q[0] * t + wp.cross(t, u)


@wp.func
def to_inertial(q: vec4, v: vec3) -> vec3:
    return to_body(vec4(q[0], -q[1], -q[2], -q[3]), v)


@wp.func
def to_body32(q: wp.vec4f, v: wp.vec3f) -> wp.vec3f:
    u = wp.vec3f(q[1], q[2], q[3])
    t = 2.0 * wp.cross(v, u)
    return v + q[0] * t + wp.cross(t, u)


@wp.func
def earth_basis(world: World, t: real) -> mat33:
    """The pole and equator in J2000. They move so slowly that this is renewed with the environment."""
    deg = real(0.017453292519943295)
    century = world.earth_angle[2] + t / real(3155760000.0)
    lean = real(0.557) * deg * century
    node = real(1.5707963267948966) - real(0.641) * deg * century
    cn, sn = wp.cos(node), wp.sin(node)
    cl, sl = wp.cos(lean), wp.sin(lean)
    x = vec3(cn, sn, real(0.0))
    y = vec3(-sn * cl, cn * cl, sl)
    return wp.matrix_from_rows(x, y, vec3(sn * sl, -cn * sl, cl))


@wp.func
def earth_axes(world: World, basis: mat33, t: real) -> mat33:
    """[PN]: rows are the Earth-fixed axes in J2000. ``t`` counts from 2025-01-01 UTC."""
    turned = world.earth_angle[0] + world.earth_angle[1] * t
    c, s = wp.cos(turned), wp.sin(turned)
    x, y = basis[0], basis[1]
    return wp.matrix_from_rows(c * x + s * y, c * y - s * x, basis[2])


@wp.func
def harmonics(
    p: wp.vec3f,
    radius: small,
    first: wp.int32,
    last: wp.int32,
    top_order: wp.int32,
    c: wp.array(dtype=small),
    s: wp.array(dtype=small),
) -> wp.vec3f:
    """Gradient of sum (R/r)^(n+1) P_nm (C cos + S sin), times R^2. Montenbruck & Gill, 3.2.5.

    Rows of V and W are made one degree at a time, and only three are kept.
    """
    v0 = wp.zeros(shape=(ORDERS,), dtype=wp.float32)
    w0 = wp.zeros(shape=(ORDERS,), dtype=wp.float32)
    v1 = wp.zeros(shape=(ORDERS,), dtype=wp.float32)
    w1 = wp.zeros(shape=(ORDERS,), dtype=wp.float32)
    v2 = wp.zeros(shape=(ORDERS,), dtype=wp.float32)
    w2 = wp.zeros(shape=(ORDERS,), dtype=wp.float32)
    k = p / radius  # keeps squares within the range of 32 bits
    rho = 1.0 / wp.dot(k, k)
    x, y, z = k[0] * rho, k[1] * rho, k[2] * rho
    v1[0] = wp.sqrt(rho)
    out = wp.vec3f()
    for n in range(1, last + 2):  # row n of V and W, then the terms of degree n - 1
        width = wp.min(n, top_order + 1)
        for m in range(width + 1):
            if m == n:
                f = wp.float32(2 * n - 1)
                v2[m] = f * (x * v1[m - 1] - y * w1[m - 1])
                w2[m] = f * (x * w1[m - 1] + y * v1[m - 1])
            else:
                over = 1.0 / wp.float32(n - m)
                a = wp.float32(2 * n - 1) * over * z
                b = wp.float32(n + m - 1) * over * rho
                v2[m] = a * v1[m] - b * v0[m]
                w2[m] = a * w1[m] - b * w0[m]
        d = n - 1
        if d >= first:
            for m in range(wp.min(d, top_order) + 1):
                cc, ss = c[d * ORDERS + m], s[d * ORDERS + m]
                e = wp.float32(d - m + 1)
                gz = -e * (cc * v2[m] + ss * w2[m])
                if m == 0:
                    out += wp.vec3f(-cc * v2[1], -cc * w2[1], gz)
                else:
                    f = 0.5 * e * wp.float32(d - m + 2)
                    out += wp.vec3f(
                        -0.5 * (cc * v2[m + 1] + ss * w2[m + 1])
                        + f * (cc * v2[m - 1] + ss * w2[m - 1]),
                        0.5 * (ss * v2[m + 1] - cc * w2[m + 1])
                        + f * (ss * v2[m - 1] - cc * w2[m - 1]),
                        gz,
                    )
        for m in range(width + 1):
            v0[m] = v1[m]
            w0[m] = w1[m]
            v1[m] = v2[m]
            w1[m] = w2[m]
    return out


@wp.func
def hermite(table: wp.array2d(dtype=vec3), step: real, t: real) -> vec3:
    i = wp.int32(t / step)
    x = t / step - wp.float64(i)
    x2, x3 = x * x, x * x * x
    a = real(2.0) * x3 - real(3.0) * x2 + real(1.0)
    return (
        a * table[i, 0]
        + (x3 - real(2.0) * x2 + x) * step * table[i, 1]
        + (real(1.0) - a) * table[i + 1, 0]
        + (x3 - x2) * step * table[i + 1, 1]
    )


@wp.func
def hermite_slope(table: wp.array2d(dtype=vec3), step: real, t: real) -> vec3:
    i = wp.int32(t / step)
    x = t / step - wp.float64(i)
    x2 = x * x
    a = real(6.0) * (x2 - x) / step
    return (
        a * (table[i, 0] - table[i + 1, 0])
        + (real(3.0) * x2 - real(4.0) * x + real(1.0)) * table[i, 1]
        + (real(3.0) * x2 - real(2.0) * x) * table[i + 1, 1]
    )


@wp.func
def sunlight(r: wp.vec3f, to_sun: wp.vec3f) -> small:
    """Fraction of the Sun's disc that the Earth leaves uncovered."""
    a = wp.asin(R_SUN / wp.length(to_sun))
    b = wp.asin(wp.min(R_GRAVITY / wp.length(r), 1.0))
    u, d = wp.normalize(to_sun), -wp.normalize(r)
    c = wp.atan2(wp.length(wp.cross(u, d)), wp.dot(u, d))
    if c >= a + b:
        return 1.0
    if c <= b - a:
        return 0.0
    if c <= a - b:
        return 1.0 - (b / a) * (b / a)
    # Seen from here the Sun is far smaller than the Earth. This form keeps its digits.
    x = ((c - b) * (c + b) + a * a) / (2.0 * c)
    y = wp.sqrt(wp.max((a - x) * (a + x), 0.0))
    ta, tb = wp.atan2(y, x), wp.atan2(y, c - x)
    area = a * a * (ta - wp.sin(ta) * wp.cos(ta))
    if tb > 0.1:
        area += b * b * (tb - wp.sin(tb) * wp.cos(tb))
    else:  # t - sin t cos t for small t
        t2 = tb * tb
        area += b * b * tb * t2 * (2.0 / 3.0 - t2 * (2.0 / 15.0 - t2 * 4.0 / 315.0))
    return wp.clamp(1.0 - area / (PI * a * a), 0.0, 1.0)


@wp.func
def pull(r: wp.vec3f, body: wp.vec3f, mu: small) -> wp.vec3f:
    """Attraction by another body, relative to the Earth's own fall towards it.

    Battin's form, which does not subtract two nearly equal numbers.
    """
    size = wp.length(body)
    s, x = body / size, r / size
    q = wp.dot(x, x - 2.0 * s)
    d2 = 1.0 + q
    d3 = d2 * wp.sqrt(d2)
    f = q * (3.0 + 3.0 * q + q * q) / (1.0 + d3)
    return -(mu / (size * size)) / d3 * (x + f * s)


@wp.func
def friction(speed: real, coulomb: real, viscous: real) -> real:
    size = wp.abs(speed)
    if size < CREEP:
        return -(coulomb / CREEP + viscous) * speed
    return -(wp.sign(speed) * coulomb + viscous * speed)


@wp.struct
class Held:
    """What stays the same during one tick, in 32 bits."""

    axes: wp.mat33f  # the Earth's
    field: wp.vec3f
    sun: wp.vec3f
    moon: wp.vec3f
    dipole_B: wp.vec3f


@wp.func
def hold(i: wp.int32, axes: mat33, dipole_B: wp.vec3f, s: State) -> Held:
    h = Held()
    h.axes = wp.mat33f(axes)
    h.field = s.field[i]
    h.sun = wp.vec3f(s.sun[i])
    h.moon = wp.vec3f(s.moon[i])
    h.dipole_B = dipole_B
    return h


@wp.func
def rates(
    i: wp.int32,
    r: vec3,
    v: vec3,
    q: vec4,
    w: vec3,
    speed: units,
    motor: units,
    held: Held,
    craft: Craft,
    world: World,
    s: State,
) -> Rates:
    """Derivatives of the state. The environment stays as last renewed."""
    size2 = wp.dot(r, r)
    distance = wp.sqrt(size2)
    main = -MU / (size2 * distance) * r
    r32, q32 = wp.vec3f(r), wp.vec4f(q)
    gravity = wp.vec3f()  # the small parts
    degree = craft.switches[i, 0]
    if degree >= 2:
        orders = wp.where(craft.switches[i, 1] == 1, 0, degree)
        bumps = harmonics(
            held.axes @ r32, R_GRAVITY, 2, degree, orders, world.gravity_c, world.gravity_s
        )
        gravity = 9.798284 * (wp.transpose(held.axes) @ bumps)  # GM / R^2
    if craft.switches[i, 2] == 1:
        gravity += pull(r32, held.sun, world.mu_sun) + pull(r32, held.moon, world.mu_moon)

    force, torque = wp.vec3f(), wp.cross(held.dipole_B, to_body32(q32, held.field))
    com = wp.vec3f(craft.com[i])
    if craft.switches[i, 3] == 1:
        air = to_body32(q32, wp.vec3f(v) - wp.cross(wp.vec3f(0.0, 0.0, SPIN), r32))
        c = -0.5 * s.density[i] * craft.drag_coefficient[i]
        for k in range(world.n_facets):
            across = craft.facet_area[i, k] * wp.dot(craft.facet_normal[i, k], air)
            if across > 0.0:
                f = c * across * air
                force += f
                torque += wp.cross(craft.facet_position[i, k] - com, f)
    if craft.switches[i, 4] == 1 and s.light[i] > 0.0:
        to_sun = to_body32(q32, held.sun - r32)
        far = wp.length(to_sun)
        u = to_sun / far
        p = PRESSURE * (AU / far) * (AU / far) * s.light[i]
        for k in range(world.n_facets):
            n = craft.facet_normal[i, k]
            slant = wp.dot(n, u)
            area = craft.facet_area[i, k] * slant
            if area > 0.0:
                shine = craft.facet_specular[i, k]
                f = (-p * area) * (
                    (1.0 - shine) * u + 2.0 * (craft.facet_diffuse[i, k] / 3.0 + shine * slant) * n
                )
                force += f
                torque += wp.cross(craft.facet_position[i, k] - com, f)
    inertia = craft.inertia[i]
    if craft.switches[i, 5] == 1:
        down = wp.normalize(to_body32(q32, r32))
        size = wp.float32(distance)
        pull3 = 3.0 * (wp.float32(MU) / size / size / size)
        torque += pull3 * wp.cross(down, wp.mat33f(inertia) @ down)
    turning = vec3(torque) - wp.cross(w, inertia @ w)
    drive = units()
    for k in range(world.n_wheels):
        axis = craft.wheel_axis[i, k]
        spin = craft.wheel[i, k * 6]
        drive[k] = motor[k] + friction(
            speed[k], craft.wheel[i, k * 6 + 3], craft.wheel[i, k * 6 + 4]
        )
        turning -= drive[k] * axis + spin * speed[k] * wp.cross(w, axis)

    out = Rates()
    out.w = craft.turn[i] @ turning
    for k in range(world.n_wheels):
        out.speed[k] = drive[k] / craft.wheel[i, k * 6] - wp.dot(craft.wheel_axis[i, k], out.w)
    out.push = to_inertial(q, vec3(force)) / craft.mass[i]
    out.a = main + vec3(gravity) + out.push
    u4 = vec3(q[1], q[2], q[3])
    d = real(0.5) * (q[0] * w + wp.cross(u4, w))
    out.q = vec4(-real(0.5) * wp.dot(u4, w), d[0], d[1], d[2])
    return out


@wp.func
def renew(i: wp.int32, craft: Craft, world: World, s: State):
    """Recompute the environment for the tick that is about to be reached."""
    now = wp.float64(s.tick[i]) * world.dt
    t = craft.epoch[i] + now
    s.sun[i] = hermite(world.sun, world.node_s, t)
    s.sun_velocity[i] = hermite_slope(world.sun, world.node_s, t)
    s.moon[i] = hermite(world.moon, world.node_s, t)
    s.basis[i] = earth_basis(world, t)
    r = wp.vec3f(s.r[i])
    s.light[i] = sunlight(r, wp.vec3f(s.sun[i] - s.r[i]))
    air = s.air[i]
    s.density[i] = wp.exp(wp.float32(air[1] + air[2] * (now - air[0])))
    axes = wp.mat33f(earth_axes(world, s.basis[i], t))
    nt = harmonics(axes @ r, R_FIELD, 1, 12, 12, craft.field_g[i], craft.field_h[i])
    s.field[i] = -1e-9 * (wp.transpose(axes) @ nt)


@wp.func
def write3(rows: wp.array3d(dtype=real), k: wp.int32, i: wp.int32, at: wp.int32, x: vec3):
    rows[k, i, at] = x[0]
    rows[k, i, at + 1] = x[1]
    rows[k, i, at + 2] = x[2]


@wp.func
def left(i: wp.int32, k: wp.int32, current: real, craft: Craft, s: State) -> real:
    """What a coil's core adds to the dipole that its current makes."""
    top, one = craft.coil[i, 0], real(1.0)
    return craft.coil[i, 5] * top * s.core[i, k] * wp.max(one - wp.abs(current) / top, real(0.0))


@wp.func
def write(
    rows: wp.array3d(dtype=real),
    row: wp.int32,
    i: wp.int32,
    push: vec3,
    w_dot: vec3,
    motor: units,
    craft: Craft,
    world: World,
    s: State,
    axes: mat33,
):
    """One truth row, in the order of :class:`~satgym.physics.layout.TruthLayout`."""
    w, com, found = s.w[i], craft.com[i], s.q[i]
    q = wp.where(found[0] < real(0.0), -found, found)
    now = wp.float64(s.tick[i]) * world.dt
    rows[row, i, 0] = now
    write3(rows, row, i, 1, s.r[i])
    write3(rows, row, i, 4, s.v[i])
    for k in range(4):
        rows[row, i, 7 + k] = q[k]
    write3(rows, row, i, 11, w)
    write3(rows, row, i, 14, w_dot)
    # Of the body origin, which circles the centre of mass.
    origin = to_body(q, push) - wp.cross(w_dot, com) - wp.cross(w, wp.cross(w, com))
    write3(rows, row, i, 17, origin)
    field = vec3(s.field[i])
    write3(rows, row, i, 20, field)
    write3(rows, row, i, 23, s.sun[i])
    write3(rows, row, i, 26, s.sun_velocity[i])
    write3(rows, row, i, 29, s.moon[i])
    for a in range(3):
        for b in range(3):
            rows[row, i, 32 + 3 * a + b] = axes[a, b]
    rows[row, i, 41] = wp.float64(s.light[i])
    rows[row, i, 42] = wp.float64(s.density[i])
    power = craft.sensor_power[i]
    dipole = vec3()
    at = 47
    for k in range(world.n_coils):
        current = s.dipole[i, k]
        d = current + left(i, k, current, craft, s)
        rows[row, i, at + k] = d
        dipole += d * craft.coil_axis[i, k]
        share = current / craft.coil[i, 0]
        power += craft.coil[i, 4] * share * share
    torque = wp.cross(dipole, to_body(q, field))
    at += world.n_coils
    for k in range(world.n_wheels):
        rows[row, i, at + k] = s.speed[i, k]
        rows[row, i, at + world.n_wheels + k] = motor[k]
        power += wp.abs(s.speed[i, k] * motor[k]) + craft.wheel[i, k * 6 + 5]
        torque -= motor[k] * craft.wheel_axis[i, k]
    rows[row, i, 43] = power
    write3(rows, row, i, 44, torque)


@wp.kernel(enable_backward=False)
def begin(
    which: wp.array(dtype=wp.int32),
    craft: Craft,
    world: World,
    s: State,
    rows: wp.array3d(dtype=real),
):
    """First truth row of spacecraft ``which``, whose states have just been set."""
    i = which[wp.tid()]
    renew(i, craft, world, s)
    speed = units()
    for k in range(world.n_wheels):
        speed[k] = s.speed[i, k]
    motor = units()
    dipole = vec3(craft.residual[i])
    for k in range(world.n_coils):
        dipole += (s.dipole[i, k] + left(i, k, s.dipole[i, k], craft, s)) * craft.coil_axis[i, k]
    axes = earth_axes(world, s.basis[i], craft.epoch[i] + wp.float64(s.tick[i]) * world.dt)
    held = hold(i, axes, wp.vec3f(dipole), s)
    d = rates(i, s.r[i], s.v[i], s.q[i], s.w[i], speed, motor, held, craft, world, s)
    write(rows, 0, i, d.push, d.w, motor, craft, world, s, axes)


@wp.kernel(enable_backward=False)
def advance(
    ticks: wp.int32,
    command: wp.array2d(dtype=real),
    health: wp.array2d(dtype=real),
    craft: Craft,
    world: World,
    s: State,
    rows: wp.array3d(dtype=real),
):
    """Hold a command for ``ticks`` steps of a fourth-order Runge-Kutta integration."""
    i = wp.tid()
    zero, one, half, dt = real(0.0), real(1.0), real(0.5), world.dt
    top, tau, dead = craft.coil[i, 0], craft.coil[i, 1], craft.coil[i, 2]
    span = wp.float64(ticks) * dt
    start, goal = units(), units()
    dipole = vec3(craft.residual[i])
    for k in range(world.n_coils):
        u = command[i, k]
        if wp.abs(u) <= dead:
            u = zero
        elif craft.coil[i, 3] > half:
            u = wp.sign(u) * top
        goal[k] = wp.clamp(u, -top, top) * health[i, k]
        start[k] = s.dipole[i, k]
        drive = goal[k] / top
        if drive != zero and (drive * s.core[i, k] <= zero or wp.abs(drive) > wp.abs(s.core[i, k])):
            s.core[i, k] = drive
        mean = goal[k]
        if tau > zero:
            mean += (start[k] - goal[k]) * (tau / span) * (one - wp.exp(-span / tau))
        dipole += (mean + left(i, k, mean, craft, s)) * craft.coil_axis[i, k]

    for row in range(ticks):
        s.tick[i] = s.tick[i] + 1
        if s.tick[i] % world.env_ticks == 0:
            renew(i, craft, world, s)
        r, v, q, w = s.r[i], s.v[i], s.q[i], s.w[i]
        speed, motor = units(), units()
        for k in range(world.n_wheels):
            at = world.n_coils + k
            speed[k] = s.speed[i, k]
            most = craft.wheel[i, k * 6 + 1]
            u = wp.clamp(command[i, at] * health[i, at] * craft.wheel_gain[i, k], -most, most)
            if wp.abs(speed[k]) >= craft.wheel[i, k * 6 + 2] and speed[k] * u >= zero:
                u = zero
            motor[k] = u

        axes = earth_axes(world, s.basis[i], craft.epoch[i] + wp.float64(s.tick[i]) * dt)
        held = hold(i, axes, wp.vec3f(dipole), s)
        h = half * dt
        a = rates(i, r, v, q, w, speed, motor, held, craft, world, s)
        vb = v + h * a.a
        b = rates(
            i, r + h * v, vb, q + h * a.q, w + h * a.w, speed + h * a.speed,
            motor, held, craft, world, s,
        )  # fmt: skip
        vc = v + h * b.a
        c = rates(
            i, r + h * vb, vc, q + h * b.q, w + h * b.w, speed + h * b.speed,
            motor, held, craft, world, s,
        )  # fmt: skip
        vd = v + dt * c.a
        d = rates(
            i, r + dt * vc, vd, q + dt * c.q, w + dt * c.w, speed + dt * c.speed,
            motor, held, craft, world, s,
        )  # fmt: skip
        k6, two = dt / real(6.0), real(2.0)
        s.r[i] = r + k6 * (v + two * vb + two * vc + vd)
        s.v[i] = v + k6 * (a.a + two * b.a + two * c.a + d.a)
        s.q[i] = wp.normalize(q + k6 * (a.q + two * b.q + two * c.q + d.q))
        s.w[i] = w + k6 * (a.w + two * b.w + two * c.w + d.w)
        speed += k6 * (a.speed + two * b.speed + two * c.speed + d.speed)
        for k in range(world.n_wheels):
            s.speed[i, k] = speed[k]
        for k in range(world.n_coils):
            x = goal[k]
            if tau > zero:
                x += (start[k] - goal[k]) * wp.exp(-wp.float64(row + 1) * dt / tau)
            s.dipole[i, k] = x
        write(rows, row, i, d.push, d.w, motor, craft, world, s, axes)

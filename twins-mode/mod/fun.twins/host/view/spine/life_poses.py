"""Small voluntary gestures. Keep both soles planted and lead torso motion with the eyes."""

from __future__ import annotations

from ..routine import FEET_SET, LIFT_HAND, SHARING_TIME, TURN_POINT, WALK_AWAY


def everyday(lap):
    poses = {}
    neck, left, right = ("F_Neck", "F_L_Ear", "F_R_Ear") if lap else ("F_Hand", "F_Ear_L", "F_Ear_R")

    def add(
        key,
        name,
        seconds,
        times,
        head,
        body,
        ears,
        tail,
        arm,
        elbow,
        hand,
        *,
        eyes=None,
        hip=None,
        free_arm=None,
        free_hand=None,
    ):
        def keys(values):
            return [[t, *v] if isinstance(v, tuple) else [t, v] for t, v in zip(times, values, strict=True)]

        tracks = {
            neck: keys(head),
            "F_Waist": keys(body),
            left: keys(ears),
            right: keys([-0.63 * v if i % 3 else -0.35 * v for i, v in enumerate(ears)]),
            "F_Tail": keys(tail),
            "F_Tail2": keys([0] + [round(-v * 0.37, 1) for v in tail[1:-1]] + [0]),
        }
        if lap:
            tracks.update(
                F_R_Arm=keys(arm),
                F_R_Forearm=keys(elbow),
                F_Back_Hair=keys([round(-v * 0.23, 1) for v in head]),
            )
            if free_arm:
                tracks["F_L_Arm"] = keys(free_arm)
        else:
            tracks["IK_F_Hand_R"] = keys(hand)
            if free_hand:
                tracks["IK_F_Hand_L"] = keys(free_hand)
        if hip:
            tracks["F_Hip"] = keys([(0, 0, y) for y in hip])
        if eyes:
            for bone, sign in (
                (("F_L_Eye", -1), ("F_R_Eye", 1)) if lap else (("F_EyeBall_L2", 1), ("F_EyeBall_R", 1))
            ):
                tracks[bone] = keys([(0, 0, v * sign) for v in eyes])
        poses[key] = (name, {"base": "Relax", "from": 0, "to": 0, "duration": seconds, "bones": tracks})

    # Generic open palm. The partner has a separate stepped reach below.
    add(
        "offer",
        "摊掌递物",
        2.1,
        [0, 0.13, 0.24, 0.39, 0.55, 0.68, 0.86, 1],
        [0, -7, 1, 10, 12, 10, 3, 0],
        [0, 4, 1, -10, -13, -10, -3, 0],
        [0, 6, -5, -9, 5, -3, 4, 0],
        [0, 1, -6, -18, -25, -13, -4, 0],
        [0, -14, 14, 64, 70, 68, 19, 0],
        [0, 9, 34, 29, 26, 24, 11, 0],
        [0, (0, -6, 4), (7, 4, 22), (17, 46, 56), (22, 52, 64), (15, 46, 58), (5, 15, 28), 0],
        hip=[0, -3, -5, -8, -10, -7, -3, 0],
        free_arm=[0, 1, -4, -13, -16, -12, -4, 0],
    )
    add(
        "taste",
        "吃百奇",
        3.10,
        [0, 0.12, 0.24, 0.36, 0.48, 0.6, 0.72, 0.87, 1],
        [0, -6, -10, -15, -7, -13, -6, 4, 0],
        [0, -2, -5, -7, -6, -5, -2, 3, 0],
        [0, 8, 12, 5, -9, 7, -8, 4, 0],
        [0, 3, -6, -24, -8, -32, -12, -5, 0],
        [0, 21, 46, 60, 46, 28, 21, 12, 0],
        [0, 12, 28, 32, 51, 94, 107, 57, 0],
        [
            0,
            (24, 17, 16),
            (60, 26, 40),
            (80, 20, 57),
            (65, 20, 40),
            (86, -4, 65),
            (63, 3, 48),
            (37, 4, 29),
            0,
        ],
        eyes=[0, -1, -3, -3, -2, -3, -1, 1, 0],
        hip=[0, -2, -5, -6, -4, -6, -1, 0, 0],
    )
    # They already closed the gap on foot. Keep both torsos vertical.
    # The more reserved partner barely tips her chin before answering.
    add(
        "murmur",
        "掩口耳语",
        2.55,
        [0, 0.12, 0.26, 0.37, 0.51, 0.62, 0.73, 0.86, 1],
        [0, 1, -2, -4, -1, -4, -2, 1, 0] if lap else [0, 0.5, -1, -2, -1, -2.5, -1, 0, 0],
        [0] * 9,
        [0, 7, -13, -4, 5, -12, -4, 7, 0],
        [0, -5, -18, -26, -19, -23, -15, -7, 0],
        [0, 6, 16, 13, 12, 14, 12, 9, 0],
        [0, 29, 96, 119, 117, 120, 116, 59, 0],
        [
            0,
            (18, 3, 8),
            (86, 11, 47),
            (117, 4, 70),
            (118, 4, 69),
            (120, 3, 71),
            (114, 4, 68),
            (55, 11, 30),
            0,
        ],
        free_arm=[0, -1, -3, -5, -4, -5, -4, -2, 0],
    )
    add(
        "attend",
        "侧耳听话",
        1.9,
        [0, 0.13, 0.24, 0.39, 0.51, 0.64, 0.77, 0.89, 1],
        [0, 2, 4, 2, -2, 1, 3, 1, 0] if lap else [0, 1, 2, 1, -2, -1, 1, 0.5, 0],
        [0] * 9,
        [0, 6, -10, -7, 4, -8, -6, -2, 0],
        [0, 2, -3, -6, -3, -5, -8, -4, 0],
        [0, 1, 2, 4, 3, 4, 3, 1, 0],
        [0, 2, 3, 6, 5, 6, 4, 2, 0],
        [0, 0, (0, 1, 1), (1, 3, 3), (1, 3, 4), (0, 2, 3), (0, 2, 2), (0, 1, 1), 0],
        eyes=[0, 0.3, 0.8, 1, 0.4, 1, 0.6, 0.3, 0],
    )
    add(
        "listen",
        "偏头倾听",
        1.9,
        [0, 0.13, 0.24, 0.39, 0.51, 0.64, 0.77, 0.89, 1],
        [0, 4, -7, -9, -5, -8, -2, 2, 0],
        [0, 0, -3, -9, -11, -10, -9, -4, 0],
        [0, 12, -18, -11, 6, -18, -12, -6, 0],
        [0, 2, -5, -8, -6, -9, -12, -5, 0],
        [0, 2, 5, 12, 10, 13, 11, 5, 0],
        [0, 10, 18, 26, 29, 24, 16, 7, 0],
        [0, (0, 2, 3), (1, 6, 5), (7, 11, 10), (9, 14, 13), (6, 12, 10), (3, 8, 8), (0, 6, 3), 0],
        eyes=[0, 2, 3, 2, 1, 2, 2, 1, 0],
    )
    add(
        "sky",
        "循光仰望",
        3.26,
        [0, 0.10, 0.22, 0.35, 0.47, 0.61, 0.73, 0.88, 1],
        [0, 7, 18, 28, 24, 31, 23, 10, 0] if lap else [0, 5, 15, 22, 19, 24, 21, 9, 0],
        [0, 1, 5, 6, 4, 7, 5, 2, 0],
        [0, -9, 12, 4, -5, 9, -4, 2, 0],
        [0, -4, -14, -19, -10, -27, -17, -6, 0],
        [0, 2, 12, 24, 19, 23, 17, 6, 0],
        [0, 2, 7, 14, 21, 18, 11, 6, 0],
        [0, (0, 1, 4), (0, 7, 9), (1, 9, 17), (1, 5, 14), (0, 7, 15), (0, 6, 9), (0, 3, 4), 0],
        eyes=[0, 2, 3.4, 4, 3, 4, 3, 1, 0],
        hip=[0, 0, -4, -6, -4, -7, -4, -2, 0],
    )
    add(
        "yawn",
        "掩嘴哈欠",
        2.84,
        [0, 0.13, 0.22, 0.37, 0.55, 0.68, 0.79, 0.91, 1],
        [0, -10, -6, 12, 18, 13, -4, -12, 0],
        [0, -3, -5, 2, 5, 2, -3, -5, 0],
        [0, 6, 11, -4, -13, -5, 15, 9, 0],
        [0, 3, 5, -3, -15, -12, -4, 4, 0],
        [0, 4, 16, 21, 27, 25, 21, 10, 0],
        [0, 9, 41, 97, 106, 103, 96, 42, 0],
        [0, (0, 0, 4), (0, 6, 27), (22, -3, 75), (32, -12, 92), (28, -8, 85), (22, 2, 63), (4, 6, 26), 0],
        eyes=[0, -2, -3, 0, 2, 0, -2, -3, 0],
        hip=[0, -4, -9, -3, 0, -1, -4, -9, 0],
    )
    add(
        "stretch",
        "松肩伸腰",
        2.57,
        [0, 0.14, 0.25, 0.39, 0.56, 0.72, 0.86, 1],
        [0, -6, 0, 9, 12, 5, -8, 0],
        [0, -8, -4, 5, 7, 5, -5, 0],
        [0, 7, -4, -13, -9, -6, 10, 0],
        [0, 6, 1, -18, -34, -27, 1, 0],
        [0, -8, 18, 86, 113, 87, 19, 0],
        [0, 6, 10, 18, 17, 15, 9, 0],
        [0, (0, -6, 3), (4, 11, 18), (23, 48, 70), (32, 48, 110), (26, 47, 82), (6, 10, 26), 0],
        hip=[0, -13, -7, -1, 0, -1, -9, 0],
        free_arm=[0, 9, -6, -41, -66, -56, -13, 0],
        free_hand=[
            0,
            (0, 5, 5),
            (0, -2, 14),
            (-12, -43, 60),
            (-21, -53, 91),
            (-16, -44, 66),
            (-5, -13, 14),
            0,
        ],
    )
    for gesture, start, end in (("yawn", 0.26, 0.76), ("taste", 0.39, 0.60), ("stretch", 0.35, 0.66)):
        before, shut, after = (1.21, 1.41, 1.58) if lap else (1.92, 2.1, 2.29)
        poses[gesture][1]["timing"] = [
            [0, before],
            [start - 0.075, before],
            [start, shut],
            [end, shut],
            [end + 0.08, after],
            [1, after],
        ]
    if lap:
        poses["bite"] = ("俯身叼住百奇", bite())
    else:
        poses["indicate"] = ("抬手示意", poses["offer"][1])
        poses["offer"] = ("摊掌递物", present_stick())
        poses["pivot"] = ("收手转身", pivot_away())
        poses["beckon"] = ("招手示意", beckon())
    poses["murmur"][1]["prop"] = "whisper"
    poses["taste"][1]["prop"] = "chocolate_stick"
    return poses


def beckon():
    """A small palm-up invitation at shoulder height, without a knee dip."""
    # Shoulder, forearm and fingertips have different clocks. The elbow stays
    # below the wrist while the fingers curl twice toward the palm.
    hand = [
        [0, 0, 0, 0],
        [0.12, 16, 9, 8],
        [0.27, 82, 30, 41],
        [0.37, 137, 45, 64],
        [0.46, 165, 29, 72],
        [0.56, 129, 45, 64],
        [0.67, 161, 30, 70],
        [0.75, 128, 40, 60],
        [0.85, 83, 25, 33],
        [0.95, 20, 5, 6],
        [1, 0, 0, 0],
    ]
    bones = {
        "IK_F_Hand_R": hand,
        "F_Arm_R": [
            [0, 0],
            [0.17, 0, 2, 0],
            [0.37, 0, 9, -10],
            [0.70, 0, 9, -10],
            [0.86, 0, 3, -3],
            [1, 0],
        ],
        "F_Hand": [[0, 0], [0.24, -1], [0.48, -3.4], [0.71, -2.6], [1, 0]],
        "F_Ear_R": [[0, 0], [0.25, 5], [0.45, -3], [0.72, 1], [1, 0]],
        "F_Ear_L": [[0, 0], [0.33, -3], [0.54, 3], [1, 0]],
        "F_R_Hand_II_A": [[0, 0], [0.34, -18, 1, 3], [0.71, -20, 1, 3], [1, 0]],
    }
    for i, finger in enumerate("BCDE"):
        lag = i * 0.011
        bend = 20 - i * 2
        bones["F_R_Hand_II_" + finger] = [
            [0, 0],
            [0.31 + lag, -10 + i * 4],
            [0.467 + lag, bend],
            [0.55 + lag, -11 + i * 4],
            [0.68 + lag, bend],
            [0.80 + lag, -5],
            [1, 0],
        ]
    return {
        "base": "Relax",
        "from": 0,
        "to": 0.95,
        "duration": 1.16,
        "interpolation": "monotone",
        "bones": bones,
    }


def _present_arm(tracks, duration):
    """Flex the elbow below the shoulder, lift the palm, then extend."""
    # Seconds, hand-target angle, wrist x/y (on the hip), shoulder x/y
    # (on the chest). The two-link IK preserves both arm lengths. Its
    # second target governs the palm separately from the forearm.
    # Wait for the trailing sole to plant. The hand is still at her side
    # through the quiet beat between the step and the lift.
    reach = (
        (0, 0, 0, 0, 0, 0),
        (LIFT_HAND, 0, 0, 0, 0, 0),
        (1.60, 14, 2, 2, 0.5, 0),
        (1.84, 42, 7, 9, 1.5, -3),
        (2.08, 70, 16, 17, 3.5, -10),
        (2.34, 87, 25.7, 18, 6.5, -20.5),
        (2.57, 89, 34, 17, 10.1, -24),
        (2.81, 88, 45.4, 16.5, 16.8, -26.2),
        (3.16, 91, 62, 30, 25, -18),
        (3.90, 91, 62, 30, 25, -18),
        (4.045, 93, 49, 32, 16, -14),
        (4.16, 79, 30, 29, 7.0, -9),
        (4.28, 45, 17, 17, 2, -3),
        (TURN_POINT, 14, 7, 9, 0.35, -0.2),
        (4.64, 0, 0, 0, 0, 0),
        (5.36, 0, 0, 0, 0, 0),
        (duration, 0, 0, 0, 0, 0),
    )
    tracks["F_Arm_R"] = [[t / duration, 0, sx, sy] for t, _, _, _, sx, sy in reach]
    tracks["IK_F_Hand_R"] = [[t / duration, angle, x, y] for t, angle, x, y, _, _ in reach]

    # Thumb against the bent index finger. Release the pinch just before
    # the forearm draws back, giving the thumb and the index different arcs.
    fingers = (
        (0, (0, 0, 0), (0, 0, 0), 0, 0, 0),
        (LIFT_HAND, (0, 0, 0), (0, 0, 0), 0, 0, 0),
        (1.69, (-4, 8, 5), (-23, 6, 2), -8, -4, -3),
        (2.07, (-6, 10, 6), (-30, 7, 2.6), -11, -7, -5),
        (3.86, (-6, 10, 6), (-30, 7, 2.6), -11, -7, -5),
        (4.035, (10, 3, 2), (-12, 6, 2), -14, -9, -8),
        (4.25, (6, 1, 1), (9, 3, 1), -4, -7, -10),
        (4.70, (0, 0, 0), (3, 0, 0), 1, -2, -3),
        (5.24, (0, 0, 0), (0, 0, 0), 0, 0, 0),
        (duration, (0, 0, 0), (0, 0, 0), 0, 0, 0),
    )
    tracks["F_R_Hand_II_A"] = [[t / duration, *thumb] for t, thumb, *_ in fingers]
    tracks["F_R_Hand_II_B"] = [[t / duration, *index] for t, _, index, *_ in fingers]
    for j, letter in enumerate("CDE"):
        tracks["F_R_Hand_II_" + letter] = [[t / duration, angles[j]] for t, _, _, *angles in fingers]


def _standing_step(tracks, duration):
    """One short step and a gather. Neither sole moves during the exchange."""

    # Time, rotation, forward and up in the shared parent space. Keep the
    # outgoing ankle planted until the leading boot has taken the weight.
    def path(*keys):
        return [[time / duration, angle, x, y] for time, angle, x, y in keys]

    tracks["IK_F_Foot_R"] = path(
        (0, 0, 0, 0),
        (0.10, 0, 0, 0),
        (0.21, 4, 5, 7.5),
        (0.32, 2, 17, 10),
        (0.45, -2, 28.5, 3.2),
        (0.51, 0, 30, 0),
        (7.40, 0, 30, 0),
        (7.52, -2, 26, 7),
        (7.65, 1, 12, 9.5),
        (7.79, 3, 1.5, 2.5),
        (7.86, 0, 0, 0),
        (duration, 0, 0, 0),
    )
    tracks["IK_F_Foot_L"] = path(
        (0, 0, 0, 0),
        (0.55, 0, 0, 0),
        (0.69, -4, 12, 9),
        (0.81, -2, 36, 12),
        (0.96, 2, 64, 4.5),
        (FEET_SET, 0, 69, 0),
        (6.79, 0, 69, 0),
        (6.94, 3, 58, 8.5),
        (7.09, 0, 31, 11.5),
        (7.25, -3, 5, 4.5),
        (7.35, 0, 0, 0),
        (duration, 0, 0, 0),
    )
    # The wide resting stance becomes narrower. Raise the pelvis a little
    # as the legs straighten and hold it still, including on a travel case.
    tracks["F_Hip"] = path(
        (0, 0, 0, 0),
        (0.10, 0, -0.8, -0.45),
        (0.32, 0, 5, -2.2),
        (0.51, 0, 14, -5.9),
        (0.58, 0, 17.6, -5.5),
        (0.81, 0, 36.5, 0.9),
        (0.98, 0, 49, 3.3),
        (1.13, 0, 50, 3.3),
        (6.75, 0, 50, 3.3),
        (6.94, 0, 46, 2.6),
        (7.09, 0, 33, 0.2),
        (7.30, 0, 16, -5.6),
        (7.40, 0, 13.5, -5.9),
        (7.65, 0, 3.2, -1.8),
        (7.90, 0, 0, 0),
        (duration, 0, 0, 0),
    )
    tracks["F_Thigh_L"] = path(
        (0, 0, 0, 0),
        (0.69, 0, 0, 0),
        (FEET_SET, 0, 1.0, 0.85),
        (6.79, 0, 1.0, 0.85),
        (7.14, 0, 0, 0),
        (duration, 0, 0, 0),
    )


def present_stick():
    """Step in, stand at ease, present the stick and wait for the bite."""
    duration = SHARING_TIME
    times = (0, 0.21, 0.56, 0.88, 1.22, 1.82, 2.48, 3.16, 3.90, 4.69, 5.56, 6.72, 7.25, 7.72, duration)

    def curve(*values):
        return [
            [t / duration, *v] if isinstance(v, tuple) else [t / duration, v]
            for t, v in zip(times, values, strict=True)
        ]

    def gaze(x, y):
        return curve(
            *[
                (0, dx * x, dy * y)
                for dx, dy in (
                    (0, 0),
                    (0.9, 0.15),
                    (1.52, 0.12),
                    (1.68, 0.08),
                    (1.66, 0.1),
                    (1.57, -0.35),
                    (1.63, -0.7),
                    (1.76, 0.22),
                    (1.78, 0.25),
                    (1.66, 0.12),
                    (1.71, 0.18),
                    (1.59, 0.13),
                    (1.52, -0.15),
                    (0.83, -0.32),
                    (0, 0),
                )
            ]
        )

    tracks = {
        # A level chin, very small shoulder turn and a steady gaze. Let
        # the coat, hair and ears settle separately from the boots.
        "F_Waist": curve(0, 0.15, -0.7, -0.4, 0, -0.4, -0.8, -1.4, -1.4, -0.6, 0, 0, 0.7, 0.35, 0),
        "F_Hand": curve(
            0,
            0.4,
            (1, 2, 0.6),
            (1, 1, 1),
            (0.8, 0, 1.4),
            (0.5, 0, 5.2),
            (0.55, 0, 7.4),
            (0.9, 0, 10),
            (0.9, 0, 10),
            (0.7, 0, 5),
            (0.35, 0, 2.8),
            (0.5, 0, 1.8),
            (-0.2, 2, 0.45),
            (0.1, 0.6, 0),
            0,
        ),
        "F_Ear_L": curve(0, 1, 2, -1, 0, 1, 0, -1, -0.6, 2, 0, 0.8, -1, 1, 0),
        "F_Ear_R": curve(0, -1, -2, 2, 3, 10, 12, 13.5, 13, 7, 1, -0.5, 3, -1, 0),
        "F_Tail": curve(0, -1, -6, -10, -4, -2, -4, -8, -9, -7, -4, -7, -3, 2, 0),
        "F_Tail2": curve(0, 1, 2, 7, 5, 0, 1, 3, 6, 3, 1, 2, 2, -1, 0),
        "F_Hair_G": curve(0, 0, -1, -4, -1, -2, -6, -7, -7, -5, -1, 0, 3, 2, 0),
        "F_Hair_G2": curve(0, -1, -4, -8, -3, -4, -12, -14, -14, -10, -2, 0, 6, 3, 0),
        "F_Hair_G3": curve(0, 0, -1, -3, -2, -3, -5, -5, -5, -3, 0, 0, 2, 1, 0),
        "F_EyeBall_L2": gaze(1.0, 1.0),
        "F_EyeBall_R": gaze(0.92, 0.9),
    }
    # Keep the loose coat corner behind the hand as the boots come together.
    for bone, weight in (("F_Coat_R_II", 1), ("F_Coat_R_II2", 0.35), ("F_Coat_R_II3", 0.25)):
        tracks[bone] = [
            [t / duration, a * weight]
            for t, a in (
                (0, 0),
                (0.50, -4),
                (0.98, -10),
                (1.40, -6),
                (2.08, -4),
                (3.20, -5),
                (4.25, -4),
                (5.30, -6),
                (6.70, -8),
                (7.26, -2),
                (7.67, 1),
                (duration, 0),
            )
        ]
    # Keep the sheaths separated and clear of the ground during both weight transfers.
    for bone, angle, x in (("F_Weapon_A_B", 5.5, -96), ("F_Weapon_B", 2.45, -108)):
        tuck = -14 if bone == "F_Weapon_B" else -3
        tracks[bone] = [
            [0, 0],
            [0.91 / duration, angle, x, tuck],
            [6.83 / duration, angle, x, tuck],
            [7.57 / duration, angle * 0.58, x * 0.54, tuck * 0.53],
            [1, 0],
        ]
    _standing_step(tracks, duration)
    _present_arm(tracks, duration)
    # Meet the mirrored pose with the head and face in their native alignment.
    for bone in ("F_Hand", "F_Ear_L", "F_Ear_R", "F_EyeBall_L2", "F_EyeBall_R"):
        tracks[bone][9:9] = [[TURN_POINT / duration, 0]]
    return {
        "base": "Relax",
        "from": 0,
        "to": 0,
        "duration": duration,
        "prop": "offer_stick",
        "bones": tracks,
        "interpolation": "monotone",
    }


def pivot_away():
    """At the turn both boot centres trade sides in the new local coordinates."""

    def keys(*points):
        return [[q, *values] for q, *values in points]

    # Mirrored stance at 4.36 s. Recover the leading foot first while
    # the planted rear boot takes the weight, then collect the rear foot.
    tracks = {
        "F_Hip": keys(
            (0, 0, -47.8, 3.3),
            (0.22, 0, -44, 2.2),
            (0.52, 0, -19, -5.8),
            (0.65, 0, -12, -5.4),
            (0.87, 0, -3, -1.4),
            (1, 0),
        ),
        "IK_F_Foot_R": keys(
            (0, 0, -56.5, 0),
            (0.11, 0, -56.5, 0),
            (0.24, 6, -44, 9),
            (0.38, 2, -18, 12),
            (0.5, -3, -3, 4),
            (0.56, 0),
            (1, 0),
        ),
        "IK_F_Foot_L": keys(
            (0, 0, -17.5, 0), (0.58, 0, -17.5, 0), (0.70, -4, -14, 5), (0.81, 2, -5, 6.5), (0.94, 0), (1, 0)
        ),
        "F_Waist": keys((0, -0.3), (0.35, -2.8), (0.75, -1.3), (1, 0)),
        "F_Hand": keys((0, 0), (0.35, 1.8), (0.7, 0.8), (1, 0)),
        "IK_F_Hand_L": keys((0, 8, -8, 10), (0.38, 3, -12, -4), (0.77, 0, 3, -1), (1, 0)),
        "IK_F_Hand_R": keys((0, 1, -2, 7), (0.46, 7, 9, 4), (0.77, 3, 4, 1), (1, 0)),
        "F_Tail": keys((0, 2), (0.49, -16), (0.77, -7), (1, 0)),
        "F_Tail2": keys((0, 3), (0.4, 8), (0.73, -6), (1, 0)),
        "F_Ear_L": keys((0, 0), (0.50, 3), (0.89, -1), (1, 0)),
        "F_Ear_R": keys((0, 0), (0.36, -3), (0.75, 1), (1, 0)),
    }
    for i, bone in enumerate(("F_Hair_G", "F_Hair_G2", "F_Hair_G3")):
        tracks[bone] = keys((0, 0), (0.30 + i * 0.12, -8), (0.81 + 0.06 * i, 2), (1, 0))
    return {
        "base": "Relax",
        "duration": WALK_AWAY - TURN_POINT,
        "from": 0,
        "to": 0,
        "prop": "turn_away",
        "interpolation": "monotone",
        "bones": tracks,
    }


def reach_for_partner(offsets, progress, height, clearance=0.0):
    """Adapt the reach with the shoulder and elbow, keeping the standing pose fixed."""

    def ease(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3 - 2 * t)

    seconds = progress * SHARING_TIME
    amount = height * ease((seconds - 1.66) / 1.35) * ease((TURN_POINT - seconds) / (TURN_POINT - 3.96))
    if clearance and "F_Ear_R" in offsets:
        room = clearance * ease((seconds - 1.67) / 1.1) * ease((TURN_POINT - seconds) / 0.19)
        angle, x, y = offsets["F_Ear_R"]
        offsets["F_Ear_R"] = angle + 14 * room, x - 11 * room, y - 2 * room
        angle, x, y = offsets["F_Hand"]
        offsets["F_Hand"] = angle, x + 0.72 * room, y + 12 * room
    if "F_Arm_R" in offsets:
        angle, x, y = offsets["F_Arm_R"]
        offsets["F_Arm_R"] = angle, x, y + (0.42 if amount > 0 else 0.69) * amount
    a, x, y = offsets["IK_F_Hand_R"]
    offsets["IK_F_Hand_R"] = a + 0.16 * amount, x - 0.018 * abs(amount), y + amount


def bite():
    """Lean slightly from the waist and lift the chin to meet the giver's eyes."""
    # Local time is measured from the receiver's response, 1.15 s after the offer.
    # Settle at the lip until the giver has let go. Neither hand takes the stick.
    times = (0, 0.08, 0.16, 0.226, 0.30, 0.36, 0.405, 0.52, 0.64, 0.74, 0.80, 0.86, 0.92, 1)

    def curve(*values):
        return [[t, *v] if isinstance(v, tuple) else [t, v] for t, v in zip(times, values, strict=True)]

    def shift(*values):
        return curve(*[(0, x, y) for x, y in values])

    # Both irises follow the approaching tip briefly, then track the other face.
    # The two eye roots are opposed in local space and the far eye is narrower.
    gaze = (
        (0, 0),
        (2.4, -2.2),
        (3.3, -2.5),
        (4.1, -1.4),
        (4.45, -0.72),
        (4.45, -0.66),
        (4.35, -0.72),
        (4.65, -0.25),
        (5.0, 0.1),
        (5.2, 0.26),
        (5.1, 0.22),
        (5.1, 0.15),
        (5.05, 0.35),
        (0, 0),
    )
    lids = (0, 0.3, 0.6, -0.1, -0.7, -0.8, -0.8, -0.45, -0.18, 0, 0.2, 0.68, 1.2, 0)
    tracks = {
        "F_Hip": shift(
            (0, 0),
            (0, 0),
            # Leave the rising tip room to clear the fringe, then lean in.
            (-6, -1),
            (3, -1),
            (19, 0),
            (19, 0),
            (19, 0),
            (11, -1),
            (5, -2),
            (3, -1),
            (3, -2),
            (2, -1),
            (1, -1),
            (0, 0),
        ),
        "F_Waist": curve(0, -1, 2, -3, -11, -11, -11, -7, -4, -2, -4, -2, -1, 0),
        "F_Neck": curve(0, -1.5, -1.3, 11.6, 24, 24.3, 24, 21, 17, 15, 11, 14, 8, 0),
        # Meet a standing partner with a small lift of the chin.
        "F_Face_CT2": shift(
            (0, 0),
            (0, -1),
            (0, 2),
            (2, 2),
            (4, 0),
            (4, 0),
            (4, 0),
            (3, -1),
            (2, -2),
            (2, -2),
            (0, -2),
            (1, -2),
            (1, -1),
            (0, 0),
        ),
        "F_OpenMouth": shift(
            (0, 0),
            (0, 0),
            (0, 0),
            (1, 0),
            (2, 0),
            (2, 0),
            (2, 0),
            (1, 0),
            (1, 0),
            (1, 0),
            (1, 0.4),
            (1, 0),
            (0, 0.4),
            (0, 0),
        ),
        "F_L_Eye": shift(*[(-x, -y) for x, y in gaze]),
        "F_R_Eye": shift(*[(x * 0.9, y * 1.05) for x, y in gaze]),
        "F_L_EyeLid_U": shift(*[(0, v) for v in lids]),
        "F_R_EyeLid_U": shift(*[(0, -v * 0.93) for v in lids]),
        "F_L_Brow": curve(0, -1, 0, 1, 1.5, 2, 1.8, 1, 0.4, 0, -0.7, 0, 0.3, 0),
        "F_R_Brow": curve(0, 0.5, 0.7, -0.6, -1.5, -1.8, -1.5, -1.2, -0.4, 0, 0.5, 0, -0.5, 0),
        "F_L_Ear": curve(0, -4, 2, -5, -9, -10, -7, 4, -3, 6, -3, 3, 2, 0),
        "F_R_Ear": curve(0, 4, 10, 19, 25, 26, 24, 18, 14, 8, 9, 4, 6, 0),
        "F_R_Hair_A": curve(0, 0, -1, -0.5, 0, 0.2, 0, -0.8, -1, 0, 0.4, -0.6, 0, 0),
        "F_R_Hair_A2": curve(0, 0, -1, -2, -3, -3, -3, -1, 1, 0.5, 0, -0.2, 0, 0),
        "F_R_Hair_C3": curve(0, 0, -6, -14, -20, -20, -20, -11, -4, -3, -2, -1, 0, 0),
        # Clear the diagonal approach to the lower lip without covering the eye.
        "F_R_Hair_C4": curve(0, -1, -3, -9, -13, -13, -13, -7, -2, -1, -1, 0, 0, 0),
        "F_R_Hair_C5": curve(0, -4, -16, -29, -34, -34, -34, -22, -8, -4, 0, 2, 1, 0),
        "F_R_Hair_C6": curve(0, -2, -10, -19, -22, -22, -22, -11, -5, 0, 1, 1, 0, 0),
        "F_Back_Hair5": curve(0, -1, -4, -7, -8, -8, -8, -5, -2, 0, 1, 2, 1, 0),
        "F_Back_Hair6": curve(0, -2, -9, -15, -16, -16, -16, -11, -5, -1, 2, 2, 1, 0),
        "F_Back_Hair7": curve(0, -2, -8, -14, -15, -15, -15, -9, -5, -1, 2, 2, 1, 0),
        "F_Back_Hair8": curve(0, -1, -4, -7, -8, -8, -8, -5, -3, 0, 1, 2, 1, 0),
        "F_R_Arm": curve(0, 0, 1, 4, 7, 8, 7, 5, 3, 2, 3, 1, 1, 0),
        "F_R_Forearm": curve(0, 0, -2, -6, -9, -9, -8, -7, -5, -4, -5, -3, -1, 0),
        "F_L_Arm": curve(0, -1, -6, -11, -14, -15, -16, -13, -9, -7, -7, -6, -3, 0),
        "F_Tail": curve(0, -2, -6, -14, -23, -29, -19, -34, -12, -25, -9, -13, -6, 0),
        "F_Tail2": curve(0, 2, 6, 8, 12, 9, -5, 13, -6, 10, 8, 4, 2, 0),
        "F_Back_Hair": curve(0, 2, 4, 6, 8, 7, 5, 0, -3, 4, -2, 2, -1, 0),
        "F_Cloak_Bc2": curve(0, 0, -3, -5, -10, -13, -10, -7, -4, -3, -4, -3, -1, 0),
    }
    # A small asymmetric brow lift, a tilt and a twitch of the nearer
    # ear telegraph her decision before either leg starts running.
    extra = {
        "F_L_Brow": (5.7, 0, -2.6),
        "F_R_Brow": (-2.1, 0, 0.5),
        "F_L_EyeLid_U": (0, 0, 2.4),
        "F_R_EyeLid_U": (0, 0, -2.1),
        "F_L_Eye": (0, -5, -0.25),
        "F_R_Eye": (0, 4.6, 0.25),
        "F_Neck": (12,),
        "F_Waist": (-5.8,),
        "F_R_Ear": (14,),
        "F_L_Ear": (-5,),
        "F_Tail": (-28,),
        "F_Tail2": (10,),
        "F_Cloak_Bc2": (-8,),
    }
    for bone, values in extra.items():
        tracks[bone].insert(-1, [0.962, *values])
    return {
        "base": "Relax",
        "duration": 6.85,
        "from": 0,
        "to": 0,
        "prop": "bite_stick",
        "interpolation": "monotone",
        "bones": tracks,
    }


# Local seconds from the receiver's first response. The jaw and the free
# end of the stick are driven by the same small bites and two deeper bites.
CHEWS = ((3.68, 0.78), (4.39, 0.92), (5.16, 1.0), (5.81, 0.82))


def chew_motion(elapsed):
    """Return change in mouth opening and rotation around the lip in radians."""

    def pulse(t, start, end):
        # Each lobe has zero slope at both ends, including the return to rest.
        u = max(0.0, min(1.0, (t - start) / (end - start)))
        return 16 * u * u * (1 - u) * (1 - u)

    for peak, amount in CHEWS:
        t = elapsed - peak
        if -0.23 <= t <= 0.38:
            # A short lift between the teeth, a bite, then a smaller rebound.
            opening = pulse(t, -0.23, 0.19)
            pressure = pulse(t, 0.01, 0.30)
            recovery = pulse(t, 0.18, 0.38)
            jaw = 0.26 * opening - 0.145 * pressure
            tilt = 0.065 * opening - 0.074 * pressure + 0.024 * recovery
            return amount * jaw, amount * tilt
    return 0.0, 0.0


def jaw_opening(elapsed):
    """Opening of the original mouth mesh, in seconds from the answering cue."""

    def smooth(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3 - 2 * t)

    # The end enters at 2.05. Close the teeth before the hand lets go at 2.71.
    open_up = smooth((elapsed - 1.22) / 0.54)
    grip = smooth((elapsed - 2.07) / 0.34)
    shut = smooth((elapsed - 6.19) / 0.21)
    jaw = (1.36 * open_up - 0.94 * grip) * (1.0 - shut)
    change, _ = chew_motion(elapsed)
    return max(0.0, jaw + change)

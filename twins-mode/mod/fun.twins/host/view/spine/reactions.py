"""Gaze tracking and low, feet-first evasions for the local pair."""


def _keys(timing, values):
    keys = []
    for t, v in zip(timing, values, strict=True):
        keys.append([t, *v] if isinstance(v, tuple) else [t, v])
    return keys


def _reaction(duration, tracks):
    return {"base": "Relax", "from": 0, "to": 0, "duration": duration, "bones": tracks}


def look_up(lap, *, legacy=False):
    # Normalised pitch is driven by the other pet's height and distance.
    # Pupils lead. The ears rise later and settle after the chin comes down.
    # At the crossing keep the chin up. Mirror the same intact profile.
    # The legacy variant only identifies unedited profiles from old installs.
    timing = [0, 0.11, 0.24, 0.36, 0.50, 0.64, 0.76, 0.89, 1]

    def a(*values):
        return _keys(timing, values)

    def gaze(y):
        return a(
            0,
            (0, 0, y * 0.7),
            (0, 0, y),
            (0, 0, y),
            (0, 0, y * 1.2),
            (0, 0, y),
            (0, 0, y),
            (0, 0, y * 0.5),
            0,
        )

    tracks = {
        "F_Waist": a(0, 0, 4, 8, 3 if legacy else 8, 7, 5, 0, 0),
        "F_Hip": a(0, 0, (0, -2, -3), (0, -4, -6), (0, -1, -10), (0, -3, -6), (0, -2, -3), 0, 0),
        "F_Tail": a(0, -3, -12, -21, -25, -22, -17, -9, 0),
    }
    if lap:
        tracks.update(
            F_Neck=a(0, 7, 21, 33, 17 if legacy else 33, 32, 22, 7, 0),
            F_L_Eye=gaze(-3.4),
            F_R_Eye=gaze(3.4),
            F_L_Brow=gaze(-1.8),
            F_R_Brow=gaze(1.8),
            F_L_Ear=a(0, 0, -7, -11, -5, -10, -8, -4, 0),
            F_R_Ear=a(0, 0, 5, 9, 3, 8, 7, 3, 0),
            F_L_Arm=a(0, 0, 5, 8, 2, 7, 5, 2, 0),
            F_R_Forearm=a(0, 3, 7, 11, 18, 13, 7, 3, 0),
            F_R_Leg_IK=a(0, 0, 0, 0, (5, -13, 6), 0, 0, 0, 0),
        )
    else:
        tracks.update(
            F_Hand=a(0, 5, 17, 26, 8 if legacy else 26, 25, 17, 5, 0),
            F_EyeBall_L2=gaze(3.0),
            F_EyeBall_R=gaze(3.0),
            F_Brow_L=gaze(1.5),
            F_Brow_R=gaze(2.0),
            F_Ear_L=a(0, 0, -5, -9, -4, -9, -7, -3, 0),
            F_Ear_R=a(0, 0, 4, 6, 3, 6, 5, 2, 0),
            IK_F_Hand_R=a(0, 0, (0, 5, 7), (0, 8, 14), (0, -2, 9), (0, 7, 14), (0, 5, 8), 0, 0),
            IK_F_Foot_L=a(0, 0, 0, 0, (-4, 11, 5), 0, 0, 0, 0),
        )
    if legacy:
        face = "F_Face_CT2" if lap else "F_Face"
        tracks[face] = a(0, 0, 0, 0, (0, -13, 7) if lap else (0, -5, 8), 0, 0, 0, 0)
    return _reaction(2.0, tracks)


def slide(lap):
    # The forward leg extends, the trailing knee folds and the far hand
    # braces near the floor. Hair and clothing trail the change in velocity.
    timing = [0, 0.13, 0.24, 0.36, 0.53, 0.69, 0.83, 0.93, 1]

    def a(*values):
        return _keys(timing, values)

    def lower(depth):
        return a(
            0,
            (0, -6, -24),
            (0, -10, -depth * 0.72),
            (0, -9, -depth),
            (0, -8, -depth),
            (0, -4, -depth * 0.93),
            (0, 5, -depth * 0.45),
            (0, 2, -9),
            0,
        )

    def leading(dx):
        return a(
            0,
            (0, 0, 0),
            (9, dx * 0.72, 9),
            (12, dx, 5),
            (14, dx, 6),
            (10, dx * 0.94, 5),
            (4, dx * 0.35, 8),
            (0, 0, 0),
            0,
        )

    def tucked(dx):
        return a(
            0,
            0,
            (-9, dx * 0.55, 12),
            (0, dx, 0),
            (0, dx, 0),
            (0, dx, 0),
            (-12, dx * 0.43, 16),
            (0, 0, 0),
            0,
        )

    tracks = {
        "F_Hip": lower(108 if lap else 101),
        "F_Waist": a(0, -12, 15, 34, 35, 23, -10, -6, 0),
        "F_Tail": a(0, -32, -59, -74, -76, -71, -48, -17, 0),
        "F_Tail2": a(0, -6, -22, -12, -12, -16, -13, -5, 0),
    }
    if lap:
        tracks.update(
            F_Neck=a(0, 9, -5, -18, -16, -10, 14, 7, 0),
            F_R_Leg_IK=leading(94),
            F_L_Leg_IK=tucked(49),
            F_L_Arm=a(0, 12, 5, -11, -13, -6, 15, 6, 0),
            F_L_Hand=a(0, -4, -10, -22, -21, -16, -8, -3, 0),
            F_L_Forearm=a(0, -17, -58, -78, -77, -58, -18, -8, 0),
            F_R_Arm=a(0, 8, 4, -5, -4, 3, 17, 5, 0),
            F_R_Forearm=a(0, 25, 35, 44, 46, 38, 22, 10, 0),
            F_Tail3=a(0, -19, -37, -32, -31, -27, -12, -4, 0),
            F_Tail4=a(0, -4, -27, -25, -23, -21, -13, -7, 0),
            F_Cloak_Bc2=a(0, -15, -55, -76, -78, -76, -42, -16, 0),
            F_Cloak_Bb5=a(0, -2, -8, -6, -7, -7, -6, -3, 0),
            F_Cloak_Bc3=a(0, -3, -10, -18, -18, -19, -14, -7, 0),
            F_Cloak_Bc6=a(0, -12, -54, -77, -77, -75, -37, -12, 0),
            F_Cloak_Bc9=a(0, -13, -48, -68, -68, -67, -33, -9, 0),
            F_Cloak_Bc13=a(0, -11, -58, -76, -74, -72, -38, -16, 0),
            F_Cloak_Bc14=a(0, -3, -16, -20, -22, -19, -16, -7, 0),
            F_Back_Hair=a(0, -4, -24, -34, -31, -27, -21, -8, 0),
        )
    else:
        tracks.update(
            F_Hand=a(0, 6, -10, -26, -26, -15, 6, 4, 0),
            IK_F_Foot_R=leading(82),
            IK_F_Foot_L=tucked(61),
            IK_F_Hand_L=a(
                0,
                (-8, -3, -4),
                (-40, -35, -13),
                (-68, -51, -20),
                (-67, -50, -20),
                (-60, -37, -20),
                (-19, -12, -4),
                0,
                0,
            ),
            IK_F_Hand_R=a(
                0, (5, 11, 11), (23, 26, 29), (29, 16, 42), (28, 16, 41), (20, 27, 36), (13, 15, 21), 0, 0
            ),
            F_Hair_K=a(0, -4, -29, -42, -40, -38, -23, -7, 0),
            F_Hair_I=a(0, -4, -23, -39, -38, -36, -20, -6, 0),
            F_Hair_H=a(0, -6, -25, -38, -37, -33, -18, -5, 0),
            F_Coat_M7=a(0, 0, (0, 0, 11), (0, 0, 25), (0, 0, 20), (0, 0, 14), 0, 0, 0),
            F_Weapon_A_B=a(0, -3, -25, -52, -54, -41, -10, -5, 0),
            F_Weapon_B=a(0, -2, -21, -37, -38, -31, -7, -3, 0),
            F_Coat_L=a(0, -7, -40, -78, -82, -68, -41, -9, 0),
            F_Coat_L_II=a(0, -9, -42, -72, -71, -67, -29, -6, 0),
        )
    return _reaction(1.36, tracks)

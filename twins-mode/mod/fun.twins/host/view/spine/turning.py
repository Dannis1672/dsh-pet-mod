"""Use the same fully rendered frame for both headings, including the face."""

from __future__ import annotations

from PySide6.QtCore import Qt


def mirror(image):
    """Flip the final pixel grid. Scaling each orientation separately can shift edges."""
    if hasattr(image, "flipped"):
        return image.flipped(Qt.Orientation.Horizontal)
    return image.mirrored(True, False)


def compatible(renderer, idle):
    if idle != "Relax":
        return False
    joints = renderer.rig.index.keys()
    if not {"F_Hip", "F_Waist", "F_Tail", "F_Tail2"} <= joints:
        return False
    if "F_L_Leg_IK" in joints:
        required = {
            "F_R_Leg_IK",
            "F_Neck",
            "F_L_Eye",
            "F_R_Eye",
            "F_L_Arm",
            "F_L_Forearm",
            "F_R_Arm",
            "F_R_Forearm",
            "F_L_Ear",
            "F_R_Ear",
            "F_Back_Hair",
            "F_Cloak_Bc2",
        }
    else:
        required = {
            "IK_F_Foot_L",
            "IK_F_Foot_R",
            "F_Hand",
            "F_EyeBall_L2",
            "F_EyeBall_R",
            "IK_F_Hand_L",
            "IK_F_Hand_R",
            "F_Ear_L",
            "F_Ear_R",
        }
    return required <= joints

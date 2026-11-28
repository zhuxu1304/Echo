import type { TalkingHead } from "@met4citizen/talkinghead";

/**
 * Seated framing behind the desk.
 *
 * TalkingHead avatars stand; the desk photo hides everything below a line. We
 * frame the camera on the avatar's own shoulder height so that line falls
 * about where a real desk meets a seated adult (≈ 33 cm below the shoulders).
 * Hands in gestures such as "shrug" then stay above the desk instead of
 * disappearing behind it.
 */

/** Desk back edge, as a fraction of the canvas height measured from its bottom.
 *  Must match .avatar-layer in consultation.css: the canvas starts at the scene
 *  bottom and is 85% tall; the desk edge behind the chair is 12.6% above the
 *  scene bottom (y ≈ 822 of 941 on the photo at x ≈ 24.8%). */
const DESK_LINE = 12.6 / 85;
/** World metres from the shoulders down to the desk edge, and up to the canvas top. */
const SHOULDER_TO_DESK = 0.33;
const SHOULDER_TO_TOP = 0.5;
/** TalkingHead's "upper" view: camera fov (deg) and base distance (m). */
const FOV_DEG = 10;
const UPPER_DISTANCE = 4.5;

export interface CameraFraming { cameraY: number; cameraDistance: number }

/** Pure helper: camera options for TalkingHead.setView("upper", …). */
export function seatedFraming(shoulderY: number, avatarHeight: number): CameraFraming {
  const desk = shoulderY - SHOULDER_TO_DESK;
  const top = shoulderY + SHOULDER_TO_TOP;
  const bottom = desk - DESK_LINE * (top - desk) / (1 - DESK_LINE);
  const tan = Math.tan((FOV_DEG / 2) * Math.PI / 180);
  const distance = (top - bottom) / (2 * tan);
  const centre = (top + bottom) / 2;
  // TalkingHead "upper": target y = (1 - cameraY) * tan * z + 2/3 * avatarHeight.
  return {
    cameraY: 1 - (centre - 2 * avatarHeight / 3) / (tan * distance),
    cameraDistance: distance - UPPER_DISTANCE,
  };
}

/** Aim the camera at a loaded avatar, jumping straight there. */
export function frameSeated(head: TalkingHead): void {
  const shoulder = head.armature.getObjectByName("LeftArm");
  if (!shoulder) return;
  const position = head.camera.position.clone();
  shoulder.getWorldPosition(position);
  // setView() glides the camera for 1 s unless no move is in progress
  // (cameraClock null); clearing it places the camera at once, so the patient
  // simply appears in the chair instead of sliding in from the default view.
  head.cameraClock = null;
  head.setView("upper", seatedFraming(position.y, head.avatarHeight));
}

/**
 * Idle poses that read wrongly for someone seated across a desk now that the
 * waist is visible: "hip" puts both hands on the hips, "turn" and "back" twist
 * the torso away from the doctor. They are swapped for calm seated poses.
 */
export function applySeatedPoses(head: TalkingHead): void {
  const poses = head.poseTemplates;
  head.poseTemplates = { ...poses, hip: poses.side, turn: poses.straight, back: poses.straight };
}

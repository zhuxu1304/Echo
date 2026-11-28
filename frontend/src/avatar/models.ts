// Stock Avaturn avatars (Mixamo rig, ARKit blend shapes + Oculus visemes).
// A case names one with `patient.avatar`; otherwise one is picked from sex and age.

export interface AvatarModel {
  name: string;
  url: string;
  body: "M" | "F";
}

const AVATARS: Record<string, AvatarModel> = {
  peter: { name: "peter", url: "/avatars/peter-facebuilder.glb", body: "M" },
  sophie: { name: "sophie", url: "/avatars/sophie-facebuilder.glb", body: "F" },
  angela: { name: "angela", url: "/avatars/angela-facebuilder.glb", body: "F" },
};

/** Women at or above this age get the older stock face. */
const OLDER_FEMALE_AGE = 45;

export interface AvatarPatient {
  patient_avatar: string | null;
  patient_sex: string;
  patient_age: number;
}

function bySexAndAge(sex: string, age: number): AvatarModel {
  const s = sex.trim().toLowerCase();
  if (s.startsWith("f") || s === "woman") return age >= OLDER_FEMALE_AGE ? AVATARS.angela : AVATARS.sophie;
  // Male, and the fallback when sex is missing or unrecognised.
  return AVATARS.peter;
}

export function resolveAvatar(patient: AvatarPatient): AvatarModel {
  const key = patient.patient_avatar;
  const named = key && Object.hasOwn(AVATARS, key) ? AVATARS[key] : undefined;
  return named ?? bySexAndAge(patient.patient_sex, patient.patient_age);
}
